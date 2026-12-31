"""Offline mod distribution: explicit allowlist, reproducible ZIP, verification."""
from pathlib import Path
import hashlib
import json
import re
import stat
import zipfile
from .evidence import is_link,load_object, digest_bytes, read_bounded

MAX_FILES=128
MAX_FILE=32*1024*1024
MAX_TOTAL=128*1024*1024
TAGS={"AI-Generated Content","AI Media","AI Assisted"}
RIGHTS={"original","permission","licensed"}
OPEN="undeclared"  # nobody said yet why this file may be passed on. The package stays a draft
RESERVED={"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))}

def _text(v,limit=4000):
    if not isinstance(v,str) or not v.strip() or len(v)>limit or "\0" in v:
        raise ValueError("Missing or oversized release metadata")
    return v.strip()

def _path(v):
    if not isinstance(v,str) or len(v)>240 or not re.fullmatch(r"[A-Za-z0-9_ .()/+-]+",v):
        raise ValueError("Invalid relative package path")
    for part in v.split("/"):
        if not part or part in (".","..") or part.startswith(".") or part.endswith((" ",".")) or part.split(".")[0].upper() in RESERVED:
            raise ValueError("Unsafe package path")
        if part.casefold() in ("id_rsa","id_ed25519","credentials.json","secrets.json") or Path(part).suffix.casefold() in (".pem",".key",".pfx",".p12"):
            raise ValueError("Potential secret file excluded")
    return v

def _strings(values, limit=50):
    if not isinstance(values,list) or len(values)>limit:
        raise ValueError("Expected bounded metadata list")
    return [_text(v) for v in values]

def template(path, slug, channel):
    if channel not in ("common","nexus") or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}",slug):raise ValueError("Invalid release ID/channel")
    doc={"schema_version":1,"id":slug,"title":"","version":"0.1.0","channel":channel,
         "game":"","game_versions":[],"platforms":[],"summary":"","distribution_rights":"",
         "dependencies":[],"installation":{"method":"manual","steps":[],"uninstall":[],"load_order":"not specified","conflicts":"not tested"},
         "changelog":[],"tests":[{"name":"install/uninstall and smoke","status":"not_tested","evidence":""}],
         "ai":{"tags":["AI-Generated Content","AI Media"] if channel=="nexus" else [],"tools":[],"outputs":[],"history":""},
         "nexus":{"ai_permission":"ask-me","fork_permission":"ask-me","credits":[]},"human_review":False,"files":[]}
    with Path(path).open("x",encoding="utf-8",newline="\n") as f:json.dump(doc,f,indent=2)
    return doc

