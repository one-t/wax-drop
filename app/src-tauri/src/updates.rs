//! In-app updates (task 8.3; design.md, decision 10). The app asks the Releases page for
//! `latest.json` at startup and once a day, offers a newer version in the window (`update` events),
//! and installs it only when the user accepts: after the running job has finished, with no new job
//! starting meanwhile, and only if its signature verifies with the public key in tauri.conf.json.
//! Then it restarts into the new version (on Windows the installer does the restart).

use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, SystemTime};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_updater::{Update, UpdaterExt};
use wax_drop_jobs::JobRunner;

use crate::tray::smoke_log;

const DAY: Duration = Duration::from_secs(24 * 60 * 60);

#[derive(Clone, Serialize, PartialEq, Debug)]
#[serde(tag = "state", rename_all = "snake_case")]
pub(crate) enum UpdateStatus {
  /// No newer version known (not checked yet, up to date, or the check failed).
  None,
  Available { version: String, current: String, notes: String },
  /// Accepted while a job runs: installs when it has finished.
  Waiting { version: String },
  Downloading { version: String, received: u64, total: u64 },
  Failed { version: String, message: String },
}

#[derive(Default)]
pub(crate) struct Updates {
  status: Mutex<Option<UpdateStatus>>,
  pending: Mutex<Option<Update>>,
  /// Set from the moment the user accepts until the install failed: no new job may start.
  installing: AtomicBool,
}

fn set(app: &AppHandle, status: UpdateStatus) {
  *app.state::<Updates>().status.lock().unwrap() = Some(status.clone());
  let _ = app.emit("update", status);
}

/// True while an accepted update waits for the job or installs; `start_job` refuses then.
pub(crate) fn installing(app: &AppHandle) -> bool {
  app.state::<Updates>().installing.load(Ordering::SeqCst)
}

#[tauri::command]
pub(crate) fn update_status(app: AppHandle) -> UpdateStatus {
  app.state::<Updates>().status.lock().unwrap().clone().unwrap_or(UpdateStatus::None)
}

/// The user accepted the offered update: install it once no job runs.
#[tauri::command]
pub(crate) fn update_install(app: AppHandle) -> Result<(), String> {
  let updates = app.state::<Updates>();
  let Some(update) = updates.pending.lock().unwrap().clone() else {
    return Err("There is no update to install.".into());
  };
  if updates.installing.swap(true, Ordering::SeqCst) {
    return Ok(());
  }
  std::thread::spawn(move || install(&app, update));
  Ok(())
}

/// Starts the startup check and the daily one after it. Wakes every minute and compares wall-clock
/// times, so a computer that slept through the day checks soon after it wakes.
pub(crate) fn start(app: &AppHandle) {
  let app = app.clone();
  std::thread::spawn(move || {
    let mut last: Option<SystemTime> = None;
    loop {
      if check_due(last, SystemTime::now()) && !installing(&app) {
        check(&app);
        last = Some(SystemTime::now());
      }
      std::thread::sleep(Duration::from_secs(60));
    }
  });
}

/// A check is due at startup (`last` is None) and when a day has passed since the last one.
fn check_due(last: Option<SystemTime>, now: SystemTime) -> bool {
  match last {
    None => true,
    Some(last) => now.duration_since(last).map(|d| d >= DAY).unwrap_or(true),
  }
}

fn check(app: &AppHandle) {
  let result = app.updater().and_then(|updater| tauri::async_runtime::block_on(updater.check()));
  match result {
    Ok(Some(update)) => {
      smoke_log(&format!("updates: offered {} (running {})", update.version, update.current_version));
      let status = UpdateStatus::Available {
        version: update.version.clone(),
        current: update.current_version.clone(),
        notes: update.body.clone().unwrap_or_default(),
      };
      *app.state::<Updates>().pending.lock().unwrap() = Some(update);
      set(app, status);
    }
    Ok(None) => smoke_log(&format!("updates: up to date ({})", app.package_info().version)),
    // Offline or no release yet: nothing to tell the user, the next daily check tries again.
    Err(e) => smoke_log(&format!("updates: check failed: {e}")),
  }
}

