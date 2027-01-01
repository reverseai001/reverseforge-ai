"""Models of Unreal Engine 4 and 5 as .glb, read by CUE4Parse (https://github.com/FabianFG/CUE4Parse, Apache-2.0) in a program of its own (tools/unreal-models), when the owner of this
computer built it. Nothing for it comes with ReverseForge, and nothing is downloaded.

Most published games leave the names of the properties out of their files, so a list of them (.usmap) is needed. marauder (https://github.com/anantoni/marauder, MIT) reads it out of the
program file of the game, which is never started and into which nothing is injected. The list is of one version of one game: it stays on this computer, under the hash of that program.
A game whose program file tells nothing is tried with the list of another game on this computer, of the same version of Unreal or of one whose differences were measured (uenames.py).

What comes back is held against what Unreal itself wrote into the asset: the number of triangles and the box around the model. If one does not agree, no file is given out.
uemesh.py numbers its vertices and puts a changed one back. An encrypted package stays closed."""
import hashlib
import importlib.util
import json
import mmap
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from . import gltf,ueanim,ueskin
from .largefiles import MIB,stream_hash

MARAUDER="1.0.0";WAIT=900;MOST=1024*MIB;KEEP=24
MISSING="Models of Unreal are read by a program that is not on this computer: tools/unreal-models of ReverseForge, built with .NET 10. docs/PACOTES.md says how"
NO_LIST=f"This game leaves the names of its properties out. They can be read from its program file when marauder is installed: pip install marauder=={MARAUDER}"
_BUILD=re.compile(rb"\+\+UE([45])\+Release-\1\.(\d{1,2})(?!\d)")
def _home():
    from .diagnostics import home
    return home()
def here():
    """The built program, or None."""
    told=os.environ.get("REVERSEFORGE_UNREAL_MODELS");p=Path(told) if told else _home()/"tools/unreal-models/unreal-models.dll"
    return p if p.is_absolute() and p.is_file() else None
def _command(tool):
    net=shutil.which("dotnet")
    if net is None:raise ValueError("The program that reads models of Unreal needs .NET 10, and dotnet is not on this computer")
    return [net,str(tool)]
def _marauder():
    from .needs import engine_python
    return [engine_python(),"-m","usmap_generator"] if importlib.util.find_spec("usmap_generator") else None
def _run(cmd,**env):
    keep={k:v for k,v in os.environ.items() if k not in ("REVERSEFORGE_OODLE","UE_OODLE_LIB")}
    try:return subprocess.run(cmd,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=WAIT,env={**keep,**env},**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}))
    except subprocess.TimeoutExpired as e:raise ValueError("A program that reads files of Unreal did not end in time") from e
    except OSError as e:raise ValueError("A program that reads files of Unreal could not be started") from e

def paks(container):
    """The folder Paks of the game that this container lies in, or the folder of the container."""
    p=Path(container).absolute();return next((x for x in p.parents if x.name.casefold()=="paks"),p.parent)
def program(container):
    """The program file of the game of a container (<Project>/Binaries/Win64/*-Shipping.exe), or None."""
    p=paks(container)
    if p.name.casefold()!="paks" or p.parent.name.casefold()!="content":return None
    found=sorted(x for d in ("Win64","WinGDK") if (f:=p.parents[1]/"Binaries"/d).is_dir() for x in f.glob("*.exe") if x.is_file() and re.search(r"(?i)-(win64|wingdk)-shipping\.exe$",x.name))
    return found[0] if len(found)==1 else None
def version(exe):
    """'5.1' of a program file, by the mark that the build of Unreal leaves in it, or None. Studios that build the engine under a name of their own have none."""
    with open(exe,"rb") as f:
        if not os.fstat(f.fileno()).st_size:return None
        with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
            hit=_BUILD.search(m)
            if hit:return f"{int(hit[1])}.{int(hit[2])}"
            hit=re.search(rb"\+\0\+\0U\0E\0([45])\0\+\0R\0e\0l\0e\0a\0s\0e\0-\0[45]\0\.\0(\d)\0(?:(\d)\0)?",m)
            return f"{hit[1].decode()}.{(hit[2]+(hit[3] or b'')).decode()}" if hit else None
