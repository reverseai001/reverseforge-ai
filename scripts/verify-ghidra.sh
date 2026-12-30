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
# Evidence on request: every part of one function, a variable, and the classes of a stripped C++ program.
g++ -O1 -s examples/shapes.cpp -o "$work/shapes-gcc"; kinds="gcc"
if command -v x86_64-w64-mingw32-g++ >/dev/null; then x86_64-w64-mingw32-g++ -O1 -s examples/shapes.cpp -o "$work/shapes-mingw.exe"; mv "$work/shapes-mingw.exe" "$work/shapes-mingw"; kinds="$kinds mingw"; fi
if command -v clang++ >/dev/null && command -v lld-link >/dev/null; then
  echo 'void *const table[2] __asm__("??_7type_info@@6B@") = {0, 0};' > "$work/table.c"
  for cpu in x86_64 i686; do
    clang --target=$cpu-pc-windows-msvc -c "$work/table.c" -o "$work/table.obj"; clang++ -O1 --target=$cpu-pc-windows-msvc -DFREE -fno-exceptions -c examples/shapes.cpp -o "$work/shapes.obj"
    lld-link /nologo /nodefaultlib /entry:entry /subsystem:console $([ $cpu = i686 ] && echo /safeseh:no) /out:"$work/shapes-$cpu" "$work/shapes.obj" "$work/table.obj"; kinds="$kinds $cpu"
  done
fi
for x in $kinds; do python -m reverseforge.cli decompile "$work/shapes-$x" --authorized --ghidra-home "$home" --out "$work/classes-$x" --max-functions 2000 --timeout 300 > /dev/null; done
python - "$work" $kinds <<'PYDETAIL'
import json,pathlib,sys
from reverseforge import classes,detail
w=pathlib.Path(sys.argv[1]);names={r["address"]:r["name"] for r in map(json.loads,(w/"run-O2/functions.jsonl").read_text().splitlines())};d=detail.Detail(w/"run-O2")
assert d.index["complete"] and d.index["counts"]["functions"]>=7 and not d.index["counts"].get("without_flow"),d.index["counts"]
size={p:len(detail.show(d,a,p,names)["text"]) for a in [next(a for a,n in names.items() if n=="lonely_sum")] for p in ("asm","cfg","flow","data")};assert size["asm"]>50 and "loop at" in detail.show(d,next(a for a,n in names.items() if n=="lonely_sum"),"cfg",names)["text"] and size["flow"]>50,size
print("Parts of lonely_sum, characters:",size)
for f in w.glob("*/ghidra-run.json"):m=json.loads(f.read_text());assert not {"detail_error","structures_error"}&m.keys() and ("structures" in m),(f,m.get("detail_error"),m.get("structures_error"))
for x in sys.argv[2:]:
    d=detail.Detail(w/f"classes-{x}");m=classes.model(d)["classes"];own={c["name"]:c for c in m.values() if c["name"].startswith("shapes::")};bases={n:[(m[b["class"]]["name"],b["virtual"],b["public"]) for b in c["bases"]] for n,c in own.items()}
    assert bases=={"shapes::Shape":[],"shapes::Named":[],"shapes::Root":[],"shapes::Box":[("shapes::Shape",False,True)],"shapes::Label":[("shapes::Box",False,True),("shapes::Named",False,True)],"shapes::Left":[("shapes::Root",True,True)],"shapes::Hidden":[("shapes::Shape",False,False)]},(x,bases)
    label=own["shapes::Label"];assert len(label["tables"])==2;kinds=[s["kind"] for s in classes.slots(m,label,label["tables"][0])[0]];assert kinds.count("replaced")>=1 and kinds.count("inherited")>=2,(x,kinds)
    print(f"Classes of a stripped program ({x}): 7 names, 5 bases, tables of Label:",[len(t["functions"]) for t in label["tables"]])
PYDETAIL
# Calls through a table of known functions keep their arguments, a table that starts with zero keeps its name, every file compiles, and two versions differ only where they do.
gcc -O2 examples/hooks.c -o "$work/hooks-one"; gcc -O2 -DNEXT examples/hooks.c -o "$work/hooks-two"; nm "$work/hooks-two" | awk '$2=="T"||$2=="t"{print $1,$3}' > "$work/hooks-names.txt"; strip "$work/hooks-one" "$work/hooks-two"
for x in one two; do python -m reverseforge.cli decompile "$work/hooks-$x" --authorized --ghidra-home "$home" --out "$work/hooks-run-$x" --max-functions 200 --timeout 300 > /dev/null; done
python - "$work" <<'PYHOOKS'
import json,pathlib,re,sys
from reverseforge import changes,detail,pseudo
w=pathlib.Path(sys.argv[1]);names={int(a,16)+0x100000:n for a,n in map(str.split,(w/"hooks-names.txt").read_text().splitlines())}
rows={names.get(int(r["address"],16)):r for r in map(json.loads,(w/"hooks-run-two/functions.jsonl").read_text().splitlines()) if ":" not in r["address"]}
own=("hooks_set","item_new","item_free","item_grow","step_of","weigh","main");assert set(own)<=rows.keys(),rows.keys()
free=rows["item_free"]["pseudo_c"];assert free.count("PTR_free_")>=2 and not re.search(r"PTR_free_\w+\)\(\)",free),free
assert re.search(r"PTR_realloc_\w+\)\([^,()]+(?:\([^()]*\))?[^,]*,",rows["item_grow"]["pseudo_c"]),rows["item_grow"]["pseudo_c"]
assert '""[' not in rows["step_of"]["pseudo_c"] and re.search(r"DAT_[0-9a-f]+\)?\[",rows["step_of"]["pseudo_c"]),rows["step_of"]["pseudo_c"]
p=pseudo.Program(w/"hooks-run-two");bad={n:x for n in own if (x:=pseudo.check(pseudo.unit(p,rows[n]["address"])["c"],p))["compiles"] is not True};assert not bad,bad
r=changes.report(w/"hooks-run-one",w/"hooks-run-two",(detail.Detail(w/"hooks-run-one"),detail.Detail(w/"hooks-run-two")),authorized=True);state={x["address"]:x["state"] for x in r["rows"]};told={n:state.get(rows[n]["address"],"same") for n in own}
assert told=={**dict.fromkeys(own,"same"),"weigh":"changed"},told
print("Two versions: only weigh changed. Seven functions of a stripped program compile; free and realloc keep their arguments")
PYHOOKS
