"""The guided specialist: from a game on this computer and a wish in plain words to a change that the person saw in the game, one simple step at a time.

    start(game, wish, folder)   looks at the game, asks the memory, and finds the way. Writes a case into a new folder of the person
    go(folder)                  does every step that needs no person, and stops at the first one that does
    tell(folder, seen)          what the person saw in the game. That is the only thing that is taken from words
    show(folder)                where the case is, and the one next step

It makes nothing anew: each step is a part of the engine that also works alone (STEPS names it). The game is only read. What a person does is not believed but looked at: a file changed in an
editor has another hash, and an installed package has the hash of the result. The case is a file, so another agent, or another day, goes on from it. What the engine cannot do is said with the
reason and with what people use instead. The sentences for the person are in Portuguese; no model is asked."""
import hashlib,json,re,shutil,struct,time
from pathlib import Path
from . import assets,gamefind,graphics,inside,integrations,memory,repack,rework,survey,unreal_models
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB,stream_hash

CASE="case.json";MOST_TAKEN=8;MOST_SHOWN=30;MOST_PACKAGES=3000;MOST_BESIDE=12;MOST_OPENED=4000;LOOKING=20
SUFFIX=(".bsa",".ba2",".vbf",".bundle",".unity3d",".assetbundle",".archive",".utoc",".pak")
STEPS={"larger":("look","know","find","plan","keep","make","install","see","learn"),"edit":("look","know","find","take","change","plan","keep","make","install","see","learn"),"no":("look","know","advise")}
BY={"look":"survey.folder, gamefind.versions","know":"memory.look, memory.expect","find":"inside.PACKS","take":"rework.picture","plan":"graphics.plan","keep":"specialist.go","make":"graphics.run, rework.patch","learn":"memory.ran","advise":"integrations.look"}
PERSON={"change","install","see"}
TITLE={"look":"Conhecer o jogo","know":"Consultar o que já se sabe","find":"Achar os arquivos","take":"Tirar os arquivos para um editor","change":"Mudar os arquivos no editor","plan":"Planejar","keep":"Guardar o original","make":"Fazer o pacote novo e conferir","install":"Pôr no jogo","see":"Ver no jogo","learn":"Guardar o que se aprendeu","advise":"Dizer o que dá para fazer"}
TECHNOLOGY={"creation":"creation","unity":"unity","unreal":"unreal","redengine":"redengine","phyreengine":"jrpg","godot":"godot","rage":"rage"};OF={"BSA":"creation","BA2":"creation","UNITYFS":"unity","UTOC":"unreal","PAK":"unreal","RDAR":"redengine","VBF":"phyreengine"}
_NO={n:re.compile(p) for n,p,_,_ in graphics.UNABLE};_MODEL=re.compile(_NO["models"].pattern+r"|\bmodelos?\b|\bmodels?\b|\bmesh\b|\bmalhas?\b");_MOVE=re.compile(_NO["animations"].pattern+r"|\bmoviment\w*|\bmovements?\b");_PICTURE=re.compile(r"textur\w*|imag\w+|\bícones?\b|\bicones?\b|pictures?|\bicons?\b");_PAINT=re.compile(r"\b(?:troc\w+|edit\w*|pint\w+|substitu\w+|redesenh\w+|replace\w*|paint\w*|redraw\w*|swap\w*)\b")
# How a file of each kind is called in the lists of the packages. What it really is, is seen when it is opened.
ENDS={"model":(".nif",".mesh",".uasset"),"movement":(".hkx",".kf",".nif",".anims",".uasset"),"texture":(".dds",".dds.phyre",".xbm",".uasset")};CLASS={"texture":("Texture2D",),"model":("StaticMesh","SkeletalMesh"),"movement":("AnimSequence",)}
OODLE={"why":"These files are packed with Oodle, a compression. Its reader is not on this computer","instead":["Install ooz, which is free: docs/PACOTES.md says how. Then ask for the next step again"]};STARTS={"model":("mesh/",),"movement":("animationclip/",),"texture":("texture2d/",)}

