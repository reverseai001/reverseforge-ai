"""Review which UE4SS mods a Mods folder would start. Follows the public UE4SS start rules; nothing is run."""
import os
from itertools import islice
from pathlib import Path
from .evidence import digest_bytes, read_bounded

MAX_FOLDERS=512
MAX_LIST=1024*1024

def parse_list(raw):
    """mods.txt entries in order, as UE4SS reads them, plus the lines it would ignore."""
    text=raw.decode("utf-8-sig");rows=[];ignored=[]
    for number,line in enumerate(text.replace("\r\n","\n").split("\n"),1):
        if ";" in line:continue
        if len(line)<=4:
            if line.strip():ignored.append({"line":number,"reason":"too_short"})
            continue
        parts=line.replace(" ","").split(":")
        if len(parts)<2:ignored.append({"line":number,"reason":"no_colon"});continue
        rows.append({"line":number,"name":parts[0],"enabled":parts[-1][:1]=="1"})
    return rows,ignored

def _entries(folder):
    with os.scandir(folder) as it:rows=list(islice(it,MAX_FOLDERS+1))
    if len(rows)>MAX_FOLDERS:raise ValueError("Mods folder entry cap")
    return {e.name:e for e in rows}

def _find(entries,name,directory):
    """Windows file names ignore case, so match that way."""
    for k,e in entries.items():
        if k.casefold()==name.casefold() and not e.is_symlink() and (e.is_dir(follow_symlinks=False) if directory else e.is_file(follow_symlinks=False)):return e
    return None

def _folder(root,control=None):
    """One Mods folder. With a controlling list, its own mods.txt is not read."""
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("Expected a real Mods directory")
    top=_entries(root);listing=_find(top,"mods.txt",False);issues=[];rows=[];ignored=[];digest=None
    if any(e.is_symlink() for e in top.values()):issues.append({"kind":"symlink_ignored"})
    if control is not None:digest=digest_bytes(control);rows,ignored=parse_list(control)
    elif listing:
        raw=read_bounded(Path(listing.path),MAX_LIST);digest=digest_bytes(raw);rows,ignored=parse_list(raw)
    else:issues.append({"kind":"no_mods_txt"})
    mods={}
    for folder,e in sorted(top.items()):
        # UE4SS names a mod after the folder without its last ".part", and skips "shared".
        name=Path(folder).stem
        if e.is_symlink() or not e.is_dir() or name.casefold()=="shared":continue
        if name!=folder:issues.append({"kind":"dot_shortens_name","mod":name,"folder":folder})
        if name in mods:issues.append({"kind":"same_name_as_another_folder","mod":name,"folder":folder});continue
        inside=_entries(e.path);types=[]
        scripts=_find(inside,"scripts",True);dlls=_find(inside,"dlls",True)
        if scripts:
            if _find(_entries(scripts.path),"main.lua",False):types.append("lua")
            else:issues.append({"kind":"missing_main_lua","mod":name})
        if dlls:
            if _find(_entries(dlls.path),"main.dll",False):types.append("cpp")
            else:issues.append({"kind":"missing_main_dll","mod":name})
        if not scripts and not dlls:issues.append({"kind":"not_a_mod_folder","mod":name})
        mods[name]={"types":types,"enabled_txt":bool(_find(inside,"enabled.txt",False)),"listed":None,"starts":None}
    order=[]
    for r in rows:
        name=r["name"]
        if name not in mods:
            close=next((k for k in mods if k.casefold()==name.casefold()),None)
            issues.append({"kind":"name_case_differs" if close else "listed_but_not_installed","mod":name,"line":r["line"],**({"folder":close} if close else {})});continue
        m=mods[name]
        if m["listed"] is not None:issues.append({"kind":"listed_twice","mod":name,"line":r["line"]})
        m["listed"]=r["enabled"] if m["listed"] is None else m["listed"] or r["enabled"]
        if r["enabled"] and m["starts"] is None and m["types"]:m["starts"]="mods.txt";order.append(name)
    for name,m in mods.items():
        if " " in name:issues.append({"kind":"space_in_folder_name","mod":name})
        if m["enabled_txt"] and m["starts"] is None and m["types"]:
            m["starts"]="enabled.txt"
            if m["listed"] is False:issues.append({"kind":"enabled_txt_overrides_disabled","mod":name})
    return {"schema_version":1,"status":"issues_found" if issues or ignored else "consistent","mods_txt_sha256":digest,
            "ordered":order,"unordered":sorted(k for k,m in mods.items() if m["starts"]=="enabled.txt"),
            "not_started":sorted(k for k,m in mods.items() if m["types"] and m["starts"] is None),"mods":mods,"issues":issues,"ignored_lines":ignored,
            "scope":"One Mods folder with its own mods.txt. UE4SS goes through Lua and C++ mods separately, so the order holds within each type. Extra Mods folders and ControllingModsTxt count only when given. No mod, UE4SS or game was run, and file contents are not checked."}

