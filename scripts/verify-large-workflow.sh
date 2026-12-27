#!/usr/bin/env bash
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir "$work/large" "$work/images"
python - "$work" <<'PY'
import json,sys,pathlib
from PIL import Image
w=pathlib.Path(sys.argv[1])
r=json.loads(pathlib.Path("examples/releases/score-nexus.json").read_text())
r.update(id="large-synthetic-test",title="Large synthetic fixture",game="Original synthetic data, not a game",game_versions=["1.0.0"],summary="192 MiB artificial payload; no external assets.",distribution_rights="Original generated dummy data; demonstration only.")
r["tests"]=[{"name":"Archive integrity","status":"not_tested","evidence":""}]
r["files"]=[]
for i in range(3):
    name=f"dummy-{i}.dat"
    with (w/"large"/name).open("wb") as f:f.truncate(64*1024*1024)
    r["files"].append({"source":name,"destination":"data/"+name,"rights":"original","provenance":"Synthetic zeros fixture"})
    Image.new("RGB",(32,32),(20*i,30,40)).save(w/"images"/f"color-{i}.png")
(w/"release.json").write_text(json.dumps(r))
PY
python -m reverseforge.cli file-inventory "$work/large" --out "$work/inventory.json" --authorized
python -m reverseforge.cli mod-package-parts "$work/release.json" --payload "$work/large" --out "$work/parts" --part-mib 80 --authorized
python -m reverseforge.cli mod-verify-parts "$work/parts"
python -m reverseforge.cli texture-batch-init "$work/images" --out "$work/batch" --backend lanczos --authorized
python -m reverseforge.cli texture-batch-run "$work/images" "$work/batch" --limit 1 --authorized
python -m reverseforge.cli texture-batch-run "$work/images" "$work/batch" --limit 2 --authorized
python -m reverseforge.cli texture-batch-status "$work/batch"
python - "$work" <<'PY'
import json,sys,pathlib
w=pathlib.Path(sys.argv[1]);r=json.loads((w/"parts/parts-receipt.json").read_text());inv=json.loads((w/"inventory.json").read_text())
assert inv["total_bytes"]==192*1024*1024 and len(r["parts"])==3
assert len(list((w/"batch/items").glob("*/receipt.json")))==3
print("192 MiB synthetic payload streamed into 3 ZIPs; 2x Lanczos batch resumed; no AI inference or upload")
PY
