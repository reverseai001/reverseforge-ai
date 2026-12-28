"""Original fixtures: standard-library reader against pyelftools, and optionally one real Ghidra type export. Nothing built here is run.

Usage: verify-types.py [GHIDRA_HOME]
"""
import subprocess
import sys
import tempfile
from pathlib import Path
from reverseforge.binary_evidence import dwarf_layout
from reverseforge.type_compare import compare
from reverseforge.type_layout import layout

with tempfile.TemporaryDirectory() as t:
    p=Path(t);target=p/"layout"
    subprocess.run(["cc","-g","-O0","examples/layout.c","-o",str(target)],check=True,timeout=60)
    ours=layout(target,"ForgeStats",authorized=True);theirs=dwarf_layout(target,"ForgeStats",authorized=True);assert ours["status"]==theirs["status"]=="found",(ours["status"],theirs["status"])
    a,b=ours["matches"][0],theirs["matches"][0];assert ours["abi"]==theirs["abi"] and a["size_bytes"]==b["size_bytes"],(ours["abi"],theirs["abi"])
    assert [(f["path"],f["offset_bytes"],f["size_bytes"]) for f in a["fields"]]==[(f["name"],f["offset_bytes"],f["size_bytes"]) for f in b["fields"]]
    print("TYPE_READER_OK fields",len(a["fields"]),"pyelftools",theirs["version"])
    if len(sys.argv)>1:
        from reverseforge.ghidra import decompile
        from reverseforge.ghidra_types import inventory,layout as ghidra_layout
        run=decompile(target,p/"run",Path(sys.argv[1]),authorized=True);assert run.get("types_sha256") and run["types_complete"],{k:run.get(k) for k in ("status","types_error","stderr")}
        paths=[x["path"] for x in inventory(p/"run",authorized=True)["types"] if x["name"]=="ForgeStats"];assert len(paths)==1,paths
        guess=ghidra_layout(p/"run",paths[0],authorized=True);r=compare(ours,guess);print("Ghidra",run["tool_version"],paths[0],guess["matches"][0]["origin"],r["status"],r["differences"]);assert r["status"]=="inferred_agreement",r
        print("GHIDRA_TYPES_OK")
