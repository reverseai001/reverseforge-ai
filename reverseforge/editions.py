"""Editions of one game that share a name and a site, but not their mods: Skyrim (2011), Special Edition, its versions from 1.6 on, and VR; Fallout 4 before and after 1.10.980, and VR.

What a mod says about its edition is read from its files (the header of a plugin, of an archive, the version data of a library of SKSE) and from words.
A word is never enough to say that a mod does not work. The game is not updated and nothing is run.

Formats: a plugin of the Special Edition has form version 44 and one of 2011 has 43; its header can be 1.71 since the game 1.6.1130, for more records;
an archive BSA has version 105 in the Special Edition and 104 before. The form version only tells which editor saved the file last."""
import re
import struct
import tempfile
import zipfile
from pathlib import Path,PurePosixPath
from .largefiles import MIB

NAMES={"skyrimse.exe":("skyrim","se"),"skyrimvr.exe":("skyrim","vr"),"tesv.exe":("skyrim","le"),"fallout4.exe":("fallout4","og"),"fallout4vr.exe":("fallout4","vr")}
SINCE={"skyrim":((1,6),"ae"),"fallout4":((1,10,980),"ng")}  # the same program, with a version from which old libraries stop
WORDS={"skyrim":{"vr":r"\bVR\b|SkyrimVR|\b1[.-]4[.-]15\b","ae":r"\bAE\b|Anniversary Edition|\b1[.-]6[.-](?:3[1-5]\d|6[2-7]\d|1130|117\d)\b","se":r"\bS?SE\b|Special Edition|\b1[.-]5[.-](?:[3-9]|[1-9]\d)\b","le":r"\bLE\b|Oldrim|Legendary Edition|\b1[.-]9[.-]32\b"},
       "fallout4":{"vr":r"\bVR\b|Fallout4VR","ng":r"\bNG\b|Next[- ]?Gen|\b1[.-]10[.-]98\d\b","og":r"\bOG\b|\b1[.-]10[.-]163\b"}}
SITES={"skyrim":{"skyrim":"le"},"fallout4":{}}
PLUGIN=(".esp",".esm",".esl");MOST=60;MOST_DLL=64*MIB
_ESL="backportedeslsupport.dll"

def _numbers(v):return tuple(int(x) for x in re.findall(r"\d+",v or "")[:3])
def of(d):
    """The edition of a linked game: {game, edition, version}, or None for a game without editions. edition is None when its version is not known."""
    from . import games
    v=games.version(d);exe=(d["profile"] or {}).get("exe") or d["exe"] or "";game,edition=NAMES.get(PurePosixPath(exe.replace("\\","/")).name.casefold(),(None,None))
    if not game:return None
    now=v["version"] if v["certainty"]=="person" else next((x["value"] for x in v["rows"] if x["source"]=="program" and x["what"]=="version"),None) or v["version"]
    if edition in ("se","og"):n=_numbers(now);edition=None if len(n)<2 else SINCE[game][1] if n>=SINCE[game][0] else edition
    return {"game":game,"edition":edition,"version":".".join(map(str,_numbers(now))) or None}

def named(game,text):
    """Editions that a text names. Short names count only in capital letters, and not in a text that is all in capitals."""
    text=(text or "").replace("_"," ");loud=text.isupper();return [k for k,p in WORDS[game].items() if re.search(p,re.sub(r"\b(?:SE|LE|AE|OG|NG)\b"," ",text) if loud else text)]
def _agrees(own,said):
    if own is None or not said:return None
    if own in said:return True
    return None if own=="ae" and "se" in said or own=="vr" and "se" in said else False  # SE is also the name of the game and of its site

def _plugin(f):
    """Form version, header version and the masters of a plugin. Nothing else of it is read."""
    from .modinventory import masters_in
    head=f.read(24)
    if len(head)<24 or head[:4]!=b"TES4" or head[20:24]==b"HEDR":raise ValueError("Not a plugin of these games")
    body=f.read(min(struct.unpack_from("<I",head,4)[0],MIB));return {"form":struct.unpack_from("<H",head,20)[0],"header":round(struct.unpack_from("<f",body,6)[0],2) if body[:4]==b"HEDR" and len(body)>=18 else None,"masters":masters_in(body)}
def _files(path):
    """(name, size, open) of the files of a mod."""
    path=Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if not i.is_dir():yield i.filename,i.file_size,lambda i=i:z.open(i)
    else:yield path.name,path.stat().st_size,lambda:path.open("rb")
