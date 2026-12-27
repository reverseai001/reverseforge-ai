"""Bounded offline dependency resolution and disposable mod-stack rehearsal."""
import re
import os
import tempfile
from pathlib import Path
from .evidence import load_object, digest_object, digest_bytes, read_bounded
from .releases import _path, _source, verify
from .largefiles import verify_parts

MAX_STATES=5000
MAX_TOTAL=64*1024*1024
MAX_FILE=16*1024*1024

def _token(v):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}",v) or v.endswith("."):
        raise ValueError("Expected bounded exact ID/version")
    _path(v)
    return v

def _text(v):
    if not isinstance(v,str) or not v.strip() or len(v)>160 or any(ord(c)<32 for c in v):raise ValueError("Invalid game/edition")
    return v

def _versions(v):
    if not isinstance(v,list) or not 1<=len(v)<=32:raise ValueError("Expected explicit accepted versions")
    vs=[_token(x) for x in v]
    if len(set(vs))!=len(vs):raise ValueError("Duplicate accepted version")
    return vs

def _reqs(v):
    if not isinstance(v,list) or len(v)>32:raise ValueError("Invalid dependency list")
    out={}
    for r in v:
        if not isinstance(r,dict):raise ValueError("Invalid dependency")
        k=_token(r.get("id"))
        if k in out:raise ValueError("Duplicate dependency")
        out[k]=_versions(r.get("versions"))
    return out

def _files(v):
    if not isinstance(v,list) or not 1<=len(v)<=256:raise ValueError("Invalid file inventory")
    out={}
    for item in v:
        if not isinstance(item,dict):raise ValueError("Invalid file record")
        p=_path(item.get("path"));h=item.get("sha256");s=item.get("size")
        if not isinstance(h,str) or not re.fullmatch(r"[0-9a-f]{64}",h) or type(s) is not int or not 0<=s<=2**40:raise ValueError("Invalid file hash/size")
        k=p.casefold()
        if any(k==a or k.startswith(a+"/") or a.startswith(k+"/") for a in out):raise ValueError("Conflicting paths inside package")
        out[k]={"path":p,"sha256":h,"size":s}
    return list(out.values())

def _parse(spec):
    if spec.get("schema_version")!=1:raise ValueError("Unsupported stack schema")
    target=spec.get("target")
    if not isinstance(target,dict):raise ValueError("Missing target")
    game=_text(target.get("game"));edition=_text(target.get("edition"));build=_token(target.get("version"))
    loaders=target.get("loaders")
    if not isinstance(loaders,dict) or len(loaders)>16:raise ValueError("Expected installed loader versions")
    loaders={_token(k):_token(v) for k,v in loaders.items()}
    requested=_reqs(spec.get("requested"))
    if not requested:raise ValueError("Request at least one mod")
    raw=spec.get("catalog")
    if not isinstance(raw,list) or not 1<=len(raw)<=128:raise ValueError("Expected 1–128 candidate versions")
    catalog={};seen=set();count=0
    for row in raw:
        if not isinstance(row,dict):raise ValueError("Invalid catalog record")
        mid=_token(row.get("id"));version=_token(row.get("version"));key=(mid.casefold(),version.casefold())
        if key in seen:raise ValueError("Duplicate candidate")
        seen.add(key)
        # Ensure case variants cannot identify different directories/owners.
        if any(x.casefold()==mid.casefold() and x!=mid for x in catalog):raise ValueError("Ambiguous mod ID casing")
        lr=row.get("loaders")
        if not isinstance(lr,dict) or len(lr)>16:raise ValueError("Expected explicit loader requirements")
        entry={"id":mid,"version":version,"game":_text(row.get("game")),"edition":_text(row.get("edition")),
               "game_versions":_versions(row.get("game_versions")),"loaders":{_token(k):_versions(v) for k,v in lr.items()},
               "requires":_reqs(row.get("requires")),"conflicts":_reqs(row.get("conflicts")),"files":_files(row.get("files"))}
        count+=len(entry["files"])
        if count>2048:raise ValueError("Catalog file inventory cap")
        if mid in entry["requires"] or mid in entry["conflicts"]:raise ValueError("Self dependency/conflict")
        catalog.setdefault(mid,[]).append(entry)
    if len(catalog)>64 or any(len(v)>8 for v in catalog.values()):raise ValueError("Candidate limits exceeded")
    overrides=spec.get("overrides",{})
    if not isinstance(overrides,dict) or len(overrides)>128:raise ValueError("Invalid explicit overrides")
    checked={}
    for path,winner in overrides.items():
        path=_path(path)
        if path.casefold() in checked:raise ValueError("Duplicate override path")
        checked[path.casefold()]={"path":path,"winner":_token(winner)}
    return {"game":game,"edition":edition,"version":build,"loaders":loaders},requested,catalog,checked

def _compatible(target,entry):
    reasons=[]
    if entry["game"]!=target["game"] or entry["edition"]!=target["edition"]:reasons.append("game_or_edition_mismatch")
    if target["version"] not in entry["game_versions"]:reasons.append("game_version_mismatch")
    for loader,versions in entry["loaders"].items():
        if target["loaders"].get(loader) not in versions:reasons.append("loader_mismatch:"+loader)
    return reasons

