//! Update signatures (design.md, decision 10). Release builds sign each update bundle with the
//! Tauri updater private key (a GitHub Actions secret); the app accepts an update only if the
//! signature checks out against the public key compiled in from `tauri.conf.json`
//! (`plugins.updater.pubkey`). This crate does the same check outside the app, so a test can prove
//! the committed public key matches the real private key, and the release workflow can check what
//! it signed. No Tauri types here (`cargo test -p wax-drop-updater-key`).

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use minisign_verify::{PublicKey, Signature};

/// The updater public key from a `tauri.conf.json` document.
pub fn pubkey_from_config(config_json: &str) -> Result<String, String> {
    let config: serde_json::Value =
        serde_json::from_str(config_json).map_err(|e| format!("tauri.conf.json: {e}"))?;
    config["plugins"]["updater"]["pubkey"]
        .as_str()
        .map(str::to_owned)
        .ok_or_else(|| "tauri.conf.json has no plugins.updater.pubkey".to_owned())
}

/// Checks `data` against a Tauri `.sig` file's contents, both encoded the way Tauri writes them
/// (base64 of the minisign text). Returns the signature's trusted comment on success.
pub fn verify(data: &[u8], sig_file: &str, pubkey: &str) -> Result<String, String> {
    let pk_text = decode("public key", pubkey)?;
    let sig_text = decode("signature", sig_file)?;
    let pk = PublicKey::decode(&pk_text).map_err(|e| format!("public key: {e}"))?;
    let sig = Signature::decode(&sig_text).map_err(|e| format!("signature: {e}"))?;
    pk.verify(data, &sig, true)
        .map_err(|e| format!("signature does not match: {e}"))?;
    Ok(sig.trusted_comment().to_owned())
}

fn decode(what: &str, b64: &str) -> Result<String, String> {
    let bytes = STANDARD
        .decode(b64.trim())
        .map_err(|e| format!("{what} is not base64: {e}"))?;
    String::from_utf8(bytes).map_err(|e| format!("{what} is not text: {e}"))
}
