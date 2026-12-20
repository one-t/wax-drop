//! The app's own yt-dlp, ffmpeg, ffprobe and Deno (design.md, decision 7; bug #34). At startup the
//! tools missing from the app's tools folder are downloaded and verified (`wax-drop-tools`), with
//! progress sent to the window as `tools` events; every engine command runs with
//! `AUTO_DJ_TOOLS_DIR` pointing at that folder, so nobody has to install anything.

use std::ffi::OsString;
use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Condvar, Mutex};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};
use wax_drop_tools::{Manifest, current_platform, install, missing};

use crate::tray::smoke_log;

pub(crate) const ENV: &str = "AUTO_DJ_TOOLS_DIR";

#[derive(Clone, Serialize, PartialEq, Debug)]
#[serde(tag = "state", rename_all = "snake_case")]
pub(crate) enum ToolsStatus {
  Checking,
  /// Downloading tool `step` of `steps` (1-based); `received`/`total` bytes of this one.
  Downloading { name: String, step: usize, steps: usize, received: u64, total: u64 },
  Ready,
  Failed { message: String },
}

pub(crate) struct Tools {
  status: Mutex<ToolsStatus>,
  changed: Condvar,
  busy: AtomicBool,
}

impl Default for Tools {
  fn default() -> Self {
    Tools { status: Mutex::new(ToolsStatus::Checking), changed: Condvar::new(), busy: AtomicBool::new(false) }
  }
}

/// The tools folder: `tools` in the app's data folder. `AUTO_DJ_TOOLS_DIR`, when set (CI, hand
/// checks), overrides it, like `AUTO_DJ_HOME` does for the engine's settings folder.
pub(crate) fn dir(app: &AppHandle) -> PathBuf {
  if let Some(dir) = std::env::var_os(ENV).filter(|d| !d.is_empty()) {
    return PathBuf::from(dir);
  }
  app
    .path()
    .app_data_dir()
    .unwrap_or_else(|_| std::env::temp_dir().join("Wax Drop"))
    .join("tools")
}

/// What every engine command gets added to its environment.
pub(crate) fn engine_env(app: &AppHandle) -> OsString {
  dir(app).into_os_string()
}

fn set(app: &AppHandle, status: ToolsStatus) {
  let tools = app.state::<Tools>();
  *tools.status.lock().unwrap() = status.clone();
  tools.changed.notify_all();
  let _ = app.emit("tools", status);
}

pub(crate) fn status(app: &AppHandle) -> ToolsStatus {
  app.state::<Tools>().status.lock().unwrap().clone()
}

/// Blocks until the tools are ready (Ok) or could not be fetched (Err with the message).
pub(crate) fn wait_ready(app: &AppHandle) -> Result<(), String> {
  let tools = app.state::<Tools>();
  let mut status = tools.status.lock().unwrap();
  loop {
    match &*status {
      ToolsStatus::Ready => return Ok(()),
      ToolsStatus::Failed { message } => return Err(message.clone()),
      _ => {}
    }
    status = tools.changed.wait(status).unwrap();
  }
}

/// Downloads whatever is missing from the tools folder, in the background. Does nothing if a
/// check is already running. Offline with every tool present is fine: nothing is fetched.
pub(crate) fn ensure(app: &AppHandle) {
  if app.state::<Tools>().busy.swap(true, Ordering::SeqCst) {
    return;
  }
  set(app, ToolsStatus::Checking);
  let app = app.clone();
  std::thread::spawn(move || {
    let result = fetch_missing(&app);
    app.state::<Tools>().busy.store(false, Ordering::SeqCst);
    match result {
      Ok(()) => {
        smoke_log(&format!("tools: ready in {}", dir(&app).display()));
        set(&app, ToolsStatus::Ready);
      }
      Err(message) => {
        smoke_log(&format!("tools: failed: {message}"));
        set(&app, ToolsStatus::Failed { message });
      }
    }
  });
}

fn fetch_missing(app: &AppHandle) -> Result<(), String> {
  // Linux (development only) is not in the manifest: the engine uses tools from PATH there.
  let Some(platform) = current_platform() else { return Ok(()) };
  let manifest = Manifest::bundled();
  let downloads = manifest.for_platform(platform).unwrap_or_default();
  let folder = dir(app);
  let todo = missing(downloads, &folder);
  let steps = todo.len();
  for (i, d) in todo.into_iter().enumerate() {
    smoke_log(&format!("tools: downloading {} {}", d.name, d.version));
    let mut last_percent = u64::MAX;
    install(d, &folder, |received, total| {
      let percent = if total == 0 { 0 } else { received * 100 / total };
      if percent != last_percent {
        last_percent = percent;
        set(app, ToolsStatus::Downloading { name: d.name.clone(), step: i + 1, steps, received, total });
      }
    })
    .map_err(|e| format!("Wax Drop couldn't get its download tools ({}: {e}).", d.name))?;
    smoke_log(&format!("tools: installed {} {}, SHA-256 verified", d.name, d.version));
  }
  Ok(())
}

#[tauri::command]
pub(crate) fn tools_status(app: AppHandle) -> ToolsStatus {
  status(&app)
}

/// Retry after a failed download (the Retry button).
#[tauri::command]
pub(crate) fn tools_retry(app: AppHandle) {
  ensure(&app);
}
