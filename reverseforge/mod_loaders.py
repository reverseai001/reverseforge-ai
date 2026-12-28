"""Declared metadata from several mod loaders, expressed as one mod_stack catalog.

Each reader returns the same shape; `catalog` resolves it against the supplied files.
Nothing is extracted to disk, loaded or executed.
"""
import io
import json
import re
import zipfile
from pathlib import Path
from . import fabric_metadata as fabric
from . import maven_versions as maven
from .evidence import is_link,load_object, digest_object, digest_bytes
from .largefiles import stream_hash
from .mod_stack import _parse, _text, _token
from .releases import _path, _source

MAX_MODS=64
MAX_BUNDLED=256
MAX_BUNDLED_BYTES=32*1024*1024
MAX_BUNDLED_TOTAL=256*1024*1024
MAX_DEPTH=3
# Installed-loader key each format needs, and IDs answered by the target instead of by a mod.
LOADERS={"fabric":("fabricloader",("minecraft","fabricloader","java")),
         "quilt":("quilt_loader",("minecraft","quilt_loader","fabricloader","java")),
         "forge":("forge",("minecraft","forge")),
         "neoforge":("neoforge",("minecraft","neoforge")),
         "thunderstore":(None,())}

def _rel(kind,mid,accepts):return {"kind":kind,"id":mid,"accepts":accepts}

# ---- Fabric -----------------------------------------------------------------
def _fabric(z,context):
    raw=fabric.member(z,"fabric.mod.json");m=fabric._metadata(raw)
    doc=json.loads(raw)
    nested=[]
    for row in doc.get("jars",[]):
        if not isinstance(row,dict) or not isinstance(row.get("file"),str):raise ValueError("Invalid nested JAR entry")
        nested.append(row["file"])
    rel=[_rel("requires",k,lambda v,r=r:fabric.matches(v,r)) for k,r in m["depends"].items()]
    rel+=[_rel("breaks",k,lambda v,r=r:fabric.matches(v,r)) for k,r in m["breaks"].items()]
    return {"id":m["id"],"version":m["version"],"side":m["environment"],"provides":[(a,m["version"]) for a in m["provides"]],
            "relations":rel,"unsupported":[],"nested":nested,"uninspected":0,"advisory":m["advisory"],"metadata_sha256":digest_bytes(raw)}

# ---- Quilt ------------------------------------------------------------------
def _quilt_id(value):
    if not isinstance(value,str):raise ValueError("Invalid Quilt identifier")
    return fabric._id(value.rsplit(":",1)[-1])

def _quilt_versions(value,depth=0):
    """Specification RFC 0002: arrays mean ANY, objects hold one `any` or `all` list."""
    if depth>8:raise ValueError("Version constraint nesting cap")
    if isinstance(value,str):
        text=value.strip()
        if " " in text:raise ValueError("One Quilt version specifier expected")
        # A bare version accepts compatible releases, unlike Fabric where it is exact.
        terms=fabric.parse_range("^"+text if re.match(r"[0-9]",text) and not re.search(r"\.[xX*]$",text.split("+")[0]) else text)
        return lambda v:fabric.matches(v,[terms])
    if isinstance(value,list):value={"any":value}
    if not isinstance(value,dict) or len(value)!=1 or next(iter(value)) not in ("any","all"):raise ValueError("Invalid Quilt version constraint")
    mode,rows=next(iter(value.items()))
    if not isinstance(rows,list) or not 1<=len(rows)<=32:raise ValueError("Invalid Quilt version list")
    tests=[_quilt_versions(x,depth+1) for x in rows];combine=any if mode=="any" else all
    return lambda v:combine(t(v) for t in tests)