def validate(d,*,max_files=MAX_FILES):
    if d.get("schema_version")!=1 or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}",d.get("id","")) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?",d.get("version","")):
        raise ValueError("Invalid ID/version/schema")
    if d.get("channel") not in ("common","nexus"):raise ValueError("Invalid channel")
    if d.get("use","game") not in ("game","general") or d.get("language","en") not in ("en","pt-BR"):raise ValueError("Invalid use or language of the package")
    if d.get("content","files") not in ("report","texture","mod","files"):raise ValueError("Invalid use or language of the package")
    general=d.get("use")=="general"  # files for any use: a game, its versions and platforms are not needed, and not invented
    for k in ("title","game","summary","distribution_rights"):
        if k!="game" or not general or d.get(k):_text(d.get(k))
    for k in ("game_versions","platforms","changelog"):
        if not _strings(d.get(k,[]) if general and k!="changelog" else d.get(k)) and not (general and k!="changelog"):raise ValueError("Required release metadata: "+k)
    made=d.get("made",[])
    if not isinstance(made,list) or len(made)>50 or any(not isinstance(x,str) or not x.strip() or len(x)>600 for x in made):raise ValueError("Invalid notes about how the files were made")
    i=d["installation"]
    if i["method"] not in ("manual","vortex","mo2","game-sdk","other"):raise ValueError("Unknown installation method")
    for k in ("steps","uninstall"):
        if not _strings(i[k]):raise ValueError("Installation and removal instructions required")
    _text(i["load_order"]);_text(i["conflicts"])
    deps=d["dependencies"]
    if not isinstance(deps,list) or len(deps)>50:raise ValueError("Invalid dependencies")
    for dep in deps:
        for k in ("name","version","url","notes"):_text(dep.get(k))
        if not re.fullmatch(r"https://[^\s]+",dep["url"]) or type(dep.get("required")) is not bool:raise ValueError("Dependency needs HTTPS source and required flag")
    tests=d["tests"]
    if not isinstance(tests,list) or not 1<=len(tests)<=50:raise ValueError("At least one test entry required")
    for t in tests:
        _text(t["name"])
        if t["status"] not in ("passed","failed","not_tested"):raise ValueError("Invalid test status")
        if t["status"]!="not_tested":_text(t["evidence"])
    ai=d["ai"]
    tags=_strings(ai["tags"])
    if any(x not in TAGS for x in tags) or len(set(tags))!=len(tags):raise ValueError("Unknown/duplicate AI tag")
    if tags:
        if not _strings(ai["tools"]) or not _strings(ai["outputs"]):raise ValueError("Record actual AI tools and outputs")
        if "AI Assisted" in tags:_text(ai["history"])
    elif ai["tools"] or ai["outputs"]:raise ValueError("AI use requires disclosure")
    if type(d["human_review"]) is not bool:raise ValueError("Human review flag required")
    if d["channel"]=="nexus":
        nexus=d["nexus"]
        for k in ("ai_permission","fork_permission"):
            if nexus[k] not in ("ask-me","allow","deny"):raise ValueError("Declare Nexus permission preferences")
        credits=nexus["credits"]
        if not isinstance(credits,list) or len(credits)>50:raise ValueError("Invalid credits")
        for c in credits:
            _text(c["name"]);_text(c["permission_ref"])
            if not re.fullmatch(r"https://[^\s]+",c["url"]):raise ValueError("Credit source link required")
    files=d["files"]
    if not isinstance(files,list) or not 1<=len(files)<=max_files:raise ValueError("Explicit file allowlist required")
    destinations=set()
    for f in files:
        _path(f["source"]);dest=_path(f["destination"]).casefold()
        if any(dest==p or dest.startswith(p+"/") or p.startswith(dest+"/") for p in destinations):raise ValueError("Conflicting archive paths")
        destinations.add(dest)
        if f["rights"] not in RIGHTS and not (f["rights"]==OPEN and d["channel"]=="common"):raise ValueError("Missing file rights")
        _text(f["provenance"])
    if d["channel"]=="nexus" and any(f["rights"]!="original" for f in files) and not d["nexus"]["credits"]:
        raise ValueError("Third-party files require explicit credits and permission references")
    return d

def _source(root, rel):
    p=root
    for part in _path(rel).split("/"):
        p=p/part
        if is_link(p):raise ValueError("Payload symlinks forbidden")
    if not p.is_file():raise ValueError("Payload must be a regular file")
    return p

def eligible(d):
    """Reviewed by a person, every test passed, and the rights of every file declared."""
    return d["human_review"] and all(t["status"]=="passed" for t in d["tests"]) and all(f["rights"]!=OPEN for f in d["files"])

