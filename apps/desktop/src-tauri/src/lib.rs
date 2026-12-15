//! AIDJ 桌面壳：启动 Python 引擎（aidj serve）并把它打印的 READY 行转成前端事件。
//!
//! 流程：
//! 1. spawn 引擎进程（开发态 `python -u -m aidj serve`，打包后是 sidecar exe）
//! 2. 读 stdout，遇到 `READY {"port":..,"token":..}` 就 emit("engine-ready", ..)
//! 3. 前端收到事件后连 ws://127.0.0.1:{port} 并先发 auth
//! 4. 窗口关闭 / 应用退出时 kill 引擎

use std::io::{BufRead, BufReader};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use tauri::{Emitter, Manager};

struct EngineChild(Mutex<Option<Child>>);

/// 最近一次引擎 READY 行的内容（port/token/pid）。前端挂载晚了错过 engine-ready 事件时，
/// 可以调 `engine_info` 命令主动来拿，避免竞态。
struct ReadyInfo(Mutex<Option<serde_json::Value>>);

fn engine_command() -> (String, Vec<String>, Option<String>) {
    // 1) 显式覆盖：AIDJ_ENGINE_CMD="python -u -m aidj serve"
    if let Ok(cmd) = std::env::var("AIDJ_ENGINE_CMD") {
        let mut parts = cmd.split_whitespace().map(|s| s.to_string());
        let prog = parts.next().unwrap_or_else(|| "python".into());
        return (prog, parts.collect(), std::env::var("AIDJ_ENGINE_CWD").ok());
    }
    // 2) 打包形态：可执行文件同目录下的 aidj-engine.exe
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let sidecar = dir.join("aidj-engine.exe");
            if sidecar.exists() {
                return (sidecar.to_string_lossy().to_string(), vec![], None);
            }
        }
    }
    // 3) 开发形态：从 src-tauri 往上找到含 aidj/engine.py 的仓库根，再 `python -u -m aidj serve`
    let mut repo = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).to_path_buf();
    loop {
        if repo.join("aidj").join("engine.py").exists() {
            break;
        }
        if !repo.pop() {
            break;
        }
    }
    (
        "python".to_string(),
        vec!["-u".into(), "-m".into(), "aidj".into(), "serve".into()],
        Some(repo.to_string_lossy().to_string()),
    )
}

fn spawn_engine(app: &tauri::AppHandle) {
    let (prog, args, cwd) = engine_command();
    eprintln!("[aidj] spawn: prog={prog} args={args:?} cwd={cwd:?}");
    let mut cmd = Command::new(&prog);
    cmd.args(&args)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .stdin(Stdio::null());
    if let Some(c) = cwd {
        cmd.current_dir(c);
    }
    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let mut child = match cmd.spawn() {
        Ok(c) => {
            eprintln!("[aidj] engine spawned pid={}", c.id());
            c
        }
        Err(e) => {
            eprintln!("[aidj] spawn FAILED: {e}");
            let _ = app.emit("engine-error", format!("启动引擎失败: {e}"));
            return;
        }
    };
    let stdout = child.stdout.take();
    let stderr = child.stderr.take();

    if let Some(out) = stdout {
        let app2 = app.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(out).lines().map_while(Result::ok) {
                eprintln!("[engine] {line}");
                if let Some(rest) = line.strip_prefix("READY ") {
                    if let Ok(v) = serde_json::from_str::<serde_json::Value>(rest) {
                        if let Some(st) = app2.try_state::<ReadyInfo>() {
                            *st.0.lock().unwrap() = Some(v.clone());
                        }
                        let _ = app2.emit("engine-ready", v);
                        continue;
                    }
                }
                let _ = app2.emit("engine-log", line);
            }
        });
    }
    if let Some(err) = stderr {
        let app3 = app.clone();
        std::thread::spawn(move || {
            for line in BufReader::new(err).lines().map_while(Result::ok) {
                eprintln!("[engine:err] {line}");
                let _ = app3.emit("engine-log", line);
            }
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