def read(path,runtime=None,store="steam",library="unknown"):
    """What the files of a mod say: plugins, archives and libraries of SKSE. chooser: the mod asks what to install, so not all of it goes to the game."""
    from .skse_plugin import inspect
    out={"plugins":[],"archives":[],"libraries":[],"chooser":False}
    try:
        with tempfile.TemporaryDirectory(prefix="rf-ed-") as t:
            for name,size,start in _files(path):
                low=name.casefold();end=PurePosixPath(low).suffix;out["chooser"]|=low.endswith("fomod/moduleconfig.xml")
                try:
                    if end in PLUGIN and len(out["plugins"])<MOST:
                        with start() as f:out["plugins"].append({"name":name,**_plugin(f)})
                    elif end==".bsa" and len(out["archives"])<MOST:
                        with start() as f:h=f.read(8)
                        if len(h)==8 and h[:4]==b"BSA\0":out["archives"].append({"name":name,"version":struct.unpack_from("<I",h,4)[0]})
                    elif end==".dll" and size<=MOST_DLL and len(out["libraries"])<MOST:
                        p=Path(t)/"x.dll"
                        with start() as f:p.write_bytes(f.read(MOST_DLL+1))
                        r=inspect(p,authorized=True,runtime=runtime,store=store,address_library=library)
                        if any(r["exports"].values()):out["libraries"].append({"name":name,"title":(r["declared"] or {}).get("name") or PurePosixPath(name).name,"query":r["exports"]["SKSEPlugin_Query"],"status":r["status"],"reasons":r["reasons"],"unknown":r["unknown"]})
                except (OSError,ValueError,RuntimeError,NotImplementedError,struct.error):continue  # a damaged file says nothing
    except (OSError,ValueError,zipfile.BadZipFile,RuntimeError,NotImplementedError):pass
    return out

def _libraries(own,rows,chooser):
    """One answer for each library. A mod can bring one copy for each edition: one that fits is enough."""
    copies={}
    for r in rows:copies.setdefault(PurePosixPath(r["name"].casefold()).name,[]).append(r)
    for same in copies.values():
        best=min(same,key=lambda r:("declared_compatible","unknown","declared_incompatible","inspected").index(r["status"]));n=_numbers(own["version"]);says="library";fits=None;why=best["unknown"]
        if own["edition"]=="le" or not n:says="library_other" if own["edition"]=="le" else "library";why=[] if own["edition"]=="le" else ["no_runtime"]
        elif n<(1,6,317):says="library" if any(r["query"] for r in same) else "library_new"  # SKSE before 1.6 looks for another function
        elif best["status"]=="declared_compatible":fits=True;why=[]
        elif best["status"]=="declared_incompatible":fits=None if chooser else False;why=best["reasons"]
        yield {"of":"library","says":says,"fits":fits,"agrees":False if says!="library" or best["status"]=="declared_incompatible" else True if fits else None,"state":"declared" if best["status"].startswith("declared") else "inferred","mod":best["title"],"files":[best["name"]],"count":len(same),"reasons":why}

def rows(own,data,*,words="",url="",support=False):
    """Rows for compat: what each part of a mod says about the edition. support: the game can load the newer plugins."""
    out=[];add=lambda of,says,fits,agrees,**more:out.append({"of":of,"says":says,"fits":fits,"agrees":agrees,"state":"inferred",**more});ed=own["edition"];many=lambda v:{"mod":PurePosixPath(v[0]["name"]).name,"files":[x["name"] for x in v[:10]],"count":len(v)}
    if data and own["game"]=="skyrim" and ed:
        new=ed!="le";old=[p for p in data["plugins"] if p["form"]<44];fresh=[p for p in data["plugins"] if p["form"]>=44];big=[p for p in data["plugins"] if (p["header"] or 0)>1.705]
        if old and new:add("plugin","form_43",None,False,**many(old))
        if fresh:add("plugin","form_44",True if new else None,new,**many(fresh))
        if big and new and (ed=="vr" or _numbers(own["version"])<(1,6,1130)) and _numbers(own["version"]):add("plugin","header_171",None if support or ed=="vr" or data["chooser"] else False,None if support else False,support=support,**many(big))
        a104=[a for a in data["archives"] if a["version"]==104];a105=[a for a in data["archives"] if a["version"]==105]
        if a104 and new:add("archive","bsa_104",None,False,**many(a104))
        if a105:add("archive","bsa_105",True if new else None if data["chooser"] else False,new,**many(a105))
        out+=_libraries(own,data["libraries"],data["chooser"])
    said=named(own["game"],words)
    if said:out.append({"of":"words","says":"words" if data is None else "name","fits":None,"agrees":_agrees(ed,said),"state":"declared" if data is None else "inferred","named":said})  # the name of a file can be of anybody
    m=re.match(r"https://(?:www\.)?nexusmods\.com/([a-z0-9]+)/",url or "");place=SITES[own["game"]].get(m[1]) if m else None
    if m and own["game"]=="skyrim" and m[1] in ("skyrim","skyrimspecialedition") and ed:
        if (place=="le")!=(ed=="le"):out.append({"of":"site","says":"site","fits":None,"agrees":False,"state":"declared","named":["le" if place else "se"]})
    return [{"what":"edition","ours":own,**r} for r in out]
