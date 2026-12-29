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
python -m reverseforge.cli callgraph "$work/decompiled" --out "$work/graph" --authorized > "$work/graph-summary.json"
python - "$work/graph/callgraph.json" <<'PYGRAPH'
import json,sys,pathlib
g=json.loads(pathlib.Path(sys.argv[1]).read_text())
nodes={n["id"]:n["name"] for n in g["nodes"]}
assert g["missing_xref_functions"]==0
assert any(e["kind"]=="call" and nodes.get(e["source"])=="main" and nodes.get(e["target"])=="transform" for e in g["edges"])
assert g["counts"].get("data",0)>0
print("Real Ghidra graph verified: main calls transform; data references recorded; counts:",g["counts"])
PYGRAPH
python -m reverseforge.cli bug-demo --out "$work/bug-demo" > "$work/bug-summary.json"
python - "$work/bug-demo/review/bug-review.json" <<'PYBUG'
import json,sys,pathlib
r=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert r["status"]=="candidate_fix" and r["fixed"]==1 and r["passed_after"]==5 and r["regressions"]==0
print("Real original bug fixture: one failing case fixed, five passing after, zero regressions")
PYBUG
echo "Evidence directory: $work"
python -m reverseforge.cli prepare "$work/decompiled" --authorized --out "$work/packet" --max-functions 100
python - "$work/packet/packet.json" "$work/proposal.json" <<'PY'
import hashlib,json,pathlib,sys
packet=json.loads(pathlib.Path(sys.argv[1]).read_text())
target=pathlib.Path(sys.argv[1]).parents[1]/"demo"
assert packet["input"]["sha256"]==hashlib.sha256(target.read_bytes()).hexdigest()
refs=[r["evidence_id"] for r in packet["selected_functions"] if r["name"] in ("main","transform")]
assert len(refs)==2
# Original, checked-in fixture creates the proposal; no model inference claimed.
proposal={"schema_version":1,"packet_id":packet["packet_id"],"agent":"original-fixture",
 "files":[{"path":"reconstruction.c","content":pathlib.Path("examples/reconstruction.c").read_text()}],
 "claims":[{"id":"fixture-functions","classification":"observed","statement":"Ghidra exported main and transform.","evidence_ids":refs}]}
pathlib.Path(sys.argv[2]).write_text(json.dumps(proposal,indent=2))
PY
python -m reverseforge.cli validate-proposal "$work/packet/packet.json" "$work/proposal.json"
python -m reverseforge.cli verify-demo --out "$work/verification" --random-cases 100
echo "Evidence packet, fixture proposal and comparison verified"
python -m reverseforge.cli session-init "$work/packet/packet.json" --out "$work/session" --agent gpt --agent claude --agent gemini
python -m reverseforge.cli session-import "$work/session" gpt "$work/proposal.json"
python -m reverseforge.cli session-import "$work/session" claude "$work/proposal.json"
python - "$work/proposal.json" "$work/variant.json" <<'PY'
import json,pathlib,sys
p=json.loads(pathlib.Path(sys.argv[1]).read_text())
p["files"][0]["content"] += "\n/* Original fixture alternative formatting. */\n"
pathlib.Path(sys.argv[2]).write_text(json.dumps(p))
PY
python -m reverseforge.cli session-import "$work/session" gemini "$work/variant.json"
python -m reverseforge.cli session-compare "$work/session" > "$work/session-comparison.json"
python - "$work/session-comparison.json" <<'PY'
import sys,json,pathlib
r=json.loads(pathlib.Path(sys.argv[1]).read_text())
assert len(r["agents"])==3 and all(a["status"]=="ready_for_human_review" for a in r["agents"])
assert all(a["receipt"]["origin"]=="manual" for a in r["agents"])
assert r["source_comparisons"][0]["status"]=="different_text"
print("Three manual fixture candidates imported and compared; no provider API calls")
PY
if [[ -n "${RF_SYNTAX_IMAGE:-}" ]]; then
  python -m reverseforge.cli session-syntax "$work/session" gpt --authorized --image "$RF_SYNTAX_IMAGE"
fi
# A stripped program whose functions have no caller, and its twin with names. The names must come back through the signatures.
for level in O2 O1; do gcc -$level examples/unwind.c -o "$work/unwind-$level"; done
gcc -O2 -fno-asynchronous-unwind-tables -fno-unwind-tables examples/unwind.c -o "$work/unwind-bare"
nm "$work/unwind-O2" | awk '$2=="T"||$2=="t"{print $1,$3}' > "$work/unwind-names.txt"
nm "$work/unwind-bare" | awk '$2=="T"||$2=="t"{print $1,$3}' > "$work/bare-names.txt"
cp "$work/unwind-O2" "$work/unwind-stripped"; strip "$work/unwind-stripped" "$work/unwind-bare"
for x in O2 stripped bare; do python -m reverseforge.cli decompile "$work/unwind-$x" --authorized --ghidra-home "$home" --out "$work/run-$x" --max-functions 200 --timeout 300 > /dev/null; done
python -m reverseforge.cli match-runs "$work/run-O2" "$work/run-stripped" --named "$work/run-named" --authorized > "$work/match-summary.json"
python - "$work" <<'PYUNWIND'
import json,pathlib,sys
w=pathlib.Path(sys.argv[1]);rows=lambda n:{int(r["address"],16)-0x100000:r for r in map(json.loads,(w/n/"functions.jsonl").read_text().splitlines()) if ":" not in r["address"]}
names=lambda f:{n:int(a,16) for a,n in map(str.split,(w/f).read_text().splitlines())}
want=("lonely_sum","lonely_mix","lonely_find","lonely_copy","main","add","twice");full,bare=names("unwind-names.txt"),names("bare-names.txt")
got=rows("run-stripped");missing=[n for n in want if full[n] not in got];assert not missing,f"Not found in the stripped program: {missing}"
print("Stripped program: found by",{n:got[full[n]]["found_by"] for n in want})
got=rows("run-bare");missing=[n for n in want if bare[n] not in got];assert not missing,f"Not found without an unwind table: {missing}"
print("Without unwind table: found by",{n:got[bare[n]]["found_by"] for n in want})
got=rows("run-named");right=[n for n in want if got[full[n]]["name"]==n];wrong=[n for n in want if got[full[n]].get("name_from") and got[full[n]]["name"]!=n];assert not wrong and len(right)>=5,(right,wrong)
print("Names carried over by similarity:",right)
PYUNWIND
