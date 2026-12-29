"""An original app of a project, step by step: evidence, specification, logic, project files and a build job.

    private/apps/SLUG/app.json           the draft: which program it is about, the specification and the logic
    private/apps/SLUG/run, packet        the excerpts and package facts that the specification may refer to
    inputs/apps/SLUG/…                   what a job or another program reads; written when it is asked for, never changed after

The specification, project and build are those of android_spec, android_project and android_build. Notes of the person become
requirements. Nothing here starts a program, and no code of the analyzed app goes into the new one.
"""
import json
import re
import shutil
import time
from pathlib import Path
from . import android_apk,android_evidence,android_project,android_spec,artifacts,knowledge,notes,projects,stores
from .artifacts import _inside,_load
from .evidence import load_object,load_packet,prepare
from .largefiles import MIB

PLACE="private/apps"
SLUG=re.compile(r"[a-z][a-z0-9-]{0,39}")
CLASSES=20
_KEYS={"schema_version","slug","file","title","spec","logic","created","updated"}

def _path(root,slug,*more):
    if not isinstance(slug,str) or not SLUG.fullmatch(slug):raise ValueError("Unknown app")
    return _inside(root,"/".join((PLACE,slug,*more)))[1]
def _load_app(root,slug):
    p=_path(root,slug,"app.json")
    if not p.is_file():raise ValueError("Unknown app")
    d=load_object(p,4*MIB)
    if set(d)!=_KEYS or d["schema_version"]!=1 or d["slug"]!=slug or not isinstance(d["spec"],dict) or not isinstance(d["logic"],(str,type(None))):raise ValueError("The draft of this app is damaged")
    return d
def _packet(root,slug):return _path(root,slug,"packet","packet.json")
def _slug(title):
    import unicodedata
    return re.sub(r"[^a-z0-9]+","-",unicodedata.normalize("NFKD",title).encode("ascii","ignore").decode().lower()).strip("-")[:32].strip("-")

# ---- packages with several APKs

def unpack(root,file,*,authorized):
    """The APKs inside an .apks or .xapk, as new files of the project. The base is what can be analyzed."""
    if not authorized:raise ValueError("Explicit authorization required")
    r=next((x for x in _load(root)["items"] if x["id"]==file),None)
    if r is None:raise ValueError("Unknown file of this project")
    path=_inside(root,r["path"])[1]
    if android_apk.intake(path,authorized=True).get("format")!="apk_set":raise ValueError("This file does not hold several APKs")
    base="inputs/"+(re.sub(r"[^A-Za-z0-9._-]+","_",path.stem).strip("._")[:60] or "pacote")+"-apks";n=1
    while _inside(root,place:=base if n==1 else f"{base}-{n}")[1].exists():n+=1
    folder=_inside(root,place)[1];stores._make(root,folder);out=[]
    try:made=android_apk.unpack(path,folder,authorized=True)
    except BaseException:shutil.rmtree(folder,ignore_errors=True);raise  # made a moment ago, by this call
    for p in made:
        info=android_apk.intake(p,authorized=True);a=artifacts.add(root,f"{place}/{p.name}",authorized=True,origin=f"inside {path.name[:200]}",sensitivity=r["sensitivity"]);out.append({"id":a["id"],"name":p.name,"size":p.stat().st_size,"status":info["status"],"base":info["status"]=="read"})
    return {"folder":place,"files":out,"base":next((x["id"] for x in out if x["base"]),None)}

# ---- from notes to a draft

def _evidence(root,sha):
    """Observed and inferred notes about classes of one program, with the text of each class from the best run."""
    rows={};use=[];left=0
    for n in notes.show(root,"accepted")["notes"][::-1]:
        s=n.get("source")
        if n["kind"] not in ("observed","inferred") or not isinstance(s,dict) or s.get("index")!=sha[:16]:continue
        e=knowledge.named(root,s.get("name"),binary=sha)
        if e is None:left+=1;continue
        rows.setdefault(e["name"],e);use.append((n,e["name"]))
    return rows,use,left
