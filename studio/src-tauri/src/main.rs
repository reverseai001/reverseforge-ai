// The window starts the Python engine as its own process and passes typed requests to it, one JSON object per line.
// There is no network port. The engine checks every request; workers are separate processes and outlive the window.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod rescue;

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
    told: bool, // its unexpected end is in the log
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
    command.stdin(Stdio::piped()).stdout(Stdio::piped());
    command.stderr(rescue::engine_errors().map(Stdio::from).unwrap_or_else(Stdio::null)); // a start that fails says why only here
    #[cfg(windows)]
    std::os::windows::process::CommandExt::creation_flags(&mut command, 0x0800_0000); // CREATE_NO_WINDOW
    let mut child = command.spawn().inspect_err(|e| rescue::note("ERROR", "engine.start", None, Some(json!({"type": e.kind().to_string(), "text": e.to_string()})), Value::Null))?;
    rescue::note("INFO", "engine.start", None, None, json!({"pid": child.id()}));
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
    Ok(Running { child, input, waiting, told: false })
}

impl Engine {
    fn stop(&self) {
        if let Some(Running { mut child, input, .. }) = self.running.lock().unwrap().take() {
            drop(input); // the engine ends when its input ends
            std::thread::spawn(move || {
                for _ in 0..30 {
                    if let Ok(Some(end)) = child.try_wait() {
                        rescue::note("INFO", "engine.end", None, None, json!({"code": end.code()}));
                        return;
                    }
                    std::thread::sleep(Duration::from_millis(100));
                }
                rescue::note("WARNING", "engine.killed", Some("It did not end within three seconds"), None, Value::Null);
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
            let state = engine.child.try_wait();
            if !matches!(state, Ok(None)) {
                if !std::mem::replace(&mut engine.told, true) {
                    rescue::note("ERROR", "engine.lost", Some("The engine ended by itself"), None, json!({"code": state.ok().flatten().and_then(|s| s.code())}));
                }
                return Err(OFFLINE.into()); // only the person starts it again
            }
            let id = self.next.fetch_add(1, Ordering::Relaxed);
            engine.waiting.lock().unwrap().insert(id, send);
            let line = json!({"id": id, "method": &method, "params": params}).to_string() + "\n";
            if engine.input.write_all(line.as_bytes()).and_then(|_| engine.input.flush()).is_err() {
                engine.waiting.lock().unwrap().remove(&id);
                return Err(OFFLINE.into());
            }
        }
        receive.recv_timeout(Duration::from_secs(200)).map_err(|e| {
            rescue::note("ERROR", "engine.silent", Some(&method), Some(json!({"type": "no answer", "text": e.to_string()})), Value::Null);
            OFFLINE.into()
        })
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

/// The window ends in the usual way, so that the engine ends too before an installer changes its files.
#[tauri::command(async)]
fn quit(app: AppHandle) {
    app.exit(0);
}

/// A fault of the page while the engine is away; otherwise the engine keeps it.
#[tauri::command(async)]
fn page_fault(error: Value) {
    static KEPT: AtomicU64 = AtomicU64::new(0); // a page that fails again and again must not fill the disk
    if KEPT.fetch_add(1, Ordering::Relaxed) < 200 {
        rescue::note("ERROR", "page", error.get("where").and_then(Value::as_str), Some(error.clone()), Value::Null);
    }
}

/// The package for help, made without the engine. The person chooses the folder; None: nothing was chosen.
#[tauri::command(async)]
fn rescue_package(app: AppHandle) -> Result<Option<String>, String> {
    let Some(folder) = app.dialog().file().blocking_pick_folder().and_then(|p| p.into_path().ok()) else { return Ok(None) };
    rescue::package(env!("CARGO_PKG_VERSION"), &folder).map(|p| Some(p.display().to_string())).map_err(|e| e.to_string())
}

/// Where a dialog begins: only a folder that is there now. For anything else the system decides, as before.
fn begins_at(start: Option<String>) -> Option<PathBuf> {
    start.map(PathBuf::from).filter(|p| p.is_absolute() && p.is_dir())
}

/// The dialog of the system. The window gets only the paths that the person chose.
#[tauri::command(async)]
fn pick(app: AppHandle, kind: String, start: Option<String>) -> Vec<String> {
    let mut dialog = app.dialog().file();
    if let Some(folder) = begins_at(start) {
        dialog = dialog.set_directory(folder);
    }
    let chosen = match kind.as_str() {
        "folder" => dialog.blocking_pick_folder().map(|p| vec![p]),
        "files" => dialog.blocking_pick_files(),
        _ => None,
    };
    chosen.unwrap_or_default().into_iter().filter_map(|p| p.into_path().ok()).filter_map(|p| p.to_str().map(String::from)).collect()
}

/// Sites whose pages the window may open in the browser of the person.
const SITES: [&str; 38] = ["drive.google.com", "console.cloud.google.com", "aistudio.google.com", "console.curseforge.com", "www.curseforge.com", "mod.io", "steamcommunity.com", "store.steampowered.com", "steamdb.info", "thunderstore.io", "modrinth.com", "github.com", "gamebanana.com", "www.nexusmods.com", "www.google.com", "www.nuget.org", "www.npmjs.com", "central.sonatype.com", "crates.io", "pypi.org", "learn.microsoft.com", "stackoverflow.com", "reverseengineering.stackexchange.com", "adoptium.net", "apktool.org", "cmake.org", "developer.android.com", "developer.nvidia.com", "dotnet.microsoft.com", "gcc.gnu.org", "gradle.org", "pytorch.org", "sourceware.org", "visualstudio.microsoft.com", "winlibs.com", "www.nvidia.com", "huggingface.co", "openmodeldb.info"];

fn allowed(url: &str) -> bool {
    let Some(rest) = url.strip_prefix("https://") else { return false };
    let host = rest.split(['/', '?', '#']).next().unwrap_or("");
    SITES.contains(&host) && url.len() <= 1500 && url.bytes().all(|b| b.is_ascii_alphanumeric() || b"-._~:/?#[]@!$&()*+,;=%".contains(&b))
}

/// From half to twice the size. The scaling of the system still counts on top of it.
fn zoom_allowed(factor: f64) -> bool {
    (0.5..=2.0).contains(&factor)
}

/// The size of everything in the window.
#[tauri::command]
fn zoom(window: tauri::WebviewWindow, factor: f64) -> bool {
    zoom_allowed(factor) && window.set_zoom(factor).is_ok()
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
    fn a_dialog_begins_only_in_a_real_folder() {
        let here = std::env::temp_dir();
        assert_eq!(super::begins_at(here.to_str().map(String::from)), Some(here.clone()));
        for bad in [String::new(), String::from("relative"), here.join("not-there-rf").to_string_lossy().into_owned(), String::from("search-ms:query=x")] {
            assert_eq!(super::begins_at(Some(bad)), None);
        }
        assert_eq!(super::begins_at(None), None);
    }

    #[test]
    fn only_sizes_that_can_be_read() {
        assert!([0.5, 0.9, 1.0, 1.5, 2.0].into_iter().all(super::zoom_allowed));
        assert!(![0.0, 0.49, 2.01, -1.0, f64::NAN, f64::INFINITY].into_iter().any(super::zoom_allowed));
    }

    #[test]
    fn only_known_pages() {
        for good in ["https://store.steampowered.com/app/489830/", "https://steamdb.info/app/489830/patchnotes/", "https://modrinth.com/mod/sodium", "https://www.google.com/search?q=site%3Amod.io+a", "https://www.npmjs.com/package/@types/node", "https://drive.google.com/drive/folders/1AbC_d-9", "https://steamcommunity.com/sharedfiles/filedetails/?id=1"] {
            assert!(super::allowed(good), "{good}");
        }
        for bad in ["https://steamdb.info.evil.test/app/1/", "http://modrinth.com/", "https://modrinth.com.evil.test/", "https://a@modrinth.com.evil.test/", "https://github.com@evil.test/", "https://github.com:81/", "https://github.com\\@evil.test", "https://github.com/a b", "https://github.com/\"&calc", "file:///etc/passwd", "calc.exe", ""] {
            assert!(!super::allowed(bad), "{bad}");
        }
    }
}

fn main() {
    let mut args = std::env::args_os().skip(1);
    if args.next().is_some_and(|a| a == "--diagnostics") {
        // Nothing of the window is needed for this, so it also helps when the window itself does not open.
        let folder = args.next().map(PathBuf::from).unwrap_or_else(rescue::standard_folder);
        let done = rescue::package(env!("CARGO_PKG_VERSION"), &folder);
        match &done {
            Ok(p) => println!("{}", p.display()),
            Err(e) => eprintln!("{e}"),
        }
        std::process::exit(i32::from(done.is_err()));
    }
    rescue::begin(env!("CARGO_PKG_VERSION"));
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Engine::default())
        .invoke_handler(tauri::generate_handler![engine_call, engine_restart, quit, pick, open_page, page_fault, rescue_package, zoom])
        .build(tauri::generate_context!())
        .expect("the window could not start")
        .run(|app, event| {
            if let tauri::RunEvent::Exit = event {
                app.state::<Engine>().stop();
                rescue::end();
            }
        });
}