def _quilt_relations(rows,kind,side,unsupported):
    if not isinstance(rows,list) or len(rows)>64:raise ValueError("Invalid Quilt dependency list")
    out=[]
    for row in rows:
        if isinstance(row,str):row={"id":row}
        if isinstance(row,list):unsupported.append("alternative_group_not_supported:"+kind);continue
        if not isinstance(row,dict):raise ValueError("Invalid Quilt dependency")
        mid=_quilt_id(row.get("id"));env=row.get("environment","*")
        if env not in ("*","client","dedicated_server"):raise ValueError("Invalid dependency environment")
        if env!="*" and env.replace("dedicated_","")!=side:continue
        if "unless" in row:unsupported.append("conditional_dependency_not_supported:"+mid);continue
        if type(row.get("optional",False)) is not bool:raise ValueError("Invalid optional flag")
        test=_quilt_versions(row.get("versions","*"))
        out.append(_rel("optional" if kind=="requires" and row.get("optional") else kind,mid,test))
    return out

def _quilt(z,context):
    if not any(e.filename=="quilt.mod.json" for e in z.infolist()):
        return {**_fabric(z,context),"format":"fabric.mod.json"}
    raw=fabric.member(z,"quilt.mod.json");doc=json.loads(raw.decode("utf-8"),object_pairs_hook=fabric._unique)
    if not isinstance(doc,dict) or type(doc.get("schema_version")) is not int or doc["schema_version"]!=1 or not isinstance(doc.get("quilt_loader"),dict):
        raise ValueError("Only quilt.mod.json schema_version 1 is supported")
    q=doc["quilt_loader"];mid=fabric._id(q.get("id"));version=_token(q.get("version"))
    game=doc.get("minecraft",{})
    if not isinstance(game,dict) or game.get("environment","*") not in ("*","client","dedicated_server"):raise ValueError("Invalid Quilt environment")
    provides=[]
    if not isinstance(q.get("provides",[]),list) or len(q.get("provides",[]))>64:raise ValueError("Invalid provides")
    for row in q.get("provides",[]):
        row={"id":row} if isinstance(row,str) else row
        if not isinstance(row,dict):raise ValueError("Invalid provides")
        provides.append((_quilt_id(row.get("id")),_token(row.get("version",version))))
    nested=q.get("jars",[]);unsupported=[]
    if not isinstance(nested,list) or len(nested)>MAX_BUNDLED or any(not isinstance(x,str) for x in nested):raise ValueError("Invalid nested JAR list")
    side=context["side"]
    rel=_quilt_relations(q.get("depends",[]),"requires",side,unsupported)+_quilt_relations(q.get("breaks",[]),"breaks",side,unsupported)
    return {"id":mid,"version":version,"side":game.get("environment","*").replace("dedicated_",""),"provides":provides,"relations":rel,
            "unsupported":unsupported,"nested":nested,"uninspected":0,"advisory":[],"metadata_sha256":digest_bytes(raw)}

# ---- Forge / NeoForge -------------------------------------------------------
def _manifest_version(z):
    text=fabric.member(z,"META-INF/MANIFEST.MF").decode("utf-8").replace("\r\n","\n").replace("\r","\n").replace("\n ","")
    for line in text.split("\n\n")[0].split("\n"):
        key,_,value=line.partition(":")
        if key.lower()=="implementation-version":return value.strip()
    raise ValueError("JAR version placeholder without Implementation-Version")

