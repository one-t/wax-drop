//! `verify-update-sig <file> [<file.sig>] [--config <tauri.conf.json>]`: exits 0 and prints the
//! trusted comment when the file's signature matches the app's updater public key, else exits 1.

use std::path::PathBuf;
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let mut config = PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../tauri.conf.json"));
    if let Some(i) = args.iter().position(|a| a == "--config") {
        if i + 1 >= args.len() {
            eprintln!("--config needs a path");
            return ExitCode::from(2);
        }
        config = PathBuf::from(args.remove(i + 1));
        args.remove(i);
    }
    let (file, sig) = match args.as_slice() {
        [file] => (PathBuf::from(file), PathBuf::from(format!("{file}.sig"))),
        [file, sig] => (PathBuf::from(file), PathBuf::from(sig)),
        _ => {
            eprintln!("usage: verify-update-sig <file> [<file.sig>] [--config <tauri.conf.json>]");
            return ExitCode::from(2);
        }
    };
    let read = |p: &PathBuf| std::fs::read(p).map_err(|e| format!("{}: {e}", p.display()));
    let result = read(&config)
        .and_then(|c| wax_drop_updater_key::pubkey_from_config(&String::from_utf8_lossy(&c)))
        .and_then(|pubkey| {
            let sig_text = String::from_utf8_lossy(&read(&sig)?).into_owned();
            wax_drop_updater_key::verify(&read(&file)?, &sig_text, &pubkey)
        });
    match result {
        Ok(comment) => {
            println!("OK {}: {comment}", file.display());
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("FAILED {}: {e}", file.display());
            ExitCode::from(1)
        }
    }
}
