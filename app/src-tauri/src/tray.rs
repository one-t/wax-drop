//! Tray / menu-bar icon (task 4.3): Open, Sync now, Quit and a syncing state. Closing the window
//! hides it (see `lib.rs`), so the app keeps running here.

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use tauri::image::Image;
use tauri::menu::{MenuBuilder, MenuItem, MenuItemBuilder};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Manager, Wry};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use wax_drop_jobs::JobRunner;

pub const TRAY_ID: &str = "main";

/// Set once the user confirmed Quit, so the exit request that follows is let through.
static QUITTING: AtomicBool = AtomicBool::new(false);

/// The tray menu's Sync now item; its text and enabled state show whether a job is running.
struct TrayItems {
  sync: MenuItem<Wry>,
}

/// Sync now item text and whether it can be clicked, for the running job's command (if any).
pub fn sync_item(job: Option<&str>) -> (&'static str, bool) {
  match job {
    None => ("Sync now", true),
    Some("sync") => ("Syncing…", false),
    Some(_) => ("Working…", false),
  }
}

/// Tray tooltip for the running job's command (if any).
pub fn tooltip(job: Option<&str>) -> &'static str {
  match job {
    None => "Wax Drop",
    Some("sync") => "Wax Drop: syncing",
    Some(_) => "Wax Drop: working",
  }
}

/// The glyph is black on transparent. macOS tints it itself (template image); on Windows it is
/// recoloured white for a dark taskbar and kept black for a light one, keeping the alpha.
pub fn tinted(rgba: &[u8], white: bool) -> Vec<u8> {
  let value = if white { 255 } else { 0 };
  rgba
    .chunks_exact(4)
    .flat_map(|px| [value, value, value, px[3]])
    .collect()
}

#[cfg(target_os = "macos")]
const GLYPH: &[u8] = include_bytes!("../../../design/icon/tray-44.png"); // 22 pt at 2x
#[cfg(not(target_os = "macos"))]
const GLYPH: &[u8] = include_bytes!("../../../design/icon/tray-32.png"); // 16 px at 200 %

fn glyph(white: bool) -> tauri::Result<Image<'static>> {
  let png = Image::from_bytes(GLYPH)?;
  Ok(Image::new_owned(tinted(png.rgba(), white), png.width(), png.height()))
}

/// Windows: true when the taskbar uses the light theme (Settings > Personalization > Colors).
#[cfg(windows)]
fn taskbar_is_light() -> bool {
  use winreg::RegKey;
  use winreg::enums::HKEY_CURRENT_USER;
  RegKey::predef(HKEY_CURRENT_USER)
    .open_subkey(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
    .and_then(|key| key.get_value::<u32, _>("SystemUsesLightTheme"))
    .map(|v| v == 1)
    .unwrap_or(false)
}

#[cfg(not(windows))]
fn taskbar_is_light() -> bool {
  false
}

pub fn create(app: &AppHandle) -> tauri::Result<()> {
  let open = MenuItemBuilder::with_id("open", "Open Wax Drop").build(app)?;
  let sync = MenuItemBuilder::with_id("sync", "Sync now").build(app)?;
  let quit_item = MenuItemBuilder::with_id("quit", "Quit Wax Drop").build(app)?;
  let menu = MenuBuilder::new(app)
    .items(&[&open, &sync])
    .separator()
    .item(&quit_item)
    .build()?;
  app.manage(TrayItems { sync });

  let light = taskbar_is_light();
  let builder = TrayIconBuilder::with_id(TRAY_ID)
    .menu(&menu)
    .tooltip(tooltip(None))
    .on_menu_event(|app, event| match event.id().as_ref() {
      "open" => show_main(app),
      "sync" => {
        if let Err(e) = crate::start_job(app, vec!["sync".into(), "--events".into()]) {
          eprintln!("Sync now: {e}");
        }
      }
      "quit" => quit(app),
      _ => {}
    })
    .on_tray_icon_event(|tray, event| {
      // Windows convention: left click opens the window, right click shows the menu.
      if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event
        && !cfg!(target_os = "macos")
      {
        show_main(tray.app_handle());
      }
    });
  #[cfg(target_os = "macos")]
  let builder = builder.icon_templated(glyph(false)?);
  #[cfg(not(target_os = "macos"))]
  let builder = builder.icon(glyph(!light)?).show_menu_on_left_click(false);
  builder.build(app)?;
  smoke_log(&format!("tray icon: present, glyph {}", glyph_name(light)));

  // Follow taskbar theme changes while the app runs.
  #[cfg(windows)]
  {
    let app = app.clone();
    std::thread::spawn(move || {
      let mut light = light;
      loop {
        std::thread::sleep(Duration::from_secs(10));
        let now = taskbar_is_light();
        if now != light {
          light = now;
          if let (Some(tray), Ok(icon)) = (app.tray_by_id(TRAY_ID), glyph(!light)) {
            let _ = tray.set_icon(Some(icon));
          }
        }
      }
    });
  }
  Ok(())
}

fn glyph_name(light: bool) -> &'static str {
  if cfg!(target_os = "macos") {
    "template (tinted by macOS)"
  } else if light {
    "black (light taskbar)"
  } else {
    "white (dark taskbar)"
  }
}