/// Calls `on_wait` once and then sleeps in `step`s while `busy()` is true.
fn wait_until_idle(busy: impl Fn() -> bool, on_wait: impl FnOnce(), step: Duration) {
  if !busy() {
    return;
  }
  on_wait();
  while busy() {
    std::thread::sleep(step);
  }
}

fn install(app: &AppHandle, update: Update) {
  let version = update.version.clone();
  wait_until_idle(
    || app.state::<JobRunner>().is_running(),
    || {
      smoke_log(&format!("updates: {version} waits for the running job"));
      set(app, UpdateStatus::Waiting { version: version.clone() });
    },
    Duration::from_secs(1),
  );
  smoke_log(&format!("updates: installing {version}"));
  set(app, UpdateStatus::Downloading { version: version.clone(), received: 0, total: 0 });
  let mut received = 0u64;
  let mut shown = 0u64;
  let result = tauri::async_runtime::block_on(update.download_and_install(
    |chunk, total| {
      received += chunk as u64;
      let total = total.unwrap_or(0);
      // One event per percent at most.
      if total == 0 || received * 100 / total > shown {
        shown = if total == 0 { 0 } else { received * 100 / total };
        set(app, UpdateStatus::Downloading { version: version.clone(), received, total });
      }
    },
    || {},
  ));
  match result {
    Ok(()) => {
      // macOS: the new app is in place. (Windows: the installer has taken over and restarts it.)
      smoke_log(&format!("updates: installed {version}, restarting"));
      app.restart();
    }
    Err(e) => {
      let message = failure_text(&e);
      smoke_log(&format!("updates: install failed: {message}"));
      app.state::<Updates>().installing.store(false, Ordering::SeqCst);
      set(app, UpdateStatus::Failed { version, message });
    }
  }
}

fn failure_text(e: &tauri_plugin_updater::Error) -> String {
  use tauri_plugin_updater::Error;
  match e {
    Error::Minisign(_)
    | Error::SignatureUtf8(_)
    | Error::Base64(_)
    | Error::SignedVersionMismatch { .. }
    | Error::MissingSignedVersion => format!(
      "The update was not installed: its signature does not match Wax Drop's update key, so it may \
       have been tampered with. ({e})"
    ),
    _ => format!("The update could not be installed: {e}. Wax Drop will offer it again tomorrow."),
  }
}

#[cfg(test)]
mod tests {
  use super::*;
  use std::cell::Cell;

  #[test]
  fn checks_at_startup_and_then_once_a_day() {
    let t0 = SystemTime::UNIX_EPOCH + Duration::from_secs(1_766_000_000);
    assert!(check_due(None, t0));
    assert!(!check_due(Some(t0), t0 + Duration::from_secs(23 * 3600)));
    assert!(check_due(Some(t0), t0 + DAY));
    // Slept through several days: due on wake-up.
    assert!(check_due(Some(t0), t0 + 3 * DAY));
    // The clock went backwards: check rather than wait a day.
    assert!(check_due(Some(t0), t0 - Duration::from_secs(60)));
  }

  #[test]
  fn install_waits_until_the_job_has_finished() {
    let polls = Cell::new(0);
    let waited = Cell::new(false);
    // The job runs for three more polls.
    wait_until_idle(
      || {
        polls.set(polls.get() + 1);
        polls.get() <= 3
      },
      || waited.set(true),
      Duration::from_millis(1),
    );
    assert!(waited.get());
    assert_eq!(polls.get(), 4);
  }

  #[test]
  fn install_starts_right_away_without_a_job() {
    let waited = Cell::new(false);
    wait_until_idle(|| false, || waited.set(true), Duration::from_millis(1));
    assert!(!waited.get());
  }
}
