"""Evidence run for an Android package: manifest facts plus the code of selected classes, read by an external static tool.

The output has the same shape as a Ghidra run, so packets, sessions, proposals and project tasks work on it unchanged.
"""
import json
import re
from pathlib import Path
from .android_apk import intake
from .analysis import run_tool
from .evidence import is_link,digest_bytes
from .largefiles import stream_hash
from .toolkit import jadx_source

RUN="android-run.json"
MAX_FACTS=512*1024
_CLASS=re.compile(r"[^\s/\\;\[\]\"'`<>:|*?-][^\s/\\;\[\]\"'`<>:|*?]{0,499}")

def sdk_tool(sdk,*choices):
    """First of several tool paths inside an SDK folder that the user named."""
    sdk=Path(sdk).resolve()
    for pattern in choices:
        found=[p for p in sdk.glob(pattern) if p.is_file()]
        if found:return max(found,key=lambda p:[int(n) for n in re.findall(r"\d+",str(p.relative_to(sdk)))])
    raise ValueError("Android SDK tool missing: "+choices[0].rsplit("/",1)[-1])

def _facts(r):
    m=r["manifest"];rows=[("identity",{k:m[k] for k in ("package","version_code","version_name","min_sdk","target_sdk","debuggable")},"observed"),("permissions",m["permissions"],"observed")]
    rows+=[("component",c,"observed") for c in m["components"][:60]]
    rows+=[("native_libraries",{k:v[:60] for k,v in r["native_libraries"].items()},"observed")] if r["native_libraries"] else []
    rows+=[("framework",{k:f[k] for k in ("framework","variant","confidence","observed_paths")},"inferred") for f in r["frameworks"]]
    # Keep the first facts that fit; the run records how many were left out.
    kept=[];size=0
    for row in rows:
        size+=len(json.dumps(row,ensure_ascii=False).encode("utf-8","replace"))
        if size>MAX_FACTS or len(kept)==100:break
        kept.append(row)
    return len(rows)-len(kept)+max(0,len(m["components"])-60),[{"evidence_id":f"A{i:04d}","classification":c,"fact":k,"value":v} for i,(k,v,c) in enumerate(kept,1)]

def check_facts(rows):
    if not isinstance(rows,list) or len(rows)>100 or len(json.dumps(rows))>4*MAX_FACTS:raise ValueError("Invalid Android evidence")
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"evidence_id","classification","fact","value"} or not isinstance(r["evidence_id"],str) or not re.fullmatch(r"A\d{4}",r["evidence_id"]) or r["classification"] not in ("observed","inferred") or not isinstance(r["fact"],str):raise ValueError("Invalid Android evidence")
    if len({r["evidence_id"] for r in rows})!=len(rows):raise ValueError("Repeated Android evidence ID")
    return rows

def collect(path,output,names,*,authorized,tool="apkanalyzer",sdk=None,jadx="jadx"):
    """Read up to 20 named classes. apkanalyzer gives Smali from the official SDK; jadx gives a Java approximation."""
    if not authorized:raise ValueError("Explicit authorization required")
    names=list(names)
    if not 1<=len(names)<=20 or len(set(names))!=len(names) or any(not isinstance(n,str) or not _CLASS.fullmatch(n) for n in names):raise ValueError("Select 1–20 different class names")
    if tool not in ("apkanalyzer","jadx"):raise ValueError("Unknown Android tool")
    if tool=="apkanalyzer" and sdk is None:raise ValueError("apkanalyzer needs --sdk, the Android SDK folder")
    path=Path(path).resolve();output=Path(output)
    if output.exists() or is_link(output):raise ValueError("Use a fresh output directory")
    r=intake(path,authorized=True)
    if r["status"]!="read":raise ValueError("Package cannot be used as evidence: "+r["status"])
    exe=str(sdk_tool(sdk,"cmdline-tools/latest/bin/apkanalyzer","cmdline-tools/*/bin/apkanalyzer")) if tool=="apkanalyzer" else str(jadx)
    rows=[];version=None
    for n in names:
        if tool=="jadx":
            t=jadx_source(exe,path,n);text=t.get("source","")
        else:
            t=run_tool([exe,"dex","code","--class",n,str(path)],timeout=60);text=t.get("stdout","") if t["status"]=="ok" else ""
        ok=t["status"]=="ok" and bool(text.strip());rows.append({"name":n,"address":"dex","status":"ok" if ok else "error","pseudo_c":text if ok else "","truncated":bool(t.get("truncated")),**({} if ok else {"error":(t.get("stderr") or t.get("error") or t["status"])[-300:]})})
        version=version or t.get("tool_version")
    if stream_hash(path)!=r["input"]:raise ValueError("Package changed while reading")
    if tool=="apkanalyzer":
        source=Path(exe).parents[1]/"source.properties";found=re.search(r"Pkg\.Revision\s*=\s*([\d.]+)",source.read_text(encoding="utf-8",errors="replace")) if source.is_file() else None;version="cmdline-tools "+found[1] if found else None
    return write(output,r,rows,tool=tool,version=version)
def write(output,r,rows,*,tool,version):
    """The run folder for these classes. r: what intake said about the package."""
    output=Path(output);names=[x["name"] for x in rows]
    omitted,facts=_facts(r);raw=b"".join(json.dumps(x,ensure_ascii=False).encode()+b"\n" for x in rows);failed=[x["name"] for x in rows if x["status"]!="ok"]
    meta={"schema_version":1,"kind":"android-run","status":"ok" if not failed else "partial" if len(failed)<len(rows) else "error","input":{**r["input"],"format":"APK","architecture":",".join(sorted(r["native_libraries"])) or "dex"},"functions_sha256":digest_bytes(raw),
          "tool":tool,"tool_version":version,"classes":names,"failed_classes":failed,"android":facts,"facts_omitted":omitted,"scope":"Selected classes only, read by a static tool. Decompiled text is untrusted and is not the original source. No code was run."}
    output.mkdir(parents=True);(output/"functions.jsonl").write_bytes(raw);(output/RUN).write_text(json.dumps(meta,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    return {k:v for k,v in meta.items() if k!="android"}|{"facts":len(meta["android"])}