/// Shows the running job (or none) in the tray menu and tooltip. Runs on the main thread without
/// waiting, so it is safe from commands and job threads alike (updates keep their order).
pub fn set_job(app: &AppHandle, job: Option<&str>) {
  let job = job.map(str::to_owned);
  let handle = app.clone();
  let _ = app.run_on_main_thread(move || {
    let job = job.as_deref();
    let (text, enabled) = sync_item(job);
    if let Some(items) = handle.try_state::<TrayItems>() {
      let _ = items.sync.set_text(text);
      let _ = items.sync.set_enabled(enabled);
    }
    if let Some(tray) = handle.tray_by_id(TRAY_ID) {
      let _ = tray.set_tooltip(Some(tooltip(job)));
    }
    smoke_log(&format!("tray menu: {text} (enabled: {enabled})"));
  });
}

pub fn show_main(app: &AppHandle) {
  if let Some(window) = app.get_webview_window("main") {
    let _ = window.unminimize();
    let _ = window.show();
    let _ = window.set_focus();
  }
}

/// Quit: straight away when idle; while a job runs, ask first, then cancel it (killed after
/// 10 s, see the job runner) and exit once it has stopped.
pub fn quit(app: &AppHandle) {
  if !app.state::<JobRunner>().is_running() {
    exit_now(app);
    return;
  }
  let handle = app.clone();
  app
    .dialog()
    .message("A sync is running. Stop it and quit Wax Drop?")
    .title("Quit Wax Drop?")
    .kind(MessageDialogKind::Warning)
    .buttons(MessageDialogButtons::OkCancelCustom("Stop and quit".into(), "Keep syncing".into()))
    .show(move |confirmed| {
      if !confirmed {
        return;
      }
      std::thread::spawn(move || {
        let runner = handle.state::<JobRunner>();
        runner.cancel();
        for _ in 0..150 {
          if !runner.is_running() {
            break;
          }
          std::thread::sleep(Duration::from_millis(100));
        }
        exit_now(&handle);
      });
    });
}

fn exit_now(app: &AppHandle) {
  QUITTING.store(true, Ordering::SeqCst);
  app.exit(0);
}

/// For `RunEvent::ExitRequested`: false when the exit should wait for the Quit confirmation.
pub fn may_exit(app: &AppHandle) -> bool {
  QUITTING.load(Ordering::SeqCst) || !app.state::<JobRunner>().is_running()
}

/// Debug builds with WAX_DROP_SMOKE (or WAX_DROP_SCHEDULER_SMOKE) set print tray changes for CI.
pub(crate) fn smoke_log(line: &str) {
  if cfg!(debug_assertions)
    && (std::env::var_os("WAX_DROP_SMOKE").is_some() || std::env::var_os("WAX_DROP_SCHEDULER_SMOKE").is_some())
  {
    println!("WAX_DROP_TRAY: {line}");
  }
}

#[cfg(test)]
mod tests {
  use super::*;

  #[test]
  fn sync_item_shows_running_job() {
    assert_eq!(sync_item(None), ("Sync now", true));
    assert_eq!(sync_item(Some("sync")), ("Syncing…", false));
    assert_eq!(sync_item(Some("prune")), ("Working…", false));
    assert_eq!(tooltip(Some("sync")), "Wax Drop: syncing");
    assert_eq!(tooltip(None), "Wax Drop");
  }

  #[test]
  fn tint_keeps_alpha() {
    let px = [0, 0, 0, 255, 0, 0, 0, 0, 0, 0, 0, 128];
    assert_eq!(tinted(&px, true), vec![255, 255, 255, 255, 255, 255, 255, 0, 255, 255, 255, 128]);
    assert_eq!(tinted(&px, false), px.to_vec());
  }

  #[test]
  fn glyph_is_black_on_transparent() {
    let png = Image::from_bytes(GLYPH).unwrap();
    assert_eq!(png.width(), png.height());
    let rgba = png.rgba();
    assert!(rgba.chunks_exact(4).any(|px| px[3] > 0), "glyph is empty");
    assert!(
      rgba.chunks_exact(4).filter(|px| px[3] > 0).all(|px| px[..3] == [0, 0, 0]),
      "glyph has non-black pixels"
    );
  }
}