def _save(folder,d):
    d={k:v for k,v in d.items() if k!="sha256"};t=folder/(CASE+".new");t.write_text(json.dumps({**d,"sha256":digest_object(d)},indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");t.replace(folder/CASE)
def load(folder):
    p=Path(folder)/CASE
    if is_link(p) or not p.is_file():raise ValueError("There is no case in this folder")
    d=load_object(p,64*MIB);own=d.pop("sha256",None)
    if d.get("kind")!="specialist-case" or own!=digest_object(d):raise ValueError("This case was changed by hand, or is damaged. Start a new one")
    return d
def _step(d,name,state,**found):
    s=next(s for s in d["steps"] if s["step"]==name);s["state"]=state
    if found:s["found"]=found
def asked(wish):
    """(way, kind of the files, what cannot be done) of a wish, by fixed words."""
    low=wish.lower();no=[{"what":n,"why":why,"instead":alt} for n,_,why,alt in graphics.UNABLE if n not in ("models","animations") and _NO[n].search(low)]
    what="model" if _MODEL.search(low) else "movement" if _MOVE.search(low) else "texture" if _PICTURE.search(low) else None
    if what=="texture":return "edit" if _PAINT.search(low) else "larger",what,no
    if what:return "edit",what,no
    if no:return "no",None,no
    said=graphics._wish(wish,[])[1]
    if said:return "larger","texture",no
    raise ValueError("Nothing in this wish was understood. Say what should change, for example: textures of the ground 2x, change a 3D model of a weapon, change an animation, edit an icon")
def advice(root,rows,goal,*,guard=(),seconds=5):
    """For an agent with a linked game: which package holds what a wish is about, and the one job that does it. None when the wish asks for nothing of this kind. Only lists are read."""
    try:way,what,no=asked(goal)
    except ValueError:return None
    if guard:return {"way":"no","not_possible":[{"what":"anticheat","why":"The game comes with "+", ".join(guard)+". The engine changes nothing there"}]}
    out={"way":way,**({"not_possible":no} if no else {})}
    if way=="no":return out
    end=time.monotonic()+seconds;root=Path(root);d={"wish":goal,"way":way,"what":what,"not_possible":[],"steps":[{"step":"find"}]};packs=_packages(root,rows,40)
    # A bundle of Unity has to be unpacked to be listed, which takes too long for an answer.
    d["packages"]=[x for x in packs if x["kind"]!="UNITYFS"]
    if not _find(d,root,(),end):return {**out,**({"not_possible":no+d["not_possible"]} if d["steps"][0]["found"].get("packed_with_oodle") else {}),"packages":[{k:x[k] for k in ("path","kind","size")} for x in packs[:8]],"note":"Which package holds it was not seen from the lists"}
    f=d["steps"][0]["found"];kind=f["kind"];job={"type":"package-graphics","params":{"wish":goal}} if way=="larger" else {"type":"package-graphics","params":{"wish":goal,"put":{"PATH":"id of the changed file"}}} if kind in repack.WRITES else {"type":"package-change","params":{"put":{"PATH":"id of the changed file"},"only_changed":True}}
    if kind=="VBF":job["params"]["loose"]=True  # the changed files alone, and no second package of tens of gigabytes
    at=root/f["package"];more=[x.relative_to(root).as_posix() for x in sorted(at.parent.iterdir()) if re.fullmatch(re.escape(at.stem)+r"(_s\d+)?\.ucas",x.name,re.I)] if kind=="UTOC" else []
    return {**out,"package":f["package"],**({"take_too":more} if more else {}),"kind":kind,"bytes":d["package"]["size"],"files":f["files"],"such_as":f["such_as"],"ask_with":"game_take",**({"take_out":{"type":"package-study","params":{"take":f["such_as"][:1],"as":"png" if what=="texture" else "glb"}}} if way=="edit" else {}),"job":job,**({"not_looked_into":f["left"]} if f.get("left") else {})}
def _packages(root,rows,most=MOST_PACKAGES):
    out=[]
    for n,size in sorted(rows,key=lambda r:(-r[1],r[0])):
        if not n.lower().endswith(SUFFIX) or len(out)>=most:continue
        try:out.append({"path":n,"size":size,"kind":inside.pack_kind(root/n)})
        except (ValueError,OSError):continue
    # A container of Unreal is the .utoc, and the .pak beside it only repeats its name.
    whole={Path(x["path"]).with_suffix("") for x in out if x["kind"]=="UTOC"};return [x for x in out if not (x["kind"]=="PAK" and Path(x["path"]).with_suffix("") in whole)]
def _files(root):
    """(name, size) of everything in a game. Links are not followed."""
    out=[];todo=[root]
    while todo:
        for p in sorted(todo.pop().iterdir()):
            if is_link(p):continue
            if p.is_dir():
                if len(p.relative_to(root).parts)<survey.DEEP:todo.append(p)
            elif p.is_file():out.append((p.relative_to(root).as_posix(),p.stat().st_size))
            if len(out)>survey.MOST:return out
    return out
def _fits(what,path):p=path.replace("\\","/").lower();return p.endswith(ENDS[what]) or p.startswith(STARTS[what]) or what=="model" and p.endswith(".phyre") and not p.endswith(".dds.phyre") or what=="movement" and p.endswith(".phyre") and not p.endswith(".dds.phyre")
def start(game,wish,folder,*,authorized=False):
    """Looks at an installed game, or one package, and finds the way for a wish. Nothing of the game changes."""
    if not authorized:raise ValueError("Explicit authorization required")
    game=Path(game).absolute();folder=Path(folder).absolute()
    if folder.exists() or not folder.parent.is_dir():raise ValueError("Name a new folder, in one that exists")
    if is_link(game) or not game.exists():raise ValueError("Choose the folder of the game, or one of its packages")
    if folder.is_relative_to(game if game.is_dir() else game.parent):raise ValueError("The case needs a folder outside of the game")
    way,what,no=asked(wish);root=game if game.is_dir() else game.parent;s=survey.folder(root,authorized=True);rows=_files(root) if game.is_dir() else [(game.name,game.stat().st_size)];packs=_packages(root,rows);guard=[x["name"] for x in s["anticheat"]] if game.is_dir() else []
    exe=gamefind.main_program(rows) if game.is_dir() else None
    try:version=gamefind.versions(root,exe) if game.is_dir() else {"version":None,"rows":[]}
    except (OSError,ValueError):version={"version":None,"rows":[]}
    kinds={}
    for x in packs:kinds[x["kind"]]=kinds.get(x["kind"],0)+1
    engine=next((e["engine"] for e in s["engines"]),None) if game.is_dir() else None;engine=engine or (OF[max(kinds,key=kinds.get)] if kinds else None)
    if guard:way="no";no.insert(0,{"what":"anticheat","why":"This game comes with a program against cheating ("+", ".join(guard)+"). A changed file can close the account, and the engine does not help around it","instead":["Look at the files without changing the game: pack-study, pack-take"]})
    elif way!="no" and not packs:way="no";no.insert(0,{"what":"packages","why":"No package that is read here lies in this folder","instead":["If the files of the game lie open in folders, pack-take is not needed: work on copies of them","docs/PACOTES.md lists what is read"]})
    d={"schema_version":1,"kind":"specialist-case","wish":wish,"game":str(root),"only":game.name if game.is_file() else None,"way":way,"what":what,"not_possible":no,"engine":engine,"steps":[{"step":n,"who":"person" if n in PERSON else "engine","state":"waiting"} for n in STEPS[way]]}
    _step(d,"look","done",engine=engine,version=version["version"],engine_version=next((x["value"] for x in version["rows"] if x["what"]=="engine"),None),program=exe,files=s["files"] if game.is_dir() else 1,packages=kinds,loaders=[x["name"] for x in s["loaders"]] if game.is_dir() else [],anticheat=guard)
    facts=[];seen=set();job={"larger":"enlarge"}.get(way,"change")
    for k in kinds:
        for f in [f for about in ({"format":k,"technology":OF[k]},*([{"format":"PHYRE","technology":"graphics"}] if k=="VBF" else [])) for f in memory.look(about=about,limit=4)["facts"]]:
            if f["id"] not in seen:seen.add(f["id"]);facts.append({x:f[x] for x in ("id","state","text")})
    _step(d,"know","done",facts=facts[:12],seen_in_games={k:{"worked":r["runs"]-r["failed"],"did_not":r["failed"]} for k in kinds if (r:=memory.expect("game",job,size=max(x["size"] for x in packs if x["kind"]==k),format=k))["runs"]},**({"earlier_changes":came} if (came:={k:c for k in kinds if (c:=memory.came("rework",k))}) else {}));d["packages"]=packs
    if way=="no":_advise(d)
    folder.mkdir();_save(folder,d);return brief(d)
def _advise(d):
    """What people use where this engine has no way, from the list of integrations."""
    got=[]
    for t in dict.fromkeys(x for x in (TECHNOLOGY.get(d["engine"]),"graphics" if any(x["what"] in ("light","shaders","upscaler") for x in d["not_possible"]) else None) if x):
        for p in ("optional","manual"):got+=[{"name":r["name"],"does":r["does"],"license":r["license"]} for r in integrations.look(technology=t,plan=p,limit=20)["rows"]]
    _step(d,"advise","done",tools=got[:12])
def _classed(pack,path,what,names,end):
    """(files of an Unreal package that are what was asked for, how many of them only by their names). Every file there ends in .uasset, so each is opened for its class. What is packed with Oodle is told by its name."""
    known=assets.classes(path) if pack.__class__.__module__.endswith("uestore") else {};rows={r["path"].replace("\\","/"):r for r in pack.rows};out=[];guessed=0;end=min(end or 1e18,time.monotonic()+LOOKING)
    for i,n in enumerate(names):
        r=rows[n];c=None
        if not r["problem"] and i<MOST_OPENED and time.monotonic()<end:
            try:
                b=b""
                for part in pack.pieces(r):  # the lists lie at the beginning
                    b+=part
                    if len(b)>=assets.MOST_ONE:break
                c=(assets.zen(b,known) or assets.old(b) or {}).get("class")
            except (ValueError,OSError,struct.error,IndexError):pass
        if c:
            if c in CLASS[what]:out.append(n)
        elif assets.called(n)[0]==what:out.append(n);guessed+=1
    return out,guessed
def _find(d,root,pick,end=None):
    """The package that holds most of what was asked for, by the names in its index. Nothing is unpacked."""
    d["not_possible"]=[x for x in d["not_possible"] if x["what"]!=d["what"]]
    what=d["what"];best=None;closed=[];left=0;lost=[];want={p.replace("\\","/").casefold() for p in pick};writes=set(repack.WRITES)|{"PAK","UTOC"}
    for x in d["packages"]:
        if end and time.monotonic()>end:left+=1;continue
        try:pack=inside.PACKS[x["kind"]](root/x["path"])
        except (ValueError,OSError) as e:closed.append({"package":x["path"],"why":str(e)[:300]});continue
        unreal=x["kind"] in ("PAK","UTOC");shut={r["path"].replace("\\","/") for r in pack.rows if r["problem"]=="unsupported"} if unreal else ()
        rows=[{"path":r["path"].replace("\\","/")} for r in pack.rows if (not r["problem"] or unreal and r["problem"]=="unsupported") and _fits(what,r["path"]) and (not r["problem"] or assets.called(r["path"])[0]==what or r["path"].replace("\\","/").casefold() in want)];x["files"]=len(rows)
        if not rows:continue
        _,_,subjects,mine,chosen,_=graphics._wish(d["wish"],rows);named=[r["path"] for r in rows if r["path"].casefold() in want];first=lambda n:(n.startswith("Engine/"),n);mine=named if want else sorted((r["path"] for r in mine),key=first);guessed=0;nothing=[]  # what every game of Unreal brings comes last
        if unreal and mine and not want:
            mine,guessed=_classed(pack,root/x["path"],what,mine,end)
            # Words that fit only other things are no words for this: all files of the kind are shown.
            if not mine and chosen and not end:mine,guessed=_classed(pack,root/x["path"],what,sorted((r["path"] for r in rows),key=first),end);chosen=False;nothing=subjects["only"];subjects={"only":[],"not":[]}
        if d["way"]=="larger" and subjects.get("not_found"):lost=subjects["not_found"];continue
        sealed=[n for n in mine if n in shut];mine=[n for n in mine if n not in shut] or mine
        # What can be written goes before what can only be read, then the words of the wish, then the number of files.
        rank=(x["kind"] in writes,chosen or bool(want),len(sealed)<len(mine) or not sealed,len(mine))
        if mine and (best is None or rank>best[0]):best=(rank,x,mine,chosen or bool(want),subjects,sealed,guessed,nothing)
    if best is None:
        why="None of the packages holds a file with a name that fits"
        if lost:why="No texture of this game has a name with: "+", ".join(lost)
        d["not_possible"].append({"what":d["what"],"why":why,"instead":["Use other words, or none for all files"]+([closed[0]["why"]] if closed else [])});_step(d,"find","no",why=why,closed=closed[:10]);return False
    _,x,mine,chosen,subjects,sealed,guessed,nothing=best;found={"package":x["path"],"kind":x["kind"],"files":len(mine),"by_words":chosen,"subjects":subjects,"such_as":mine[:5],**({"words_without_a_file":nothing} if nothing else {}),**({"only_by_name":guessed} if guessed else {}),**({"packed_with_oodle":len(sealed)} if sealed else {})}
    if sealed and len(sealed)==len(mine):d["not_possible"].append({"what":what,**OODLE});_step(d,"find","no",**found,why=OODLE["why"]);d["package"]=x;return False
    _step(d,"find","done",**found,**({"left":left} if left else {}),**({"closed":closed[:10]} if closed else {}));d["package"]=x;d["files"]=mine if len(mine)<=MOST_TAKEN else [];d["shown"]=mine[:MOST_SHOWN];return True
def _beside(d,root):
    """Packages of the same kind that hold the other half: pictures for models, models for pictures."""
    return [root/x["path"] for x in d["packages"] if x["kind"]==d["package"]["kind"] and x["path"]!=d["package"]["path"]][:MOST_BESIDE]
def _take(d,root,folder):
    d["not_possible"]=[x for x in d["not_possible"] if x["what"]!=d["what"]];edit=folder/"edit";edit.mkdir(exist_ok=True);d["taken"]=[];bad=[];form="png" if d["what"]=="texture" else "glb"
    for i,n in enumerate(d["files"],1):
        to=edit/f"{i:02}";to.mkdir(exist_ok=True)
        for old in to.iterdir():old.unlink()  # of a run that was cut off: nobody was asked to work on it yet
        try:r=rework.picture(root/d["package"]["path"],n,to,form,authorized=True,beside=[] if form=="png" else _beside(d,root),**(d.get("told",{}) if form=="glb" and _small(d) else {}))
        except (ValueError,OSError) as e:bad.append({"path":n,"why":str(e)[:300]});continue
        d["taken"].append({"path":n,"file":Path(r["path"]).relative_to(folder).as_posix(),"sha256":r["sha256"]})
    _step(d,"take","done" if d["taken"] and not bad else "part" if d["taken"] else "no",files=[{k:t[k] for k in ("path","file")} for t in d["taken"]],**({"failed":bad} if bad else {}))
    if not d["taken"]:d["not_possible"].append({"what":d["what"],"why":bad[0]["why"],"instead":["Build that program, then ask for the next step again","A texture of this game needs no such program"] if bad[0]["why"]==unreal_models.MISSING else ["Choose another file with --pick"]+(["Say the version of Unreal with --engine, such as 5.1"] if "Which version" in bad[0]["why"] else [])})
    return bool(d["taken"])
def _changed(d,folder):
    out={}
    for t in d["taken"]:
        p=folder/t["file"]
        if p.is_file() and not is_link(p) and stream_hash(p)["sha256"]!=t["sha256"]:out[t["path"]]=p
    return out
def _small(d):return d["package"]["kind"] in ("PAK","UTOC")
def _by_loader(d):
    """A .vbf has tens of gigabytes, and a loader of the game's players reads open files before it. So only the changed files are made."""
    return d["package"]["kind"]=="VBF"
def _lies(d,root,deep=5):
    """Where the person put the open files, found by their paths and hashes: no folder of a loader is taken for granted. A loader may leave out the first folder of the path."""
    files=d["result"]["open_files"];todo=[(root,0)];seen=0
    while todo:
        at,n=todo.pop();seen+=1
        for cut in range(3):
            short=[x["path"].split("/",cut)[-1] for x in files]
            if all((at/s).is_file() and stream_hash(at/s)["sha256"]==x["sha256"] for s,x in zip(short,files)):return at
        if n<deep and seen<20_000:
            try:todo+=[(p,n+1) for p in at.iterdir() if p.is_dir() and not is_link(p)]
            except OSError:pass
    return None
def _loose(d,root):
    """Skyrim takes a file that lies open in its folder Data before the one in an archive. So nothing of the game is replaced, and going back means deleting. Other games of this family need settings for that."""
    p=Path(d["package"]["path"]);return d["package"]["kind"]=="BSA" and p.parent.name.casefold()=="data" and any((root/p.parent/n).is_file() for n in ("Skyrim.esm","skyrim.esm"))
def _open_files(d,root,folder):
    """The changed files out of the new package, laid out as in the game. Their place is taken by another mod when a file lies there already: that one is kept first."""
    out=folder/"mod"/"Data";pack=inside.PACKS["BSA"](Path(d["result"]["package"]));want={x["path"].replace("\\","/") for x in load_object(Path(d["result"]["receipt"]),64*MIB)["changed"]};at=root/Path(d["package"]["path"]).parent;got=[]
    for r in pack.rows:
        p,odd=inside._clean(r["path"])
        if r["path"].replace("\\","/") not in want:continue
        if odd:return False
        b=b"".join(pack.pieces(r));to=out/p;to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(b);old=at/p;got.append({"path":p,"sha256":hashlib.sha256(b).hexdigest()})
        if old.is_file() and not is_link(old):keep=folder/"original"/"Data"/p;keep.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(old,keep);got[-1]["was_there"]=True
    d["result"]["open_files"]=got;return bool(got)
def _there(d,root):
    """Whether the result lies in the game, by its hash."""
    if _by_loader(d):return _lies(d,root) is not None
    if files:=d["result"].get("open_files"):at=root/Path(d["package"]["path"]).parent;return all((at/x["path"]).is_file() and stream_hash(at/x["path"])["sha256"]==x["sha256"] for x in files)
    p=_place(d,root);return all((p.parent/n).is_file() and stream_hash(p.parent/n)["sha256"]==sha for n,sha in ((p.name,d["result"]["sha256"]),*((x["name"],x["sha256"]) for x in load_object(Path(d["result"]["receipt"]),64*MIB)["to"].get("with",()))))
def _with(receipt):return [x["name"] for x in load_object(Path(receipt),64*MIB)["to"].get("with",())]  # a container of Unreal is three files
def _place(d,root):
    """Where the result belongs in the game. A small package of Unreal stands beside the one that it goes before."""
    p=root/d["package"]["path"];return p.with_name(Path(d["result"]["package"]).name) if _small(d) else p
def go(folder,*,pick=(),authorized=False,device="auto",engine=None,names=None):
    """Goes on until a person is needed, the case is done, or it cannot be done."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder).absolute();d=load(folder);root=Path(d["game"]);state=lambda n:next((s["state"] for s in d["steps"] if s["step"]==n),"done")
    if engine or names:d["told"]={**d.get("told",{}),**({"engine":engine} if engine else {}),**({"names":str(Path(names).absolute())} if names else {})}
    if pick and state("find") not in ("waiting","no") and state("take") in ("waiting","no"):_step(d,"find","waiting");_step(d,"take","waiting");d["not_possible"]=[x for x in d["not_possible"] if x["what"]!=d["what"]]
    elif pick and state("take") not in ("waiting","no"):raise ValueError("The files of this case were already taken out. Start a new case for other files")
    for s in d["steps"]:
        n=s["step"]
        if s["state"] in ("done","part"):continue
        if s["state"]=="no" and n not in ("find","take"):break  # what stopped these two may be there by now: a program, or another file
        try:
            if n=="find" and not _find(d,root,pick):break
            if n=="take" and (not d["files"] or not _take(d,root,folder)):break
            if n=="change":
                if not (new:=_changed(d,folder)):break
                _step(d,n,"done",files=sorted(new))
            if n=="plan" and not _plan(d,root,folder):break
            if n=="keep":_keep(d,root,folder)
            if n=="make" and not _make(d,root,folder,device):break
            if n=="install":
                if not _there(d,root):break
                _step(d,n,"done",seen_by="the hash of each file in the game")
            if n in ("see","learn"):break
        finally:_save(folder,d)
    return brief(d)
def _plan(d,root,folder):
    pack=root/d["package"]["path"];put=_changed(d,folder) if d["way"]=="edit" else {}
    if d["way"]=="edit" and _small(d):_step(d,"plan","done",small_package=True,files=len(put));return True
    work=folder/"work"
    if work.exists():
        # A case that was cut off between the plan and its note: what the plan says still holds.
        try:r=graphics.show(work)
        except ValueError:raise ValueError("The folder work of this case is damaged. Start a new case") from None
    else:r=graphics.plan(pack,d["wish"],work,beside=_beside(d,root),put=put or None,authorized=True,loose=_by_loader(d))
    if r["feasible"]=="no":
        f=r["steps"][4]["found"];d["not_possible"].append({"what":"plan","why":f["why"],"instead":f["instead"]});_step(d,"plan","no",**f);return False
    _step(d,"plan","done",textures=r["textures"],given=len(r.get("given",[])),how_sure=r["how_sure"],left_out=r["left_out"][:6]);return True
def _keep(d,root,folder):
    """A copy of the old package in the case, so that going back never hangs on the person."""
    if _small(d) or _loose(d,root) or _by_loader(d):_step(d,"keep","done",why="The result lies beside the package of the game, which is not replaced");return
    pack=root/d["package"]["path"];size=pack.stat().st_size;sha=stream_hash(pack)["sha256"];to=folder/"original"/pack.name
    if shutil.disk_usage(folder).free<3*size+256*MIB:_step(d,"keep","part",why="Too little room on this disk for a copy. Copy the package yourself before it is replaced",sha256=sha);return
    to.parent.mkdir(exist_ok=True)
    if not to.is_file() or stream_hash(to)["sha256"]!=sha:
        t=to.with_name(to.name+".new");shutil.copyfile(pack,t)
        if stream_hash(t)["sha256"]!=sha:t.unlink();raise ValueError("The copy of the original is not the same. Try again")
        t.replace(to)
    d["kept"]=to.relative_to(folder).as_posix();_step(d,"keep","done",file=d["kept"],sha256=sha)
def _make(d,root,folder,device):
    if d["way"]=="edit" and _small(d):
        kind=d["package"]["kind"];out=folder/"result";out.mkdir(exist_ok=True);out=out/("ReverseForge_P."+kind.lower())
        if out.exists():raise ValueError("The folder result of this case already holds a package without a note. Start a new case")
        r=rework.patch(root/d["package"]["path"],out,_changed(d,folder),authorized=True);fine=rework.again(Path(r["receipt"]))["result"];d["result"]={"package":str(out),"sha256":r["to"]["sha256"],"receipt":r["receipt"],"with":_with(r["receipt"])}
    else:
        r=graphics.run(folder/"work",authorized=True,device=device);last={s["step"]:s for s in r["steps"]};fine=last["check"]["state"]=="done"
        if "result" not in r:_step(d,"make","waiting",why=last["change"]["state"]);return False
        d["result"]={"package":r["result"]["package"],"sha256":last["rebuild"]["found"]["sha256"],"receipt":r["result"]["receipt"],"with":_with(r["result"]["receipt"]),**({"open_files":r["result"]["open_files"]} if "open_files" in r["result"] else {})}
        if r["failed"]:d["result"]["failed"]=r["failed"][:10]
        if fine and _loose(d,root) and not _open_files(d,root,folder):d["result"].pop("open_files",None);_step(d,"make","no");d["not_possible"].append({"what":"path","why":"A file of this package has a path that is not written outside of it","instead":["pack-edit makes a whole new package"]});return False
    _step(d,"make","done" if fine else "no",file=Path(d["result"]["package"]).name,sha256=d["result"]["sha256"],**({"failed":d["result"]["failed"]} if d["result"].get("failed") else {}))
    if not fine:d["not_possible"].append({"what":"check","why":"The check of the new package failed, so it is not offered","instead":["Start a new case"]})
    return fine
def tell(folder,seen,*,note=None):
    """What the person saw in the game: True, or False with what went wrong. Kept in the case; the memory gets only the kind of the package and the outcome."""
    folder=Path(folder).absolute();d=load(folder);steps={s["step"]:s for s in d["steps"]}
    if steps.get("see",{}).get("state")!="waiting" or steps["install"]["state"]!="done":raise ValueError("There is nothing to tell yet: the result has to lie in the game first. specialist-go looks whether it does")
    if type(seen) is not bool or note is not None and (not isinstance(note,str) or len(note)>500 or not note.isprintable()):raise ValueError("Say yes or no, and a note of at most 500 letters")
    _step(d,"see","done" if seen else "no",by="what the person said",**({"note":note} if note else {}))
    try:memory.ran(tool="game",job="enlarge" if d["way"]=="larger" else "change",size=d["package"]["size"],settings={"what":d["what"],"engine":d["engine"]},state="done" if seen else "failed",format=d["package"]["kind"],why=None if seen else "The person did not see the change in the game");_step(d,"learn","done",kept="the kind of the package and the outcome, without a name")
    except (ValueError,OSError):_step(d,"learn","no")
    _save(folder,d);return brief(d)
def _next(d):
    """The one next step in plain words, for a person who knows none of the tools."""
    if d["way"]=="no":
        x=d["not_possible"][0];return {"step":"advise","who":"person","say":"O motor não faz isso neste jogo. O motivo e o que as pessoas usam no lugar estão em not_possible e em tools.","why":x["why"]}
    s=next((s for s in d["steps"] if s["state"] in ("waiting","no")),None);root=Path(d["game"]);old=f"Para voltar: feche o jogo e ponha de volta a cópia que está em {d['kept']}, na pasta deste caso." if d.get("kept") else "Para voltar: feche o jogo e apague o pacote novo." if d.get("result") and _small(d) else "Para voltar: feche o jogo e ponha de volta a cópia que você guardou."
    if (files:=(d.get("result") or {}).get("open_files")) and _by_loader(d):
        old="Para voltar: feche o jogo e apague só os arquivos que você copiou, os de result.open_files. Se algum já estava lá, de outro mod, ponha de volta a sua cópia dele."
    elif files:
        old="Para voltar: feche o jogo e apague só os arquivos que você copiou, os de result.open_files."+(" Os que já estavam lá, de outro mod, estão guardados em original, na pasta deste caso: ponha-os de volta." if any(x.get("was_there") for x in files) else "")
    if s is None:return {"step":None,"who":None,"say":"Pronto: a mudança foi vista no jogo. "+old}
    n=s["step"]
    if s["state"]=="no" and n=="see":return {"step":"see","who":"person","say":"A mudança não apareceu, ou deu problema. "+old+" Depois comece outro caso, com menos arquivos, para achar a causa."}
    if s["state"]=="no":x=d["not_possible"][-1];return {"step":n,"who":"person","say":"Este caminho parou aqui. Veja o motivo e as alternativas em not_possible.","why":x["why"]}
    if n=="take" and d.get("shown") and not d["files"]:return {"step":"take","who":"person","say":"Há arquivos demais para escolher sozinho. Diga qual você quer mudar, com --pick e o caminho dele.","choose_from":d["shown"],"command":"reverseforge specialist-go PASTA --pick CAMINHO --authorized"}
    if n=="change":return {"step":n,"who":"person","say":("Abra a imagem em um editor, mude e salve no mesmo arquivo PNG." if d["what"]=="texture" else "Abra o arquivo no Blender (Arquivo, Importar, glTF), mude e exporte por cima do mesmo arquivo, em glTF binário (.glb). Não troque os nomes dos objetos.")+" Não precisa mudar todos.","files":[t["file"] for t in d["taken"]],"then":"reverseforge specialist-go PASTA --authorized"}
    if n=="install":
        if files and _by_loader(d):return {"step":n,"who":"person","say":"Este jogo precisa de um carregador de arquivos soltos, como o External File Loader dos jogadores de FINAL FANTASY XII. Instale-o pela página dele, se ainda não tiver. Feche o jogo e copie o que está em work/result/open, na pasta deste caso, com todas as pastas, para a pasta de onde o carregador lê: a página dele diz qual é. Se o Windows perguntar se troca um arquivo, guarde antes uma cópia do antigo.","from":"work/result/open","back":old,"without_a_loader":"pack-edit grava um pacote inteiro, do tamanho do original. Isso ainda não foi visto funcionar no jogo","then":"reverseforge specialist-go PASTA --authorized"}
        if files:return {"step":n,"who":"person","say":f"Feche o jogo. Copie a pasta Data que está em mod, na pasta deste caso, para dentro de {(root/d['package']['path']).parent.parent}. O Windows vai dizer que a pasta já existe: aceite juntar."+(" Alguns arquivos são de outro mod e serão trocados; eles já estão guardados." if any(x.get("was_there") for x in files) else " Se ele perguntar se troca algum arquivo, cancele e avise."),"from":"mod/Data","back":old,"then":"reverseforge specialist-go PASTA --authorized"}
        p=_place(d,root);more=d["result"]["with"]
        return {"step":n,"who":"person","say":f"Feche o jogo. Copie {Path(d['result']['package']).name}"+(" e os arquivos "+", ".join(more) if more else "")+f" para a pasta {p.parent}"+("." if _small(d) else ", no lugar do antigo."),"from":str(Path(d["result"]["package"]).parent),"back":old,"then":"reverseforge specialist-go PASTA --authorized"}
    if n=="see":return {"step":n,"who":"person","say":"Abra o jogo e vá a um lugar onde a mudança deve aparecer. Depois diga se apareceu.","then":"reverseforge specialist-tell PASTA yes, ou no"}
    return {"step":n,"who":"engine","say":f"{TITLE[n]}: o motor faz sozinho.","then":"reverseforge specialist-go PASTA --authorized"}
def brief(d):
    return {"kind":"specialist-case","wish":d["wish"],"way":d["way"],"engine":d["engine"],"next":_next(d),"steps":[{"step":s["step"],"title":TITLE[s["step"]],"who":s["who"],"state":s["state"],**({"found":s["found"]} if "found" in s else {})} for s in d["steps"]],"not_possible":d["not_possible"],**({"result":d["result"]} if "result" in d else {})}
def show(folder):return brief(load(folder))
