// The window starts the Python engine as its own process and passes typed requests to it, one JSON object per line.
// There is no network port. The engine checks every request; workers are separate processes and outlive the window.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::mpsc::{channel, Sender};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::{AppHandle, Manager, State};
use tauri_plugin_dialog::DialogExt;

const OFFLINE: &str = "offline";
type Waiting = Arc<Mutex<HashMap<u64, Sender<Value>>>>;

struct Running {
    child: Child,
    input: ChildStdin,
    waiting: Waiting,
}

#[derive(Default)]
struct Engine {
    running: Mutex<Option<Running>>,
    next: AtomicU64,
}

/// Python and the folder that holds the reverseforge package: installed next to the window, or a checkout.
fn place(app: &AppHandle) -> (PathBuf, PathBuf) {
    let windows = cfg!(windows);
    if let Ok(base) = app.path().resource_dir() {
        let engine = base.join("engine");
        let python = engine.join(if windows { "python/python.exe" } else { "python/bin/python3" });
        if python.is_file() {
            return (plain(python), plain(engine.join("app")));
        }
    }
    let python = std::env::var_os("REVERSEFORGE_PYTHON").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(if windows { "python" } else { "python3" }));
    (python, PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../.."))
}

/// Python does not accept every path that starts with \\?\.
fn plain(p: PathBuf) -> PathBuf {
    match p.to_str().and_then(|s| s.strip_prefix(r"\\?\")) {
        Some(s) if !s.starts_with("UNC") => PathBuf::from(s),
        _ => p,
    }
}

fn start(app: &AppHandle) -> std::io::Result<Running> {
    let (python, code) = place(app);
    let mut command = Command::new(python);
    command.args(["-m", "reverseforge.studio"]).current_dir(&code).env("PYTHONPATH", &code).env("PYTHONUTF8", "1").env("PYTHONDONTWRITEBYTECODE", "1");
    command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)]
    std::os::windows::process::CommandExt::creation_flags(&mut command, 0x0800_0000); // CREATE_NO_WINDOW
    let mut child = command.spawn()?;
    let input = child.stdin.take().expect("stdin is piped");
    let output = child.stdout.take().expect("stdout is piped");
    let waiting: Waiting = Arc::default();
    let answers = waiting.clone();
    std::thread::spawn(move || {
        for line in BufReader::new(output).lines() {
            let Ok(line) = line else { break };
            let Ok(answer) = serde_json::from_str::<Value>(&line) else { continue };
            let id = answer.get("id").and_then(Value::as_u64);
            if let Some(send) = id.and_then(|id| answers.lock().unwrap().remove(&id)) {
                let _ = send.send(answer);
            }
        }
        answers.lock().unwrap().clear(); // whoever still waits learns that the engine ended
    });
    Ok(Running { child, input, waiting })
}

impl Engine {
    fn stop(&self) {
        if let Some(Running { mut child, input, .. }) = self.running.lock().unwrap().take() {
            drop(input); // the engine ends when its input ends
            std::thread::spawn(move || {
                for _ in 0..30 {
                    if matches!(child.try_wait(), Ok(Some(_))) {
                        return;
                    }
                    std::thread::sleep(Duration::from_millis(100));
                }
                let _ = child.kill();
                let _ = child.wait();
            });
        }
    }

    fn call(&self, app: &AppHandle, method: String, params: Value) -> Result<Value, String> {
        let (send, receive) = channel();
        {
            let mut running = self.running.lock().unwrap();
            if running.is_none() {
                *running = Some(start(app).map_err(|_| OFFLINE)?);
            }
            let engine = running.as_mut().unwrap();
            if !matches!(engine.child.try_wait(), Ok(None)) {
                return Err(OFFLINE.into()); // only the person starts it again
            }
            let id = self.next.fetch_add(1, Ordering::Relaxed);
            engine.waiting.lock().unwrap().insert(id, send);
            let line = json!({"id": id, "method": method, "params": params}).to_string() + "\n";
            if engine.input.write_all(line.as_bytes()).and_then(|_| engine.input.flush()).is_err() {
                engine.waiting.lock().unwrap().remove(&id);
                return Err(OFFLINE.into());
            }
        }
        receive.recv_timeout(Duration::from_secs(200)).map_err(|_| OFFLINE.into())
    }
}

#[tauri::command(async)]
fn engine_call(app: AppHandle, engine: State<'_, Engine>, method: String, params: Value) -> Result<Value, String> {
    engine.call(&app, method, params)
}

#[tauri::command(async)]
fn engine_restart(engine: State<'_, Engine>) {
    engine.stop();
}

/// The dialog of the system. The window gets only the paths that the person chose.
#[tauri::command(async)]
fn pick(app: AppHandle, kind: String) -> Vec<String> {
    let dialog = app.dialog().file();
    let chosen = match kind.as_str() {
        "folder" => dialog.blocking_pick_folder().map(|p| vec![p]),
        "files" => dialog.blocking_pick_files(),
        _ => None,
    };
    chosen.unwrap_or_default().into_iter().filter_map(|p| p.into_path().ok()).filter_map(|p| p.to_str().map(String::from)).collect()
}

/// Sites whose pages the window may open in the browser of the person.
const SITES: [&str; 8] = ["store.steampowered.com", "steamdb.info", "thunderstore.io", "modrinth.com", "github.com", "gamebanana.com", "www.nexusmods.com", "www.google.com"];

fn allowed(url: &str) -> bool {
    let Some(rest) = url.strip_prefix("https://") else { return false };
    let host = rest.split(['/', '?', '#']).next().unwrap_or("");
    SITES.contains(&host) && url.len() <= 1500 && url.bytes().all(|b| b.is_ascii_alphanumeric() || b"-._~:/?#[]@!$&()*+,;=%".contains(&b))
}

/// No shell is involved: the address is one argument of the program that opens it.
#[tauri::command(async)]
fn open_page(url: String) -> bool {
    let program = if cfg!(windows) { "explorer.exe" } else { "xdg-open" };
    allowed(&url) && Command::new(program).arg(&url).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn().is_ok()
}

#[cfg(test)]
mod tests {
    #[test]
    fn only_known_pages() {
        for good in ["https://store.steampowered.com/app/489830/", "https://steamdb.info/app/489830/patchnotes/", "https://modrinth.com/mod/sodium", "https://www.google.com/search?q=site%3Amod.io+a"] {
            assert!(super::allowed(good), "{good}");
        }
        for bad in ["https://steamdb.info.evil.test/app/1/", "http://modrinth.com/", "https://modrinth.com.evil.test/", "https://a@modrinth.com.evil.test/", "https://github.com@evil.test/", "https://github.com:81/", "https://github.com\\@evil.test", "https://github.com/a b", "https://github.com/\"&calc", "file:///etc/passwd", "calc.exe", ""] {
            assert!(!super::allowed(bad), "{bad}");
        }
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Engine::default())
        .invoke_handler(tauri::generate_handler![engine_call, engine_restart, pick, open_page])
        .build(tauri::generate_context!())
        .expect("the window could not start")
        .run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                app.state::<Engine>().stop();
            }
        });
}
