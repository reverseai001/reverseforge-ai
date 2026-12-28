#!/usr/bin/env bash
# Save, read and delete a test value in a real Linux keyring, inside a temporary session of its own.
set -euo pipefail
cd "$(dirname "$0")/.."
for x in secret-tool gnome-keyring-daemon dbus-run-session;do command -v "$x" >/dev/null||{ echo "Missing: $x" >&2;exit 2;};done
HOME=$(mktemp -d);export HOME;trap 'rm -rf "$HOME"' EXIT
REVERSEFORGE_TEST_KEYRING=1 dbus-run-session -- bash -c 'printf test|gnome-keyring-daemon --unlock --components=secrets >/dev/null;sleep 1;python3 -m unittest tests.test_v28.CredentialTests.test_real_linux_keyring'
echo KEYRING_OK