def _jarjar(z):
    """Entries of META-INF/jarjar/metadata.json, plus the count of bundled JARs it does not describe."""
    names={e.filename for e in z.infolist() if e.filename.startswith("META-INF/jarjar/") and e.filename.endswith(".jar")}
    if not any(e.filename=="META-INF/jarjar/metadata.json" for e in z.infolist()):return [],len(names)
    doc=json.loads(fabric.member(z,"META-INF/jarjar/metadata.json").decode("utf-8"),object_pairs_hook=fabric._unique)
    rows=doc.get("jars") if isinstance(doc,dict) else None
    if not isinstance(rows,list) or len(rows)>MAX_BUNDLED:raise ValueError("Invalid jarjar metadata")
    out=[]
    for r in rows:
        ident=r.get("identifier") if isinstance(r,dict) else None;v=r.get("version") if isinstance(r,dict) else None
        if not isinstance(ident,dict) or not isinstance(v,dict) or not isinstance(r.get("path"),str):raise ValueError("Invalid jarjar entry")
        group,artifact=ident.get("group"),ident.get("artifact")
        if any(not isinstance(x,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}",x) for x in (group,artifact)):raise ValueError("Invalid jarjar identifier")
        maven.parse(v.get("artifactVersion"));maven.parse_range(v.get("range"))
        out.append({"identifier":group+":"+artifact,"version":v["artifactVersion"],"range":v["range"],"path":r["path"]})
    return out,len(names-{x["path"] for x in out})

def _toml(z,context):
    try:import tomllib
    except ImportError:raise RuntimeError("Forge and NeoForge metadata need Python 3.11 or newer") from None
    neo=context["loader"]=="neoforge";name="META-INF/neoforge.mods.toml" if neo else "META-INF/mods.toml"
    raw=fabric.member(z,name);doc=tomllib.loads(raw.decode("utf-8"))
    rows=doc.get("mods");deps=doc.get("dependencies",{})
    if not isinstance(rows,list) or not 1<=len(rows)<=16 or not isinstance(deps,dict):raise ValueError("Invalid mods.toml structure")
    mods=[]
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("modId"),str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,63}",row["modId"]):raise ValueError("Invalid mod ID")
        version=row.get("version","1")
        if version=="${file.jarVersion}":version=_manifest_version(z)
        mods.append((row["modId"],_token(version)))
    if len({m for m,_ in mods})!=len(mods):raise ValueError("Duplicate mod ID in file")
    rel=[];advisory=set();side=context["side"].upper()
    for owner,items in deps.items():
        if owner not in {m for m,_ in mods}:advisory.add("dependencies_for_unknown_mod:"+str(owner)[:64]);continue
        if not isinstance(items,list) or len(items)>64:raise ValueError("Invalid dependency list")
        for d in items:
            if not isinstance(d,dict):raise ValueError("Invalid dependency")
            mid=d.get("modId")
            if not isinstance(mid,str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,63}",mid):raise ValueError("Invalid dependency ID")
            if neo:
                kind=d.get("type","required")
                if not isinstance(kind,str) or kind.lower() not in ("required","optional","incompatible","discouraged"):raise ValueError("Invalid dependency type")
                kind=kind.lower()
            else:
                if type(d.get("mandatory")) is not bool:raise ValueError("Forge dependency needs mandatory")
                kind="required" if d["mandatory"] else "optional"
            where=d.get("side","BOTH")
            if not isinstance(where,str) or where.upper() not in ("BOTH","CLIENT","SERVER"):raise ValueError("Invalid dependency side")
            if where.upper() not in ("BOTH",side):continue
            text=d.get("versionRange","");ranges=maven.parse_range(text)
            if ranges is None and text.strip() not in ("","*"):advisory.add("soft_version_accepts_any:"+mid)
            if kind=="discouraged":advisory.add("discouraged:"+mid);continue
            rel.append(_rel({"required":"requires","optional":"optional","incompatible":"breaks"}[kind],mid,lambda v,r=ranges:maven.contains(r,v)))
    libraries,loose=_jarjar(z)
    if doc.get("loaderVersion"):advisory.add("loaderVersion_not_enforced")
    only=doc.get("clientSideOnly",False)
    if type(only) is not bool:raise ValueError("Invalid clientSideOnly")
    # Further mods in the same file always travel with the first one.
    return {"id":mods[0][0],"version":mods[0][1],"side":"client" if only and not neo else "*","provides":mods[1:],"relations":rel,"unsupported":[],
            "nested":[x["path"] for x in libraries],"libraries":libraries,"uninspected":loose,
            "advisory":sorted(advisory),"metadata_sha256":digest_bytes(raw)}

