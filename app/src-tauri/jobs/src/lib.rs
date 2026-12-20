//! Runs engine jobs for the app (design.md, decision 3): one process per job, one job at a time,
//! every stdout/stderr line handed to a callback as it arrives, and cancel.
//!
//! Cancel asks politely first: a `cancel` line on stdin (all platforms) and SIGTERM (macOS/Linux).
//! If the engine is still running after the grace period (10 s in the app), its whole process
//! tree is killed. The engine runs yt-dlp/ffmpeg in their own process groups, so the tree is
//! walked by parent PID (`pgrep -P` on Unix, `taskkill /T` on Windows) rather than by group.
//!
//! No Tauri types here, so the runner is tested on its own (`cargo test -p wax-drop-jobs`).

use std::ffi::OsStr;
use std::fmt;
use std::io::{self, BufRead, BufReader, Read, Write};
use std::path::Path;
use std::process::{Child, ChildStdin, Command, ExitStatus, Stdio};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

/// How long a cancelled job gets to stop on its own before its process tree is killed.
pub const KILL_AFTER: Duration = Duration::from_secs(10);

const POLL: Duration = Duration::from_millis(50);

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Stream {
  Stdout,
  Stderr,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum JobEvent {
  /// One output line, without the line ending. Stdout carries the engine's JSON events.
  Line { stream: Stream, line: String },
  /// Always the last event of a job, sent after every line. `code` is `None` when the process
  /// ended by a signal; `killed` means the runner had to kill it after the grace period.
  Finished { code: Option<i32>, cancelled: bool, killed: bool },
}

#[derive(Debug)]
pub enum StartError {
  /// Another job is still running.
  Busy,
  /// The engine could not be started.
  Spawn(io::Error),
}

impl fmt::Display for StartError {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    match self {
      StartError::Busy => write!(f, "another job is already running"),
      StartError::Spawn(e) => write!(f, "could not start the engine: {e}"),
    }
  }
}

impl std::error::Error for StartError {}

struct Running {
  id: u64,
  child: Child,
  stdin: Option<ChildStdin>,
  status: Option<ExitStatus>,
  cancelled: bool,
  killed: bool,
}

#[derive(Default)]
struct State {
  next_id: u64,
  running: Option<Running>,
}

pub struct JobRunner {
  kill_after: Duration,
  state: Arc<Mutex<State>>,
}

impl Default for JobRunner {
  fn default() -> Self {
    Self::new(KILL_AFTER)
  }
}

impl JobRunner {
  pub fn new(kill_after: Duration) -> Self {
    Self { kill_after, state: Arc::default() }
  }

  pub fn is_running(&self) -> bool {
    self.state.lock().unwrap().running.is_some()
  }

  /// Starts `program args...` (with `envs` added to its environment) unless a job is running.
  /// Events go to `on_event` from background threads; the job counts as running until its
  /// `Finished` event has been sent.
  pub fn start<F>(&self, program: &Path, args: &[String], envs: &[(&str, &OsStr)], on_event: F) -> Result<(), StartError>
  where
    F: Fn(JobEvent) + Send + Sync + 'static,
  {
    let mut state = self.state.lock().unwrap();
    if state.running.is_some() {
      return Err(StartError::Busy);
    }
    let mut cmd = Command::new(program);
    cmd.args(args).envs(envs.iter().copied()).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(windows)]
    {
      use std::os::windows::process::CommandExt;
      const CREATE_NO_WINDOW: u32 = 0x0800_0000;
      cmd.creation_flags(CREATE_NO_WINDOW);
    }
    let mut child = cmd.spawn().map_err(StartError::Spawn)?;
    let on_event = Arc::new(on_event);
    let readers = [
      forward_lines(child.stdout.take().unwrap(), Stream::Stdout, on_event.clone()),
      forward_lines(child.stderr.take().unwrap(), Stream::Stderr, on_event.clone()),
    ];
    let id = state.next_id;
    state.next_id += 1;
    let stdin = child.stdin.take();
    state.running = Some(Running { id, child, stdin, status: None, cancelled: false, killed: false });
    drop(state);

