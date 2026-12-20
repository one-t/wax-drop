//! A stand-in for the frozen engine, used by tests/runner.rs. Modes:
//!
//! - `lines N CODE`: print N JSON lines on stdout and one line on stderr, exit with CODE.
//! - `env NAME`: print the value of environment variable NAME (empty if unset), exit 0.
//! - `wait-cancel`: ignore SIGTERM, wait for a `cancel` line on stdin, print a final event, exit 0.
//! - `wait-sigterm`: never read stdin; the default SIGTERM action ends it (Unix).
//! - `stubborn`: ignore SIGTERM and stdin, start a `sleeper` grandchild in its own process group
//!   (as the engine does for yt-dlp) and print its PID, then wait forever.
//! - `sleeper`: ignore SIGTERM and wait forever.

use std::io::{BufRead, Write};
use std::process::{Command, Stdio};
use std::time::Duration;

fn say(line: &str) {
  let mut out = std::io::stdout().lock();
  writeln!(out, "{line}").unwrap();
  out.flush().unwrap();
}

fn ignore_sigterm() {
  #[cfg(unix)]
  unsafe {
    libc::signal(libc::SIGTERM, libc::SIG_IGN);
  }
}

fn wait_forever() -> ! {
  loop {
    std::thread::sleep(Duration::from_secs(60));
  }
}

fn main() {
  let args: Vec<String> = std::env::args().skip(1).collect();
  match args.first().map(String::as_str) {
    Some("lines") => {
      let n: u32 = args[1].parse().unwrap();
      for i in 1..=n {
        say(&format!("{{\"event\":\"track_done\",\"n\":{i}}}"));
      }
      eprintln!("human output goes to stderr");
      std::process::exit(args[2].parse().unwrap());
    }
    Some("env") => {
      say(&std::env::var(&args[1]).unwrap_or_default());
    }
    Some("wait-cancel") => {
      ignore_sigterm();
      say("{\"event\":\"waiting\"}");
      for line in std::io::stdin().lock().lines() {
        if line.unwrap().trim() == "cancel" {
          say("{\"event\":\"run_finished\",\"cancelled\":true}");
          std::process::exit(0);
        }
      }
      std::process::exit(9);
    }
    Some("wait-sigterm") => {
      say("{\"event\":\"waiting\"}");
      wait_forever();
    }
    Some("stubborn") => {
      ignore_sigterm();
      let mut cmd = Command::new(std::env::current_exe().unwrap());
      cmd.arg("sleeper").stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
      #[cfg(unix)]
      {
        use std::os::unix::process::CommandExt;
        cmd.process_group(0);
      }
      #[cfg(windows)]
      {
        use std::os::windows::process::CommandExt;
        const CREATE_NEW_PROCESS_GROUP: u32 = 0x0000_0200;
        cmd.creation_flags(CREATE_NEW_PROCESS_GROUP);
      }
      let grandchild = cmd.spawn().unwrap();
      say(&format!("{{\"event\":\"child\",\"pid\":{}}}", grandchild.id()));
      say("{\"event\":\"waiting\"}");
      wait_forever();
    }
    Some("sleeper") => {
      ignore_sigterm();
      wait_forever();
    }
    other => panic!("unknown mode {other:?}"),
  }
}
