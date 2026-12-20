//! Task 7.1: the daily sync rule, driven minute by minute with an injected clock.

use std::cell::Cell;
use std::fs;
use std::path::PathBuf;

use chrono::{DateTime, Duration, FixedOffset, TimeZone};
use wax_drop_scheduler::{Scheduler, Tick, latest_slot};
use wax_drop_settings::{AppSettings, load, save};

/// Pacific time (UTC-8), where the owner lives; a fixed offset keeps the tests independent of
/// the machine's time zone.
fn at(day: u32, hour: u32, minute: u32) -> DateTime<FixedOffset> {
  FixedOffset::west_opt(8 * 3600).unwrap().with_ymd_and_hms(2026, 12, day, hour, minute, 0).unwrap()
}

fn settings_dir(name: &str, last: Option<DateTime<FixedOffset>>) -> PathBuf {
  let dir = std::env::temp_dir().join(format!("wax-drop-scheduler-{name}-{}", std::process::id()));
  let _ = fs::remove_dir_all(&dir);
  let settings = AppSettings { setup_done: true, last_scheduled_run: last.map(|t| t.timestamp()), ..AppSettings::default() };
  save(&dir, &settings).unwrap();
  dir
}

fn ok() -> Result<(), String> {
  Ok(())
}

/// Ticks once a minute from `from` to `to` (inclusive) and returns the times a sync started.
fn run_minutes(s: &mut Scheduler, from: DateTime<FixedOffset>, to: DateTime<FixedOffset>) -> Vec<DateTime<FixedOffset>> {
  let mut started = Vec::new();
  let mut now = from;
  while now <= to {
    if let Tick::Started { save_error } = s.tick(&now, ok) {
      assert_eq!(save_error, None);
      started.push(now);
    }
    now += Duration::minutes(1);
  }
  started
}

#[test]
fn latest_slot_is_today_after_the_hour_and_yesterday_before_it() {
  assert_eq!(latest_slot(&at(20, 2, 59), 3), at(19, 3, 0));
  assert_eq!(latest_slot(&at(20, 3, 0), 3), at(20, 3, 0));
  assert_eq!(latest_slot(&at(20, 23, 59), 3), at(20, 3, 0));
  assert_eq!(latest_slot(&at(20, 0, 0), 0), at(20, 0, 0));
}

