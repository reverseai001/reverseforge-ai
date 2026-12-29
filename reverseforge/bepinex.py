"""What BepInEx plugins declare, and which ones a plugins folder would load. Follows the BepInEx 5 and 6 chainloaders; no DLL is loaded."""
import os
import re
from pathlib import Path
from .evidence import is_link
from .dotnet_metadata import Assembly,NotManaged
from .largefiles import stream_hash
from .semver import parse,satisfies

MAX_FILES=2000
_GUID=re.compile(r"[a-zA-Z0-9._\-]+")
_BASES={"BepInEx.BaseUnityPlugin":"BepInEx 5 or Unity Mono","BepInEx.Unity.Mono.BaseUnityPlugin":"BepInEx 6 Unity Mono","BepInEx.IL2CPP.BasePlugin":"BepInEx 6 IL2CPP","BepInEx.Unity.IL2CPP.BasePlugin":"BepInEx 6 IL2CPP","BepInEx.NET.Common.BasePlugin":"BepInEx 6 .NET","BepInEx.NetLauncher.Common.BasePlugin":"BepInEx 6 .NET"}
_NAMES={"BepInEx.BepInPlugin":"plugin","BepInEx.BepInDependency":"dependency","BepInEx.BepInProcess":"process","BepInEx.BepInIncompatibility":"incompatibility","HarmonyLib.HarmonyPatch":"patch",
        "HarmonyLib.HarmonyPrefix":"prefix","HarmonyLib.HarmonyPostfix":"postfix","HarmonyLib.HarmonyTranspiler":"transpiler","HarmonyLib.HarmonyFinalizer":"finalizer"}
_KINDS=("prefix","postfix","transpiler","finalizer")

def version(text):
    """System.Version order: two to four numbers, where a missing part sorts before zero."""
    if not isinstance(text,str):return None
    parts=[p.strip() for p in text.split(".")]
    if not 2<=len(parts)<=4 or any(not re.fullmatch(r"\+?[0-9]{1,10}",p) or int(p)>=2**31 for p in parts):return None
    return tuple([int(p) for p in parts]+[-1]*(4-len(parts)))

def _target(arguments):
    """(type, method) named by one HarmonyPatch attribute. Either can be missing."""
    texts=[a for a in arguments or [] if isinstance(a,str)];out=[None,None]
    if not texts:return tuple(out)
    # typeof(X) is stored as an assembly-qualified or namespaced name; a lone plain word is a method name.
    first=texts[0].split(",")[0].strip()
    if len(texts)>1 or "," in texts[0] or "." in first and not first.startswith("."):out[0]=first;out[1]=texts[1] if len(texts)>1 else None
    else:out[1]=first
    return tuple(out)

def _patches(a,index,attributes):
    """Patch targets written as attributes on one class and its methods. Targets computed at run time are not visible."""
    own=[_target(x) for n,x in attributes.get((2,index),[]) if _NAMES[n]=="patch"];base=[None,None]
    for t,m in own:base=[base[0] or t,base[1] or m]
    if not own:return []
    out=[]
    for row,name in a.methods(index):
        marks=attributes.get((6,row),[]);kinds=[_NAMES[n] for n,_ in marks if _NAMES[n] in _KINDS] or ([name.lower()] if name.lower() in _KINDS else [])
        if not kinds:continue
        t,m=base
        for n,x in marks:
            if _NAMES[n]=="patch":tt,mm=_target(x);t,m=tt or t,mm or m
        out.append({"type":t,"method":m,"kinds":sorted(kinds),"by":name})
    return out

def _base(a,index):
    """Known plugin base class, following parents inside the same file."""
    for _ in range(32):
        parent=a.row(2,index)[3]
        if not parent>>2:return None
        table,i=a.coded("TypeDefOrRef",parent);name=a.type_name(table,i)
        if name in _BASES:return name
        if table!=2:return "unknown" if name and name not in ("System.Object","System.ValueType","System.Enum","System.MulticastDelegate","System.Attribute") else None
        index=i
    return None