# ---- Thunderstore (BepInEx and MelonLoader packages) ------------------------
def _thunderstore(z,context):
    raw=fabric.member(z,"manifest.json");doc=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=fabric._unique)
    team=context["team"]
    if not isinstance(team,str) or not re.fullmatch(r"[A-Za-z0-9_]{1,64}",team):raise ValueError("Reviewer must supply the Thunderstore team name")
    if not isinstance(doc,dict) or not isinstance(doc.get("name"),str) or not re.fullmatch(r"[A-Za-z0-9_]{1,128}",doc["name"]):raise ValueError("Invalid package name")
    if not isinstance(doc.get("version_number"),str) or not re.fullmatch(r"[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}",doc["version_number"]):raise ValueError("Invalid package version")
    deps=doc.get("dependencies")
    if not isinstance(deps,list) or len(deps)>64:raise ValueError("Invalid package dependencies")
    rel=[]
    for text in deps:
        m=re.fullmatch(r"([A-Za-z0-9_]+)-([A-Za-z0-9_]+)-([0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9})",text) if isinstance(text,str) else None
        if not m:raise ValueError("Invalid dependency string")
        low=[int(x) for x in m[3].split(".")]
        def accepts(v,low=low,newer=context["accept_newer"]):
            parts=[int(x) for x in v.split(".")] if re.fullmatch(r"[0-9]+(\.[0-9]+){2}",v) else None
            return parts is not None and (parts>=low if newer else parts==low)
        rel.append(_rel("requires",m[1]+"-"+m[2],accepts))
    return {"id":_token(team+"-"+doc["name"]),"version":doc["version_number"],"side":"*","provides":[],"relations":rel,"unsupported":[],"nested":[],
            "uninspected":0,"advisory":[],"metadata_sha256":digest_bytes(raw)}

READERS={"fabric":_fabric,"quilt":_quilt,"forge":_toml,"neoforge":_toml,"thunderstore":_thunderstore}
_BAD=(ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError,EOFError,OSError,RecursionError)

def _bundled(z,names,context,budget,depth,trail):
    """Read nested JAR metadata in memory, bounded by count, bytes and depth."""
    found=[];failed=0;libraries=[]
    toml={"forge":"META-INF/mods.toml","neoforge":"META-INF/neoforge.mods.toml"}.get(context["loader"])
    for name in names:
        budget["count"]+=1
        if budget["count"]>MAX_BUNDLED or depth>MAX_DEPTH or budget["bytes"]>=MAX_BUNDLED_TOTAL:failed+=1;continue
        try:
            raw=fabric.member(z,name,min(MAX_BUNDLED_BYTES,MAX_BUNDLED_TOTAL-budget["bytes"]));budget["bytes"]+=len(raw)
            if budget["bytes"]>MAX_BUNDLED_TOTAL:raise ValueError("Nested JAR byte cap")
            fabric.check_directory(raw[-65557:],len(raw))
            with zipfile.ZipFile(io.BytesIO(raw)) as inner:
                if len(inner.infolist())>fabric.MAX_ENTRIES:raise ValueError("Nested JAR entry cap")
                if toml and not any(e.filename==toml for e in inner.infolist()):
                    # A plain library travels in jarjar without mod metadata.
                    own,loose=_jarjar(inner);m={"id":None,"nested":[x["path"] for x in own],"libraries":own,"uninspected":loose}
                else:m=READERS[context["loader"]](inner,context)
                more,bad,deeper=_bundled(inner,m["nested"],context,budget,depth+1,trail+[name])
        except _BAD:failed+=1;continue
        failed+=bad+m["uninspected"];libraries+=m.get("libraries",[])+deeper
        if m["id"] is not None:found.append({**m,"path":trail+[name],"sha256":digest_bytes(raw)})
        found.extend(more)
    return found,failed,libraries

