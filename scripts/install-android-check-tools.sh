#!/usr/bin/env bash
# Puts the official tools that the Android checks need into one folder, each compared with its SHA-256. They are used for the checks only; the engine does not need them.
set -euo pipefail
into="${1:?Name a folder}"; mkdir -p "$into"
get() { # name, address, SHA-256
  [[ -f "$into/$1" ]] || curl -fsSL --retry 3 -o "$into/$1.part" "$2"
  if [[ -f "$into/$1.part" ]]; then mv "$into/$1.part" "$into/$1"; fi
  echo "$3  $into/$1" | sha256sum -c -
}
maven=https://dl.google.com/dl/android/maven2/com/android/tools
get r8.jar "$maven/r8/8.9.35/r8-8.9.35.jar" 204b2fc2b0f4e888dc0ef748b58090def1bf4185068d36abbb94841dbc7107a8
get aapt2.jar "$maven/build/aapt2/8.7.3-12006047/aapt2-8.7.3-12006047-linux.jar" 028916a040b58f34c9c89984e1bc48f8da6581662014f2b66391860def8b9c36
get bundletool.jar https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar a099cfa1543f55593bc2ed16a70a7c67fe54b1747bb7301f37fdfd6d91028e29
python3 -c 'import sys,zipfile;zipfile.ZipFile(sys.argv[1]+"/aapt2.jar").extract("aapt2",sys.argv[1])' "$into"; chmod +x "$into/aapt2"; "$into/aapt2" version