#[test]
fn minute_ticks_start_one_sync_per_day_at_the_chosen_hour() {
  let dir = settings_dir("daily", Some(at(17, 3, 0)));
  let mut s = Scheduler::new(dir.clone(), at(17, 12, 0).timestamp());
  let started = run_minutes(&mut s, at(17, 12, 0), at(20, 12, 0));
  assert_eq!(started, vec![at(18, 3, 0), at(19, 3, 0), at(20, 3, 0)]);
  assert_eq!(load(&dir).last_scheduled_run, Some(at(20, 3, 0).timestamp()));
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_sync_missed_while_asleep_runs_once_on_waking() {
  let dir = settings_dir("asleep", Some(at(18, 3, 0)));
  let mut s = Scheduler::new(dir.clone(), at(18, 1, 0).timestamp());
  assert_eq!(s.tick(&at(18, 23, 0), ok), Tick::Waiting);
  // The computer sleeps from 23:00 until 9:30 two days later: the next tick runs one sync.
  let started = run_minutes(&mut s, at(20, 9, 30), at(20, 23, 59));
  assert_eq!(started, vec![at(20, 9, 30)]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_sync_missed_while_the_app_was_closed_runs_once_after_it_starts() {
  let dir = settings_dir("closed", Some(at(18, 3, 0)));
  // The app starts at 8:00 two days later; the missed sync runs on the first tick, once.
  let mut s = Scheduler::new(dir.clone(), at(20, 8, 0).timestamp());
  let started = run_minutes(&mut s, at(20, 8, 0), at(20, 23, 59));
  assert_eq!(started, vec![at(20, 8, 0)]);
  // A restart the same day reads app.json and does not run it again.
  let mut restarted = Scheduler::new(dir.clone(), at(20, 12, 0).timestamp());
  assert_eq!(restarted.tick(&at(20, 12, 0), ok), Tick::Waiting);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_new_install_waits_for_the_next_slot_instead_of_syncing_right_after_setup() {
  let dir = settings_dir("new", None);
  let mut s = Scheduler::new(dir.clone(), at(20, 10, 0).timestamp());
  let started = run_minutes(&mut s, at(20, 10, 0), at(21, 12, 0));
  assert_eq!(started, vec![at(21, 3, 0)]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_due_sync_waits_while_another_job_runs_and_starts_after_it() {
  let dir = settings_dir("busy", Some(at(19, 3, 0)));
  let mut s = Scheduler::new(dir.clone(), at(19, 12, 0).timestamp());
  let calls = Cell::new(0);
  let busy = || {
    calls.set(calls.get() + 1);
    Err("another job is running".to_string())
  };
  assert_eq!(s.tick(&at(20, 3, 0), busy), Tick::NotStarted("another job is running".into()));
  assert_eq!(s.tick(&at(20, 3, 1), busy), Tick::NotStarted("another job is running".into()));
  assert_eq!(calls.get(), 2);
  // Nothing recorded while it could not start.
  assert_eq!(load(&dir).last_scheduled_run, Some(at(19, 3, 0).timestamp()));
  // The job ends: the next tick starts the sync, and only once.
  assert_eq!(s.tick(&at(20, 3, 2), ok), Tick::Started { save_error: None });
  assert_eq!(s.tick(&at(20, 3, 3), ok), Tick::Waiting);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn nothing_runs_when_daily_sync_is_off_or_setup_is_not_finished() {
  let dir = settings_dir("off", Some(at(18, 3, 0)));
  let mut s = Scheduler::new(dir.clone(), at(18, 12, 0).timestamp());
  let never = || -> Result<(), String> { panic!("must not start a sync") };
  save(&dir, &AppSettings { daily_sync: false, setup_done: true, ..load(&dir) }).unwrap();
  assert_eq!(s.tick(&at(20, 3, 0), never), Tick::Off);
  save(&dir, &AppSettings { daily_sync: true, setup_done: false, ..load(&dir) }).unwrap();
  assert_eq!(s.tick(&at(20, 3, 0), never), Tick::Off);
  // Turned back on: the missed sync runs on the next tick.
  save(&dir, &AppSettings { setup_done: true, ..load(&dir) }).unwrap();
  assert_eq!(s.tick(&at(20, 3, 1), ok), Tick::Started { save_error: None });
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_new_hour_from_settings_applies_on_the_next_tick() {
  let dir = settings_dir("hour", Some(at(20, 3, 0)));
  let mut s = Scheduler::new(dir.clone(), at(20, 4, 0).timestamp());
  save(&dir, &AppSettings { sync_hour: 22, ..load(&dir) }).unwrap();
  let started = run_minutes(&mut s, at(20, 4, 0), at(21, 23, 59));
  assert_eq!(started, vec![at(20, 22, 0), at(21, 22, 0)]);
  // The start is recorded without touching the other settings.
  let saved = load(&dir);
  assert_eq!((saved.sync_hour, saved.daily_sync, saved.setup_done), (22, true, true));
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_start_that_cannot_be_saved_still_runs_only_once() {
  let dir = settings_dir("unsaved", Some(at(19, 3, 0)));
  let mut s = Scheduler::new(dir.clone(), at(19, 12, 0).timestamp());
  // A folder named like the temp file makes the save fail; app.json stays readable.
  fs::create_dir_all(dir.join("app.json.tmp")).unwrap();
  match s.tick(&at(20, 3, 0), ok) {
    Tick::Started { save_error: Some(_) } => {}
    other => panic!("expected a start with a save error, got {other:?}"),
  }
  assert_eq!(s.tick(&at(20, 3, 1), ok), Tick::Waiting);
  fs::remove_dir_all(&dir).unwrap();
}
