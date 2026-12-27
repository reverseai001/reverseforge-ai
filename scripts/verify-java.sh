#!/usr/bin/env bash
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
javac -d "$work" examples/java/ForgeFixture.java
jar --create --file "$work/fixture.jar" -C "$work" ForgeFixture.class
python -m reverseforge.cli tool-inspect "$work/fixture.jar" --tool javap --class-name ForgeFixture --authorized --out "$work/report"
python - "$work/report/tool-report.json" <<'PY'
import json,sys
with open(sys.argv[1]) as f:r=json.load(f)
assert r["result"]["status"]=="ok" and "bonus" in r["result"]["stdout"] and "imul" in r["result"]["stdout"]
print("Real javap original fixture verified; no target execution")
PY