def begin(root,file,title,package,*,authorized):
    """A draft whose requirements are the notes of the person about this program."""
    if not authorized:raise ValueError("Explicit authorization required")
    r=next((x for x in _load(root)["items"] if x["id"]==file),None)
    if r is None:raise ValueError("Unknown file of this project")
    path=_inside(root,r["path"])[1];info=android_apk.intake(path,authorized=True)
    if info["status"]!="read":raise ValueError("Package cannot be used as evidence: "+info["status"])
    title=" ".join(title.split());slug=_slug(title)
    if not SLUG.fullmatch(slug):raise ValueError("Use a name with letters, at most 40 characters")
    if _path(root,slug).exists():raise ValueError("An app with this name exists in the project")
    rows,use,left=_evidence(root,r["sha256"])
    if not rows:raise ValueError("Keep at least one observed or inferred note about a class of this program first")
    if len(rows)>CLASSES:raise ValueError(f"These notes are about {len(rows)} classes. Use at most {CLASSES}")
    spec={"schema_version":1,"kind":"android-app-spec","packet_id":"0"*64,"project_id":_load(root)["project_id"],"app":{"name":title,"package":package,"version_code":1,"version_name":"0.1.0","min_sdk":24},"requirements":[],"functions":[]}
    wrong=[p for p in android_spec.problems(spec) if "app" in p.lower() and "package" in p or p=="Invalid app name"]+(["The new app needs its own package name"] if package==info["manifest"]["package"] else [])
    if wrong:raise ValueError(wrong[0])
    folder=_path(root,slug);stores._make(root,folder)
    try:
        ids={n:f"F{i:04d}" for i,n in enumerate(rows,1)};tools={e["tool"] for e in rows.values()}
        android_evidence.write(folder/"run",info,[{"name":n,"address":"dex","status":"ok" if e["text"].strip() else "error","pseudo_c":e["text"],"truncated":e["partial"]} for n,e in rows.items()],tool=" and ".join(sorted(tools)),version=next(iter(rows.values()))["tool_version"] if len(tools)==1 else None)
        spec["packet_id"]=prepare(folder/"run",folder/"packet",authorized=True)["packet_id"]
        spec["requirements"]=[{"id":f"R{i}","statement":n["text"],"classification":n["kind"],"evidence_ids":[ids[name]]} for i,(n,name) in enumerate(use[:200],1)]
        now=int(time.time());stores._write(root,folder/"app.json",{"schema_version":1,"slug":slug,"file":file,"title":title,"spec":spec,"logic":None,"created":now,"updated":now})
    except BaseException:shutil.rmtree(folder,ignore_errors=True);raise  # made a moment ago, by this call
    return {**show(root,slug),"notes_without_class":left}

def _state(root,d):
    packet=load_packet(_packet(root,d["slug"]));found=android_spec.problems(d["spec"],packet);logic=None
    if d["logic"] is not None and not found:
        try:android_project.files(d["spec"],d["logic"])
        except ValueError as e:logic=str(e)
    return found,logic,packet
def show(root,slug):
    d=_load_app(root,slug);found,logic,packet=_state(root,d);made=_inside(root,f"inputs/apps/{slug}")[1];facts={"F":[(x["evidence_id"],x["name"]) for x in packet["selected_functions"]]}
    return {k:d[k] for k in ("slug","file","title","spec","logic","updated")}|{"problems":found,"logic_problem":logic,"ready":not found,"complete":not found and d["logic"] is not None and logic is None,"evidence":[{"id":i,"name":n} for i,n in facts["F"]],"projects":sorted(p.name for p in made.iterdir() if p.is_dir() and p.name.startswith("projeto")) if made.is_dir() else []}
def listing(root):
    base=_inside(root,PLACE)[1];out=[]
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        try:d=_load_app(root,p.name);found,logic,_=_state(root,d);out.append({"slug":d["slug"],"title":d["title"],"file":d["file"],"functions":len(d["spec"].get("functions") or []),"requirements":len(d["spec"].get("requirements") or []),"ready":not found,"logic":d["logic"] is not None and logic is None,"updated":d["updated"]})
        except (ValueError,OSError,KeyError,TypeError) as e:out.append({"slug":p.name,"problem":str(e)[:200]})
    return out

