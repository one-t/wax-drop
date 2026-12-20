use std::path::PathBuf;
use std::process::Command;
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, Ordering};

use serde::Serialize;
use tauri::{AppHandle, Emitter, Manager, RunEvent, State, WindowEvent};
use wax_drop_jobs::{JobEvent, JobRunner, Stream};
use wax_drop_settings::AppSettings;

mod background;
mod managed_tools;
mod tray;
mod updates;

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
/// the full report, so only other exit codes or empty output are errors. Waits for the app's
/// tools download first, so the check shows the tools the syncs will use.
#[tauri::command(async)]
fn engine_doctor(app: AppHandle) -> Result<String, String> {
  let _ = managed_tools::wait_ready(&app);
  run_doctor(&app)
}

fn run_doctor(app: &AppHandle) -> Result<String, String> {
  let out = run_engine(app, &["doctor", "--json"])?;
  let stdout = String::from_utf8_lossy(&out.stdout).into_owned();
  match out.status.code() {
    Some(0) | Some(2) if !stdout.trim().is_empty() => Ok(stdout),
    code => Err(format!(
      "engine exited with {code:?}: {}",
      String::from_utf8_lossy(&out.stderr).trim()
    )),
  }
}

/// Runs one engine command to completion (no console window on Windows) and returns its output.
fn run_engine<S: AsRef<std::ffi::OsStr>>(app: &AppHandle, args: &[S]) -> Result<std::process::Output, String> {
  let mut cmd = Command::new(engine_path(app)?);
  cmd.args(args).env(managed_tools::ENV, managed_tools::engine_env(app));
  #[cfg(windows)]
  {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    cmd.creation_flags(CREATE_NO_WINDOW);
  }
  cmd.output().map_err(|e| format!("could not start the engine: {e}"))
}

/// Engine commands the screens may run directly: queries and config edits that finish quickly and
/// take no job lock (design.md, decision 4: the engine does every write to config and state).
const QUERY_COMMANDS: &[&[&str]] = &[
  &["status"],
  &["tracks"],
  &["retry"],
  // `--json` first: `logs --follow` never ends.
  &["logs", "--json"],
  // Lists orphaned files without deleting (asks YouTube, takes no lock); deleting is a job.
  &["prune", "--list"],
  &["config", "show"],
  &["config", "set"],
  &["playlist", "probe"],
  &["playlist", "add"],
  &["playlist", "edit"],
  &["playlist", "remove"],
  &["schedule", "status"],
  &["schedule", "remove"],
];

#[derive(Serialize)]
struct EngineOutput {
  code: Option<i32>,
  stdout: String,
  stderr: String,
}

/// Runs a query or config command (e.g. `["status", "--json"]`) and returns its exit code and
/// output; the screen decides what a non-zero exit means (see docs/engine-interface.md).
#[tauri::command(async)]
fn engine_run(app: AppHandle, args: Vec<String>) -> Result<EngineOutput, String> {
  if !QUERY_COMMANDS.iter().any(|prefix| args.len() >= prefix.len() && prefix.iter().zip(&args).all(|(p, a)| p == a)) {
    return Err(format!("not an engine query: {args:?}"));
  }
  // Checking a playlist link runs yt-dlp: wait for the tools download (a failure is then
  // reported by the engine's own exit-2 message).
  if args.starts_with(&["playlist".to_string(), "probe".to_string()]) {
    let _ = managed_tools::wait_ready(&app);
  }
  let out = run_engine(&app, &args)?;
  Ok(EngineOutput {
    code: out.status.code(),
    stdout: String::from_utf8_lossy(&out.stdout).into_owned(),
    stderr: String::from_utf8_lossy(&out.stderr).into_owned(),
  })
}

#[derive(Serialize)]
struct AppInfo {
  /// `macos`, `windows` or `linux`: which install and DJay Pro steps to show.
  os: &'static str,
  /// The suggested music folder for a new user: `Music/Wax Drop` in the user's music folder.
  default_music_folder: String,
}