def names(exe,folder=None):
    """(the .usmap of this program file, what is known of it). Made once by marauder and then kept; None when marauder is not there."""
    exe=Path(exe);keep=_home()/"unreal-names";mark=stream_hash(exe)["sha256"];at=keep/(mark+".usmap");note=keep/(mark+".json")
    if at.is_file() and note.is_file():
        try:return at,json.loads(note.read_text(encoding="utf-8"))
        except ValueError:pass
    cmd=_marauder()
    if cmd is None:return None,None
    keep.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=keep) as t:
        r=_run([*cmd,"generate",str(exe),*(["--paks",str(folder)] if folder else []),"-q","-o",str(Path(t)/"n.usmap"),"--report",str(Path(t)/"n.json")],UE_OODLE_LIB="none")  # else it would load a library out of the folder of the game
        if r.returncode or not (Path(t)/"n.usmap").is_file():raise ValueError("marauder found no list of properties in the program file of this game: "+" ".join((r.stderr or r.stdout).split())[-300:])
        try:d=json.loads((Path(t)/"n.json").read_text(encoding="utf-8"))
        except (OSError,ValueError):d={}
        said={"engine":d["engineVersion"] if re.fullmatch(r"[45]\.\d{1,2}",str(d.get("engineVersion"))) else None,"by":"marauder"}
        n=Path(t)/"kept.json";n.write_text(json.dumps(said)+"\n",encoding="utf-8",newline="\n");(Path(t)/"n.usmap").replace(at);n.replace(note)
    for old in sorted(keep.glob("*.usmap"),key=lambda p:p.stat().st_mtime,reverse=True)[KEEP:]:old.unlink(missing_ok=True);old.with_suffix(".json").unlink(missing_ok=True)
    return at,said
def _borrowed(engine):
    """(a list of another game on this computer that fits this version of Unreal, where it is from), the same version first, or None."""
    from . import uenames
    keep=_home()/"unreal-names";known=[]
    for note in sorted(keep.glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True):
        try:theirs=json.loads(note.read_text(encoding="utf-8")).get("engine")
        except (OSError,ValueError,AttributeError):continue
        if theirs and note.with_suffix(".usmap").is_file():known.append((theirs!=engine,theirs,note.with_suffix(".usmap")))
    for other,theirs,p in sorted(known,key=lambda x:x[0]):
        try:b=uenames.fitted(p.read_bytes(),theirs,engine)
        except (OSError,ValueError):continue
        if b is not None:return b,f"from another game of Unreal {theirs} on this computer"+(f", without what {engine} does not have" if other else "")
    return None
def _agrees(b,about):
    """What does not agree between a .glb and the numbers of Unreal: [] when all of it does."""
    m=gltf.read(b);first=(about.get("levels") or [{}])[0];bad=[];n=sum(len(o["faces"]) for o in m);at=[p for o in m for p in o["at"]]
    if first.get("triangles")!=n:bad.append(f"{n} triangles, and Unreal says {first.get('triangles')}")
    box=about.get("bounds")
    if box and at and "bones" not in about:
        # Unreal counts in centimetres with z up; a .glb in metres with y up. The box of a model with bones may be set by hand.
        o,e=([box[k][i]/100 for i in (0,2,1)] for k in ("origin","extent"));room=max(*e,1e-6)*.01
        if any(abs(min(p[i] for p in at)-o[i]+e[i])>room or abs(max(p[i] for p in at)-o[i]-e[i])>room for i in range(3)):bad.append("the size is not the one that Unreal says")
    return bad
def _movement(x,b,engine,source):
    """(.glb, what is in it) of a movement. The keys are read here; the skeleton, the length and a second look at each key come from the other program."""
    about=x["about"]
    if not about or not about.get("bones"):raise ValueError("The skeleton of this movement could not be read: "+str(x["error"] or "it is not in this game, or tools/unreal-models was built before movements were read. Build it again"))
    mine={t["bone"]:t for t in ueanim.read(b)["tracks"]}  # says why, when it is packed in another way
    theirs={t["bone"]:t for t in about.get("keys") or []}
    for bone,t in theirs.items():
        for k in ueanim.KINDS:
            a=mine.get(bone,{}).get(k);c=t[k]
            if a is not None and (len(a)!=len(c) or any(abs(p-q)>1e-3*max(1,abs(p)) for (_,v),w in zip(a,c) for p,q in zip(v,w if k!="rotation" or sum(m*n for m,n in zip(v,w))>=0 else [-n for n in w]))):raise ValueError("The keys of this movement are read differently by the two readers, so it is not given out")
    both=about.get("keys") is not None  # a project may leave out the asset that names its compression, and then only we read the keys
    if both and set(theirs)!=set(mine):raise ValueError("The bones of this movement are read differently by the two readers, so it is not given out")
    out,facts=ueanim.glb(b,x["name"],about);return out,{"movement":x["name"],**facts,"engine":engine,"skeleton":about.get("skeleton"),"names_of_properties":source,"read_by":"ReverseForge, and compared with CUE4Parse key by key" if both else "ReverseForge alone: CUE4Parse reads the skeleton, but not these keys"}
