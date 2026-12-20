//! Daily background sync (design.md, decision 6; task 7.1). The app wakes once a minute and asks
//! [`Scheduler::tick`] whether a sync is due: daily sync is on, setup is finished, and the latest
//! daily slot (today at the chosen hour, or yesterday's if that hour has not come yet) is after
//! the last scheduled sync. That one rule covers the normal case and a sync missed while the
//! computer slept or the app was not running: the next tick after waking or starting runs it,
//! once. A sync that can't start (another job is running, tools still downloading) is not
//! recorded, so the next tick tries again.
//!
//! The clock is passed in (`now`), so the rule is tested with made-up times
//! (`cargo test -p wax-drop-scheduler`). No Tauri types here.

use std::path::PathBuf;

pub mod notice;

use chrono::{DateTime, Duration, LocalResult, NaiveDate, NaiveDateTime, TimeZone};

/// How often the app's scheduler wakes.
pub const TICK: std::time::Duration = std::time::Duration::from_secs(60);

/// The latest daily slot at or before `now`: today at `hour`:00 local time if that has passed,
/// else yesterday's. A slot inside a daylight-saving gap moves to the first valid time after it;
/// an hour that happens twice (clocks going back) counts from its first occurrence.
pub fn latest_slot<Tz: TimeZone>(now: &DateTime<Tz>, hour: u8) -> DateTime<Tz> {
  let tz = now.timezone();
  let hour = u32::from(hour.min(23));
  let slot_on = |date: NaiveDate| resolve(&tz, date.and_hms_opt(hour, 0, 0).expect("hour is 0-23"));
  let date = now.naive_local().date();
  let today = slot_on(date);
  if today <= *now { today } else { slot_on(date.pred_opt().unwrap_or(date)) }
}

fn resolve<Tz: TimeZone>(tz: &Tz, naive: NaiveDateTime) -> DateTime<Tz> {
  let mut t = naive;
  // Daylight-saving gaps are at most a few hours; step past one in 15-minute steps.
  for _ in 0..16 {
    match tz.from_local_datetime(&t) {
      LocalResult::Single(d) => return d,
      LocalResult::Ambiguous(first, _) => return first,
      LocalResult::None => t += Duration::minutes(15),
    }
  }
  tz.from_utc_datetime(&naive)
}

/// What one tick did.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Tick {
  /// Daily sync is off, or first-run setup is not finished.
  Off,
  /// The latest slot already had its sync (or came before the app started, see [`Scheduler::new`]).
  Waiting,
  /// A sync was started. `save_error` is set if `last_scheduled_run` could not be written to
  /// `app.json`; this run of the app still remembers it, so it does not start twice.
  Started { save_error: Option<String> },
  /// A sync was due but did not start (e.g. another job is running); the next tick tries again.
  NotStarted(String),
}

pub struct Scheduler {
  settings_dir: PathBuf,
  /// Slots before this time (Unix seconds) are not caught up while `app.json` has no
  /// `last_scheduled_run` yet, so a new install does not sync the moment setup ends.
  since: i64,
  /// The last sync this scheduler started, in case saving it to `app.json` failed.
  last_started: Option<i64>,
}

impl Scheduler {
  /// `since` is when the app started (Unix seconds).
  pub fn new(settings_dir: PathBuf, since: i64) -> Self {
    Scheduler { settings_dir, since, last_started: None }
  }

  /// Checks `app.json` (read fresh every tick, so Settings changes apply at once) and calls
  /// `start_sync` if the latest slot has not had its sync yet. Records the start in `app.json`.
  pub fn tick<Tz: TimeZone>(&mut self, now: &DateTime<Tz>, start_sync: impl FnOnce() -> Result<(), String>) -> Tick {
    let settings = wax_drop_settings::load(&self.settings_dir);
    if !settings.daily_sync || !settings.setup_done {
      return Tick::Off;
    }
    let last = settings.last_scheduled_run.max(self.last_started).unwrap_or(self.since);
    if latest_slot(now, settings.sync_hour).timestamp() <= last {
      return Tick::Waiting;
    }
    if let Err(e) = start_sync() {
      return Tick::NotStarted(e);
    }
    let started = now.timestamp();
    self.last_started = Some(started);
    // Read again: the user may have changed a setting while the sync was being started.
    let mut settings = wax_drop_settings::load(&self.settings_dir);
    settings.last_scheduled_run = Some(started);
    Tick::Started { save_error: wax_drop_settings::save(&self.settings_dir, &settings).err().map(|e| e.to_string()) }
  }
}
