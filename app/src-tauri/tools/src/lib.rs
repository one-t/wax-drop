//! Managed tools (design.md, decision 7): the pinned manifest of tool downloads (URL and SHA-256
//! per platform/arch, bundled into the app) and a downloader that reports progress, verifies the
//! checksum and only replaces the installed tool once the new one is complete and verified. Any
//! failure (network, HTTP status, checksum mismatch, broken archive) leaves the previous version
//! in place and no partial files behind. No Tauri types here, so this is tested on its own
//! (`cargo test -p wax-drop-tools`).

use std::collections::BTreeMap;
use std::fmt;
use std::fs;
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::time::Duration;

use serde::Deserialize;
use sha2::{Digest, Sha256};

/// The manifest bundled into the app.
pub const BUNDLED_MANIFEST: &str = include_str!("../manifest.json");

#[derive(Debug, Clone, Deserialize)]
pub struct Manifest {
  /// Downloads per platform key (`macos-aarch64`, `macos-x86_64`, `windows-x86_64`).
  pub platforms: BTreeMap<String, Vec<Download>>,
}

/// One file to fetch; a zip may provide several tools (ffmpeg and ffprobe on Windows).
#[derive(Debug, Clone, Deserialize)]
pub struct Download {
  pub name: String,
  pub version: String,
  pub url: String,
  /// Lowercase hex SHA-256 of the downloaded file (the zip, for archives).
  pub sha256: String,
  /// Expected size in bytes, used for progress when the server sends no length.
  pub size: u64,
  pub unpack: Unpack,
}

#[derive(Debug, Clone, Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
pub enum Unpack {
  /// The download is the tool itself, saved under this name.
  File { save_as: String },
  /// Installed name -> path inside the zip. Only these entries are extracted.
  Zip { files: BTreeMap<String, String> },
}

impl Download {
  /// The file names this download puts into the tools folder.
  pub fn installed_files(&self) -> Vec<&str> {
    match &self.unpack {
      Unpack::File { save_as } => vec![save_as.as_str()],
      Unpack::Zip { files } => files.keys().map(String::as_str).collect(),
    }
  }
}

impl Manifest {
  pub fn parse(json: &str) -> Result<Manifest, serde_json::Error> {
    serde_json::from_str(json)
  }

  pub fn bundled() -> Manifest {
    Manifest::parse(BUNDLED_MANIFEST).expect("the bundled manifest.json is valid (checked by tests)")
  }

  pub fn for_platform(&self, platform: &str) -> Option<&[Download]> {
    self.platforms.get(platform).map(Vec::as_slice)
  }
}

/// The downloads whose files are not all in `tools_dir` yet. Tools already there are kept as they
/// are (yt-dlp updates itself; the engine runs `yt-dlp -U`), so a complete folder needs no network.
pub fn missing<'a>(downloads: &'a [Download], tools_dir: &Path) -> Vec<&'a Download> {
  downloads
    .iter()
    .filter(|d| d.installed_files().iter().any(|name| !tools_dir.join(name).is_file()))
    .collect()
}

/// The manifest key for the machine this runs on; `None` where the app does not ship.
pub fn current_platform() -> Option<&'static str> {
  match (std::env::consts::OS, std::env::consts::ARCH) {
    ("macos", "aarch64") => Some("macos-aarch64"),
    ("macos", "x86_64") => Some("macos-x86_64"),
    ("windows", "x86_64") => Some("windows-x86_64"),
    _ => None,
  }
}

#[derive(Debug)]
pub enum ToolError {
  /// Could not connect or the connection broke off.
  Network(String),
  /// The server answered with an error status.
  Http(u16),
  ChecksumMismatch { expected: String, actual: String },
  /// The archive could not be read or lacks a file the manifest lists.
  Archive(String),
  Io(io::Error),
}

impl fmt::Display for ToolError {
  fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
    match self {
      ToolError::Network(e) => write!(f, "the download failed: {e}"),
      ToolError::Http(code) => write!(f, "the download failed: the server answered {code}"),
      ToolError::ChecksumMismatch { expected, actual } => write!(
        f,
        "the downloaded file is not the expected one (SHA-256 {actual}, expected {expected}); it was discarded"
      ),
      ToolError::Archive(e) => write!(f, "the downloaded archive is unusable: {e}"),
      ToolError::Io(e) => write!(f, "could not save the tool: {e}"),
    }
  }
}

impl std::error::Error for ToolError {}

impl From<io::Error> for ToolError {
  fn from(e: io::Error) -> Self {
    ToolError::Io(e)
  }
}

fn agent() -> ureq::Agent {
  ureq::Agent::config_builder()
    .timeout_connect(Some(Duration::from_secs(30)))
    .timeout_recv_response(Some(Duration::from_secs(60)))
    .timeout_recv_body(Some(Duration::from_secs(30 * 60)))
    .http_status_as_error(false)
    .build()
    .into()
}

