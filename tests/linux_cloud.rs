#![cfg(target_os = "linux")]
use serde_json::Value;
use std::{
    io::Write,
    process::{Command, Stdio},
};
#[test]
fn linux_broker_handshake_without_auth() {
    let root = tempfile::tempdir().unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_rcodex"))
        .arg("broker")
        .env_clear()
        .env("HOME", root.path())
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    writeln!(
        child.stdin.take().unwrap(),
        "{}",
        r#"{"version":1,"id":1,"type":"handshake","minimumVersion":1,"maximumVersion":1}"#
    )
    .unwrap();
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    let reply: Value = serde_json::from_slice(&out.stdout).unwrap();
    assert_eq!(reply["type"], "handshake");
    assert_eq!(reply["version"], 1);
    assert!(
        reply["capabilities"]
            .as_array()
            .unwrap()
            .iter()
            .any(|v| v == "open_app_server")
    );
}
#[test]
fn missing_provider_fails_closed() {
    if std::env::var_os("RCODEX_PKCS11_MODULE").is_none() {
        let err = rcodex::device_key::create_os_protected_device_key().unwrap_err();
        assert!(err.to_string().contains("RCODEX_PKCS11_MODULE"));
    }
}
