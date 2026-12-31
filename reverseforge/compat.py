"""Does a mod fit the linked game? Each statement has one of four states, and they are never mixed:

    declared   the author or the mod itself says so
    inferred   names, headers and the files of the game point to it
    unknown    nothing says it
    tested     the person tried it in this game and wrote down what happened

Nothing is installed or run here. Only a test of the person can say that a mod works, and only for the game as it was then.
"""
import json
import re
import tempfile
import time
import zipfile
from pathlib import Path
from . import artifacts,editions,games,mod_scout,projects,survey
from .artifacts import _inside
from .largefiles import MIB

STATES=("declared","inferred","unknown","tested")
MOST_DLLS=30;MOST_DLL=64*MIB

def _plain(v):return re.sub(r"(\.0)+$","",re.sub(r"[^0-9.].*$","",(v or "").strip().lstrip("vV")))
def _same(a,b):return bool(_plain(a)) and _plain(a)==_plain(b)
def _mod(path,name):
    """What a mod file says about itself, also from the libraries and the manifest inside a ZIP. Those are read in a folder that is thrown away."""
    f,inside=survey.facts(path,name);out={"plugins":[f["plugin"]] if f.get("plugin") else [],"parts":[f] if f["kind"]=="program" and not inside else [],"names":inside or [name],"needs":[],"loaders":set()}
    if not inside:return out
    try:
        with zipfile.ZipFile(path) as z,tempfile.TemporaryDirectory(prefix="rf-mod-") as t:
            for n,i in enumerate([i for i in z.infolist() if i.filename.casefold().endswith(".dll") and i.file_size<=MOST_DLL][:MOST_DLLS]):
                p=Path(t)/f"{n}.dll"
                with z.open(i) as g:p.write_bytes(g.read(MOST_DLL+1))
                x,_=survey.facts(p,i.filename);out["parts"].append(x);out["plugins"]+=[x["plugin"]] if x.get("plugin") else []
            for i in z.infolist():
                if i.filename.casefold().rsplit("/",1)[-1]=="manifest.json" and i.filename.count("/")<2 and i.file_size<=MIB:
                    d=json.loads(z.read(i).decode("utf-8-sig"));out["needs"]+=[x[:200] for x in d.get("dependencies",[]) if isinstance(x,str)][:50] if isinstance(d,dict) and isinstance(d.get("dependencies",[]),list) else []
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError):pass
    return out
def _row(what,state,fits,**more):return {"what":what,"state":state,"fits":fits,**more}

def _edition(root,game,d,own,at):
    """The edition of the game and that of this mod, and the plugins that it needs. Mods of Mod Organizer 2 are not in the folder of the game: then what is absent there is not known to be absent."""
    from . import modinventory
    seen=modinventory.known(root,game) or {};away=any(m.get("manager")=="mo2" and m.get("state") in ("read","other_instance") for m in seen.get("managers",[]));names=set()
    if d["profile"]:
        with games._db(root,game) as c:names={r[0].casefold().replace("\\","/") for r in c.execute("SELECT path FROM files WHERE path LIKE 'data/%' ESCAPE '!'")}
    run=own["version"];library=run and any(re.fullmatch(rf"data/skse/plugins/version(lib)?-{re.escape(run.replace('.','-'))}(-\d+)?\.bin",n) for n in names)
    support="data/skse/plugins/"+editions._ESL in names or any(m["state"]=="active" and "extended esl" in m["name"].casefold() for m in seen.get("mods",[]))
    data=editions.read(at,run if run and own["game"]=="skyrim" and len(run.split("."))==3 else None,d["store"] if d["store"] in ("gog","epic") else "steam","present" if library else "unknown");out=editions.rows(own,data,words=at.stem,support=support)
    have={n.split("/")[1] for n in names if n.count("/")==1}|{x["name"].casefold() for x in (seen.get("order") or {}).get("plugins",[]) if x["active"]}|{x["name"].casefold().rsplit("/",1)[-1] for x in data["plugins"]}
    for n in sorted({m for x in data["plugins"] for m in x["masters"]},key=str.casefold)[:30]:
        there=n.casefold() in have;out.append(_row("needs","inferred" if d["profile"] else "unknown",True if there else None if away or data["chooser"] or not d["profile"] else False,mod=n,**({"why":"elsewhere"} if d["profile"] and not there else {})))
    return out