_RIGHT={"original":"feito por quem distribui","permission":"com permissão do autor","licensed":"a licença permite","undeclared":"ainda não declarado"}
_STATE={"passed":"passou","failed":"falhou","not_tested":"não testado"}
def _portuguese(d,archive,ok):
    i=d["installation"];section=lambda title,rows:["","## "+title,*rows] if rows else []
    where=[*(["Jogo ou programa: "+d["game"]] if d.get("game") else ["Uso geral, sem um jogo definido"]),*(["Versões: "+", ".join(d["game_versions"])] if d.get("game_versions") else []),*(["Plataformas: "+", ".join(d["platforms"])] if d.get("platforms") else [])]
    return "\n".join(["# "+d["title"],"","Situação: "+("revisado e testado por quem fez" if ok else "RASCUNHO: falta revisão, teste ou declaração de direitos"),"",d["summary"],"",*["- "+x for x in where],"- Versão do pacote: "+d["version"],"- Arquivo: "+archive,
        *section("Requisitos",[f"- {v['name']} ({v['version']}), {'obrigatório' if v['required'] else 'opcional'}: {v['url']}. {v['notes']}" for v in d["dependencies"]]),
        *section("Como ler" if d.get("content")=="report" else "Como instalar",[f"{n}. {v}" for n,v in enumerate(i["steps"],1)]),*section("Como remover",[f"{n}. {v}" for n,v in enumerate(i["uninstall"],1)]),
        *section("Como foi feito",["- "+x for x in d.get("made",[])]),
        *section("Inteligência artificial",["- Ferramentas: "+", ".join(d["ai"]["tools"]),"- O que foi feito: "+", ".join(d["ai"]["outputs"]),*(["- Histórico: "+d["ai"]["history"]] if d["ai"]["history"] else [])] if d["ai"]["tags"] else ["- Nenhuma ferramenta de IA declarada."]),
        *section("Direitos",[d["distribution_rights"],"",*[f"- {f['destination']}: {_RIGHT[f['rights']]}. Origem: {f['provenance']}" for f in d["files"]]]),
        *section("Testes declarados",[f"- {v['name']}: {_STATE[v['status']]}"+(f". {v['evidence']}" if v.get("evidence") else "") for v in d["tests"]]),
        *section("Mudanças",["- "+v for v in d["changelog"]]),"","O recibo permite conferir que os arquivos não mudaram. Ele não prova direitos, segurança ou compatibilidade.",""])

def documents(d, archives, parts=False):
    """The texts that go beside the archives, by file name. They can be written again after a review; the archives stay."""
    ok=eligible(d);pt=d.get("language")=="pt-BR";text=_portuguese(d,", ".join(archives),ok) if pt and d["channel"]=="common" else _render(d,", ".join(archives),ok);nexus=text
    if parts:text+="\n"+("Cada ZIP é independente. Instale todos os que forem necessários, sem juntar os arquivos." if pt and d["channel"]=="common" else "All archives are independent ZIPs. Install all required parts following the game's loader instructions. Do not concatenate them.")+"\n"
    out={"INSTALL_AND_RELEASE.md":text,"CHANGELOG.md":("# Mudanças\n\n" if pt else "# Changelog\n\n")+"\n".join("- "+v for v in d["changelog"])+"\n"}
    if d["channel"]=="nexus":out["NEXUS_DRAFT.md"]=nexus+"\n## Before uploading\nReview the current Nexus rules and game-specific archive layout; verify the game page, category, images, required links, permissions and AI tags. No upload performed.\n"
    return out

def _render(d, archive, eligible):
    i=d["installation"]
    deps=["- "+v["name"]+" ("+v["version"]+") — "+("required" if v["required"] else "optional")+" — "+v["url"]+" — "+v["notes"] for v in d["dependencies"]] or ["- None declared"]
    tests=["- "+v["name"]+": "+v["status"]+(" — "+v["evidence"] if v.get("evidence") else "") for v in d["tests"]]
    listing="\n".join(["# "+d["title"],"","Status: "+("candidate for human/platform review" if eligible else "DRAFT — missing passing tests or human review"),"",d["summary"],"",
        "Game: "+d["game"],"Versions: "+", ".join(d["game_versions"]),"Platforms: "+", ".join(d["platforms"]),"Version: "+d["version"],"Archive: "+archive,
        "","## Requirements",*deps,"","## Compatibility","Installation method: "+i["method"],"Load order: "+i["load_order"],"Conflicts: "+i["conflicts"],
        "","## Installation",*[f"{n}. {v}" for n,v in enumerate(i["steps"],1)],"","## Uninstall",*[f"{n}. {v}" for n,v in enumerate(i["uninstall"],1)],
        "","## Permissions",d["distribution_rights"],*["- "+f["destination"]+": "+f["rights"]+" — "+f["provenance"] for f in d["files"]],
        "","## AI disclosure","Tags: "+(", ".join(d["ai"]["tags"]) or "None declared"),"Tools: "+", ".join(d["ai"]["tools"]),"Outputs: "+", ".join(d["ai"]["outputs"]),"History: "+d["ai"]["history"],
        "","## Tests (author declarations)",*tests,"","## Changelog",*["- "+v for v in d["changelog"]],""])
    if d["channel"]=="nexus":
        n=d["nexus"]
        listing += "\n## Nexus permission preferences (confirm on upload)\nAI use: "+n["ai_permission"]+"\nForks: "+n["fork_permission"]+"\n\n## Credits\n"
        listing += "\n".join("- "+c["name"]+" — "+c["url"]+" — "+c["permission_ref"] for c in n["credits"]) or "- No third-party content declared"
        listing += "\n"
    return listing

