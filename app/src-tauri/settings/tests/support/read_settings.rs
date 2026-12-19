//! Test helper: loads `app.json` from the folder given as the first argument in a fresh process
//! and prints it as JSON, standing in for the app after a restart.

fn main() {
  let dir = std::env::args_os().nth(1).expect("usage: read-settings <settings folder>");
  let settings = wax_drop_settings::load(std::path::Path::new(&dir));
  println!("{}", serde_json::to_string(&settings).unwrap());
}