def review(root,*,authorized,extra=(),controlling=None):
    """extra: more Mods folders, lowest priority first, as in ModsFolderPaths. controlling: the file named by ControllingModsTxt."""
    if not authorized:raise ValueError("Explicit authorization required")
    if not extra and controlling is None:return _folder(root)
    paths=[Path(root),*map(Path,extra)]
    if len(paths)>16:raise ValueError("Mods folder cap")
    for p in paths:
        if p.is_symlink() or not p.is_dir():raise ValueError("Expected a real Mods directory")
    if len({p.resolve() for p in paths})!=len(paths):raise ValueError("The same Mods folder was given twice")
    control=None if controlling is None else read_bounded(Path(controlling),MAX_LIST)
    found=[_folder(p,control) for p in paths];where={};issues=[]
    for i,f in enumerate(found):
        for name in f["mods"]:where.setdefault(name,[]).append(i)
    twice={n:v for n,v in where.items() if len(v)>1};issues=[{"kind":"same_name_in_two_folders","mod":n,"folders":v} for n,v in sorted(twice.items())];undecided=set(twice)
    for i,f in enumerate(found):
        rest=[]
        for x in f["issues"]:
            others=x["kind"]=="listed_but_not_installed" and where.get(x["mod"])
            if not others:rest.append(x)
            elif control is None:
                # The documentation does not say whether one folder's list can start a mod from another folder.
                rest.append({**x,"kind":"listed_in_another_folder","folders":others});undecided.add(x["mod"])
        if control is not None:
            missing=[x for x in rest if x["kind"]=="listed_but_not_installed"];rest=[x for x in rest if x not in missing]
            if i==0:issues+=missing
        f["issues"]=rest
    for x in found:x.pop("scope")
    order=None
    if control is not None:
        order=[]
        for r in parse_list(control)[0]:
            if r["enabled"] and r["name"] not in order and r["name"] not in undecided and any(r["name"] in f["ordered"] for f in found):order.append(r["name"])
        ignored=found[0]["ignored_lines"]
        for f in found:f["ignored_lines"]=[];f["status"]="issues_found" if f["issues"] else "consistent"
    else:
        ignored=[]
        for f in found:f["status"]="issues_found" if f["issues"] or f["ignored_lines"] else "consistent"
    return {"schema_version":1,"status":"issues_found" if issues or ignored or any(f["status"]=="issues_found" for f in found) else "consistent","controlling_list_sha256":found[0]["mods_txt_sha256"] if control is not None else None,
            "ordered":order,"undecided":sorted(undecided),"issues":issues,"ignored_lines":ignored,"folders":[{"folder":i,"path":str(p),**f} for i,(p,f) in enumerate(zip(paths,found))],
            "scope":"Mods folders and controlling list given on the command line, following the UE4SS documentation; UE4SS-settings.ini and UE4SS_MODS_PATHS are not read. Without a controlling list, each folder has its own order. Which copy wins, when two folders hold the same mod, is not documented and stays undecided. No mod, UE4SS or game was run."}
