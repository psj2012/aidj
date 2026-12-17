//! AIDJ 桌面壳：启动 Python 引擎（aidj serve）并把它打印的 READY 行转成前端事件。
//!
//! 流程：
//! 1. spawn 引擎进程（开发态 `python -u -m aidj serve`，打包后是 sidecar exe）
//! 2. 读 stdout，遇到 `READY {"port":..,"token":..}` 就 emit("engine-ready", ..)
//! 3. 前端收到事件后连 ws://127.0.0.1:{port} 并先发 auth
//! 4. 托盘常驻：托盘菜单 播放/暂停 · 下一首 · 跳过这段话 · 显示主窗 · 退出；点 X = 退出
//! 5. 引擎看门狗：子进程意外退出 → 发 engine-restarting 并自动拉起

use std::io::BufReader;
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use tauri::menu::{Menu, MenuItem, PredefinedMenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{Emitter, Manager};

struct EngineChild(Mutex<Option<Child>>);

/// 最近一次引擎 READY 行的内容（port/token/pid）。前端挂载晚了错过 engine-ready 事件时，
/// 可以调 `engine_info` 命令主动来拿，避免竞态。
struct ReadyInfo(Mutex<Option<serde_json::Value>>);

static EXITING: AtomicBool = AtomicBool::new(false);
static MONITOR_STARTED: AtomicBool = AtomicBool::new(false);
/// 连续重启次数（拿到 READY 后归零）：短时间内反复崩溃时退避，避免疯狂拉起
static RESTART_COUNT: AtomicU32 = AtomicU32::new(0);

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
fn engine_candidates(app: &tauri::AppHandle) -> Vec<(String, Vec<String>, Option<String>)> {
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

    // 2) 打包形态一：可执行文件同目录下的 aidj-engine.exe（安装包 / 绿色版）
    //    注意：开发态 cargo build 会把 bundle.resources 里的 sidecar 复制到 target/debug，
    //    如果优先用它，开发模式就会跑起来一个没有 secrets.toml 的旧 exe。所以在仓库里
    //    （能向上找到 aidj/engine.py）一律跳过 sidecar，走下面的 python 候选。
    let repo = repo_root();
    // 是不是"在仓库里跑开发二进制"：exe 自身向上能找到 aidj/engine.py（即 target/debug/aidj-desktop.exe）。
    // 安装版的 exe 不在仓库里，照常优先用 sidecar。
    let exe_in_repo = std::env::current_exe()
        .ok()
        .map(|e| {
            let mut d = e.parent().map(|p| p.to_path_buf());
            while let Some(p) = d {
                if p.join("aidj").join("engine.py").exists() {
                    return true;
                }
                d = p.parent().map(|x| x.to_path_buf());
            }
            false
        })
        .unwrap_or(false);
    if !exe_in_repo {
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
        // 2b) 打包形态二：Tauri 资源目录（bundle.resources 放进去的 sidecar）
        if let Ok(res) = app.path().resource_dir() {
            for cand in [res.join("aidj-engine.exe"), res.join("binaries").join("aidj-engine.exe")] {
                if cand.exists() {
                    let cwd = cand.parent().map(|p| p.to_string_lossy().to_string());
                    out.push((cand.to_string_lossy().to_string(), vec![], cwd));
                }
            }
        }
    }

    // 3) 开发形态：python 解释器候选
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
    let candidates = engine_candidates(app);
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
            .env("PYTHONIOENCODING", "utf-8")
            // 引擎会盯着这个 pid：桌面壳不管以什么方式退出（崩溃/被任务管理器杀），
            // 引擎都自行退出，避免"没界面没图标但音乐还在响"的孤儿进程
            .env("AIDJ_PARENT_PID", std::process::id().to_string());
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
        std::thread::sleep(Duration::from_millis(450));
        if let Ok(Some(status)) = child.try_wait() {
            eprintln!("[aidj] {prog} 秒退 status={status:?}，试下一个候选");
            last_err = format!("{prog} 启动后立即退出 ({status})");
            continue;
        }
        eprintln!("[aidj] engine spawned pid={} via {prog}", child.id());
        attach_and_store(app, child);
        ensure_monitor(app);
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
                        RESTART_COUNT.store(0, Ordering::SeqCst);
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

/// 看门狗：引擎进程意外退出 → 清掉旧 READY → 通知前端 → 拉起新引擎。
fn ensure_monitor(app: &tauri::AppHandle) {
    if MONITOR_STARTED.swap(true, Ordering::SeqCst) {
        return;
    }
    let app = app.clone();
    std::thread::spawn(move || loop {
        std::thread::sleep(Duration::from_millis(1200));
        if EXITING.load(Ordering::SeqCst) {
            return;
        }
        let exit_status = match app.try_state::<EngineChild>() {
            Some(st) => {
                let mut g = st.0.lock().unwrap();
                match g.as_mut() {
                    Some(c) => match c.try_wait() {
                        Ok(Some(s)) => Some(s),
                        _ => None,
                    },
                    None => None,
                }
            }
            None => None,
        };
        let Some(status) = exit_status else {
            continue;
        };
        if let Some(st) = app.try_state::<EngineChild>() {
            *st.0.lock().unwrap() = None;
        }
        if let Some(st) = app.try_state::<ReadyInfo>() {
            *st.0.lock().unwrap() = None;
        }
        if EXITING.load(Ordering::SeqCst) {
            return;
        }
        let n = RESTART_COUNT.fetch_add(1, Ordering::SeqCst) + 1;
        eprintln!("[aidj] 引擎意外退出（{status}，第 {n} 次），自动重启");
        let _ = app.emit("engine-restarting", ());
        // 连续崩溃就退避：第 3 次起多等 3 秒
        let wait_ms = if n >= 3 { 3800 } else { 800 };
        std::thread::sleep(Duration::from_millis(wait_ms));
        if EXITING.load(Ordering::SeqCst) {
            return;
        }
        spawn_engine(&app);
        let _ = app.emit("engine-restarted", ());
    });
}

fn show_main(app: &tauri::AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

fn quit_app(app: &tauri::AppHandle) {
    EXITING.store(true, Ordering::SeqCst);
    if let Some(st) = app.try_state::<EngineChild>() {
        if let Some(mut c) = st.0.lock().unwrap().take() {
            let _ = c.kill();
        }
    }
    app.exit(0);
}

fn setup_tray(app: &tauri::AppHandle) -> tauri::Result<()> {
    let toggle = MenuItem::with_id(app, "toggle", "播放 / 暂停", true, None::<&str>)?;
    let skip_talk = MenuItem::with_id(app, "skip_talk", "跳过这段话", true, None::<&str>)?;
    let next = MenuItem::with_id(app, "next", "下一首", true, None::<&str>)?;
    let show = MenuItem::with_id(app, "show", "显示主窗口", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "退出 AIDJ", true, None::<&str>)?;
    let sep1 = PredefinedMenuItem::separator(app)?;
    let sep2 = PredefinedMenuItem::separator(app)?;
    let menu = Menu::with_items(app, &[&toggle, &skip_talk, &next, &sep1, &show, &sep2, &quit])?;

    let mut builder = TrayIconBuilder::with_id("aidj-tray")
        .tooltip("AIDJ 电台")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "quit" => quit_app(app),
            "show" => show_main(app),
            id => {
                let _ = app.emit("tray-action", id.to_string());
            }
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_main(tray.app_handle());
            }
        });
    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    builder.build(app)?;
    Ok(())
}

