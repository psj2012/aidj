//! AIDJ 桌面壳：启动 Python 引擎（aidj serve）并把它打印的 READY 行转成前端事件。
//!
//! 流程：
//! 1. spawn 引擎进程（开发态 `python -u -m aidj serve`，打包后是 sidecar exe）
//! 2. 读 stdout，遇到 `READY {"port":..,"token":..}` 就 emit("engine-ready", ..)
//! 3. 前端收到事件后连 ws://127.0.0.1:{port} 并先发 auth
//! 4. 窗口关闭 / 应用退出时 kill 引擎

use std::io::BufReader;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use tauri::{Emitter, Manager};

struct EngineChild(Mutex<Option<Child>>);

/// 最近一次引擎 READY 行的内容（port/token/pid）。前端挂载晚了错过 engine-ready 事件时，
/// 可以调 `engine_info` 命令主动来拿，避免竞态。
struct ReadyInfo(Mutex<Option<serde_json::Value>>);

/// 从 src-tauri 往上找含 aidj/engine.py 的仓库根（开发态用）。
fn repo_root() -> Option<String> {
    let mut repo = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).to_path_buf();
    loop {
        if repo.join("aidj").join("engine.py").exists() {
            return Some(repo.to_string_lossy().to_string());
        }
        if !repo.pop() {
            return None;
        }
    }
}

/// 按优先级排列的启动候选：(程序, 完整参数, 工作目录)。
/// 这样即使 `python` 被解析到 Microsoft Store 的占位 stub（秒退），也能落到真正的解释器上。
fn engine_candidates() -> Vec<(String, Vec<String>, Option<String>)> {
    let mut out: Vec<(String, Vec<String>, Option<String>)> = Vec::new();

    // 1) 显式覆盖：AIDJ_ENGINE_CMD="python -u -m aidj serve"
    if let Ok(cmd) = std::env::var("AIDJ_ENGINE_CMD") {
        let mut parts = cmd.split_whitespace().map(|s| s.to_string());
        if let Some(prog) = parts.next() {
            out.push((
                prog,
                parts.collect(),
                std::env::var("AIDJ_ENGINE_CWD").ok().or_else(repo_root),
            ));
        }
    }

    // 2) 打包形态：可执行文件同目录下的 aidj-engine.exe
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let sidecar = dir.join("aidj-engine.exe");
            if sidecar.exists() {
                out.push((sidecar.to_string_lossy().to_string(), vec![], Some(
                    dir.to_string_lossy().to_string(),
                )));
            }
        }
    }

    // 3) 开发形态：python 解释器候选
    let repo = repo_root();
    let serve_args = || vec!["-u".to_string(), "-m".into(), "aidj".into(), "serve".into()];
    if let Ok(p) = std::env::var("AIDJ_PYTHON") {
        out.push((p, serve_args(), repo.clone()));
    }
    out.push(("python".into(), serve_args(), repo.clone()));
    // 显式扫 %LOCALAPPDATA%\Programs\Python\Python3*\python.exe（避开 PATH 里的 WindowsApps 占位 stub）
    if let Ok(local) = std::env::var("LOCALAPPDATA") {
        if let Ok(rd) = std::fs::read_dir(std::path::Path::new(&local).join("Programs").join("Python")) {
            let mut hits: Vec<String> = rd
                .flatten()
                .map(|e| e.path().join("python.exe"))
                .filter(|p| p.exists())
                .map(|p| p.to_string_lossy().to_string())
                .collect();
            hits.sort(); // 版本号越大排后面，倒序让新版本优先
            hits.reverse();
            for h in hits {
                out.push((h, serve_args(), repo.clone()));
            }
        }
    }
    out.push(("py".into(), vec!["-3".into(), "-u".into(), "-m".into(), "aidj".into(), "serve".into()], repo));
    out
}

