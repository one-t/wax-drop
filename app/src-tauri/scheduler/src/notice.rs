//! Completion notification for a background sync (task 7.2): what it says, from the engine's
//! `run_finished` event (docs/engine-interface.md). No Tauri types here, so the wording rules are
//! tested with `cargo test -p wax-drop-scheduler`.

/// The counts of a finished sync, read from its `run_finished` JSON line.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RunFinished {
  pub downloaded: u64,
  pub failed: u64,
  pub enumeration_errors: u64,
  pub cancelled: bool,
}

/// Reads a `--events` line; `None` for any other line.
pub fn run_finished(line: &str) -> Option<RunFinished> {
  let v: serde_json::Value = serde_json::from_str(line.trim()).ok()?;
  if v["type"] != "run_finished" {
    return None;
  }
  let count = |key: &str| v[key].as_u64().unwrap_or(0);
  Some(RunFinished {
    downloaded: count("downloaded"),
    failed: count("failed"),
    enumeration_errors: count("enumeration_errors"),
    cancelled: v["cancelled"].as_bool().unwrap_or(false),
  })
}

/// The notification for a background sync, or `None` when there is nothing to tell: nothing
/// added and nothing failed, or the user cancelled it.
pub fn completion(run: &RunFinished) -> Option<(String, String)> {
  let failed = run.failed + run.enumeration_errors;
  if run.cancelled || (run.downloaded == 0 && failed == 0) {
    return None;
  }
  let mut body = format!("{} added, {} failed.", run.downloaded, run.failed);
  if run.enumeration_errors > 0 {
    let s = if run.enumeration_errors == 1 { "" } else { "s" };
    body.push_str(&format!(" {} playlist{s} could not be read.", run.enumeration_errors));
  }
  if failed > 0 {
    body.push_str(" Click to see what failed.");
  }
  Some(("Wax Drop sync finished".to_owned(), body))
}

#[cfg(test)]
mod tests {
  use super::*;

  fn run(downloaded: u64, failed: u64, enumeration_errors: u64, cancelled: bool) -> RunFinished {
    RunFinished { downloaded, failed, enumeration_errors, cancelled }
  }

  #[test]
  fn reads_the_engine_line() {
    let line = r#"{"type": "run_finished", "ts": "2026-12-19T19:50:46.888Z", "downloaded": 5, "failed": 2, "enumeration_errors": 0, "cancelled": false}"#;
    assert_eq!(run_finished(line), Some(run(5, 2, 0, false)));
    assert_eq!(run_finished(&format!("{line}\r\n")), Some(run(5, 2, 0, false)));
    assert_eq!(run_finished(r#"{"type": "track_done", "video_id": "x"}"#), None);
    assert_eq!(run_finished("Playlist: TF2"), None);
  }

  #[test]
  fn five_added_two_failed() {
    let (title, body) = completion(&run(5, 2, 0, false)).unwrap();
    assert_eq!(title, "Wax Drop sync finished");
    assert_eq!(body, "5 added, 2 failed. Click to see what failed.");
  }

  #[test]
  fn only_new_tracks() {
    assert_eq!(completion(&run(3, 0, 0, false)).unwrap().1, "3 added, 0 failed.");
  }

  #[test]
  fn unreadable_playlist_counts_as_a_failure() {
    assert_eq!(
      completion(&run(0, 0, 1, false)).unwrap().1,
      "0 added, 0 failed. 1 playlist could not be read. Click to see what failed."
    );
    assert!(completion(&run(1, 0, 2, false)).unwrap().1.contains("2 playlists could not be read"));
  }

  #[test]
  fn nothing_new_or_cancelled_is_silent() {
    assert_eq!(completion(&run(0, 0, 0, false)), None);
    assert_eq!(completion(&run(4, 1, 0, true)), None);
  }
}
