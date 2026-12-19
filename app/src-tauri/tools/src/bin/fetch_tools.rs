//! `fetch-tools [platform] <folder>`: installs every tool in the bundled manifest for `platform`
//! (default: this machine's) into `folder`, printing progress. Used by CI on macOS and Windows.

use std::path::PathBuf;
use std::process::ExitCode;

use wax_drop_tools::{Manifest, current_platform, install};

fn main() -> ExitCode {
  let args: Vec<String> = std::env::args().skip(1).collect();
  let (platform, folder) = match args.as_slice() {
    [folder] => match current_platform() {
      Some(p) => (p.to_string(), PathBuf::from(folder)),
      None => {
        eprintln!("this platform is not in the manifest; name one: fetch-tools <platform> <folder>");
        return ExitCode::from(1);
      }
    },
    [platform, folder] => (platform.clone(), PathBuf::from(folder)),
    _ => {
      eprintln!("usage: fetch-tools [platform] <folder>");
      return ExitCode::from(1);
    }
  };
  let manifest = Manifest::bundled();
  let Some(downloads) = manifest.for_platform(&platform) else {
    eprintln!("no tools for {platform} in the manifest");
    return ExitCode::from(1);
  };
  for d in downloads {
    let mut last_tenth = u64::MAX;
    let result = install(d, &folder, |received, total| {
      let tenth = if total == 0 { 0 } else { received * 10 / total };
      if tenth != last_tenth {
        last_tenth = tenth;
        println!("{} {}: {received}/{total} bytes", d.name, d.version);
      }
    });
    match result {
      Ok(()) => println!("{} {}: installed {:?}, SHA-256 verified", d.name, d.version, d.installed_files()),
      Err(e) => {
        eprintln!("{} {}: {e}", d.name, d.version);
        return ExitCode::from(1);
      }
    }
  }
  ExitCode::SUCCESS
}