def check(root,game,*,file=None,found=None):
    """found: a mod of a search, as the workshop keeps it. file: a file of the project."""
    d=games.load(root,game);v=games.version(d);p=d["profile"] or {};own=editions.of(d);rows=[]
    if (file is None)==(found is None):raise ValueError("Name one mod")
    if found:
        key="mod:"+found["id"];title=found["title"] or found["id"];said=found["game_versions"]
        if not said:rows.append(_row("version","unknown",None))
        elif not v["version"]:rows.append(_row("version","unknown",None,mod=said[-8:]))
        else:rows.append(_row("version","declared",any(_same(x,v["version"]) for x in said),mod=said[-8:],game=v["version"]))
        if own:rows+=editions.rows(own,None,words=f"{title} {found.get('summary') or ''} {' '.join(said[-40:])}",url=found.get("url"))
        mod=None
    else:
        r=next((x for x in artifacts._load(root)["items"] if x["id"]==file),None)
        if r is None:raise ValueError("Unknown file")
        at=_inside(root,r["path"])[1]
        if not at.is_file():raise ValueError("A mod is not on this computer now")
        if at.suffix.casefold()==".zip":
            from . import modcheck
            if bad:=modcheck.broken(at):raise modcheck.refuse(at.name,bad)
        key="file:"+r["sha256"];title=at.name;mod=_mod(at,at.name);runtimes=sorted({x for g in mod["plugins"] for x in g.get("runtimes",[])});program=next((x["value"] for x in v["rows"] if x["source"]=="program" and x["what"]=="version"),None);now=program or v["version"]
        about=_edition(root,game,d,own,at) if own else [];skse=any(x.get("of")=="library" for x in about)  # its libraries answer for the version
        if skse:pass
        elif runtimes:rows.append(_row("version","declared" if now else "unknown",any(_same(x,now) for x in runtimes) if now else None,mod=runtimes[:8],game=now))
        else:rows.append(_row("version","unknown",None))
        loaders=set(p.get("loaders",[]));wants={g["loader"].split(" ")[0] for g in mod["plugins"] if g.get("loader")}
        if own and own["edition"]=="vr":wants={"SKSEVR" if w=="SKSE64" else w for w in wants}
        asked=sorted(wants or ({"BepInEx"} if any("bepinex" in n.casefold() for n in mod["needs"]) else set()))
        for w in asked:rows.append(_row("loader","inferred" if p else "unknown",w in loaders if p else None,mod=w))
        rows+=about;have={x["guid"] for x in p.get("plugins",[]) if x["guid"]};own={x["guid"] for g in mod["plugins"] for x in g["plugins"] if x["guid"]}
        for n in sorted({n for g in mod["plugins"] for x in g["plugins"] for n in x["needs"]}-own)[:30]:rows.append(_row("needs","inferred" if p else "unknown",n in have if p else None,mod=n))
        native={x["architecture"] for x in mod["parts"] if x.get("format")=="PE" and not x.get("managed") and x.get("architecture") not in (None,"unknown")}
        if native and p.get("architecture"):rows.append(_row("architecture","inferred",p["architecture"] in native,mod=", ".join(sorted(native)),game=p["architecture"]))
        if p:
            names=mod["names"];tops={x.split("/",1)[0] for x in names if "/" in x};tries=set(names)|({x.split("/",1)[1] for x in names if "/" in x} if len(tops)==1 and all("/" in x for x in names) else set());tries={x for x in tries if not x.endswith("/")}
            with games._db(root,game) as c:hit=[n for n in sorted(tries)[:20000] if c.execute("SELECT 1 FROM files WHERE path=? COLLATE NOCASE",(n,)).fetchone()]
            hit=[n for n in hit if n.casefold().rsplit("/",1)[-1] not in ("readme.md","readme.txt","manifest.json","icon.png","license","changelog.md")]
            if hit:rows.append(_row("replaces","inferred",None,count=len(hit),files=hit[:10]))
    if p.get("anticheat"):rows.append(_row("anticheat","inferred",None,mod=", ".join(p["anticheat"])))
    trial=next((t for t in reversed(d.get("trials",[])) if t["key"]==key),None);now=_mark(d)
    if trial:rows.insert(0,_row("test","tested",trial["result"]=="works" if trial["mark"]==now else None,old=trial["mark"]!=now,result=trial["result"],note=trial["note"],at=trial["at"]))
    state="tested" if trial and trial["mark"]==now else next((s for s in ("declared","inferred") if any(r["state"]==s and r["what"]!="anticheat" for r in rows)),"unknown");bad=[r for r in rows if r["fits"] is False]
    return {"title":title,"key":key,"state":state,"fits":trial["result"]=="works" if state=="tested" else False if bad else None,"rows":rows,"scope":"Only a test in the game shows that a mod works. Nothing was installed or run."}
def _mark(d):v=games.version(d);return {"build":v["build"],"version":v["version"],"exe":(d["profile"] or {}).get("exe_sha256")}
def record(root,game,result,note="",*,file=None,found=None):
    """The person tried this mod in this game. It counts until the game changes."""
    if result not in ("works","broken"):raise ValueError("Unknown result")
    r=check(root,game,file=file,found=found)
    with projects._lock(root):
        d=games.load(root,game);d["trials"]=[t for t in d.get("trials",[]) if t["key"]!=r["key"]][-299:]+[{"key":r["key"],"title":r["title"],"result":result,"note":" ".join(str(note).split())[:500],"at":int(time.time()),"mark":_mark(d)}];games._save(root,d)
    return check(root,game,file=file,found=found)
