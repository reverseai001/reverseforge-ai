#!/usr/bin/env bash
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
wat2wasm examples/wasm/score.wat -o "$work/score.wasm"
python -m reverseforge.cli tool-inspect "$work/score.wasm" --tool wasm-objdump --out "$work/report" --authorized
python - "$work/report/tool-report.json" <<'PY'
import json,sys
with open(sys.argv[1]) as f:r=json.load(f)
assert r["result"]["status"]=="ok" and "i32.mul" in r["result"]["stdout"] and "score" in r["result"]["stdout"]
print("Real WABT original fixture verified; no target execution")
PY
