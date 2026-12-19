use std::path::PathBuf;
use std::process::Command;

use tauri::{AppHandle, Manager};

/// The frozen engine (PyInstaller one-folder build) ships as the `engine/` resource
/// (design.md, decision 2). In `tauri dev` the resource folder is next to the debug binary.
fn engine_path(app: &AppHandle) -> Result<PathBuf, String> {
  let exe = if cfg!(windows) { "auto-dj.exe" } else { "auto-dj" };
  let path = app
    .path()
    .resource_dir()
    .map_err(|e| e.to_string())?
    .join("engine")
    .join(exe);
  if path.is_file() {
    Ok(path)
  } else {
    Err(format!("engine not found at {}", path.display()))
  }
}

/// Runs `auto-dj doctor --json` and returns its JSON. Exit 2 (tools missing) still prints
/// the full report, so only other exit codes or empty output are errors.
#[tauri::command]
fn engine_doctor(app: AppHandle) -> Result<String, String> {
  let mut cmd = Command::new(engine_path(&app)?);
  cmd.args(["doctor", "--json"]);
  #[cfg(windows)]
  {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
  }
  let out = cmd
    .output()
    .map_err(|e| format!("could not start the engine: {e}"))?;
  let stdout = String::from_utf8_lossy(&out.stdout).into_owned();
  match out.status.code() {
    Some(0) | Some(2) if !stdout.trim().is_empty() => Ok(stdout),
    code => Err(format!(
      "engine exited with {code:?}: {}",
      String::from_utf8_lossy(&out.stderr).trim()
    )),
  }
}

/// Debug builds only: with WAX_DROP_SMOKE=1 the app prints the rendered page text once the
/// engine check is on screen, then quits. CI uses this to check `tauri dev` end to end.
#[cfg(debug_assertions)]
#[tauri::command]
fn smoke_report(app: AppHandle, text: String) {
  println!("WAX_DROP_SMOKE_BEGIN\n{text}\nWAX_DROP_SMOKE_END");
  app.exit(0);
}

#[cfg(debug_assertions)]
fn start_smoke(app: &AppHandle) {
  if std::env::var_os("WAX_DROP_SMOKE").is_none() {
    return;
  }
  let app = app.clone();
  std::thread::spawn(move || {
    for _ in 0..120 {
      std::thread::sleep(std::time::Duration::from_secs(1));
      if let Some(window) = app.get_webview_window("main") {
        let _ = window.eval(
          "if (document.querySelector('[data-doctor]')) \
           window.__TAURI_INTERNALS__.invoke('smoke_report', { text: document.body.innerText })",
        );
      }
    }
    eprintln!("WAX_DROP_SMOKE: the engine check never appeared");
    std::process::exit(1);
  });
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  let builder = tauri::Builder::default();
  #[cfg(debug_assertions)]
  let builder = builder
    .setup(|app| {
      start_smoke(app.handle());
      Ok(())
    })
    .invoke_handler(tauri::generate_handler![engine_doctor, smoke_report]);
  #[cfg(not(debug_assertions))]
  let builder = builder.invoke_handler(tauri::generate_handler![engine_doctor]);
  builder
    .run(tauri::generate_context!())
    .expect("error while running Wax Drop");
}