def to_glb(container,name,*,shared=None,engine=None,mappings=None,content=None,_source=None):
    """(.glb, what is in it) of one .uasset with a model, or with a movement when content gives the bytes of it. engine: '5.1', when the program file of the game does not say it. mappings: a .usmap of the person."""
    tool=here()
    if tool is None:raise ValueError(MISSING)
    from . import oodle
    folder=paks(container);exe=program(container);found=None
    source=_source or ("from a file of the person" if mappings else "in the files")
    if mappings is None and exe:
        mappings,found=names(exe,folder)
        if mappings:source="from the program file of the game, by marauder"
    engine=engine or exe and version(exe) or found and found["engine"]
    if not engine:raise ValueError("Which version of Unreal this game was made with is not known. Say it, such as 5.1")
    if not re.fullmatch(r"[45]\.\d{1,2}",engine):raise ValueError("The version of Unreal is written like 4.27 or 5.1")
    if shared is None and str(container).lower().endswith(".utoc") and not (folder/"global.utoc").is_file():raise ValueError("A mod of Unreal 5 needs the file global.utoc of its game. Give it along")
    library=oodle.here()
    with tempfile.TemporaryDirectory() as t:
        r=_run([*_command(tool),str(folder),"--game","GAME_UE"+engine.replace(".","_"),"--container",str(Path(container).absolute()),"--exact",name,"--first","--keys","--out",t,*(["--mappings",str(mappings)] if mappings else []),*(["--global",str(shared)] if shared else [])],**({"REVERSEFORGE_OODLE":str(library)} if library else {}))
        try:d=json.loads((Path(t)/"models.json").read_text(encoding="utf-8"))
        except (OSError,ValueError) as e:raise ValueError("The program that reads models of Unreal failed: "+" ".join((r.stderr or r.stdout).split())[-300:]) from e
        rows=[x for x in d["models"] if x["kind"] in ("StaticMesh","SkeletalMesh") or x["kind"]=="AnimSequence" and content]
        if not rows:
            why=(d["not_read"] or [{}])[0].get("error","")
            if "unversioned" in why:
                if mappings is None and (other:=_borrowed(engine)):
                    (p:=Path(t)/"other.usmap").write_bytes(other[0]);return to_glb(container,name,shared=shared,engine=engine,mappings=p,content=content,_source=other[1])
                raise ValueError(NO_LIST)
            if "Oodle" in why:raise ValueError("This content is packed with Oodle, and ooz is not installed. docs/PACOTES.md says how")
            raise ValueError("This asset could not be read: "+why if why else "This asset holds no model")
        x=rows[0];about=x["about"]
        if x["kind"]=="AnimSequence":return _movement(x,content(),engine,source)
        f=[Path(t)/n for n in x["files"] if n.endswith(".glb")]
        if x["error"] or not f:raise ValueError("This model could not be read: "+str(x["error"] or "no file came out"))
        if f[0].stat().st_size>MOST:raise ValueError("This model is too large")
        b=f[0].read_bytes()
    if bad:=_agrees(b,about):raise ValueError("What came out is not what Unreal wrote into this asset, so it is not given out: "+"; ".join(bad))
    if about.get("bones"):b=ueskin.named(b,about["bones"])
    first=about["levels"][0]
    return b,{"model":x["name"],"kind":x["kind"],"engine":engine,"triangles":first["triangles"],"vertices":first["vertices"],"levels":len(about["levels"]),"materials":about["materials"],**({"bones":len(about["bones"])} if about.get("bones") else {}),"names_of_properties":source,"read_by":"CUE4Parse",
        "scope":"The first level of the model, without its pictures (pack-take --as png takes those). Its triangles and size agree with the numbers of Unreal."}