def read(path,context):
    path=Path(path)
    size=fabric.check_container(path,(".zip",) if context["loader"]=="thunderstore" else (".jar",))
    before=stream_hash(path)
    if before["size"]!=size:raise ValueError("JAR changed while reading")
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>fabric.MAX_ENTRIES:raise ValueError("JAR entry cap")
        m=READERS[context["loader"]](z,context)
        bundled,failed,deeper=_bundled(z,m["nested"],context,{"count":0,"bytes":0},1,[])
    if stream_hash(path)!=before:raise ValueError("JAR changed while reading")
    return {**m,"file":before,"bundled":bundled,"libraries":m.get("libraries",[])+deeper,"uninspected":m["uninspected"]+failed}

def _target_check(m,known,environment,side):
    """Reasons this one mod cannot run on the declared target, ignoring other mods."""
    why=list(m["unsupported"])
    if m["side"] not in ("*",side):why.append("wrong_side:"+m["side"])
    for r in m["relations"]:
        if r["id"] not in environment:continue
        if r["id"] not in known:
            why.append("undeclared_environment:"+r["id"]);continue
        ok=r["accepts"](known[r["id"]])
        if r["kind"]=="breaks" and ok:why.append("breaks_environment:"+r["id"])
        elif r["kind"]!="breaks" and not ok:why.append("environment_mismatch:"+r["id"])
    return why

def _resolve(mods,known,environment,side):
    """Map every declared relation to exact supplied mods. Bundled mods count as part of their parent."""
    # offers: id -> [(parent index, offered version, how)]
    offers={};bundles=[]
    for i,(_,m) in enumerate(mods):
        offers.setdefault(m["id"],[]).append((i,m["version"],"direct"))
        for alias,v in m["provides"]:offers.setdefault(alias,[]).append((i,v,"alias"))
        usable=[];skipped=[]
        for b in m["bundled"]:
            why=_target_check(b,known,environment,side)
            (skipped if why else usable).append((b,why))
        bundles.append((usable,skipped))
        for b,_ in usable:
            for mid,v in [(b["id"],b["version"]),*b["provides"]]:offers.setdefault(mid,[]).append((i,v,"bundled"))
    out=[]
    for i,(_,m) in enumerate(mods):
        why=_target_check(m,known,environment,side);needs=[];conflicts={};notes=set()
        def clash(j,reason_id):
            other=mods[j][1]
            if j!=i and other["id"]!=m["id"]:conflicts.setdefault(other["id"],set()).add(other["version"])
            elif j==i:why.append("breaks_self" if reason_id==m["id"] else "breaks_own_content:"+reason_id)
        usable,skipped=bundles[i]
        for owner,part in [(m,False),*((b,True) for b,_ in usable)]:
            for r in owner["relations"]:
                mid=r["id"]
                if mid in environment:continue
                rows=offers.get(mid,[])
                good=[x for x in rows if r["accepts"](x[1])]
                if r["kind"]=="breaks":
                    # A bundled mod is loaded only when needed, so its conflicts are notes, not blocks.
                    if part:
                        if good:notes.add("bundled_conflict_not_enforced:"+owner["id"]+">"+mid)
                        continue
                    for j,_,how in good:
                        if how=="bundled":notes.add("breaks_bundled_mod:"+mid)
                        else:clash(j,mid)
                elif r["kind"]=="optional":
                    if part:continue
                    for j,v,how in rows:
                        if r["accepts"](v):continue
                        if how=="bundled":notes.add("optional_mismatch_with_bundled:"+mid)
                        else:clash(j,mid)
                else:
                    if any(x[0]==i for x in good):
                        if mid==m["id"] and not part:why.append("self_dependency")
                        continue
                    if not good:
                        reason=("no_matching_version:" if rows else "missing_dependency:")+mid
                        if part:notes.add("bundled_"+reason)
                        else:why.append(reason)
                        continue
                    # The planner stores one provider ID per requirement, so prefer the mod itself.
                    direct=[x for x in good if x[2]=="direct"];pool=direct or good
                    providers=sorted({mods[x[0]][1]["id"] for x in pool})
                    if len(providers)>1:
                        if part:notes.add("bundled_ambiguous_provider:"+mid)
                        else:why.append("ambiguous_provider:"+mid)
                        continue
                    needs.append((providers[0],{mods[x[0]][1]["version"] for x in pool}))
                    if not direct:notes.add("resolved_through_"+pool[0][2]+":"+mid)
        # Loaders treat an alias as the mod it names, so both cannot be active together.
        for alias,_ in m["provides"]:
            for j,_,how in offers.get(alias,[]):
                if how!="bundled" and j!=i and mods[j][1]["id"]!=m["id"]:clash(j,alias)
        for b,_ in usable:
            if len({v for _,v,_ in offers[b["id"]]})>1:notes.add("bundled_version_choice:"+b["id"])
        requires={}
        for mid,versions in needs:requires[mid]=requires[mid]&versions if mid in requires else set(versions)
        why+=["no_common_version:"+k for k,v in requires.items() if not v]
        out.append({"why":sorted(set(why)),"requires":requires,"conflicts":conflicts,"notes":sorted(notes),
                    "bundled":[{"id":b["id"],"version":b["version"],"path":b["path"],"sha256":b["sha256"],"usable":not w,"reasons":sorted(set(w))} for b,w in usable+skipped]})
    return out