#[tauri::command]
fn app_info(app: AppHandle) -> AppInfo {
  let music = app
    .path()
    .audio_dir()
    .or_else(|_| app.path().home_dir().map(|h| h.join("Music")))
    .unwrap_or_else(|_| PathBuf::from("Music"));
  AppInfo { os: std::env::consts::OS, default_music_folder: music.join("Wax Drop").display().to_string() }
}

/// Opens the system folder picker; `None` when the user cancels.
#[tauri::command(async)]
fn pick_folder(app: AppHandle, start: Option<String>) -> Option<String> {
  use tauri_plugin_dialog::DialogExt;
  let mut dialog = app.dialog().file().set_title("Choose the music folder");
  if let Some(start) = start.map(PathBuf::from).filter(|p| p.is_dir()) {
    dialog = dialog.set_directory(start);
  }
  dialog.blocking_pick_folder().and_then(|p| p.into_path().ok()).map(|p| p.display().to_string())
}

/// Creates the music folder (and its parents) if it does not exist yet.
#[tauri::command]
fn make_folder(path: String) -> Result<(), String> {
  let path = PathBuf::from(path.trim());
  if !path.is_absolute() {
    return Err("Please choose a full folder path.".into());
  }
  std::fs::create_dir_all(&path).map_err(|e| format!("Could not create {}: {e}", path.display()))
}

/// Track list (task 6.5): opens Finder/Explorer with a downloaded file selected.
#[tauri::command(async)]
fn reveal_file(path: String) -> Result<(), String> {
  let path = PathBuf::from(path);
  if !path.is_file() {
    return Err(format!("The file is no longer there: {}", path.display()));
  }
  tauri_plugin_opener::reveal_item_in_dir(&path).map_err(|e| format!("Could not show {}: {e}", path.display()))
}

/// Where first-run's one-line unsigned-app note points (#19): the download page's "how to open"
/// steps. A fixed address, so the frontend can't ask the app to open anything else.
const GUIDE_URL: &str = "https://one-t.github.io/wax-drop/#download";

/// First-run setup (task 6.1): opens the "how to open" steps in the default browser.
#[tauri::command(async)]
fn open_guide() -> Result<(), String> {
  tauri_plugin_opener::open_url(GUIDE_URL, None::<&str>).map_err(|e| format!("Could not open {GUIDE_URL}: {e}"))
}

/// The engine's settings folder (`paths.home` in `doctor --json`; design.md, decision 8). The app
/// reads it from the engine rather than computing it, once per run.
fn settings_dir(app: &AppHandle) -> Result<PathBuf, String> {
  static DIR: OnceLock<PathBuf> = OnceLock::new();
  if let Some(dir) = DIR.get() {
    return Ok(dir.clone());
  }
  let report: serde_json::Value =
    serde_json::from_str(&run_doctor(app)?).map_err(|e| format!("doctor --json is not JSON: {e}"))?;
  let home = report["paths"]["home"]
    .as_str()
    .filter(|h| !h.is_empty())
    .ok_or("doctor --json has no paths.home")?;
  Ok(DIR.get_or_init(|| PathBuf::from(home)).clone())
}

/// The app's own settings from `app.json` in the settings folder (defaults when there is none).
#[tauri::command]
fn settings_get(app: AppHandle) -> Result<AppSettings, String> {
  Ok(wax_drop_settings::load(&settings_dir(&app)?))
}

/// Saves the app's own settings to `app.json` right away, so they survive a restart.
/// `last_scheduled_run` belongs to the scheduler: the value on disk is kept, so a screen that
/// loaded the settings before a scheduled sync can't make that sync run again.
#[tauri::command]
fn settings_set(app: AppHandle, mut settings: AppSettings) -> Result<(), String> {
  let dir = settings_dir(&app)?;
  settings.last_scheduled_run = wax_drop_settings::load(&dir).last_scheduled_run;
  wax_drop_settings::save(&dir, &settings).map_err(|e| e.to_string())?;
  // Launch at login (task 7.2): the login item follows the saved value at once.
  background::apply_login_item(&app, &settings);
  Ok(())
}

