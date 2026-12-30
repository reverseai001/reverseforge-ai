"""An analysis in steps against one in one go, with the real Ghidra and original programs only. Usage: verify-continue.py GHIDRA_HOME"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge.detail import Detail  # noqa: E402
from reverseforge.ghidra import decompile  # noqa: E402

def main():
    home=Path(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="rf-continue-") as td:
        w=Path(td);target=w/"demo";subprocess.run(["gcc","-O2","-s",str(ROOT/"examples/demo.c"),"-o",str(target)],check=True)
        go=lambda out,most,**kw:decompile(target,w/out,home,authorized=True,max_functions=most,timeout=600,**kw)
        one=go("one",1000);assert one["status"]=="ok" and not one["limit_reached"],one.get("stderr")
        total=one["functions_exported"];step=total//3+1;runs=[];r={"limit_reached":True}
        while r["limit_reached"]:
            r=go(f"r{len(runs)}",step,project=w/"kept",**({"after":w/runs[-1]} if runs else {}));assert r["status"]=="ok" and not any(k.endswith("error") for k in r),r;runs.append(f"r{len(runs)}")
        rows=[{x["address"]:x for x in map(json.loads,(w/f/"functions.jsonl").read_text().splitlines())} for f in ("one",runs[-1])];a,b=rows
        assert len(runs)==3 and list(a)==list(b),(len(runs),len(a),len(b))
        for k in ("name","pseudo_c","xrefs","found_by","strings"):assert all(a[x].get(k)==b[x].get(k) for x in a),(k,[x for x in a if a[x].get(k)!=b[x].get(k)])
        d,e=Detail(w/"one"),Detail(w/runs[-1]);assert all(d.function(x)["asm"]==e.function(x)["asm"] for x in d.index["functions"]) and set(d.index["functions"])==set(e.index["functions"])
        assert [x["address"] for x in d.all_data()]==[x["address"] for x in e.all_data()];assert one["signatures_exported"]==r["signatures_exported"],(one["signatures_exported"],r["signatures_exported"])
        print(f"CONTINUE_OK {total} functions in {len(runs)} steps of {step}: the same as in one go")
if __name__=="__main__":main()