def read(path):
    """Plugins and patches of one assembly."""
    path=Path(path);before=stream_hash(path);a=Assembly(path);attributes=a.attributes(_NAMES);plugins=[];patches=[];skipped=[]
    references=a.references();core=next((r["version"] for r in references if r["name"]=="BepInEx"),None);six=any(r["name"]=="BepInEx.Core" for r in references)
    for i in range(1,a.count.get(2,0)+1):
        patches+=[{**p,"class":a.type_name(2,i)} for p in _patches(a,i,attributes)]
        rows=[(_NAMES[n],x) for n,x in attributes.get((2,i),[])]
        declared=next((x for n,x in rows if n=="plugin"),None);base=_base(a,i) if declared is not None or not a.row(2,i)[0]&0xa0 else None
        if declared is None and base not in _BASES:continue
        name=a.type_name(2,i);flags=a.row(2,i)[0];why=None
        if flags&0xa0:why="abstract_or_interface"
        elif base is None:why="not_a_plugin_class"
        elif declared is None and not any(n=="plugin" for n,_ in rows):why="no_plugin_attribute"
        elif declared is None or len(declared)!=3 or not all(x is None or isinstance(x,str) for x in declared):why="unreadable_plugin_attribute"
        elif not declared[0] or not _GUID.fullmatch(declared[0]):why="invalid_guid"
        elif declared[1] is None:why="no_name"
        elif (parse if six else version)(declared[2]) is None:why="invalid_version"
        if why:skipped.append({"class":name,"reason":why});continue
        dependencies=[];bad=False
        for n,x in rows:
            if n!="dependency":continue
            if x is None or len(x)!=2 or not isinstance(x[0],str) or not isinstance(x[1],(str,int)):bad=True;continue
            text=isinstance(x[1],str);dependencies.append({"guid":x[0],"hard":text or bool(x[1]&1),"minimum":x[1] if text else None})
            if text and not six and version(x[1]) is None:bad=True
        if bad:skipped.append({"class":name,"reason":"unreadable_dependency"});continue
        plugins.append({"guid":declared[0],"name":declared[1],"version":declared[2],"class":name,"base":base,"dependencies":dependencies,"processes":[x[0] for n,x in rows if n=="process" and x and isinstance(x[0],str)],"incompatible_with":[x[0] for n,x in rows if n=="incompatibility" and x and isinstance(x[0],str)]})
    if stream_hash(path)!=before:raise ValueError("DLL changed while reading")
    generation="6" if six or any(p["base"]!="BepInEx.BaseUnityPlugin" and p["base"] in _BASES for p in plugins) else "5" if core else None
    return {"input":before,"assembly":a.identity(),"references":references[:200],"generation":generation,"built_for":core,"plugins":plugins,"skipped":skipped,"patches":patches[:2000]}