/// Daily background sync (task 7.1; design.md, decision 6): ticks at startup and then once a
/// minute; `wax_drop_scheduler` decides whether a sync is due. Not started in the smoke walk
/// (WAX_DROP_SMOKE), which runs its own jobs; CI checks it with WAX_DROP_SCHEDULER_SMOKE instead.
fn start_scheduler(app: &AppHandle) {
  if cfg!(debug_assertions) && std::env::var_os("WAX_DROP_SMOKE").is_some() {
    return;
  }
  let smoke = cfg!(debug_assertions) && std::env::var_os("WAX_DROP_SCHEDULER_SMOKE").is_some();
  let app = app.clone();
  std::thread::spawn(move || {
    use wax_drop_scheduler::{Scheduler, TICK, Tick};
    let since = chrono::Local::now().timestamp();
    let dir = loop {
      match settings_dir(&app) {
        Ok(dir) => break dir,
        Err(e) => {
          println!("scheduler: no settings folder yet: {e}");
          std::thread::sleep(TICK);
        }
      }
    };
    if smoke {
      let visible = app.get_webview_window("main").map(|w| w.is_visible().unwrap_or(false));
      println!("scheduler: started at login: {}, window visible: {visible:?}", background::started_at_login());
    }
    let mut scheduler = Scheduler::new(dir, since);
    for minute in 0u32.. {
      let now = chrono::Local::now();
      match scheduler.tick(&now, || start_background_sync(&app)) {
        Tick::Started { save_error } => {
          println!("scheduler: started the daily sync at {}", now.format("%Y-%m-%d %H:%M"));
          if let Some(e) = save_error {
            println!("scheduler: {e}");
          }
          if smoke {
            // CI: wait for the scheduled sync to end, then quit.
            while app.state::<JobRunner>().is_running() {
              std::thread::sleep(std::time::Duration::from_secs(1));
            }
            println!("scheduler: daily sync finished");
            // Task 7.2: do what a click on the notification does (CI can't click one), then the
            // web view reports which screen is showing.
            std::thread::sleep(std::time::Duration::from_secs(2));
            background::open_failed_list(&app);
            std::thread::sleep(std::time::Duration::from_secs(3));
            if let Some(window) = app.get_webview_window("main") {
              println!("scheduler: after click, window visible: {}", window.is_visible().unwrap_or(false));
              let _ = window.eval(
                "window.__TAURI_INTERNALS__.invoke('smoke_note', { line: 'notification click: ' + \
                   [...document.querySelectorAll('.screen')].filter((s) => !s.hidden).map((s) => s.innerText).join(' ').replace(/\\s+/g, ' ').slice(0, 300) })",
              );
            }
            std::thread::sleep(std::time::Duration::from_secs(3));
            app.exit(0);
            return;
          }
        }
        Tick::NotStarted(e) => println!("scheduler: daily sync is due but did not start: {e}"),
        Tick::Off | Tick::Waiting => {}
      }
      if smoke && minute >= 5 {
        eprintln!("scheduler: no daily sync started within 5 minutes");
        std::process::exit(1);
      }
      std::thread::sleep(TICK);
    }
  });
}

/// Brings the login item in line with `app.json` at startup (it may have changed while the app
/// was not running).
fn start_login_item(app: &AppHandle) {
  let app = app.clone();
  std::thread::spawn(move || match settings_dir(&app) {
    Ok(dir) => background::apply_login_item(&app, &wax_drop_settings::load(&dir)),
    Err(e) => eprintln!("autostart: no settings folder: {e}"),
  });
}