#[tauri::command]
fn restart_engine(app: tauri::AppHandle) {
    if let Some(state) = app.try_state::<EngineChild>() {
        if let Some(mut c) = state.0.lock().unwrap().take() {
            let _ = c.kill();
        }
    }
    if let Some(st) = app.try_state::<ReadyInfo>() {
        *st.0.lock().unwrap() = None;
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

#[tauri::command]
fn quit(app: tauri::AppHandle) {
    quit_app(&app);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            show_main(app);
        }))
        .manage(EngineChild(Mutex::new(None)))
        .manage(ReadyInfo(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![
            restart_engine,
            engine_status,
            engine_info,
            quit
        ])
        .setup(|app| {
            spawn_engine(app.handle());
            if let Err(e) = setup_tray(app.handle()) {
                eprintln!("[aidj] 托盘初始化失败：{e}");
            }
            Ok(())
        })
        .on_window_event(|window, event| match event {
            // 点 X = 真正退出（停掉引擎、停止播放）。之前是"隐藏到托盘"，
            // 但 Win11 新托盘图标默认收在溢出区里，用户会以为程序没了而音乐还在放。
            // 托盘仍常驻：最小化不退出，托盘左键恢复主窗，右键菜单「退出」。
            tauri::WindowEvent::CloseRequested { .. } => {
                quit_app(window.app_handle());
            }
            tauri::WindowEvent::Destroyed => {
                if let Some(state) = window.try_state::<EngineChild>() {
                    if let Some(mut c) = state.0.lock().unwrap().take() {
                        let _ = c.kill();
                    }
                }
            }
            _ => {}
        })
        .run(tauri::generate_context!())
        .expect("error while running aidj desktop");
}
