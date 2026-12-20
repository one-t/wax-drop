//! Task 8.1: a bundle signed locally with the real updater private key verifies with the public
//! key in tauri.conf.json, and nothing else does.

use std::fs;
use std::path::PathBuf;
use std::process::Command;

use wax_drop_updater_key::{pubkey_from_config, verify};

fn fixture(name: &str) -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("tests/fixtures")
        .join(name)
}

fn app_pubkey() -> String {
    let config = fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../tauri.conf.json"))
        .expect("read tauri.conf.json");
    pubkey_from_config(&config).expect("updater pubkey in tauri.conf.json")
}

fn signed_bundle() -> (Vec<u8>, String) {
    (
        fs::read(fixture("update.tar.gz")).unwrap(),
        fs::read_to_string(fixture("update.tar.gz.sig")).unwrap(),
    )
}

#[test]
fn locally_signed_bundle_verifies_with_the_app_public_key() {
    let (data, sig) = signed_bundle();
    let comment = verify(&data, &sig, &app_pubkey()).expect("signature verifies");
    assert!(comment.contains("file:update.tar.gz"), "{comment}");
}

#[test]
fn a_changed_bundle_is_rejected() {
    let (mut data, sig) = signed_bundle();
    let last = data.len() - 1;
    data[last] ^= 0x01;
    let err = verify(&data, &sig, &app_pubkey()).unwrap_err();
    assert!(err.contains("does not match"), "{err}");
}

#[test]
fn a_signature_from_another_key_is_rejected() {
    // A throwaway key pair made with `tauri signer generate`, not the release key.
    let other = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IEEyNzFCQTk0MDExQkE2RDMKUldUVHBoc0JsTHB4b3Y1aHVNN00ydTkxeEhRTDZNandOQzByR2ZvNTVLZXplVW1wMEtVcDlvUGoK";
    let (data, sig) = signed_bundle();
    assert!(verify(&data, &sig, other).is_err());
}

#[test]
fn config_without_updater_key_is_an_error() {
    let err = pubkey_from_config(r#"{"plugins":{}}"#).unwrap_err();
    assert!(err.contains("plugins.updater.pubkey"), "{err}");
}

#[test]
fn cli_reports_ok_and_failure_with_exit_codes() {
    let bin = env!("CARGO_BIN_EXE_verify-update-sig");
    let ok = Command::new(bin).arg(fixture("update.tar.gz")).output().unwrap();
    assert!(ok.status.success(), "{}", String::from_utf8_lossy(&ok.stderr));
    assert!(String::from_utf8_lossy(&ok.stdout).starts_with("OK "));

    let dir = std::env::temp_dir().join(format!("wax-drop-sig-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let tampered = dir.join("update.tar.gz");
    let mut data = fs::read(fixture("update.tar.gz")).unwrap();
    data.push(0);
    fs::write(&tampered, data).unwrap();
    let bad = Command::new(bin)
        .arg(&tampered)
        .arg(fixture("update.tar.gz.sig"))
        .output()
        .unwrap();
    fs::remove_dir_all(&dir).ok();
    assert_eq!(bad.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&bad.stderr).starts_with("FAILED "));
}