/// The scheduler's sync (task 7.2): watched for its `run_finished` counts, which become the
/// completion notification when it ends.
fn start_background_sync(app: &AppHandle) -> Result<(), String> {
  use std::sync::{Arc, Mutex};
  let last = Arc::new(Mutex::new(None));
  let handle = app.clone();
  start_job_with(app, vec!["sync".into(), "--events".into()], move |event| match event {
    JobEvent::Line { line, .. } => {
      if let Some(run) = wax_drop_scheduler::notice::run_finished(line) {
        *last.lock().unwrap() = Some(run);
      }
    }
    JobEvent::Finished { .. } => background::sync_finished(&handle, last.lock().unwrap().take()),
  })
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

/// Starts an engine job (e.g. `["sync", "--events"]`), streams it to the web view as `job`
/// events and shows it in the tray. Fails if another job is running.
pub(crate) fn start_job(app: &AppHandle, args: Vec<String>) -> Result<(), String> {
  start_job_with(app, args, |_| {})
}

/// [`start_job`] that also passes every event to `watch` before the web view gets it.
fn start_job_with<W>(app: &AppHandle, args: Vec<String>, watch: W) -> Result<(), String>
where
  W: Fn(&JobEvent) + Send + Sync + 'static,
{
  tray::smoke_log(&format!("job requested: {args:?}"));
  let Some(command) = args.first().filter(|c| JOB_COMMANDS.contains(&c.as_str())).cloned() else {
    return Err(format!("not an engine job: {args:?}"));
  };
  let runner = app.state::<JobRunner>();
  if runner.is_running() {
    return Err("another job is running".into());
  }
  if updates::installing(app) {
    return Err("Wax Drop is installing an update and will restart in a moment.".into());
  }
  match managed_tools::status(app) {
    managed_tools::ToolsStatus::Ready => {}
    managed_tools::ToolsStatus::Failed { message } => return Err(message),
    _ => return Err("Wax Drop is still downloading its tools. Try again when that has finished.".into()),
  }
  let engine = engine_path(app)?;
  let tools_dir = managed_tools::engine_env(app);
  tray::set_job(app, Some(&command));
  let emitter = app.clone();
  let started = runner.start(&engine, &args, &[(managed_tools::ENV, tools_dir.as_os_str())], move |event| {
    let finished = matches!(event, JobEvent::Finished { .. });
    watch(&event);
    let _ = emitter.emit("job", JobPayload::from(event));
    if finished {
      tray::set_job(&emitter, None);
    }
  });
  started.map_err(|e| {
    tray::set_job(app, None);
    e.to_string()
  })
}

#[tauri::command]
fn job_start(app: AppHandle, args: Vec<String>) -> Result<(), String> {
  start_job(&app, args)
}

/// Asks the running job to stop (killed after 10 s if it does not). False when none is running.
#[tauri::command]
fn job_cancel(runner: State<'_, JobRunner>) -> bool {
  runner.cancel()
}

/// Set when a second copy of the app was started and handed over to this one.
static SECOND_INSTANCE_SEEN: AtomicBool = AtomicBool::new(false);

#[cfg(debug_assertions)]
static SMOKE_REPORTED: AtomicBool = AtomicBool::new(false);

/// Debug builds only: with WAX_DROP_SMOKE=1 the app starts a dry-run sync once the engine check
/// is on screen and prints the rendered page text when that job has finished. It then closes the
/// window (which must only hide it), starts a second copy of itself (which must hand over and
/// exit), prints what happened and quits. CI uses this to check `tauri dev` end to end.
#[cfg(debug_assertions)]
#[tauri::command]
fn smoke_report(app: AppHandle, text: String) {
  if SMOKE_REPORTED.swap(true, Ordering::SeqCst) {
    return;
  }
  println!("WAX_DROP_SMOKE_BEGIN\n{text}\nWAX_DROP_SMOKE_END");
  std::thread::spawn(move || {
    use std::time::Duration;
    let visible = |app: &AppHandle| app.get_webview_window("main").map(|w| w.is_visible().unwrap_or(false));

    if let Some(window) = app.get_webview_window("main") {
      let _ = window.close();
    }
    std::thread::sleep(Duration::from_secs(1));
    println!(
      "WAX_DROP_TRAY: window after close: {}",
      match visible(&app) {
        Some(false) => "hidden, app running",
        Some(true) => "still visible",
        None => "destroyed",
      }
    );

    let outcome = match std::env::current_exe().and_then(|exe| Command::new(exe).env_remove("WAX_DROP_SMOKE").spawn()) {
      Err(e) => format!("could not start: {e}"),
      Ok(mut child) => {
        let mut outcome = None;
        for _ in 0..200 {
          if let Ok(Some(status)) = child.try_wait() {
            outcome = Some(format!("exited with {:?}", status.code()));
            break;
          }
          std::thread::sleep(Duration::from_millis(100));
        }
        outcome.unwrap_or_else(|| {
          let _ = child.kill();
          "kept running (killed after 20 s)".into()
        })
      }
    };
    println!("WAX_DROP_TRAY: second instance: {outcome}");
    for _ in 0..50 {
      if SECOND_INSTANCE_SEEN.load(Ordering::SeqCst) && visible(&app) == Some(true) {
        break;
      }
      std::thread::sleep(Duration::from_millis(100));
    }
    println!(
      "WAX_DROP_TRAY: first instance told: {}, window shown again: {}",
      SECOND_INSTANCE_SEEN.load(Ordering::SeqCst),
      visible(&app) == Some(true)
    );
    // Settings (task 4.4): save known values; CI's next start with this folder must load them.
    // What setup saved is printed first (task 6.1: launch at login on, setup done).
    match settings_dir(&app) {
      Ok(dir) => {
        let after_setup = wax_drop_settings::load(&dir);
        println!("WAX_DROP_SETTINGS: after setup {}", serde_json::to_string(&after_setup).unwrap_or_default());
        let saved = AppSettings {
          daily_sync: false,
          sync_hour: 21,
          launch_at_login: false,
          last_scheduled_run: Some(1_766_000_000),
          setup_done: true,
        };
        match wax_drop_settings::save(&dir, &saved) {
          Ok(()) => println!("WAX_DROP_SETTINGS: saved {}", serde_json::to_string(&saved).unwrap_or_default()),
          Err(e) => println!("WAX_DROP_SETTINGS: save failed: {e}"),
        }
      }
      Err(e) => println!("WAX_DROP_SETTINGS: no settings folder: {e}"),
    }
    app.exit(0);
  });
}

#[cfg(debug_assertions)]
#[tauri::command]
fn smoke_note(line: String) {
  tray::smoke_log(&line);
}

#[cfg(debug_assertions)]
fn start_smoke(app: &AppHandle) {
  if std::env::var_os("WAX_DROP_SMOKE").is_none() {
    return;
  }
  let app = app.clone();
  std::thread::spawn(move || {
    // Settings (task 4.4): print what app.json held at start. The known values are saved at the
    // end (smoke_report); CI starts the app again with the same settings folder and expects them.
    match settings_dir(&app) {
      Ok(dir) => {
        let loaded = wax_drop_settings::load(&dir);
        println!("WAX_DROP_SETTINGS: loaded {}", serde_json::to_string(&loaded).unwrap_or_default());
      }
      Err(e) => println!("WAX_DROP_SETTINGS: no settings folder: {e}"),
    }
    // First-run setup (task 6.1): src/smoke.ts (dev builds) walks through the setup screens,
    // using this folder as the music folder.
    let music = std::env::temp_dir().join("wax-drop-smoke-music");
    let drive_setup = format!(
      "window.__waxSmoke && window.__waxSmoke({})",
      serde_json::to_string(&music.display().to_string()).unwrap_or_default()
    );
    // (Up to 10 minutes: on a fresh runner the app first downloads its tools, bug #34.)
    for tick in 0..600 {
      std::thread::sleep(std::time::Duration::from_secs(1));
      if SMOKE_REPORTED.load(Ordering::SeqCst) {
        // The tray checks in smoke_report take at most ~30 s more.
        std::thread::sleep(std::time::Duration::from_secs(60));
        break;
      }
      if let Some(window) = app.get_webview_window("main") {
        if tick % 15 == 14 {
          let _ = window.eval(
            "window.__TAURI_INTERNALS__.invoke('smoke_note', { line: 'page: ' + document.body.innerText.slice(0, 300) })",
          );
        }
        let _ = window.eval(&drive_setup);
        // Dev builds also wait for src/smoke.ts to finish its screens (__waxSmokeDone). The report
        // has every screen's text: the job's result is on the Sync screen, the engine check on Home.
        let _ = window.eval(
          "if (document.querySelector('[data-job-finished]') && (!window.__waxSmoke || window.__waxSmokeDone)) \
             window.__TAURI_INTERNALS__.invoke('smoke_report', { text: [...document.querySelectorAll('.screen')] \
               .map((s) => { s.hidden = false; return s.innerText }).join('\\n') || document.body.innerText }); \
           else if (document.querySelector('[data-doctor]') && !window.__smokeJob) { \
             window.__smokeJob = true; \
             window.__TAURI_INTERNALS__.invoke('job_start', { args: ['sync', '--events', '--dry-run'] }) \
               .catch((e) => window.__TAURI_INTERNALS__.invoke('smoke_note', { line: 'job_start failed: ' + e })); \
           }",
        );
      }
    }
    eprintln!("WAX_DROP_SMOKE: the engine check, the job or the tray checks never finished");
    std::process::exit(1);
  });
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  // single-instance must be the first plugin: a second copy hands over to this one and exits.
  let builder = tauri::Builder::default()
    .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
      SECOND_INSTANCE_SEEN.store(true, Ordering::SeqCst);
      tray::show_main(app);
    }))
    .plugin(tauri_plugin_dialog::init())
    .plugin(tauri_plugin_notification::init())
    .plugin(background::autostart_plugin())
    .plugin(tauri_plugin_updater::Builder::new().build())
    .manage(JobRunner::default())
    .manage(updates::Updates::default())
    .manage(managed_tools::Tools::default())
    .on_window_event(|window, event| {
      // Closing the window only hides it; the app keeps running in the tray.
      if let WindowEvent::CloseRequested { api, .. } = event
        && window.label() == "main"
      {
        api.prevent_close();
        let _ = window.hide();
      }
    })
    .setup(|app| {
      managed_tools::ensure(app.handle());
      tray::create(app.handle())?;
      // Task 7.2: the window starts hidden (tauri.conf.json) and is shown unless the OS started
      // the app at login, which leaves it in the tray.
      if !background::started_at_login() {
        tray::show_main(app.handle());
      }
      background::handle_clicks(app.handle());
      start_login_item(app.handle());
      updates::start(app.handle());
      start_scheduler(app.handle());
      #[cfg(debug_assertions)]
      start_smoke(app.handle());
      Ok(())
    });
  #[cfg(debug_assertions)]
  let builder = builder.invoke_handler(tauri::generate_handler![
    engine_doctor,
    engine_run,
    app_info,
    pick_folder,
    make_folder,
    reveal_file,
    open_guide,
    job_start,
    job_cancel,
    settings_get,
    settings_set,
    managed_tools::tools_status,
    managed_tools::tools_retry,
    updates::update_status,
    updates::update_install,
    smoke_report,
    smoke_note
  ]);
  #[cfg(not(debug_assertions))]
  let builder = builder.invoke_handler(tauri::generate_handler![
    engine_doctor,
    engine_run,
    app_info,
    pick_folder,
    make_folder,
    reveal_file,
    open_guide,
    job_start,
    job_cancel,
    settings_get,
    settings_set,
    managed_tools::tools_status,
    managed_tools::tools_retry,
    updates::update_status,
    updates::update_install
  ]);
  builder
    .build(tauri::generate_context!())
    .expect("error while running Wax Drop")
    .run(|app, event| match event {
      // Quitting another way (e.g. Cmd+Q) during a job asks first, like the tray's Quit.
      RunEvent::ExitRequested { api, .. } if !tray::may_exit(app) => {
        api.prevent_exit();
        tray::quit(app);
      }
      #[cfg(target_os = "macos")]
      RunEvent::Reopen { .. } => tray::show_main(app),
      _ => {}
    });
}
