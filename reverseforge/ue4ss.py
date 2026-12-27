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

def review(root,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("Expected a real Mods directory")
    top=_entries(root);listing=_find(top,"mods.txt",False);issues=[];rows=[];ignored=[];digest=None
    if any(e.is_symlink() for e in top.values()):issues.append({"kind":"symlink_ignored"})
    if listing:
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
            "scope":"One Mods folder with its own mods.txt. UE4SS goes through Lua and C++ mods separately, so the order holds within each type. Extra Mods folders and ControllingModsTxt are not read. No mod, UE4SS or game was run, and file contents are not checked."}
