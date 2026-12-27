#!/usr/bin/env bash
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
javac -d "$work" examples/java/ForgeFixture.java
jar --create --file "$work/fixture.jar" -C "$work" ForgeFixture.class
python -m reverseforge.cli tool-inspect "$work/fixture.jar" --tool jadx --class-name ForgeFixture --authorized --out "$work/jadx"
# Use a copy so dotnet build does not leave files in the repository.
mkdir "$work/dotnet"
cp examples/dotnet/* "$work/dotnet/"
python -m reverseforge.cli mod-scaffold --kind unity --slug score_rules --out "$work/unity" --authorized
cp "$work/unity/Runtime/ScoreRules.cs" "$work/dotnet/"
dotnet build "$work/dotnet/ForgeFixture.csproj" --configuration Release --output "$work/assembly" --nologo
python -m reverseforge.cli tool-inspect "$work/assembly/ForgeFixture.dll" --tool ilspycmd --authorized --out "$work/ilspy"
python - "$work" <<'PY'
import json,sys,pathlib
root=pathlib.Path(sys.argv[1])
j=json.loads((root/"jadx/tool-report.json").read_text())
i=json.loads((root/"ilspy/tool-report.json").read_text())
assert j["result"]["status"]=="ok" and "bonus" in j["result"]["source"]
assert i["result"]["status"]=="ok" and "Bonus" in i["result"]["stdout"]
print("Real JADX and ILSpy original fixtures verified; no target execution")
PY
