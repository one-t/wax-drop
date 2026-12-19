use std::path::PathBuf;
use std::process::Command;

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, State};
use wax_drop_jobs::{JobEvent, JobRunner, Stream};

/// The frozen engine (PyInstaller one-folder build) ships as the `engine/` resource
/// (design.md, decision 2). In `tauri dev` the resource folder is next to the debug binary.
fn engine_path(app: &AppHandle) -> Result<PathBuf, String> {
  let exe = if cfg!(windows) { "auto-dj.exe" } else { "auto-dj" };
  let path = app
    .path()
    .resource_dir()
    .map_err(|e| e.to_string())?
    .join("engine")
    .join(exe);
  if path.is_file() {
    Ok(path)
  } else {
    Err(format!("engine not found at {}", path.display()))
  }
}

/// Runs `auto-dj doctor --json` and returns its JSON. Exit 2 (tools missing) still prints
/// the full report, so only other exit codes or empty output are errors.
#[tauri::command]
fn engine_doctor(app: AppHandle) -> Result<String, String> {
  let mut cmd = Command::new(engine_path(&app)?);
  cmd.args(["doctor", "--json"]);
  #[cfg(windows)]
  {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
  }
  let out = cmd
    .output()
    .map_err(|e| format!("could not start the engine: {e}"))?;
  let stdout = String::from_utf8_lossy(&out.stdout).into_owned();
  match out.status.code() {
    Some(0) | Some(2) if !stdout.trim().is_empty() => Ok(stdout),
    code => Err(format!(
      "engine exited with {code:?}: {}",
      String::from_utf8_lossy(&out.stderr).trim()
    )),
  }
}

/// Engine commands that run as jobs (they take the engine's job lock and support `--events`).
const JOB_COMMANDS: &[&str] = &["sync", "prune", "fix-art", "redownload"];

/// Payload of the `job` event: every engine output line as it arrives, then `finished`.
#[derive(Clone, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case")]
enum JobPayload {
  Line { stream: &'static str, line: String },
  Finished { code: Option<i32>, cancelled: bool, killed: bool },
}

impl From<JobEvent> for JobPayload {
  fn from(event: JobEvent) -> Self {
    match event {
      JobEvent::Line { stream, line } => JobPayload::Line {
        stream: match stream {
          Stream::Stdout => "stdout",
          Stream::Stderr => "stderr",
        },
        line,
      },
      JobEvent::Finished { code, cancelled, killed } => JobPayload::Finished { code, cancelled, killed },
    }
  }
}

/// Starts an engine job (e.g. `["sync", "--events"]`) and streams it to the web view as `job`
/// events. Fails if another job is running.
#[tauri::command]
fn job_start(app: AppHandle, runner: State<'_, JobRunner>, args: Vec<String>) -> Result<(), String> {
  if !args.first().is_some_and(|c| JOB_COMMANDS.contains(&c.as_str())) {
    return Err(format!("not an engine job: {args:?}"));
  }
  let engine = engine_path(&app)?;
  let emitter = app.clone();
  runner
    .start(&engine, &args, move |event| {
      let _ = emitter.emit("job", JobPayload::from(event));
    })
    .map_err(|e| e.to_string())
}

/// Asks the running job to stop (killed after 10 s if it does not). False when none is running.
#[tauri::command]
fn job_cancel(runner: State<'_, JobRunner>) -> bool {
  runner.cancel()
}

/// Debug builds only: with WAX_DROP_SMOKE=1 the app starts a dry-run sync once the engine check
/// is on screen, prints the rendered page text when that job has finished, then quits. CI uses
/// this to check `tauri dev` end to end.
#[cfg(debug_assertions)]
#[tauri::command]
fn smoke_report(app: AppHandle, text: String) {
  println!("WAX_DROP_SMOKE_BEGIN\n{text}\nWAX_DROP_SMOKE_END");
  app.exit(0);
}

#[cfg(debug_assertions)]
fn start_smoke(app: &AppHandle) {
  if std::env::var_os("WAX_DROP_SMOKE").is_none() {
    return;
  }
  let app = app.clone();
  std::thread::spawn(move || {
    for _ in 0..120 {
      std::thread::sleep(std::time::Duration::from_secs(1));
      if let Some(window) = app.get_webview_window("main") {
        let _ = window.eval(
          "if (document.querySelector('[data-job-finished]')) \
             window.__TAURI_INTERNALS__.invoke('smoke_report', { text: document.body.innerText }); \
           else if (document.querySelector('[data-doctor]') && !window.__smokeJob) { \
             window.__smokeJob = true; \
             window.__TAURI_INTERNALS__.invoke('job_start', { args: ['sync', '--events', '--dry-run'] }); \
           }",
        );
      }
    }
    eprintln!("WAX_DROP_SMOKE: the engine check or the job never finished on screen");
    std::process::exit(1);
  });
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  let builder = tauri::Builder::default().manage(JobRunner::default());
  #[cfg(debug_assertions)]
  let builder = builder
    .setup(|app| {
      start_smoke(app.handle());
      Ok(())
    })
    .invoke_handler(tauri::generate_handler![engine_doctor, job_start, job_cancel, smoke_report]);
  #[cfg(not(debug_assertions))]
  let builder = builder.invoke_handler(tauri::generate_handler![engine_doctor, job_start, job_cancel]);
  builder
    .run(tauri::generate_context!())
    .expect("error while running Wax Drop");
}
