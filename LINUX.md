# Linux controller preview

This fork adds Linux PKCS#11 support and a concurrent, read-only App Server
probe. It is unofficial. Production enrollment, relay compatibility and remote
command execution remain unverified. No GitHub release binary is required.
The upstream macOS updater does not install Linux builds.

## Build and validate

Use Rust 1.93 or compatible and Python 3.11+. Build with
`cargo build --locked --release`, then run `cargo test --locked`.
The binary is `target/release/rcodex`. Keep the upstream version matching
requirement for the stock Codex CLI and the target App Server.

Run `python3 scripts/cloud_probe.py --local-test` to spawn two isolated
local Codex processes with temporary homes. It checks initialization and
thread listing without printing thread content. This test uses stdio directly
and does not authenticate, enroll or use the relay. Add `--exec-test` to
require an exact response from /usr/bin/printf. A nested sandbox may deny
that command. Do not disable sandbox protections to fix it.

## Linux credentials

Use a trusted, dedicated PKCS#11 hardware token and a trusted module. The
module must report HW_SLOT and support token-local P-256 key generation,
sensitive, never-extractable keys and ECDSA. Module and interpreter paths
are trusted code. Use a private, persistent controller home and a dedicated
Linux user. Do not share it with unrelated jobs. Never copy another
device's auth.json or save credentials in this repository.

- Set RCODEX_PYTHON to the absolute Python interpreter in a trusted virtual
  environment containing python-pkcs11==0.10.1.
- Set RCODEX_PKCS11_MODULE to the absolute vendor library path and
  RCODEX_TOKEN_LABEL to the dedicated token's unique label.
- Set RCODEX_PIN_FILE to a private, owner-only regular file mounted by a secret
  manager. Do not put the PIN on the command line.
- Use the official Codex login on this machine. A separate interactive
  step-up is needed for controller enrollment. RCODEX_BROWSER can select an
  absolute path to a trusted browser launcher sharing the VM's loopback.
  It must return promptly. A phone browser on a different network namespace
  cannot complete this callback. If no such browser or hardware is available,
  this VM cannot enroll. No software fallback is enabled.
- On an authorized machine use the upstream enroll, pair and devices workflow.
  Pair each host with this controller. Run
  `python3 scripts/cloud_probe.py --binary target/release/rcodex ID1 ID2`
  for one broker per environment. The probe assumes completed enrollment.
  A nonzero exit reports failure on at least one host.

## Isolated tests

With SoftHSM2, openssl and the Python dependency installed, set
RCODEX_PKCS11_MODULE to the SoftHSM library just for
`python3 tests/linux_token.py`. This creates a temporary test token with
dummy PINs, checks that production rejects that slot, and tests the primitive
key lifecycle and OpenSSL verification offline. Never use this fixture for
enrollment. It does not prove physical hardware or service compatibility.

## Validation on Linux x86_64

Release and debug builds succeeded. Rust tests passed (71), upstream Python
tests passed (10), and the separate SoftHSM test passed. Two local Codex
0.172.0-alpha.2 processes returned thread lists. The optional local exec
test failed in bubblewrap at NETLINK_ROUTE creation. No remote host was used.
