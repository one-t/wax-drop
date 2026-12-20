use std::fs;
use std::path::PathBuf;
use std::process::Command;

use wax_drop_settings::{AppSettings, SettingsError, load, save};

fn temp_dir(name: &str) -> PathBuf {
  let dir = std::env::temp_dir().join(format!("wax-drop-settings-{name}-{}", std::process::id()));
  let _ = fs::remove_dir_all(&dir);
  dir
}

fn changed() -> AppSettings {
  AppSettings {
    daily_sync: false,
    sync_hour: 21,
    launch_at_login: false,
    last_scheduled_run: Some(1_766_000_000),
    setup_done: true,
  }
}

#[test]
fn missing_file_gives_defaults() {
  let dir = temp_dir("missing");
  let s = load(&dir);
  assert_eq!(s, AppSettings::default());
  assert!(s.daily_sync && s.launch_at_login);
  assert!(!s.setup_done);
  assert_eq!(s.sync_hour, 3);
  assert_eq!(s.last_scheduled_run, None);
}

#[test]
fn values_survive_a_restart() {
  let dir = temp_dir("restart");
  save(&dir, &changed()).unwrap();
  // A fresh process reads only what is on disk, like the app after a restart.
  let out = Command::new(env!("CARGO_BIN_EXE_read-settings")).arg(&dir).output().unwrap();
  assert!(out.status.success(), "{out:?}");
  let reloaded: AppSettings = serde_json::from_slice(&out.stdout).unwrap();
  assert_eq!(reloaded, changed());
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn saving_again_replaces_the_file_and_leaves_no_temp_file() {
  let dir = temp_dir("replace");
  save(&dir, &AppSettings::default()).unwrap();
  save(&dir, &changed()).unwrap();
  assert_eq!(load(&dir), changed());
  let names: Vec<_> = fs::read_dir(&dir).unwrap().map(|e| e.unwrap().file_name()).collect();
  assert_eq!(names, vec![std::ffi::OsString::from("app.json")]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn file_is_readable_json_with_the_documented_keys() {
  let dir = temp_dir("keys");
  save(&dir, &changed()).unwrap();
  let v: serde_json::Value = serde_json::from_str(&fs::read_to_string(dir.join("app.json")).unwrap()).unwrap();
  assert_eq!(v["daily_sync"], false);
  assert_eq!(v["sync_hour"], 21);
  assert_eq!(v["launch_at_login"], false);
  assert_eq!(v["last_scheduled_run"], 1_766_000_000);
  assert_eq!(v["setup_done"], true);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn missing_keys_take_defaults() {
  let dir = temp_dir("partial");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("app.json"), r#"{"sync_hour": 6}"#).unwrap();
  assert_eq!(load(&dir), AppSettings { sync_hour: 6, ..AppSettings::default() });
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn broken_file_gives_defaults_and_is_replaced_on_save() {
  let dir = temp_dir("broken");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("app.json"), "{not json").unwrap();
  assert_eq!(load(&dir), AppSettings::default());
  fs::write(dir.join("app.json"), r#"{"sync_hour": 99}"#).unwrap();
  assert_eq!(load(&dir), AppSettings::default());
  save(&dir, &changed()).unwrap();
  assert_eq!(load(&dir), changed());
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn invalid_hour_is_rejected_and_nothing_is_written() {
  let dir = temp_dir("hour");
  let err = save(&dir, &AppSettings { sync_hour: 24, ..AppSettings::default() }).unwrap_err();
  assert!(matches!(err, SettingsError::InvalidHour(24)));
  assert!(!dir.join("app.json").exists());
}