def package(manifest, payload, output, *, authorized):
    if not authorized:raise ValueError("Explicit redistribution authorization required")
    d=validate(load_object(Path(manifest),1024*1024))
    root=Path(payload);out=Path(output)
    if is_link(root) or not root.is_dir():raise ValueError("Payload root must be a real directory")
    root=root.resolve();out=out.resolve()
    if out.exists() or out==root or root in out.parents:raise ValueError("Use fresh output outside payload")
    items=[];total=0
    for f in sorted(d["files"],key=lambda x:x["destination"]):
        raw=read_bounded(_source(root,f["source"]),MAX_FILE)
        total+=len(raw)
        if total>MAX_TOTAL:raise ValueError("Package size cap exceeded")
        items.append((f["destination"],raw))
    out.mkdir(parents=True,exist_ok=False)
    archive=d["id"]+"-"+d["version"]+".zip"
    with zipfile.ZipFile(out/archive,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,raw in items:
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    for n,text in documents(d,[archive]).items():(out/n).write_text(text,encoding="utf-8",newline="\n")
    receipt={"schema_version":1,"id":d["id"],"version":d["version"],"channel":d["channel"],"archive":archive,
             "archive_sha256":digest_bytes(read_bounded(out/archive,MAX_TOTAL+1024*1024)),
             "files":[{"path":n,"size":len(r),"sha256":digest_bytes(r)} for n,r in items],
             "status":"candidate_for_review" if eligible(d) else "draft",
             "limitations":"Metadata/test claims are author declarations; no malware scan, game compatibility, mod-manager test or Nexus approval."}
    (out/"release-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    return receipt

def verify(output):
    out=Path(output);r=load_object(out/"release-receipt.json",1024*1024)
    archive=_path(r["archive"])
    if "/" in archive or not archive.endswith(".zip"):raise ValueError("Invalid archive name")
    p=out/archive
    if is_link(p) or not p.is_file():raise ValueError("Unsafe archive")
    if digest_bytes(read_bounded(p,MAX_TOTAL+1024*1024))!=r["archive_sha256"]:raise ValueError("Archive hash mismatch")
    expected={_path(f["path"]):f for f in r["files"]}
    if len(expected)!=len(r["files"]) or not 1<=len(expected)<=MAX_FILES:raise ValueError("Invalid receipt")
    with zipfile.ZipFile(p) as z:
        entries=z.infolist()
        if len(entries)!=len(expected) or set(x.filename for x in entries)!=set(expected):raise ValueError("Archive member mismatch")
        if sum(x.file_size for x in entries)>MAX_TOTAL:raise ValueError("Archive size exceeds limit")
        for i in entries:
            f=expected[i.filename]
            if i.is_dir() or stat.S_ISLNK(i.external_attr>>16) or i.file_size>MAX_FILE or i.file_size!=f["size"]:
                raise ValueError("Invalid ZIP member")
            if digest_bytes(z.read(i))!=f["sha256"]:raise ValueError("Member hash mismatch")
    return {"status":"integrity_passed","files":len(expected),"archive_sha256":r["archive_sha256"],
            "limitations":"Receipt and ZIP agree; receipt is unsigned, no installation or functionality verification."}
