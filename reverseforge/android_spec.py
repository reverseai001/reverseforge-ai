"""Functional specification for an original Android app: what it must do, why, and examples that can be tested."""
import json
import math
import re
from pathlib import Path
from .evidence import load_object,load_packet
from .session import write_new

TYPES=("string","int","long","double","boolean")
_WORDS=set("as break class continue do else false for fun if in interface is null object package return super this throw true try typealias typeof val var when while abstract assert boolean byte case catch char const default double enum extends final finally float goto implements import instanceof int long native new private protected public short static strictfp switch synchronized throws transient void volatile".split())
_NAME=re.compile(r"[a-z][A-Za-z0-9]{0,39}")

def _line(v,limit=300):return isinstance(v,str) and 0<len(v.strip())<=limit and v.isprintable()
def _value(kind,v):
    if kind=="string":
        try:return isinstance(v,str) and len(v)<=2000 and (v.encode("utf-8") or True)
        except UnicodeError:return False
    if kind=="boolean":return type(v) is bool
    if kind=="double":return type(v) in (int,float) and abs(v)<=1.7e308 and math.isfinite(v)
    size=31 if kind=="int" else 63;return type(v) is int and -2**size<=v<2**size

def template(packet_path,out,*,authorized,project_id=None):
    if not authorized:raise ValueError("Explicit authorization required")
    p=load_packet(Path(packet_path));facts=p.get("android")
    if not facts:raise ValueError("Use a packet made from an Android run")
    if project_id is not None and not re.fullmatch(r"[0-9a-f]{32}",project_id):raise ValueError("Invalid project ID")
    d={"schema_version":1,"kind":"android-app-spec","packet_id":p["packet_id"],"project_id":project_id,"app":{"name":"","package":"","version_code":1,"version_name":"0.1.0","min_sdk":24},
       "requirements":[{"id":"R1","statement":"","classification":"observed","evidence_ids":[]}],"functions":[{"name":"","title":"","requirements":["R1"],"params":[{"name":"","title":"","type":"string"}],"returns":"string","cases":[{"args":[""],"returns":""}]}]}
    write_new(Path(out),d)
    return {"status":"written","packet_id":p["packet_id"],"evidence_ids":[r["evidence_id"] for r in [*p["selected_functions"],*facts]],"scope":"Empty form. Describe behavior in your own words; do not paste decompiled text, names or assets of the analyzed app."}

def requirement_problems(rows,known=None,guesses=frozenset()):
    """(valid IDs, problems) of the requirement list that Android and desktop specifications share."""
    out=[];say=out.append;ids=set()
    if not isinstance(rows,list) or not 1<=len(rows)<=200:return ids,["Use 1–200 requirements"]
    for i,r in enumerate(rows):
        if not isinstance(r,dict) or set(r)!={"id","statement","classification","evidence_ids"} or not isinstance(r["id"],str) or not re.fullmatch(r"R[0-9]{1,4}",r["id"]) or r["id"] in ids or not _line(r["statement"],1000) or not isinstance(r["evidence_ids"],list) or any(not isinstance(x,str) or not re.fullmatch(r"[A-Z][0-9]{4}",x) for x in r["evidence_ids"]):say(f"Requirement {i}: invalid");continue
        ids.add(r["id"]);refs=r["evidence_ids"]
        if r["classification"] not in ("observed","inferred","original"):say(r["id"]+": use observed, inferred or original")
        elif known is not None and set(refs)-known:say(r["id"]+": unknown evidence ID")
        elif r["classification"]!="original" and not refs:say(r["id"]+": needs evidence")
        elif known is not None and r["classification"]=="observed" and set(refs)<=guesses:say(r["id"]+": inferred facts cannot support an observed requirement")
    return ids,out