def _order(selected,overrides):
    edges={mid:set(x["requires"]) for mid,x in selected.items()}
    groups={};collisions=[];blocks=[]
    for mid,x in selected.items():
        for f in x["files"]:groups.setdefault(f["path"].casefold(),[]).append({"mod":mid,**f})
    # Detect case-folded path-prefix collisions in linear path depth.
    spellings={}
    for key,rows in sorted(groups.items()):
        for row in rows:
            parts=row["path"].split("/")
            for i in range(1,len(parts)+1):
                actual="/".join(parts[:i]);fold=actual.casefold()
                if fold in spellings and spellings[fold]!=actual:
                    blocks.append({"kind":"case_collision","paths":[spellings[fold],actual]})
                spellings.setdefault(fold,actual)
                if i<len(parts) and fold in groups:
                    blocks.append({"kind":"file_directory_collision","paths":[fold,key]})
    used=set()
    for key,rows in sorted(groups.items()):
        if len(rows)<2:continue
        same_path=len({r["path"] for r in rows})==1
        same_bytes=len({(r["sha256"],r["size"]) for r in rows})==1
        override=overrides.get(key)
        if not same_path:
            blocks.append({"kind":"case_collision","path":key,"owners":[r["mod"] for r in rows]});continue
        if same_bytes:
            collisions.append({"kind":"identical_shared_file","path":rows[0]["path"],"owners":sorted(r["mod"] for r in rows)});continue
        if not override or override["path"]!=rows[0]["path"] or override["winner"] not in {r["mod"] for r in rows}:
            blocks.append({"kind":"different_file_content","path":rows[0]["path"],"owners":sorted(r["mod"] for r in rows)});continue
        win=override["winner"];used.add(key)
        edges[win].update(r["mod"] for r in rows if r["mod"]!=win)
        collisions.append({"kind":"explicit_override","path":rows[0]["path"],"winner":win,"owners":sorted(r["mod"] for r in rows)})
    if set(overrides)-used:blocks.append({"kind":"unused_override","paths":sorted(set(overrides)-used)})
    order=[]
    while edges:
        ready=sorted(k for k,v in edges.items() if not v)
        if not ready:
            blocks.append({"kind":"dependency_or_override_cycle","mods":sorted(edges)});break
        for k in ready:del edges[k];order.append(k)
        for v in edges.values():v.difference_update(ready)
    return order,collisions,blocks