def inspect(path,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    r=read(path);return {"schema_version":1,"kind":"bepinex-plugin","status":"inspected" if r["plugins"] else "no_plugin",**r,"scope":"Declarations stored in the file. Patches made with code instead of attributes are not visible. No DLL, loader or game was run."}

def _files(root):
    out=[]
    for folder,ds,fs in os.walk(root,followlinks=False):
        ds[:]=sorted(d for d in ds if not is_link(Path(folder)/d))  # walk follows junctions before Python 3.12
        for n in sorted(fs):
            p=Path(folder)/n
            if n.casefold().endswith(".dll") and not is_link(p) and p.is_file():out.append(p)
            if len(out)>MAX_FILES:raise ValueError("Plugin file cap")
    return out

def _order(graph):
    """Dependencies first, in the loader's case-insensitive name order. None when they form a cycle."""
    done=[];state={}
    for start in sorted(graph,key=lambda g:(g.casefold(),g)):
        stack=[(start,iter(graph[start]))] if start not in state else []
        if stack:state[start]=1
        while stack:
            node,rest=stack[-1];nxt=next(rest,None)
            if nxt is None:state[node]=2;done.append(node);stack.pop();continue
            if state.get(nxt)==1:return None
            if nxt not in state:state[nxt]=1;stack.append((nxt,iter(graph.get(nxt,()))))
    return done

def review(root,*,authorized,process=None):
    if not authorized:raise ValueError("Explicit authorization required")
    if process is not None and (not isinstance(process,str) or not 1<=len(process)<=200):raise ValueError("Invalid process name")
    root=Path(root)
    if is_link(root) or not root.is_dir():raise ValueError("Expected a real plugins directory")
    found=[];files=[];unread=[];other=[];issues=[];unknown=[]
    for p in _files(root):
        rel=p.relative_to(root).as_posix()
        try:r=read(p)
        except NotManaged:continue
        except ValueError as why:unread.append({"file":rel,"reason":str(why)});continue
        files.append({"file":rel,"sha256":r["input"]["sha256"],"plugins":[x["guid"] for x in r["plugins"]]})
        issues+=[{"kind":"class_skipped","file":rel,**s} for s in r["skipped"]]
        for x in r["plugins"]:
            if r["generation"]=="6":other.append({**x,"file":rel,"patches":r["patches"]});continue
            if x["base"]=="unknown":unknown.append({"guid":x["guid"],"file":rel,"reason":"base_class_in_another_file"});continue
            found.append({**x,"file":rel,"patches":r["patches"]})
            if r["built_for"] and not r["built_for"].startswith("5."):issues.append({"kind":"built_for_other_bepinex","plugin":x["guid"],"version":r["built_for"]})
    # One loader serves one kind of BepInEx 6 plugin, so a mixed folder is not decided.
    six=not found and not unknown and len({x["base"] for x in other})==1 and other[0]["base"] in _BASES and other[0]["base"]!="BepInEx.BaseUnityPlugin"
    if six:
        for x in other:
            odd=[d["minimum"] for d in x["dependencies"] if d["minimum"] is not None and satisfies("1.0.0",d["minimum"]) is None]
            if odd:unknown.append({"guid":x["guid"],"file":x["file"],"reason":"unsupported_version_range","ranges":odd})
            else:found.append(x)
        other=[]
    order_of=parse if six else version
    enough=(lambda have,wanted:satisfies(have,wanted)) if six else (lambda have,wanted:version(have)>=version(wanted))
    skipped={};chosen={};groups={}
    for x in found:groups.setdefault(x["guid"],[]).append(x)
    clean=lambda n:n.replace(".exe","").casefold()
    for guid,rows in groups.items():
        for x in sorted(rows,key=lambda x:order_of(x["version"]),reverse=True):
            if guid in chosen:
                tie=order_of(chosen[guid]["version"])==order_of(x["version"]);issues.append({"kind":"same_guid_same_version" if tie else "older_copy_ignored","plugin":guid,"file":x["file"],"kept":chosen[guid]["file"]});continue
            if x["processes"] and process is not None and clean(process) not in [clean(n) for n in x["processes"]]:skipped.setdefault(guid,{"reason":"other_process","processes":x["processes"]});continue
            if x["processes"] and process is None:issues.append({"kind":"process_filter_not_checked","plugin":guid,"processes":x["processes"]})
            chosen[guid]=x;skipped.pop(guid,None)
    graph={g:[d["guid"] for d in x["dependencies"]] for g,x in chosen.items()}
    # The loader tests these one by one, so of two plugins that exclude each other only the first is removed.
    for guid in list(chosen):
        hits=[g for g in chosen[guid]["incompatible_with"] if g in chosen]
        if hits:del chosen[guid];del graph[guid];skipped[guid]={"reason":"incompatible_with_installed","plugins":hits}
    order=_order(graph);loads=[]
    if order is None:issues.append({"kind":"dependency_cycle"})
    else:
        seen={};invalid=set()
        for guid in order:
            x=chosen.get(guid)
            if x is None:continue
            missing=[];broken=[]
            for d in x["dependencies"]:
                have=seen.get(d["guid"])
                if have is None or d["minimum"] is not None and not enough(have,d["minimum"]):
                    if d["hard"]:missing.append({"guid":d["guid"],"minimum":d["minimum"],"installed":chosen[d["guid"]]["version"] if d["guid"] in chosen else None})
                    else:issues.append({"kind":"soft_dependency_absent","plugin":guid,"dependency":d["guid"]})
                elif d["guid"] in invalid and d["hard"]:broken.append(d["guid"])
            seen[guid]=x["version"]
            if broken:skipped[guid]={"reason":"dependency_not_loaded","plugins":broken}
            elif missing:skipped[guid]={"reason":"missing_dependency","needs":missing};invalid.add(guid)
            else:loads.append(guid)
    shared={}
    for guid in loads:
        for p in chosen[guid]["patches"]:
            if p["type"] and p["method"]:shared.setdefault((p["type"],p["method"]),{}).setdefault(guid,set()).update(p["kinds"])
    overlaps=[{"type":t,"method":m,"plugins":{g:sorted(k) for g,k in sorted(v.items())},"attention":"transpiler_involved" if any("transpiler" in k for k in v.values()) else "several_prefixes" if sum("prefix" in k for k in v.values())>1 else "usually_independent"} for (t,m),v in sorted(shared.items()) if len(v)>1]
    bad=skipped or unread or order is None or any(i["kind"] in ("class_skipped","same_guid_same_version") for i in issues)
    return {"schema_version":1,"kind":"bepinex-review","status":"issues_found" if bad else "unknown" if unknown or other else "consistent","loader":"6" if six else "5" if found else None,"process":process,"load_order":loads,"not_loaded":skipped,"overlapping_patches":overlaps,"issues":issues,"names":{g:{k:(chosen.get(g) or v[0])[k] for k in ("name","version","file")} for g,v in sorted(groups.items())},"undecided":unknown,"bepinex_6_plugins":[{k:x[k] for k in ("guid","file","base")} for x in other],"unreadable":unread,"files":files,
            "scope":"Start rules of the BepInEx 5 or 6 loader, named in loader, applied to declarations in one plugins folder. BepInEx 6 plugins mixed with other kinds are listed but not decided. A shared patch target is a place to look, not proof of a conflict. No DLL, loader or game was run."}
