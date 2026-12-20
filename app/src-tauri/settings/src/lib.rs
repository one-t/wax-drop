//! The app's own settings (design.md, decision 5): daily sync on/off, the sync hour, launch at
//! login and when the scheduler last started a sync. They live in `app.json` in the engine's
//! settings folder, next to `config.toml`; engine settings (workers, delay) stay in `config.toml`.
//!
//! Every value is on disk the moment it is saved (written to a temp file, then renamed over
//! `app.json`), so it survives a restart or a crash mid-write. No Tauri types here, so this is
//! tested on its own (`cargo test -p wax-drop-settings`).

use std::fmt;
use std::fs;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

use serde::{Deserialize, Serialize};

pub const FILE_NAME: &str = "app.json";

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct AppSettings {
  /// Whether the app starts a sync once a day by itself.
  pub daily_sync: bool,
  /// Local hour (0-23) after which the daily sync runs; 3 like `auto-dj schedule install`.
  pub sync_hour: u8,
  /// Whether the app starts, hidden in the tray, when the user logs in.
  pub launch_at_login: bool,
  /// When the scheduler last started a daily sync (Unix seconds); `None` before the first one.
  pub last_scheduled_run: Option<i64>,
  /// Whether first-run setup was finished; until then the app opens on the setup screen.
  pub setup_done: bool,
}

impl Default for AppSettings {
  fn default() -> Self {
    AppSettings { daily_sync: true, sync_hour: 3, launch_at_login: true, last_scheduled_run: None, setup_done: false }
  }
}

#[derive(Debug)]
pub enum SettingsError {
  /// The sync hour is outside 0-23; nothing was written.
  InvalidHour(u8),
  Io(io::Error),
}

impl fmt::Display for SettingsError {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    match self {
      SettingsError::InvalidHour(h) => write!(f, "the sync hour must be between 0 and 23, not {h}"),
      SettingsError::Io(e) => write!(f, "could not save the app settings: {e}"),
    }
  }
}

impl std::error::Error for SettingsError {}

impl From<io::Error> for SettingsError {
  fn from(e: io::Error) -> Self {
    SettingsError::Io(e)
  }
}

pub fn path_in(settings_dir: &Path) -> PathBuf {
  settings_dir.join(FILE_NAME)
}

/// Reads `app.json` from the settings folder. A missing file gives the defaults, and so does a
/// file that is not valid JSON (it is replaced on the next save); missing keys take defaults.
pub fn load(settings_dir: &Path) -> AppSettings {
  fs::read(path_in(settings_dir))
    .ok()
    .and_then(|bytes| serde_json::from_slice::<AppSettings>(&bytes).ok())
    .filter(|s| s.sync_hour <= 23)
    .unwrap_or_default()
}

/// Writes `app.json` atomically, creating the settings folder if needed.
pub fn save(settings_dir: &Path, settings: &AppSettings) -> Result<(), SettingsError> {
  if settings.sync_hour > 23 {
    return Err(SettingsError::InvalidHour(settings.sync_hour));
  }
  fs::create_dir_all(settings_dir)?;
  let target = path_in(settings_dir);
  let tmp = settings_dir.join(format!("{FILE_NAME}.tmp"));
  let mut json = serde_json::to_vec_pretty(settings).map_err(io::Error::other)?;
  json.push(b'\n');
  {
    let mut file = fs::File::create(&tmp)?;
    file.write_all(&json)?;
    file.sync_all()?;
  }
  // On Windows std's rename replaces an existing file (MoveFileExW with REPLACE_EXISTING).
  fs::rename(&tmp, &target)?;
  Ok(())
}
