//! Downloader tests against a local HTTP file server (task 5.1), plus checks of the bundled manifest.

use std::collections::BTreeMap;
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::net::TcpListener;
use std::path::{Path, PathBuf};
use std::thread;

use sha2::{Digest, Sha256};
use wax_drop_tools::{Download, Manifest, ToolError, Unpack, current_platform, install, missing};

/// Serves `files` (path -> bytes) over HTTP on 127.0.0.1; unknown paths get 404.
fn serve(files: Vec<(&'static str, Vec<u8>)>) -> String {
  let listener = TcpListener::bind("127.0.0.1:0").unwrap();
  let addr = listener.local_addr().unwrap();
  let files: BTreeMap<String, Vec<u8>> = files.into_iter().map(|(p, b)| (p.to_string(), b)).collect();
  thread::spawn(move || {
    for stream in listener.incoming() {
      let Ok(mut stream) = stream else { continue };
      let mut reader = BufReader::new(stream.try_clone().unwrap());
      let mut request_line = String::new();
      if reader.read_line(&mut request_line).is_err() {
        continue;
      }
      loop {
        let mut line = String::new();
        if reader.read_line(&mut line).unwrap_or(0) == 0 || line == "\r\n" {
          break;
        }
      }
      let path = request_line.split_whitespace().nth(1).unwrap_or("/").to_string();
      let (status, body) = match files.get(&path) {
        Some(b) => ("200 OK", b.clone()),
        None => ("404 Not Found", b"not found".to_vec()),
      };
      let head = format!("HTTP/1.1 {status}\r\nContent-Length: {}\r\nConnection: close\r\n\r\n", body.len());
      let _ = stream.write_all(head.as_bytes());
      let _ = stream.write_all(&body);
    }
  });
  format!("http://{addr}")
}

fn sha(bytes: &[u8]) -> String {
  Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

fn temp_dir(name: &str) -> PathBuf {
  let dir = std::env::temp_dir().join(format!("wax-drop-tools-{name}-{}", std::process::id()));
  let _ = fs::remove_dir_all(&dir);
  dir
}

fn zip_of(entries: &[(&str, &[u8])]) -> Vec<u8> {
  let mut cursor = std::io::Cursor::new(Vec::new());
  {
    let mut w = zip::ZipWriter::new(&mut cursor);
    for (name, data) in entries {
      w.start_file(*name, zip::write::SimpleFileOptions::default()).unwrap();
      w.write_all(data).unwrap();
    }
    w.finish().unwrap();
  }
  cursor.into_inner()
}

fn file_download(url: String, bytes: &[u8], save_as: &str) -> Download {
  Download {
    name: "yt-dlp".into(),
    version: "1".into(),
    url,
    sha256: sha(bytes),
    size: bytes.len() as u64,
    unpack: Unpack::File { save_as: save_as.into() },
  }
}

/// The tools folder holds only the installed files: no staging folder, download or `.old` file.
fn listing(dir: &Path) -> Vec<String> {
  let mut names: Vec<String> =
    fs::read_dir(dir).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
  names.sort();
  names
}

#[test]
fn installs_a_plain_file_with_progress_up_to_the_full_size() {
  let body = vec![7u8; 300_000];
  let base = serve(vec![("/yt-dlp_macos", body.clone())]);
  let dir = temp_dir("file");
  let mut seen = Vec::new();
  install(&file_download(format!("{base}/yt-dlp_macos"), &body, "yt-dlp"), &dir, |r, t| seen.push((r, t))).unwrap();
  assert_eq!(fs::read(dir.join("yt-dlp")).unwrap(), body);
  assert_eq!(listing(&dir), ["yt-dlp"]);
  assert_eq!(seen.first(), Some(&(0, 300_000)));
  assert_eq!(seen.last(), Some(&(300_000, 300_000)));
  assert!(seen.len() > 2, "progress is reported while downloading: {seen:?}");
  assert!(seen.windows(2).all(|w| w[0].0 <= w[1].0));
  #[cfg(unix)]
  {
    use std::os::unix::fs::PermissionsExt;
    assert_eq!(fs::metadata(dir.join("yt-dlp")).unwrap().permissions().mode() & 0o111, 0o111);
  }
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn extracts_only_the_listed_files_from_a_zip() {
  let archive = zip_of(&[
    ("ffmpeg-N-1-win64-gpl/bin/ffmpeg.exe", b"ffmpeg build"),
    ("ffmpeg-N-1-win64-gpl/bin/ffprobe.exe", b"ffprobe build"),
    ("ffmpeg-N-1-win64-gpl/bin/ffplay.exe", b"not wanted"),
    ("ffmpeg-N-1-win64-gpl/doc/readme.txt", b"not wanted"),
  ]);
  let base = serve(vec![("/ffmpeg.zip", archive.clone())]);
  let dir = temp_dir("zip");
  let d = Download {
    name: "ffmpeg".into(),
    version: "N-1".into(),
    url: format!("{base}/ffmpeg.zip"),
    sha256: sha(&archive),
    size: archive.len() as u64,
    unpack: Unpack::Zip {
      files: [
        ("ffmpeg.exe".to_string(), "ffmpeg-N-1-win64-gpl/bin/ffmpeg.exe".to_string()),
        ("ffprobe.exe".to_string(), "ffmpeg-N-1-win64-gpl/bin/ffprobe.exe".to_string()),
      ]
      .into(),
    },
  };
  install(&d, &dir, |_, _| {}).unwrap();
  assert_eq!(listing(&dir), ["ffmpeg.exe", "ffprobe.exe"]);
  assert_eq!(fs::read(dir.join("ffmpeg.exe")).unwrap(), b"ffmpeg build");
  assert_eq!(fs::read(dir.join("ffprobe.exe")).unwrap(), b"ffprobe build");
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn a_newer_version_replaces_the_old_one() {
  let base = serve(vec![("/v2", b"version 2".to_vec())]);
  let dir = temp_dir("replace");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("yt-dlp"), b"version 1").unwrap();
  install(&file_download(format!("{base}/v2"), b"version 2", "yt-dlp"), &dir, |_, _| {}).unwrap();
  assert_eq!(fs::read(dir.join("yt-dlp")).unwrap(), b"version 2");
  assert_eq!(listing(&dir), ["yt-dlp"]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn checksum_mismatch_discards_the_download_and_keeps_the_previous_version() {
  let base = serve(vec![("/tampered", b"tampered build".to_vec())]);
  let dir = temp_dir("mismatch");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("yt-dlp"), b"previous version").unwrap();
  // The manifest expects the real build; the server sends something else.
  let d = file_download(format!("{base}/tampered"), b"real build", "yt-dlp");
  let err = install(&d, &dir, |_, _| {}).unwrap_err();
  match &err {
    ToolError::ChecksumMismatch { expected, actual } => {
      assert_eq!(expected, &sha(b"real build"));
      assert_eq!(actual, &sha(b"tampered build"));
    }
    other => panic!("expected a checksum mismatch, got {other:?}"),
  }
  assert!(err.to_string().contains("discarded"), "{err}");
  assert_eq!(fs::read(dir.join("yt-dlp")).unwrap(), b"previous version");
  assert_eq!(listing(&dir), ["yt-dlp"]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn checksum_mismatch_on_first_install_leaves_nothing() {
  let base = serve(vec![("/tampered", b"tampered build".to_vec())]);
  let dir = temp_dir("mismatch-first");
  let d = file_download(format!("{base}/tampered"), b"real build", "yt-dlp");
  assert!(matches!(install(&d, &dir, |_, _| {}), Err(ToolError::ChecksumMismatch { .. })));
  assert!(listing(&dir).is_empty(), "{:?}", listing(&dir));
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn http_error_keeps_the_previous_version() {
  let base = serve(vec![]);
  let dir = temp_dir("404");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("deno"), b"previous deno").unwrap();
  let d = file_download(format!("{base}/gone.zip"), b"anything", "deno");
  assert!(matches!(install(&d, &dir, |_, _| {}), Err(ToolError::Http(404))));
  assert_eq!(fs::read(dir.join("deno")).unwrap(), b"previous deno");
  assert_eq!(listing(&dir), ["deno"]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn unreachable_server_keeps_the_previous_version() {
  // Bind then drop a listener so the port is (almost certainly) closed.
  let port = TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
  let dir = temp_dir("offline");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("yt-dlp"), b"previous version").unwrap();
  let d = file_download(format!("http://127.0.0.1:{port}/yt-dlp"), b"x", "yt-dlp");
  assert!(matches!(install(&d, &dir, |_, _| {}), Err(ToolError::Network(_))));
  assert_eq!(fs::read(dir.join("yt-dlp")).unwrap(), b"previous version");
  assert_eq!(listing(&dir), ["yt-dlp"]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn only_missing_tools_are_downloaded_so_a_full_folder_needs_no_network() {
  // Bug #34: the app fetches what is missing at startup; offline with every tool present is fine.
  let ytdlp = file_download("http://127.0.0.1:9/yt-dlp".into(), b"x", "yt-dlp");
  let ff = Download {
    name: "ffmpeg".into(),
    version: "1".into(),
    url: "http://127.0.0.1:9/ffmpeg.zip".into(),
    sha256: sha(b"x"),
    size: 1,
    unpack: Unpack::Zip {
      files: [("ffmpeg".to_string(), "ffmpeg".to_string()), ("ffprobe".to_string(), "ffprobe".to_string())].into(),
    },
  };
  let downloads = [ytdlp, ff];
  let dir = temp_dir("missing");
  let names = |m: Vec<&Download>| m.iter().map(|d| d.name.clone()).collect::<Vec<_>>();
  assert_eq!(names(missing(&downloads, &dir)), ["yt-dlp", "ffmpeg"], "folder not created yet");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("yt-dlp"), b"installed").unwrap();
  fs::write(dir.join("ffmpeg"), b"installed").unwrap();
  assert_eq!(names(missing(&downloads, &dir)), ["ffmpeg"], "ffprobe from the same zip is missing");
  fs::write(dir.join("ffprobe"), b"installed").unwrap();
  assert!(missing(&downloads, &dir).is_empty());
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn zip_without_a_listed_file_keeps_the_previous_version() {
  let archive = zip_of(&[("bin/ffmpeg.exe", b"new ffmpeg")]);
  let base = serve(vec![("/ffmpeg.zip", archive.clone())]);
  let dir = temp_dir("zip-missing");
  fs::create_dir_all(&dir).unwrap();
  fs::write(dir.join("ffmpeg.exe"), b"old ffmpeg").unwrap();
  fs::write(dir.join("ffprobe.exe"), b"old ffprobe").unwrap();
  let d = Download {
    name: "ffmpeg".into(),
    version: "2".into(),
    url: format!("{base}/ffmpeg.zip"),
    sha256: sha(&archive),
    size: archive.len() as u64,
    unpack: Unpack::Zip {
      files: [
        ("ffmpeg.exe".to_string(), "bin/ffmpeg.exe".to_string()),
        ("ffprobe.exe".to_string(), "bin/ffprobe.exe".to_string()),
      ]
      .into(),
    },
  };
  let err = install(&d, &dir, |_, _| {}).unwrap_err();
  assert!(matches!(err, ToolError::Archive(_)), "{err:?}");
  assert_eq!(fs::read(dir.join("ffmpeg.exe")).unwrap(), b"old ffmpeg");
  assert_eq!(fs::read(dir.join("ffprobe.exe")).unwrap(), b"old ffprobe");
  assert_eq!(listing(&dir), ["ffmpeg.exe", "ffprobe.exe"]);
  fs::remove_dir_all(&dir).unwrap();
}

#[test]
fn bundled_manifest_covers_every_shipped_platform() {
  let m = Manifest::bundled();
  let expected = [("macos-aarch64", ""), ("macos-x86_64", ""), ("windows-x86_64", ".exe")];
  assert_eq!(m.platforms.keys().map(String::as_str).collect::<Vec<_>>(), expected.map(|(p, _)| p));
  for (platform, ext) in expected {
    let downloads = m.for_platform(platform).unwrap();
    let mut installed: Vec<&str> = downloads.iter().flat_map(Download::installed_files).collect();
    installed.sort();
    // The names the engine looks for in AUTO_DJ_TOOLS_DIR (auto_dj/tools.py).
    let mut want: Vec<String> = ["deno", "ffmpeg", "ffprobe", "yt-dlp"].iter().map(|n| format!("{n}{ext}")).collect();
    want.sort();
    assert_eq!(installed, want, "{platform}");
    for d in downloads {
      assert!(d.url.starts_with("https://"), "{platform} {}: {}", d.name, d.url);
      assert_eq!(d.sha256.len(), 64, "{platform} {}", d.name);
      assert!(d.sha256.chars().all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase()), "{platform} {}", d.name);
      assert!(d.size > 1_000_000, "{platform} {}", d.name);
      assert!(!d.version.is_empty());
    }
  }
}

#[test]
fn current_platform_is_in_the_manifest_where_the_app_ships() {
  let m = Manifest::bundled();
  match current_platform() {
    Some(p) => assert!(m.for_platform(p).is_some(), "{p}"),
    None => assert!(!(cfg!(target_os = "macos") || cfg!(all(windows, target_arch = "x86_64")))),
  }
}