/// Downloads `download` into `tools_dir`, calling `on_progress(received, total)` as bytes arrive.
/// The installed tool is replaced only after the download is complete and its SHA-256 matches;
/// on any error the previous version (if any) is untouched and the staging folder is removed.
pub fn install(
  download: &Download,
  tools_dir: &Path,
  mut on_progress: impl FnMut(u64, u64),
) -> Result<(), ToolError> {
  fs::create_dir_all(tools_dir)?;
  let staging = tools_dir.join(format!(".staging-{}", download.name));
  let _ = fs::remove_dir_all(&staging);
  fs::create_dir_all(&staging)?;
  let result = fetch_and_unpack(download, &staging, &mut on_progress)
    .and_then(|()| replace_installed(download, &staging, tools_dir));
  let _ = fs::remove_dir_all(&staging);
  result
}

fn fetch_and_unpack(
  download: &Download,
  staging: &Path,
  on_progress: &mut dyn FnMut(u64, u64),
) -> Result<(), ToolError> {
  let response = agent().get(&download.url).call().map_err(|e| ToolError::Network(e.to_string()))?;
  let status = response.status().as_u16();
  if status != 200 {
    return Err(ToolError::Http(status));
  }
  let total = response
    .headers()
    .get("content-length")
    .and_then(|v| v.to_str().ok())
    .and_then(|v| v.parse().ok())
    .unwrap_or(download.size);
  let mut body = response.into_body();
  let mut reader = body.with_config().limit(u64::MAX).reader();

  let file_path = staging.join("download");
  let mut file = fs::File::create(&file_path)?;
  let mut hasher = Sha256::new();
  let mut received = 0u64;
  let mut buf = vec![0u8; 64 * 1024];
  on_progress(0, total);
  loop {
    let n = reader.read(&mut buf).map_err(|e| ToolError::Network(e.to_string()))?;
    if n == 0 {
      break;
    }
    hasher.update(&buf[..n]);
    file.write_all(&buf[..n])?;
    received += n as u64;
    on_progress(received, total);
  }
  file.sync_all()?;
  drop(file);

  let actual = hex(&hasher.finalize());
  let expected = download.sha256.to_ascii_lowercase();
  if actual != expected {
    return Err(ToolError::ChecksumMismatch { expected, actual });
  }

  match &download.unpack {
    Unpack::File { save_as } => fs::rename(&file_path, staging.join(save_as))?,
    Unpack::Zip { files } => {
      let mut archive = zip::ZipArchive::new(fs::File::open(&file_path)?)
        .map_err(|e| ToolError::Archive(e.to_string()))?;
      for (save_as, inner) in files {
        let mut entry = archive
          .by_name(inner)
          .map_err(|_| ToolError::Archive(format!("{inner} is missing from {}", download.url)))?;
        let mut out = fs::File::create(staging.join(save_as))?;
        io::copy(&mut entry, &mut out).map_err(|e| ToolError::Archive(format!("{inner}: {e}")))?;
        out.sync_all()?;
      }
    }
  }
  for name in download.installed_files() {
    make_executable(&staging.join(name))?;
  }
  Ok(())
}

/// Moves the verified files from staging into the tools folder. An existing file is first renamed
/// to `<name>.old` (Windows allows renaming a running .exe but not overwriting it); if any step
/// fails, the files already swapped are put back.
fn replace_installed(download: &Download, staging: &Path, tools_dir: &Path) -> Result<(), ToolError> {
  let mut swapped: Vec<(PathBuf, Option<PathBuf>)> = Vec::new();
  for name in download.installed_files() {
    let target = tools_dir.join(name);
    let old = tools_dir.join(format!("{name}.old"));
    let step = (|| -> io::Result<Option<PathBuf>> {
      let backup = if target.exists() {
        let _ = fs::remove_file(&old);
        fs::rename(&target, &old)?;
        Some(old.clone())
      } else {
        None
      };
      if let Err(e) = fs::rename(staging.join(name), &target) {
        if let Some(b) = &backup {
          let _ = fs::rename(b, &target);
        }
        return Err(e);
      }
      Ok(backup)
    })();
    match step {
      Ok(backup) => swapped.push((target, backup)),
      Err(e) => {
        for (target, backup) in swapped.into_iter().rev() {
          let _ = fs::remove_file(&target);
          if let Some(b) = backup {
            let _ = fs::rename(b, &target);
          }
        }
        return Err(e.into());
      }
    }
  }
  for (_, backup) in swapped {
    if let Some(b) = backup {
      // May fail on Windows while the old .exe still runs; the next install removes it.
      let _ = fs::remove_file(b);
    }
  }
  Ok(())
}

#[cfg(unix)]
fn make_executable(path: &Path) -> io::Result<()> {
  use std::os::unix::fs::PermissionsExt;
  fs::set_permissions(path, fs::Permissions::from_mode(0o755))?;
  // A quarantined tool would be stopped by Gatekeeper when the engine runs it. Our own downloads
  // normally carry no quarantine flag; clear it anyway (no flag is not an error worth reporting).
  #[cfg(target_os = "macos")]
  let _ = std::process::Command::new("/usr/bin/xattr")
    .args(["-d", "com.apple.quarantine"])
    .arg(path)
    .stderr(std::process::Stdio::null())
    .status();
  Ok(())
}

#[cfg(not(unix))]
fn make_executable(_path: &Path) -> io::Result<()> {
  Ok(())
}

fn hex(bytes: &[u8]) -> String {
  bytes.iter().map(|b| format!("{b:02x}")).collect()
}