def save(root,slug,part):
    """Replace parts of the specification, or the logic. The draft may be unfinished; what is missing is told."""
    if not isinstance(part,dict) or not part or set(part)-{"app","requirements","functions","logic"} or len(json.dumps(part))>2*MIB:raise ValueError("Unknown part of the specification")
    with projects._lock(root):
        d=_load_app(root,slug);spec=dict(d["spec"])
        for k in ("app","requirements","functions"):
            if k in part:
                if not isinstance(part[k],dict if k=="app" else list):raise ValueError("Unknown part of the specification")
                spec[k]=part[k]
        if "logic" in part:
            if part["logic"] is not None and (not isinstance(part["logic"],str) or not 0<len(part["logic"])<=256*1024 or "\0" in part["logic"]):raise ValueError("Unknown part of the specification")
            d["logic"]=part["logic"]
        # An answer can have any shape. What android_spec cannot even read is refused, so the draft stays usable.
        try:android_spec.problems(spec,load_packet(_packet(root,slug)))
        except (KeyError,TypeError,AttributeError,IndexError):raise ValueError("This specification has an unknown shape") from None
        d.update(spec=spec,updated=int(time.time()));stores._write(root,_path(root,slug,"app.json"),d)
    return show(root,slug)

# ---- help of an agent, as text that the person sends

_SHAPE='{"requirements":[{"id":"R9","statement":"…","classification":"original","evidence_ids":[]}],"functions":[{"name":"camelCase","title":"…","requirements":["R1"],"params":[{"name":"camelCase","title":"…","type":"double"}],"returns":"int","cases":[{"args":[1.5],"returns":2},{"args":[0],"returns":0}]}]}'
def ask(root,slug,what):
    """What to tell an agent. For the logic it names only the specification, so new code is not written from the old one."""
    d=_load_app(root,slug);s=d["spec"];found,_,packet=_state(root,d);short=lambda v:json.dumps(v,ensure_ascii=False,separators=(",",":"))
    if what=="functions":
        return "\n".join(["Complete a especificação de um aplicativo Android original. Responda só com um bloco ```json neste formato:",_SHAPE,"","Regras: descreva o comportamento com as suas palavras e não copie código. type e returns são string, int, long, double ou boolean. Cada função tem de 2 a 100 exemplos com o resultado exato, e só exemplos que você consiga justificar. Cada requisito precisa de uma função. Requisito novo é original, com evidence_ids vazio. Mantenha os requisitos que já existem.","",
            "Requisitos: "+short(s["requirements"]),*(["Funções atuais: "+short(s["functions"])] if s["functions"] else []),"Classes de onde vieram as evidências, no índice deste projeto: "+", ".join(x["name"] for x in packet["selected_functions"])])
    if what=="logic":
        if found:raise ValueError("Finish the specification first")
        return "\n".join(["Escreva Logic.kt em Kotlin para um aplicativo Android original. Use só a especificação abaixo. Não leia nem copie código do programa analisado. Responda só com um bloco ```kotlin.",f"O arquivo começa com `package {s['app']['package']}` e tem `object Logic` com estas funções, sem dependências além do Java e do Kotlin:",*(android_project._signature(f) for f in s["functions"]),"","Especificação: "+short({k:s[k] for k in ("requirements","functions")})])
    raise ValueError("Ask for functions or logic")
def take(root,slug,text):
    """Read the block of an answer: JSON with functions and requirements, or Kotlin with the logic."""
    if not isinstance(text,str) or not 0<len(text)<=MIB:raise ValueError("Paste the answer with its block")
    blocks=re.findall(r"```([A-Za-z]*)[ \t]*\r?\n(.*?)```",text,re.S);raw=text.strip()
    kotlin=next((b for n,b in blocks if n.lower() in ("kotlin","kt")),None) or (raw if re.search(r"(?m)^object Logic\b",raw) and not blocks else None)
    if kotlin:return save(root,slug,{"logic":kotlin.replace("\r\n","\n").strip()+"\n"})
    data=next((b for n,b in blocks if n.lower() in ("json","")),raw)
    try:d=json.loads(data)
    except ValueError:raise ValueError("No block with JSON or Kotlin in this text") from None
    if not isinstance(d,dict) or not isinstance(d.get("functions"),list):raise ValueError("No block with JSON or Kotlin in this text")
    part={"functions":d["functions"]};old=_load_app(root,slug)["spec"]["requirements"];ids={r["id"] for r in old};more=[r for r in d.get("requirements") or [] if isinstance(r,dict) and r.get("id") not in ids]
    # What the person noted stays as it is. An agent adds, and what it adds is not called observed.
    if any(r.get("classification")!="original" for r in more):raise ValueError("New requirements of an agent must be original")
    return save(root,slug,{**part,**({"requirements":[*old,*more]} if more else {})})

