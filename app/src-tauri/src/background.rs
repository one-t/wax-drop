//! Task 7.2: launch at login (hidden, in the tray) and the notification when a sync the app
//! started by itself finishes. The notification's wording is decided in
//! `wax_drop_scheduler::notice` (tested there); clicking it opens the failed list.

use tauri::plugin::TauriPlugin;
use tauri::{AppHandle, Emitter, Runtime};
use tauri_plugin_autostart::ManagerExt;
use tauri_plugin_notification::NotificationExt;
use wax_drop_scheduler::notice::{self, RunFinished};
use wax_drop_settings::AppSettings;

/// The login item starts the app with this argument: tray only, no window.
pub const AUTOSTART_ARG: &str = "--autostart";

/// The web view listens for this event and opens the Library screen's failed list.
const OPEN_FAILED: &str = "open-failed";

/// The launch-at-login plugin: a LaunchAgent on macOS (the plugin's default), the `Run` registry
/// value on Windows, both starting the app with [`AUTOSTART_ARG`].
pub fn autostart_plugin<R: Runtime>() -> TauriPlugin<R> {
  tauri_plugin_autostart::Builder::new().arg(AUTOSTART_ARG).build()
}

/// True when the OS started the app at login.
pub fn started_at_login() -> bool {
  std::env::args().any(|a| a == AUTOSTART_ARG)
}

/// Registers or removes the login item to match `app.json`: on once setup is finished and the
/// user left launch at login on (spec: Launch at login), off otherwise.
pub fn apply_login_item(app: &AppHandle, settings: &AppSettings) {
  let want = settings.setup_done && settings.launch_at_login;
  let launcher = app.autolaunch();
  let result = if want { launcher.enable() } else { launcher.disable() };
  match result {
    Ok(()) => println!(
      "autostart: launch at login {} (registered: {})",
      if want { "on" } else { "off" },
      launcher.is_enabled().map_or_else(|e| e.to_string(), |on| on.to_string())
    ),
    Err(e) => eprintln!("autostart: could not turn launch at login {}: {e}", if want { "on" } else { "off" }),
  }
}

/// Clicking a notification (any of ours) opens the window on the failed list. Registered at
/// startup: notifications shown before a handler exists report no click.
pub fn handle_clicks(app: &AppHandle) {
  let handle = app.clone();
  let _ = app.notification().on_action(move |_| open_failed_list(&handle));
}

pub fn open_failed_list(app: &AppHandle) {
  crate::tray::show_main(app);
  let _ = app.emit(OPEN_FAILED, ());
}

/// A background sync ended: notify with its counts when it added or failed something.
/// `run` is the engine's `run_finished` event (`None` if the sync ended without one).
pub fn sync_finished(app: &AppHandle, run: Option<RunFinished>) {
  let Some(run) = run else {
    println!("scheduler: the sync ended without a summary; no notification");
    return;
  };
  println!(
    "scheduler: run finished: {} downloaded, {} failed, {} playlist errors, cancelled: {}",
    run.downloaded, run.failed, run.enumeration_errors, run.cancelled
  );
  match notice::completion(&run) {
    None => println!("scheduler: no notification (nothing added or failed)"),
    Some((title, body)) => match app.notification().builder().title(&title).body(&body).show() {
      Ok(()) => println!("scheduler: notification shown: {title}: {body}"),
      Err(e) => eprintln!("scheduler: notification failed: {e}"),
    },
  }
}