    let shared = self.state.clone();
    thread::spawn(move || {
      // Poll instead of a blocking wait(): the child stays unreaped (so its PID cannot be
      // reused) while cancel() may still signal or kill it under the same lock.
      let status = loop {
        {
          let mut state = shared.lock().unwrap();
          let job = state.running.as_mut().expect("job slot emptied while running");
          if let Ok(Some(status)) = job.child.try_wait() {
            job.status = Some(status);
            break status;
          }
        }
        thread::sleep(POLL);
      };
      for reader in readers {
        let _ = reader.join();
      }
      let job = shared.lock().unwrap().running.take().expect("job slot emptied while running");
      on_event(JobEvent::Finished { code: status.code(), cancelled: job.cancelled, killed: job.killed });
    });
    Ok(())
  }

  /// Asks the running job to stop; kills its process tree if it is still running after the
  /// grace period. Returns false when no job is running.
  pub fn cancel(&self) -> bool {
    let mut state = self.state.lock().unwrap();
    let Some(job) = state.running.as_mut() else {
      return false;
    };
    if job.cancelled || job.status.is_some() {
      return true;
    }
    job.cancelled = true;
    if let Some(stdin) = job.stdin.as_mut() {
      let _ = stdin.write_all(b"cancel\n").and_then(|_| stdin.flush());
    }
    #[cfg(unix)]
    unsafe {
      libc::kill(job.child.id() as libc::pid_t, libc::SIGTERM);
    }
    let id = job.id;
    drop(state);

    let shared = self.state.clone();
    let kill_after = self.kill_after;
    thread::spawn(move || {
      thread::sleep(kill_after);
      let mut state = shared.lock().unwrap();
      if let Some(job) = state.running.as_mut()
        && job.id == id
        && job.status.is_none()
        && matches!(job.child.try_wait(), Ok(None))
      {
        job.killed = true;
        kill_tree(&mut job.child);
      }
    });
    true
  }
}

fn forward_lines<R, F>(pipe: R, stream: Stream, on_event: Arc<F>) -> thread::JoinHandle<()>
where
  R: Read + Send + 'static,
  F: Fn(JobEvent) + Send + Sync + 'static,
{
  thread::spawn(move || {
    let mut reader = BufReader::new(pipe);
    let mut buf = Vec::new();
    loop {
      buf.clear();
      match reader.read_until(b'\n', &mut buf) {
        Ok(0) | Err(_) => break,
        Ok(_) => {
          while matches!(buf.last(), Some(b'\n' | b'\r')) {
            buf.pop();
          }
          let line = String::from_utf8_lossy(&buf).into_owned();
          on_event(JobEvent::Line { stream, line });
        }
      }
    }
  })
}

#[cfg(unix)]
fn kill_tree(child: &mut Child) {
  fn descendants(pid: u32, out: &mut Vec<u32>) {
    let Ok(found) = Command::new("pgrep").arg("-P").arg(pid.to_string()).output() else {
      return;
    };
    for kid in String::from_utf8_lossy(&found.stdout).split_whitespace() {
      if let Ok(kid) = kid.parse() {
        out.push(kid);
        descendants(kid, out);
      }
    }
  }
  // Collect the whole tree first: once a parent dies its children are re-parented.
  let mut pids = Vec::new();
  descendants(child.id(), &mut pids);
  let _ = child.kill();
  for pid in pids {
    unsafe {
      libc::kill(pid as libc::pid_t, libc::SIGKILL);
    }
  }
}

#[cfg(windows)]
fn kill_tree(child: &mut Child) {
  use std::os::windows::process::CommandExt;
  const CREATE_NO_WINDOW: u32 = 0x0800_0000;
  let _ = Command::new("taskkill")
    .args(["/T", "/F", "/PID", &child.id().to_string()])
    .creation_flags(CREATE_NO_WINDOW)
    .output();
  let _ = child.kill();
}