# ---- files and build

def _complete(root,slug,logic):
    d=_load_app(root,slug);found,wrong,_=_state(root,d)
    if found:raise ValueError("Specification is not ready: "+"; ".join(found[:5]))
    if logic and (d["logic"] is None or wrong):raise ValueError(wrong or "Write Logic.kt first")
    return d
def _fresh(root,slug,name):
    n=1
    while (p:=_inside(root,rel:=f"inputs/apps/{slug}/{name}-{n}")[1]).exists():n+=1
    stores._make(root,p.parent);return rel,p
def project(root,slug,*,authorized):
    """The Gradle project as files, for Android Studio or another tool. Without logic it has empty functions."""
    d=_complete(root,slug,False);rel,to=_fresh(root,slug,"projeto");work=_path(root,slug,"spec.json");stores._write(root,work,d["spec"]);logic=None
    if d["logic"] is not None:logic=_path(root,slug,"Logic.kt");logic.write_text(d["logic"],encoding="utf-8",newline="\n")
    r=android_project.scaffold(work,_packet(root,slug),to,authorized=authorized,logic=logic);return {**r,"folder":rel}
def freeze(root,slug,*,authorized):
    """The specification, its evidence packet and the logic as recorded files, for a build job."""
    if not authorized:raise ValueError("Explicit authorization required")
    d=_complete(root,slug,True);last=0;want={"spec.json":json.dumps(d["spec"],indent=2,ensure_ascii=False)+"\n","packet.json":_packet(root,slug).read_text(encoding="utf-8"),"Logic.kt":d["logic"]}
    items={r["path"]:r["id"] for r in _load(root)["items"]};base=_inside(root,f"inputs/apps/{slug}")[1]
    for p in base.glob("versao-*") if base.is_dir() else []:  # the same version is not written twice, so the same job is found again
        rels={n:f"inputs/apps/{slug}/{p.name}/{n}" for n in want}
        if all((p/n).is_file() and (p/n).read_text(encoding="utf-8")==v and rels[n] in items for n,v in want.items()):return {"folder":f"inputs/apps/{slug}/{p.name}","files":[items[rels[n]] for n in want]}
    rel,to=_fresh(root,slug,"versao");stores._make(root,to);out=[]
    for n,v in want.items():(to/n).write_text(v,encoding="utf-8",newline="\n");out.append(artifacts.add(root,f"{rel}/{n}",authorized=True,kind="derived",origin="original app "+slug)["id"])
    return {"folder":rel,"files":out}
def make(inputs,out,work,*,sdk,seconds):
    """The build job: project, Gradle, examples as tests, and the checks of the finished APK. inputs: (path, name)."""
    from .android_build import build,verify
    if sdk is None:raise ValueError("The Android SDK was not found. Install it in its usual folder, or name its folder in ANDROID_HOME")
    at={Path(n).name:p for p,n in inputs};android_project.scaffold(at["spec.json"],at["packet.json"],out/"project",authorized=True,logic=at["Logic.kt"])
    r=build(out/"project",out/"build",sdk=sdk,gradle=shutil.which("gradle") or "gradle",authorized=True,trusted=True,allow_network=True,run_tests=True,packet=at["packet.json"],timeout=max(60,min(3600,seconds)))
    if r["status"] not in ("built_and_tested","built_untested"):raise ValueError({"dependencies_unavailable":"Gradle could not get its libraries","tests_failed":"An example of the specification failed: "+", ".join(x["name"] for x in (r["tests"] or {}).get("failed",[])[:5]),"tests_incomplete":"The tests did not finish"}.get(r["status"],"Gradle reported an error")+". "+r["log_tail"][-600:])
    v=verify(out/"build",out/"project",sdk=sdk,authorized=True,packet=at["packet.json"]);(out/"build"/"verification.json").write_text(json.dumps(v,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    if v["status"]!="verified":raise ValueError("The finished APK does not match the specification: "+", ".join(x["check"] for x in v["checks"] if not x["passed"]))
    return {"apk":r["apk"],"tests":len(r["tests"]["passed"]),"checks":len(v["checks"])}