def plan(spec_path,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    spec=load_object(Path(spec_path),4*1024*1024)
    target,requested,catalog,overrides=_parse(spec)
    states=0;diagnostics=[];rejected=[];solution=None;order=[];collisions=[]
    # Catalog order is reviewer priority, never assume newest or compatible.
    compatible={}
    for mid,entries in catalog.items():
        compatible[mid]=[]
        for x in entries:
            why=_compatible(target,x)
            if why:rejected.append({"id":mid,"version":x["version"],"reasons":why})
            else:compatible[mid].append(x)
    def note(row):
        if len(diagnostics)<50 and row not in diagnostics:diagnostics.append(row)
    def solve(selected,need):
        nonlocal states,solution,order,collisions
        states+=1
        if states>MAX_STATES:return False
        for mid,versions in need.items():
            if mid in selected and selected[mid]["version"] not in versions:
                note({"kind":"version_constraint","mod":mid,"accepted":sorted(versions)});return False
        pending=[k for k in need if k not in selected]
        if not pending:
            o,c,b=_order(selected,overrides)
            if b:
                for item in b:note(item)
                return False
            solution=selected;order=o;collisions=c;return True
        mid=min(pending,key=lambda k:(sum(x["version"] in need[k] for x in compatible.get(k,[])),k))
        candidates=[x for x in compatible.get(mid,[]) if x["version"] in need[mid]]
        if not candidates:note({"kind":"missing_compatible_dependency","mod":mid,"accepted":sorted(need[mid])})
        for x in candidates:
            if states>=MAX_STATES:return False
            conflict=next((other for other,y in selected.items() if y["version"] in x["conflicts"].get(other,[]) or x["version"] in y["conflicts"].get(mid,[])),None)
            if conflict:
                note({"kind":"declared_conflict","mods":sorted([mid,conflict])});continue
            n={k:set(v) for k,v in need.items()}
            for dep,versions in x["requires"].items():
                n[dep]=n.get(dep,set(versions)).intersection(versions)
            if solve({**selected,mid:x},n):return True
        return False
    solve({}, {k:set(v) for k,v in requested.items()})
    status="plan_ready" if solution is not None else "search_limit" if states>=MAX_STATES else "blocked"
    report={"schema_version":1,"status":status,"spec_id":digest_object(spec),"target":target,"states":states,
            "selected":[solution[k] for k in order] if solution else [],"install_order":order,"uninstall_order":list(reversed(order)),
            "collisions":collisions,"rejected_candidates":rejected,"attempt_diagnostics":diagnostics,
            "scope":"Reviewer-supplied exact game/loader versions and catalog hashes only. No online lookup, semantic conflict detection, real installation or guarantee of runtime compatibility. Catalog order defines candidate preference."}
    report["report_id"]=digest_object(report);return report

def release_files(output,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    root=Path(output)
    if root.is_symlink() or not root.is_dir():raise ValueError("Expected release directory")
    if (root/"release-receipt.json").is_file():
        r=load_object(_source(root,"release-receipt.json"),1024*1024);verify(root);rows=r["files"]
    elif (root/"parts-receipt.json").is_file():
        r=load_object(_source(root,"parts-receipt.json"),16*1024*1024);verify_parts(root);rows=[f for p in r["parts"] for f in p["files"]]
    else:raise ValueError("Missing release receipt")
    return {"schema_version":1,"files":_files(rows),"receipt_id":digest_object(r),"scope":"Verified release file hashes; supply exact game/edition, loader requirements and dependency IDs separately. Unsigned receipt."}

def _snapshot(root):
    files={};count=0;total=0
    if root.is_symlink() or not root.is_dir():raise ValueError("Expected real fixture directory")
    for folder,ds,fs in os.walk(root,followlinks=False):
        for name in ds+fs:
            count+=1
            if count>512 or (Path(folder)/name).is_symlink():raise ValueError("Unsafe or oversized fixture tree")
        for name in fs:
            p=Path(folder)/name
            if not p.is_file():raise ValueError("Unsafe fixture member")
            rel=_path(p.relative_to(root).as_posix());data=read_bounded(p,MAX_FILE)
            total+=len(data)
            if total>MAX_TOTAL or any(rel.casefold()==k.casefold() for k in files):raise ValueError("Fixture size or casing conflict")
            files[rel]=data
    return files

def rehearse(spec_path,fixture,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    p=plan(spec_path,authorized=True)
    if p["status"]!="plan_ready":raise ValueError("Stack must have a resolved plan")
    fixture=Path(fixture)
    if fixture.is_symlink() or not fixture.is_dir():raise ValueError("Expected local fixture")
    baseline=_snapshot(fixture/"base");payloads=fixture/"payloads"
    if payloads.is_symlink() or not payloads.is_dir():raise ValueError("Expected fixture payloads")
    contents={};total=sum(map(len,baseline.values()))
    # All payloads are checked before any disposable filesystem writes.
    for m in p["selected"]:
        data={}
        for f in m["files"]:
            raw=read_bounded(_source(payloads,m["id"]+"/"+m["version"]+"/"+f["path"]),MAX_FILE)
            if len(raw)!=f["size"] or digest_bytes(raw)!=f["sha256"]:raise ValueError("Payload hash/size mismatch")
            data[f["path"]]=raw;total+=len(raw)
            if total>MAX_TOTAL:raise ValueError("Rehearsal size cap")
        contents[m["id"]]=data
    def digest(files):return digest_object({k:digest_bytes(v) for k,v in sorted(files.items())})
    def check_path(path,files):
        k=path.casefold()
        if any((x.casefold()==k and x!=path) or x.casefold().startswith(k+"/") or k.startswith(x.casefold()+"/") for x in files):
            raise ValueError("Baseline or stack path collision")
        parts=path.split("/")
        for x in files:
            other=x.split("/")
            for a,b in zip(parts[:-1],other[:-1]):
                if a.casefold()!=b.casefold():break
                if a!=b:raise ValueError("Baseline or stack directory casing conflict")
    current=dict(baseline);history=[];steps=[]
    with tempfile.TemporaryDirectory(prefix="rf-stack-") as td:
        root=Path(td)
        for rel,raw in baseline.items():
            dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(raw)
        for mid in p["install_order"]:
            backup={}
            for rel,raw in contents[mid].items():
                check_path(rel,current)
                old=current.get(rel);backup[rel]=old
                dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(raw)
                current[rel]=raw
            if _snapshot(root)!=current:raise ValueError("Install rehearsal verification failed")
            history.append((mid,backup));steps.append({"action":"install","mod":mid,"replaced":sum(v is not None for v in backup.values()),"tree_id":digest(current)})
        installed_id=digest(current)
        for mid,backup in reversed(history):
            for rel,old in backup.items():
                dst=root/rel
                if old is None:
                    dst.unlink();current.pop(rel)
                    while dst.parent!=root:
                        dst=dst.parent
                        try:dst.rmdir()
                        except OSError:break
                else:dst.write_bytes(old);current[rel]=old
            if _snapshot(root)!=current:raise ValueError("Uninstall rehearsal verification failed")
            steps.append({"action":"uninstall","mod":mid,"tree_id":digest(current)})
        restored=_snapshot(root)==baseline
    r={"schema_version":1,"status":"rehearsal_passed" if restored else "rehearsal_failed",
       "plan_id":p["report_id"],"initial_tree_id":digest(baseline),"installed_tree_id":installed_id,"restored_tree_id":digest(current),
       "restored_file_contents":restored,"steps":steps,"scope":"Disposable copy only; restoration of file paths and bytes (not empty directories/metadata). No game, script, mod loader or actual installation executed."}
    r["report_id"]=digest_object(r);return r
