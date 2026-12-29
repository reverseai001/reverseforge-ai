#!/usr/bin/env bash
# Godot 4.5.1, its export template for Linux and Godot Mod Loader 7.0.1, for scripts/verify-godot-mod.py. Everything goes into one folder.
set -euo pipefail
out="${1:?folder}"; mkdir -p "$out"; cd "$out"
get() { curl --fail --location --silent --show-error --retry 2 --output "$2" "$1"; echo "$3  $2" | "$4" -c -; }
base=https://github.com/godotengine/godot/releases/download/4.5.1-stable
get "$base/Godot_v4.5.1-stable_linux.x86_64.zip" godot.zip 5bccbed65a94b82c7c319fdb15719ee8113a6e503976cc54e16f1c61fe95f3d74e5e40b8449b5bb89ff7f424574c20af01a4f5ef08b389e4dc338b245185b0b9 sha512sum
get "$base/Godot_v4.5.1-stable_export_templates.tpz" templates.zip 8a65c73541184fbcf1a7afedb37c9c15ed0f3babdaafe36ff47ccc515548ac84bc7563ba5b94c253e6085b121ac608b7e03d35dfc0b2c8c690a646a8755b57e5 sha512sum
get https://github.com/GodotModding/godot-mod-loader/archive/refs/tags/v7.0.1.zip loader.zip d3aa447bd2ebddea9e77ef40dd2d4741db5adfdb30c3d64f28a1a4f1656a0449 sha256sum
unzip -q godot.zip; mv Godot_v4.5.1-stable_linux.x86_64 godot; unzip -q -j templates.zip templates/linux_release.x86_64; chmod +x godot linux_release.x86_64; unzip -q loader.zip; mv godot-mod-loader-7.0.1 loader; rm -f ./*.zip
echo GODOT_TOOLS_READY
