//! Task 4.2: the job runner against a fake engine (tests/support/fake_engine.rs).

use std::path::Path;
use std::process::Command;
use std::sync::mpsc::{self, Receiver};
use std::time::{Duration, Instant};

use wax_drop_jobs::{JobEvent, JobRunner, StartError, Stream};

const FAKE: &str = env!("CARGO_BIN_EXE_fake-engine");
const TIMEOUT: Duration = Duration::from_secs(30);

fn start(runner: &JobRunner, args: &[&str]) -> Receiver<JobEvent> {
  let (tx, rx) = mpsc::channel();
  let args: Vec<String> = args.iter().map(|a| a.to_string()).collect();
  runner
    .start(Path::new(FAKE), &args, &[], move |event| {
      let _ = tx.send(event);
    })
    .expect("start");
  rx
}

/// Collects events until one matches `stop` (inclusive).
fn until(rx: &Receiver<JobEvent>, stop: impl Fn(&JobEvent) -> bool) -> Vec<JobEvent> {
  let deadline = Instant::now() + TIMEOUT;
  let mut seen = Vec::new();
  loop {
    let left = deadline.saturating_duration_since(Instant::now());
    let event = rx.recv_timeout(left).unwrap_or_else(|_| panic!("timed out; saw {seen:?}"));
    let done = stop(&event);
    seen.push(event);
    if done {
      return seen;
    }
  }
}

fn finished(e: &JobEvent) -> bool {
  matches!(e, JobEvent::Finished { .. })
}

fn stdout_line(e: &JobEvent, needle: &str) -> bool {
  matches!(e, JobEvent::Line { stream: Stream::Stdout, line } if line.contains(needle))
}

fn stdout_lines(events: &[JobEvent]) -> Vec<&str> {
  events
    .iter()
    .filter_map(|e| match e {
      JobEvent::Line { stream: Stream::Stdout, line } => Some(line.as_str()),
      _ => None,
    })
    .collect()
}

#[test]
fn streams_every_line_in_order_then_finished() {
  let runner = JobRunner::default();
  let events = until(&start(&runner, &["lines", "3", "0"]), finished);
  assert_eq!(
    stdout_lines(&events),
    [r#"{"event":"track_done","n":1}"#, r#"{"event":"track_done","n":2}"#, r#"{"event":"track_done","n":3}"#]
  );
  assert!(events.contains(&JobEvent::Line {
    stream: Stream::Stderr,
    line: "human output goes to stderr".into()
  }));
  assert_eq!(events.last(), Some(&JobEvent::Finished { code: Some(0), cancelled: false, killed: false }));
  assert!(!runner.is_running());
}

#[test]
fn reports_the_engine_exit_code() {
  let runner = JobRunner::default();
  let events = until(&start(&runner, &["lines", "0", "4"]), finished);
  assert_eq!(events.last(), Some(&JobEvent::Finished { code: Some(4), cancelled: false, killed: false }));
}

#[test]
fn passes_extra_environment_to_the_engine() {
  // Bug #34: every engine job gets AUTO_DJ_TOOLS_DIR pointing at the app's tools folder.
  let runner = JobRunner::default();
  let (tx, rx) = mpsc::channel();
  let dir = std::ffi::OsString::from("/app data/tools");
  runner
    .start(Path::new(FAKE), &["env".into(), "AUTO_DJ_TOOLS_DIR".into()], &[("AUTO_DJ_TOOLS_DIR", dir.as_os_str())], move |e| {
      let _ = tx.send(e);
    })
    .expect("start");
  let events = until(&rx, finished);
  assert_eq!(stdout_lines(&events), ["/app data/tools"]);
}

#[test]
fn runs_one_job_at_a_time() {
  let runner = JobRunner::default();
  let rx = start(&runner, &["wait-cancel"]);
  until(&rx, |e| stdout_line(e, "waiting"));
  assert!(runner.is_running());
  let second = runner.start(Path::new(FAKE), &["lines".into(), "1".into(), "0".into()], &[], |_| {});
  assert!(matches!(second, Err(StartError::Busy)), "{second:?}");
  assert!(runner.cancel());
  until(&rx, finished);
  assert!(!runner.is_running());
  let events = until(&start(&runner, &["lines", "1", "0"]), finished);
  assert_eq!(stdout_lines(&events).len(), 1);
}

#[test]
fn cancel_sends_cancel_on_stdin_and_the_engine_finishes_cleanly() {
  let runner = JobRunner::default();
  let rx = start(&runner, &["wait-cancel"]);
  until(&rx, |e| stdout_line(e, "waiting"));
  assert!(runner.cancel());
  let events = until(&rx, finished);
  assert!(stdout_lines(&events).contains(&r#"{"event":"run_finished","cancelled":true}"#), "{events:?}");
  assert_eq!(events.last(), Some(&JobEvent::Finished { code: Some(0), cancelled: true, killed: false }));
}

#[cfg(unix)]
#[test]
fn cancel_sends_sigterm_on_unix() {
  let runner = JobRunner::default();
  let rx = start(&runner, &["wait-sigterm"]);
  until(&rx, |e| stdout_line(e, "waiting"));
  let asked = Instant::now();
  assert!(runner.cancel());
  let events = until(&rx, finished);
  assert_eq!(events.last(), Some(&JobEvent::Finished { code: None, cancelled: true, killed: false }));
  assert!(asked.elapsed() < Duration::from_secs(5), "SIGTERM should end it well before the kill");
}

#[test]
fn kills_the_process_tree_after_the_grace_period() {
  let runner = JobRunner::new(Duration::from_millis(500));
  let rx = start(&runner, &["stubborn"]);
  let events = until(&rx, |e| stdout_line(e, "waiting"));
  let grandchild: u32 = stdout_lines(&events)
    .iter()
    .find_map(|l| l.strip_prefix(r#"{"event":"child","pid":"#)?.strip_suffix('}')?.parse().ok())
    .expect("grandchild pid");
  assert!(alive(grandchild));
  let asked = Instant::now();
  assert!(runner.cancel());
  let events = until(&rx, finished);
  assert!(asked.elapsed() >= Duration::from_millis(500), "killed before the grace period");
  assert!(matches!(events.last(), Some(JobEvent::Finished { cancelled: true, killed: true, .. })), "{events:?}");
  let deadline = Instant::now() + Duration::from_secs(5);
  while alive(grandchild) {
    assert!(Instant::now() < deadline, "grandchild {grandchild} survived the tree kill");
    std::thread::sleep(Duration::from_millis(100));
  }
}

#[test]
fn cancel_with_no_job_does_nothing() {
  assert!(!JobRunner::default().cancel());
}

#[test]
fn a_missing_engine_is_a_spawn_error_and_leaves_the_runner_free() {
  let runner = JobRunner::default();
  let err = runner.start(Path::new("/no/such/engine"), &[], &[], |_| {});
  assert!(matches!(err, Err(StartError::Spawn(_))), "{err:?}");
  assert!(!runner.is_running());
}

/// True while `pid` is a live process (zombies count as gone).
fn alive(pid: u32) -> bool {
  if cfg!(windows) {
    let out = Command::new("tasklist").args(["/FI", &format!("PID eq {pid}"), "/NH"]).output().unwrap();
    String::from_utf8_lossy(&out.stdout).split_whitespace().any(|w| w == pid.to_string())
  } else {
    let out = Command::new("ps").args(["-o", "stat=", "-p", &pid.to_string()]).output().unwrap();
    let stat = String::from_utf8_lossy(&out.stdout);
    let stat = stat.trim();
    !stat.is_empty() && !stat.starts_with('Z')
  }
}