def _library_clashes(mods):
    """JarJar keeps one version per artifact, so some bundled version must satisfy every declared range."""
    groups={}
    for i,(_,m) in enumerate(mods):
        for x in m["libraries"]:groups.setdefault(x["identifier"],[]).append((i,x))
    out={}
    for ident,rows in groups.items():
        tests=[maven.parse_range(x["range"]) for _,x in rows]
        if any(all(maven.contains(t,x["version"]) for t in tests) for _,x in rows):continue
        for i,_ in rows:out.setdefault(i,set()).add("jarjar_no_common_version:"+ident)
    return out

def catalog(intake_path,root,*,loader,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    if loader not in LOADERS:raise ValueError("Unknown loader")
    spec=load_object(Path(intake_path),1024*1024)
    if spec.get("schema_version")!=1:raise ValueError("Unsupported intake schema")
    target=spec.get("target")
    if not isinstance(target,dict) or target.get("side") not in ("client","server"):raise ValueError("Target needs side: client or server")
    key,environment=LOADERS[loader];loaders=target.get("loaders")
    if not isinstance(loaders,dict) or not (1 if key else 0)<=len(loaders)<=16:raise ValueError("Expected installed loader versions")
    loaders={_token(k):_token(v) for k,v in loaders.items()}
    if key and key not in loaders:raise ValueError(f"Target needs the installed {key} version")
    # Thunderstore ships the loader itself as a package, so installed ones answer dependencies.
    if not key:environment=tuple(loaders)
    side=target["side"]
    clean={"game":_text(target.get("game")),"edition":_text(target.get("edition")),"version":_token(target.get("version")),"loaders":loaders}
    known={**{k:loaders[k] for k in environment if k in loaders}}
    if "minecraft" in environment:known["minecraft"]=clean["version"]
    names=spec.get("jars");root=Path(root)
    if not isinstance(names,list) or not 1<=len(names)<=MAX_MODS or is_link(root) or not root.is_dir():raise ValueError("Expected 1-64 JAR names and a real JAR directory")
    names=[_path(n) for n in names]
    if len({n.casefold() for n in names})!=len(names):raise ValueError("Duplicate JAR name")
    teams=spec.get("teams",{});newer=spec.get("accept_newer",False)
    if not isinstance(teams,dict) or type(newer) is not bool:raise ValueError("Invalid teams or accept_newer")
    mods=[];excluded=[]
    for name in names:
        context={"loader":loader,"side":side,"team":teams.get(name),"accept_newer":newer}
        try:m=read(_source(root,name),context)
        except _BAD as e:
            excluded.append({"jar":name,"reasons":["unreadable_metadata: "+str(e)[:200]]});continue
        if m["id"] in LOADERS[loader][1]:raise ValueError("JAR claims an environment ID")
        if any((x["id"],x["version"])==(m["id"],m["version"]) for _,x in mods):raise ValueError("Duplicate mod ID and version")
        mods.append((name,m))
    rows=[];evidence=[];open_points=False
    folder="packages/" if loader=="thunderstore" else "mods/"
    clashes=_library_clashes(mods)
    for i,((name,m),r) in enumerate(zip(mods,_resolve(mods,known,environment,side))):
        r["notes"]=sorted({*r["notes"],*clashes.get(i,())})
        evidence.append({"jar":name,"id":m["id"],"version":m["version"],**m["file"],"metadata_sha256":m["metadata_sha256"],
                         "provides":[{"id":a,"version":v} for a,v in m["provides"]],"bundled":r["bundled"],"bundled_libraries":m["libraries"],"bundled_jars_not_inspected":m["uninspected"],
                         "notes":r["notes"],"advisory_not_enforced":m["advisory"]})
        open_points|=bool(m["uninspected"] or [n for n in r["notes"] if not n.startswith("resolved_through_")])
        if r["why"]:excluded.append({"jar":name,"id":m["id"],"version":m["version"],"reasons":r["why"]});continue
        order=[x["version"] for _,x in mods]
        def exact(table):return [{"id":k,"versions":sorted(v,key=order.index)} for k,v in table.items()]
        rows.append({"id":m["id"],"version":m["version"],"game":clean["game"],"edition":clean["edition"],"game_versions":[clean["version"]],
                     "loaders":{key:[loaders[key]]} if key else {},"requires":exact(r["requires"]),"conflicts":exact(r["conflicts"]),
                     "files":[{"path":_path(folder+name.rsplit("/",1)[-1]),**m["file"]}]})
    wanted=spec.get("requested")
    if not isinstance(wanted,list) or not 1<=len(wanted)<=32:raise ValueError("Request at least one mod")
    requested=[];unmet=[]
    for r in wanted:
        if not isinstance(r,dict):raise ValueError("Invalid request")
        mid=_token(r.get("id"));ask=r.get("ranges","*")
        if loader in ("forge","neoforge"):
            ranges=maven.parse_range(ask);accepts=lambda v,x=ranges:maven.contains(x,v)
        else:
            ranges=fabric._ranges(ask);accepts=lambda v,x=ranges:fabric.matches(v,x)
        if any(x["id"]==mid for x in requested+unmet):raise ValueError("Duplicate request")
        ok=[x["version"] for x in rows if x["id"]==mid and accepts(x["version"])]
        (requested if ok else unmet).append({"id":mid,"versions":ok})
    status="blocked" if unmet else "catalog_partial" if excluded or open_points else "catalog_ready"
    stack=None
    if not unmet:
        stack={"schema_version":1,"target":clean,"requested":requested,"catalog":rows,"overrides":spec.get("overrides",{})}
        _parse(stack)
    report={"schema_version":1,"loader":loader,"status":status,"intake_id":digest_object(spec),"side":side,"stack_spec":stack,"evidence":evidence,"excluded":excluded,
            "unmet_requests":[x["id"] for x in unmet],
            "scope":"Author-declared metadata from local files, evaluated for this one target; not verified compatibility. Ranges are expanded only to supplied versions. Which copy of a mod bundled in several files gets loaded is the loader's choice and is not predicted. No mod, loader or game was run and no permission to redistribute is implied."}
    report["report_id"]=digest_object(report);return report
