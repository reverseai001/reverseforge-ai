#!/usr/bin/env bash
# Install official release in user space; does not alter system Java or apt config.
set -euo pipefail
version=12.2
archive=ghidra_12.2_PUBLIC_20261016.zip
sha=2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67
url="https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_${version}_build/${archive}"
root="${GHIDRA_INSTALL_ROOT:-$HOME/.local/opt}"
dest="$root/ghidra_${version}_PUBLIC"
for tool in java javac curl sha256sum; do
  command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; exit 2; }
done
java_major="$(javac -version 2>&1 | awk '$1=="javac"{print $2}' | cut -d. -f1)"  # JAVA_TOOL_OPTIONS puts a line before it
if [[ ! "$java_major" =~ ^[0-9]+$ ]] || (( java_major < 25 )); then
  echo "Ghidra 12.2 requires a 64-bit JDK 25 or newer. Rebuild the Codespace." >&2
  exit 2
fi
if [[ -x "$dest/support/analyzeHeadless" ]]; then
  echo "Existing installation: $dest (not reverified)"
  exit 0
fi
if [[ -e "$dest" ]]; then
  echo "Existing incomplete installation: $dest; choose a fresh GHIDRA_INSTALL_ROOT." >&2
  exit 2
fi
mkdir -p "$root"
temp="$(mktemp -d "$root/.ghidra-install.XXXXXX")"
trap 'rm -rf -- "$temp"' EXIT
curl --fail --location --retry 2 --connect-timeout 15 --max-time 600 --proto '=https' --output "$temp/$archive" "$url"
printf '%s  %s\n' "$sha" "$temp/$archive" | sha256sum --check --strict -
if command -v unzip >/dev/null; then
  unzip -q "$temp/$archive" -d "$temp"
else
  # Git Bash on Windows has no unzip. The JDK can extract, but does not keep the executable mark.
  (cd "$temp" && jar xf "$archive")
  chmod +x "$temp/ghidra_${version}_PUBLIC/support/analyzeHeadless"
fi
test -x "$temp/ghidra_${version}_PUBLIC/support/analyzeHeadless"
mv -- "$temp/ghidra_${version}_PUBLIC" "$dest"
echo "Installed and verified: $dest"
