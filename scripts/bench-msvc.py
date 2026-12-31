"""Measure readers on programs from the compiler of Microsoft, against the map of its linker. docs/BENCHMARK.md 18.
Usage: bench-msvc.py FOLDER [--ghidra RUNS] [--out RESULT.json] [--show]
FOLDER holds what scripts/build-msvc.py made. RUNS holds a folder NAME-ARCH for each program that Ghidra read (optional).
True starts are the functions that the map names from our own files; those of Microsoft's library, and the pieces that
the compiler cuts out of a function for errors, are left out of recall and counted apart. True calls are the direct calls in the true functions, read instruction by instruction."""
import argparse
import bisect
import json
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
ROW=re.compile(r"^ [0-9a-f]{4}:[0-9a-f]{8}\s+(\S+)\s+([0-9a-f]{8,16})\s+(f )?\s*(i )?\s*(\S.*)$")
PIECE=re.compile(r"dtor\$\d|catch\$|unwindfunclet\$|ehhandler\$|filt\$|fin\$")  # what the compiler cuts out of a function for the case of an error: a piece of it, and no function
def truth(path):
    """({start: name} of our functions, {start} of the library, {place: class, as the compiler writes it} of the class tables)."""
    own={};library=set();tables={}
    for l in path.read_text(encoding="utf-8",errors="replace").splitlines():
        if not (x:=ROW.match(l)):continue
        name,at,f,obj=x[1],int(x[2],16),x[3],x[5]
        if name.startswith("??_7"):tables[at]=name[4:].split("@@6B")[0]
        elif f:
            if ":" in obj or PIECE.search(name):library.add(at)
            else:own.setdefault(at,name)
    return own,library,tables
def calls(path,own,every):
    """Direct calls from our functions, to anything that the map names as a function."""
    import capstone as c
    from reverseforge import quickmap
    m,_=quickmap._pe(path.read_bytes());md=c.Cs(c.CS_ARCH_X86,c.CS_MODE_64 if "x64" in path.stem else c.CS_MODE_32);marks=sorted(every);out=set()
    for a in own:
        i=bisect.bisect_right(marks,a);end=marks[i] if i<len(marks) else a+4096;p=m.place(a)
        if p is None:continue
        for at,n,op,arg in md.disasm_lite(m.raw[p[0]:p[0]+min(end-a,p[1])],a):
            if op in ("call","jmp") and arg.startswith("0x") and (t:=int(arg,16)) in every and t!=a:out.add((a,t))  # a jump to a function is its last call
    return out
def score(found,true):hit=len(found&true);return {"found":len(found),"true":len(true),"hit":hit,"recall":round(hit/len(true),4) if true else None,"precision":round(hit/len(found),4) if found else None}
def measure(rows,own,library,true):
    every=set(own)|library;starts={int(r["address"],16) for r in rows if re.fullmatch("[0-9a-f]+",r["address"])};marks=sorted(every)
    def ours(a):i=bisect.bisect_right(marks,a)-1;return i>=0 and marks[i] in own  # what lies behind a function of the library belongs to the library
    edges={(int(r["address"],16),int(x["target"],16)) for r in rows for x in r["xrefs"] if x["kind"].endswith("call") and x["target"] and re.fullmatch("[0-9a-f]+",x["target"]) and re.fullmatch("[0-9a-f]+",r["address"])}
    return {"functions":{**score({a for a in starts if ours(a) and a not in library},set(own))},"calls":score({(a,b) for a,b in edges if a in own and b in every},true),"library_starts_named":len(starts&library),"library_starts_in_the_map":len(library)}
def classes(run,tables):
    """The tables of virtual functions that Ghidra's result ties to a class, by place and by the name of the class that the compiler wrote."""
    from reverseforge import classes as c,detail
    d=c.model(detail.Detail(run))["classes"].values();return score({(int(t["address"],16),re.sub(r"^\.\?A[UV]|@@$","",x["mangled"])) for x in d for t in x["tables"]},set(tables.items()))
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("folder",type=Path);p.add_argument("--ghidra",type=Path);p.add_argument("--out",type=Path);p.add_argument("--show",action="store_true");a=p.parse_args()
    import time
    from reverseforge import quickmap
    out={"schema_version":1,**json.loads((a.folder/"built.json").read_text(encoding="utf-8")),"programs":{}}
    for exe in sorted(a.folder.glob("*.exe")):
        own,library,tables=truth(exe.with_suffix(".map"));true=calls(exe,own,set(own)|library);t=time.monotonic();r=quickmap.read(exe,seconds=100,jumps_too=True);row={"size":exe.stat().st_size,"class_tables":len(tables),"jumps":len(r["switches"]),"map":{"seconds":round(time.monotonic()-t,1),**measure(r["rows"],own,library,true)}}
        if a.ghidra and (f:=a.ghidra/exe.stem/"functions.jsonl").is_file():row["ghidra"]=measure([json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()],own,library,true)|({"classes":classes(f.parent,tables)} if tables and (f.parent/"detail.json").is_file() else {})
        out["programs"][exe.stem]=row
        for who in ("map","ghidra"):
            if who in row:f,c=row[who]["functions"],row[who]["calls"];print(f"{exe.stem:14} {who:6} functions {f['hit']:5}/{f['true']:5} {f['precision']}  calls {c['hit']:5}/{c['true']:5} {c['precision']}  tables {len(tables)} jumps {row['jumps']}"+(f"  classes {k['hit']}/{k['true']} {k['precision']}" if (k:=row[who].get("classes")) else ""))
        if a.show:
            got={int(x["address"],16) for x in r["rows"]};print("   missed",[(hex(s),own[s][:60]) for s in sorted(set(own)-got)[:8]],"wrong",[(hex(int(x["address"],16)),x["found_by"]) for x in r["rows"] if min(own)<=int(x["address"],16)<=max(own) and int(x["address"],16) not in own and int(x["address"],16) not in library][:8])
    if a.out:a.out.write_text(json.dumps(out,indent=1,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
