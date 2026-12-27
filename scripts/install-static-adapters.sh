#!/usr/bin/env bash
set -euo pipefail
# Opt-in cloud smoke setup. Requires JDK and .NET 8 SDK.
dest="${1:?choose fresh installation directory}"
mkdir "$dest"
curl -fL --proto '=https' --tlsv1.2 --max-time 120 -o "$dest/jadx.zip" https://github.com/skylot/jadx/releases/download/v1.5.3/jadx-1.5.3.zip
printf '%s  %s\n' 8280f3799c0273fe797a2bcd90258c943e451fd195f13d05400de5e6451d15ec "$dest/jadx.zip" | sha256sum -c -
mkdir "$dest/jadx"
unzip -q "$dest/jadx.zip" -d "$dest/jadx"
dotnet tool install ilspycmd --version 9.1.0.7988 --tool-path "$dest/dotnet-tools"
printf '%s\n' "$dest/jadx/bin" "$dest/dotnet-tools"
