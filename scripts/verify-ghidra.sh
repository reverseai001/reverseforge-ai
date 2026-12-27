#!/usr/bin/env bash
# Smoke test ONLY the original fixture; never execute an arbitrary binary.
set -euo pipefail
cd "$(dirname "$0")/.."
home="${GHIDRA_HOME:-$HOME/.local/opt/ghidra_12.2_PUBLIC}"
test -x "$home/support/analyzeHeadless" || { echo "Run bash scripts/install-ghidra.sh first." >&2; exit 2; }
mkdir -p runs
work="$(mktemp -d "$PWD/runs/ghidra-smoke.XXXXXX")"
gcc -O0 -g examples/demo.c -o "$work/demo"
python -m reverseforge.cli decompile "$work/demo" --authorized --ghidra-home "$home" --out "$work/decompiled" --max-functions 100 --timeout 300
python - "$work/decompiled/functions.jsonl" <<'PY'
import sys,json,pathlib
rows=[json.loads(x) for x in pathlib.Path(sys.argv[1]).read_text().splitlines()]
healthy={r["name"] for r in rows if r["status"]=="ok" and r.get("pseudo_c","").strip()}
assert {"main","transform"} <= healthy, f"Expected named functions were not successfully exported: {sorted(healthy)}"
print("Ghidra smoke test passed: main and transform exported")
PY
echo "Evidence directory: $work"
