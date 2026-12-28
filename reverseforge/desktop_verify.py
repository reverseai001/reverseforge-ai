"""Compile a new program and compare it with imported results of the original one, in the containers of behavior.py.

It never runs the analyzed program and never falls back to the host.
"""
import re
import tempfile
import uuid
from pathlib import Path
from . import behavior as b
from .desktop_spec import load
from .evidence import digest_bytes,digest_object
from .session import write_new
from .source_compare import tokens
from .validation import check_image,pin_image,seal,translation_units,write_sources

WINDOW=40

def read_sources(folder,language):
    """Source files of a real folder, checked like the files of a proposal."""
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir():raise ValueError("Expected a real source folder")
    want={"c":(".c",".h"),"cpp":(".cpp",".hpp",".h")}[language];files=[];total=0
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():raise ValueError("Symlinks are not allowed in the source folder")
        if p.is_dir() or p.suffix not in (".c",".h",".cpp",".hpp"):continue
        rel=p.relative_to(folder).as_posix();size=p.stat().st_size;total+=size
        if p.suffix not in want or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,200}",rel) or size>200000 or total>1000000 or len(files)>=40:raise ValueError("Unexpected source file, name or size: "+rel[:100])
        files.append({"path":rel,"content":p.read_text(encoding="utf-8")})
    if not files:raise ValueError("No source files found")
    return files,translation_units(files)

def shared_code(files,known):
    """Evidence functions that share a long run of tokens with the new source, with all names treated as equal."""
    def grams(text):
        try:rows=["n" if k=="name" and not re.fullmatch(r"if|else|for|while|do|return|switch|case|break|continue",t) else t for k,t in tokens(text)]
        except ValueError:return None
        return {tuple(rows[i:i+WINDOW]) for i in range(len(rows)-WINDOW+1)}
    mine=set();unread=[]
    for f in files:
        g=grams(f["content"])
        if g is None:unread.append(f["path"])
        else:mine|=g
    hits=[]
    for i,r in sorted(known.items()):
        g=grams(r["pseudo_c"][:200000])
        if g is None:unread.append(i)
        elif g&mine:hits.append(i)
    return {"status":"review_needed" if hits else "partial" if unread else "none_found","evidence_ids":hits,"not_compared":unread,"scope":f"Runs of {WINDOW} equal tokens, ignoring names. A hint for a person, not proof of copying or of independence."}

def _difference(want,got):
    """The first line that differs, so a miss can be understood without reading both texts."""
    if want["exit"]!=got["exit"]:return {"where":"exit","expected":want["exit"],"got":got["exit"]}
    for k in ("stdout","stderr"):
        if want[k]!=got[k]:
            a,c=want[k].split("\n"),got[k].split("\n");n=next((i for i,(x,y) in enumerate(zip(a,c)) if x!=y),min(len(a),len(c)))
            return {"where":k,"line":n+1,"expected":a[n][:200] if n<len(a) else None,"got":c[n][:200] if n<len(c) else None}

def verify(spec_path,packets,examples,held_out,source,image,out,*,authorized,allow_execution,repeats=2,timeout=10):
    if not authorized:raise ValueError("Explicit authorization required")
    if not allow_execution:raise ValueError("Running the new program needs --allow-execution, inside a disposable VM")
    if type(repeats) is not int or not 2<=repeats<=5 or type(timeout) is not int or not 1<=timeout<=60:raise ValueError("Use 2–5 repeats and 1–60 seconds")
    spec,known,(a,h)=load(spec_path,packets,examples,held_out);check_image(image);out=Path(out)
    if out.exists() or out.is_symlink():raise ValueError("Use a fresh report path")
    files,units=read_sources(source,spec["program"]["language"]);pin=pin_image(image);environment=b._environment()
    groups={"examples":a["cases"],"held_out":h["cases"],"new_features":spec["original_cases"]};results={};binary_sha=None
    with tempfile.TemporaryDirectory(prefix="rf-desktop-") as td:
        work=Path(td)/"src";work.mkdir();Path(td).chmod(0o755);write_sources(work,files)
        box="rf-compile-"+uuid.uuid4().hex;state,code,binary,log=b.execute(b.compile_command(pin,work,*units,box),box,b"",60,b.MAX_BINARY)
        linked=state=="ok" and code==0 and binary[:4]==b"\x7fELF"
        if linked:
            target=Path(td)/"candidate";target.write_bytes(binary);target.chmod(0o555);binary_sha=digest_bytes(binary)
            for name,cases in groups.items():
                rows=[]
                for c in cases:
                    seen=[]
                    for _ in range(repeats):
                        box="rf-run-"+uuid.uuid4().hex;seen.append(b.execute(b.run_command(pin,target,c.get("args",[]),box),box,c.get("stdin","").encode("utf-8"),timeout,b.MAX_OUTPUT))
                        if seen[-1][0]!="ok":break
                    s,code_,o,e=seen[0];stable=all(x==seen[0] for x in seen);row={"id":c["id"]}
                    if any(x[0]!="ok" for x in seen):row["result"]=next(x[0] for x in seen if x[0]!="ok")
                    elif not stable:row["result"]="unstable"
                    else:
                        want=c["expected"];exact=(code_,o,e)==(want["exit"],want["stdout"].encode("utf-8"),want["stderr"].encode("utf-8"));row["result"]="met" if exact else "missed"
                        if not exact:row["difference"]=_difference(want,{"exit":code_,"stdout":o.decode("utf-8","replace"),"stderr":e.decode("utf-8","replace")}) or {"where":"bytes"}
                    rows.append(row)
                results[name]=rows
    count={n:{"cases":len(r),"met":sum(x["result"]=="met" for x in r),"missed":[x["id"] for x in r if x["result"]=="missed"],"inconclusive":[x["id"] for x in r if x["result"] not in ("met","missed")]} for n,r in results.items()}
    full=lambda n:count[n]["met"]==count[n]["cases"]
    status="build_failed" if not linked else "all_met" if all(map(full,count)) else "inconclusive" if not any(c["missed"] for c in count.values()) else "held_out_missed" if full("examples") and full("new_features") else "missed"
    report=seal({"schema_version":1,"kind":"desktop-verification","status":status,"spec_sha256":digest_object(spec),"target_sha256":spec["target_sha256"],"oracle":{k:a["oracle"][k] for k in ("request_id","observations_sha256","environment","newlines","excluded")},
        "sources":[{"path":f["path"],"sha256":digest_bytes(f["content"].encode())} for f in files],"binary_sha256":binary_sha,"diagnostics":b._text(log),"image_id":pin,"environment":environment,"repeats":repeats,"timeout_seconds":timeout,"counts":count,"cases":results,"shared_code":shared_code(files,known),
        "scope":"Exit code, output and error text on the listed inputs only. Meeting them is not proof of equivalence. The expected results were imported and cannot be authenticated. A container is not a VM."})
    write_new(out,report);return report