def problems(d,packet=None):
    """Reasons why a specification cannot be used. Without the packet, everything except the evidence itself is checked."""
    out=[];say=out.append
    if d.get("schema_version")!=1 or d.get("kind")!="android-app-spec" or set(d)!={"schema_version","kind","packet_id","project_id","app","requirements","functions"}:return ["Unsupported specification"]
    facts=(packet or {}).get("android") or [];guesses={r["evidence_id"] for r in facts if r["classification"]=="inferred"};known={r["evidence_id"] for r in [*packet["selected_functions"],*facts]} if packet else None
    analyzed=next((r["value"].get("package") for r in facts if r["fact"]=="identity" and isinstance(r["value"],dict)),None)
    if not isinstance(d["packet_id"],str) or not re.fullmatch(r"[0-9a-f]{64}",d["packet_id"]):say("Invalid packet ID")
    elif packet and (d["packet_id"]!=packet["packet_id"] or not facts):say("Specification belongs to a different evidence packet")
    if d["project_id"] is not None and (not isinstance(d["project_id"],str) or not re.fullmatch(r"[0-9a-f]{32}",d["project_id"])):say("Invalid project ID")
    a=d["app"]
    if not isinstance(a,dict) or set(a)!={"name","package","version_code","version_name","min_sdk"}:return out+["Invalid app section"]
    if not _line(a["name"],40) or a["name"][0] in "@?" or "\\" in a["name"]:say("Invalid app name")
    if not isinstance(a["package"],str) or len(a["package"])>120 or not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,7}",a["package"]) or set(a["package"].split("."))&_WORDS:say("Invalid app package")
    elif a["package"]==analyzed:say("The new app needs its own package name")
    if type(a["version_code"]) is not int or not 1<=a["version_code"]<=2100000000 or not isinstance(a["version_name"],str) or not re.fullmatch(r"[0-9A-Za-z.+-]{1,40}",a["version_name"]) or type(a["min_sdk"]) is not int or not 23<=a["min_sdk"]<=36:say("Invalid app version or minimum SDK (23–36)")
    ids,more=requirement_problems(d["requirements"],known,guesses);out+=more
    if not isinstance(d["requirements"],list) or not 1<=len(d["requirements"])<=200:return out
    names=set();rows=d["functions"];used=set()
    if not isinstance(rows,list) or not 1<=len(rows)<=30:return out+["Use 1–30 functions"]
    for i,f in enumerate(rows):
        if not isinstance(f,dict) or set(f)!={"name","title","requirements","params","returns","cases"} or not isinstance(f["name"],str) or not _NAME.fullmatch(f["name"]) or f["name"] in names|_WORDS or not _line(f["title"],80):say(f"Function {i}: invalid name or title");continue
        names.add(f["name"]);refs=f["requirements"];params=f["params"];cases=f["cases"]
        if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or x not in ids for x in refs):say(f["name"]+": needs known requirements")
        else:used.update(refs)
        if not isinstance(params,list) or len(params)>8 or any(not isinstance(p,dict) or set(p)!={"name","title","type"} or not isinstance(p["name"],str) or not _NAME.fullmatch(p["name"]) or p["name"] in _WORDS or not _line(p["title"],80) or p["type"] not in TYPES for p in params) or len({p["name"] for p in params})!=len(params) or f["returns"] not in TYPES:say(f["name"]+": invalid parameters or result type");continue
        if not isinstance(cases,list) or not 2<=len(cases)<=100:say(f["name"]+": needs 2–100 example cases");continue
        for n,c in enumerate(cases):
            if not isinstance(c,dict) or set(c)!={"args","returns"} or not isinstance(c["args"],list) or len(c["args"])!=len(params) or any(not _value(p["type"],v) for p,v in zip(params,c["args"])) or not _value(f["returns"],c["returns"]):say(f"{f['name']}: case {n} does not fit the declared types")
    if not out:out+=[f"{x}: no function covers it" for x in sorted(ids-used)]
    return out

def load(spec_path,packet_path):
    d=load_object(Path(spec_path),2*1024*1024);packet=load_packet(Path(packet_path));found=problems(d,packet)
    if found:raise ValueError("Specification is not ready: "+"; ".join(found[:10]))
    return d

def check(spec_path,packet_path):
    d=load_object(Path(spec_path),2*1024*1024);found=problems(d,load_packet(Path(packet_path)))
    rows=[r for r in d.get("requirements",[]) if isinstance(r,dict)] if isinstance(d.get("requirements"),list) else []
    return {"schema_version":1,"kind":"app-spec-check","status":"ready" if not found else "invalid","problems":found,"requirements":{k:sum(r.get("classification")==k for r in rows) for k in ("observed","inferred","original")},
            "scope":"Structure, references and types. It does not prove that a statement follows from its evidence, or that the examples match the analyzed app."}