fn spawn_engine(app: &tauri::AppHandle) {
    let candidates = engine_candidates();
    let mut last_err = String::from("no candidates");

    for (prog, args, cwd) in candidates {
        eprintln!("[aidj] try: prog={prog} args={args:?} cwd={cwd:?}");
        let mut cmd = Command::new(&prog);
        cmd.args(&args)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .stdin(Stdio::null())
            // 引擎输出统一走 UTF-8，不然 GBK 字节会让下面的读取线程解码失败
            .env("PYTHONUTF8", "1")
            .env("PYTHONIOENCODING", "utf-8");
        if let Some(c) = cwd {
            cmd.current_dir(c);
        }
        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
        }
        let mut child = match cmd.spawn() {
            Ok(c) => c,
            Err(e) => {
                eprintln!("[aidj] spawn {prog} failed: {e}");
                last_err = format!("{prog}: {e}");
                continue;
            }
        };
        // 等一小会儿看它会不会秒退（WindowsApps 的 python stub / 缺模块 / 解释器坏了）
        std::thread::sleep(std::time::Duration::from_millis(450));
        if let Ok(Some(status)) = child.try_wait() {
            eprintln!("[aidj] {prog} 秒退 status={status:?}，试下一个候选");
            last_err = format!("{prog} 启动后立即退出 ({status})");
            continue;
        }
        eprintln!("[aidj] engine spawned pid={} via {prog}", child.id());
        attach_and_store(app, child);
        return;
    }
    eprintln!("[aidj] all candidates failed: {last_err}");
    let _ = app.emit("engine-error", format!("启动引擎失败：{last_err}"));
}

/// 逐行读子进程输出，非法 UTF-8 用替换符兜底（不会像 BufRead::lines() 那样整条线程挂掉）。
fn read_lines_lossy<R: std::io::Read>(r: R, mut f: impl FnMut(String)) {
    use std::io::BufRead;
    let mut reader = BufReader::new(r);
    let mut buf: Vec<u8> = Vec::new();
    loop {
        buf.clear();
        match reader.read_until(b'\n', &mut buf) {
            Ok(0) => return,
            Ok(_) => {
                let line = String::from_utf8_lossy(&buf);
                f(line.trim_end_matches(['\r', '\n']).to_string());
            }
            Err(_) => return,
        }
    }
}

fn attach_and_store(app: &tauri::AppHandle, mut child: Child) {
    let stdout = child.stdout.take();
    let stderr = child.stderr.take();

    if let Some(out) = stdout {
        let app2 = app.clone();
        std::thread::spawn(move || {
            read_lines_lossy(out, |line| {
                eprintln!("[engine] {line}");
                if let Some(rest) = line.strip_prefix("READY ") {
                    if let Ok(v) = serde_json::from_str::<serde_json::Value>(rest) {
                        if let Some(st) = app2.try_state::<ReadyInfo>() {
                            *st.0.lock().unwrap() = Some(v.clone());
                        }
                        let _ = app2.emit("engine-ready", v);
                        return;
                    }
                }
                let _ = app2.emit("engine-log", line);
            });
        });
    }
    if let Some(err) = stderr {
        let app3 = app.clone();
        std::thread::spawn(move || {
            read_lines_lossy(err, |line| {
                eprintln!("[engine:err] {line}");
                let _ = app3.emit("engine-log", line);
            });
        });
    }

    if let Some(state) = app.try_state::<EngineChild>() {
        *state.0.lock().unwrap() = Some(child);
    }
}

#[tauri::command]
fn restart_engine(app: tauri::AppHandle) {
    if let Some(state) = app.try_state::<EngineChild>() {
        if let Some(mut c) = state.0.lock().unwrap().take() {
            let _ = c.kill();
        }
    }
    spawn_engine(&app);
}

#[tauri::command]
fn engine_status(app: tauri::AppHandle) -> bool {
    app.try_state::<EngineChild>()
        .map(|s| s.0.lock().unwrap().is_some())
        .unwrap_or(false)
}

#[tauri::command]
fn engine_info(app: tauri::AppHandle) -> Option<serde_json::Value> {
    app.try_state::<ReadyInfo>()
        .and_then(|s| s.0.lock().unwrap().clone())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(EngineChild(Mutex::new(None)))
        .manage(ReadyInfo(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![restart_engine, engine_status, engine_info])
        .setup(|app| {
            spawn_engine(app.handle());
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if let Some(state) = window.try_state::<EngineChild>() {
                    if let Some(mut c) = state.0.lock().unwrap().take() {
                        let _ = c.kill();
                    }
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running aidj desktop");
}
