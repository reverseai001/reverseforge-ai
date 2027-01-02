"""What a package of a game says itself about its textures. Names are a hint; this is what the game goes by.

    read(package, game=...)      the tables that give shared textures their names back, and the materials of all models
    known(package)               the same from the last reading, while the package has not changed; None when it was never read whole

Two things are read, and nothing of the game is changed or copied:
  tables     a game may keep a texture that several places share once, under a name with hashes, and a list of whose texture it is (the "pool" of a knowledge pack).
             With it the name of the maker is known, and with the name the other maps of the same material. Nothing is guessed from the hashes.
  materials  a model names the texture that it wears, and for what. Where the pack says so ("companions"), the game itself looks for the other maps by the name of that one.
A reading that was stopped is never kept as a whole one. Names of files stay on this computer."""
import json
import os
import time
from collections import Counter,defaultdict
from pathlib import Path
from . import phyre,phyre_mesh,purpose,texture_names,texture_users as users
from .evidence import digest_object,load_object
from .largefiles import MIB

MOST_MODEL=256*MIB;MOST_TABLE=64*MIB;MOST_PAIRS=1_000_000;LEAST_PAIRS=.9;VERSION=1

def _home():
    from .diagnostics import home
    return home()/"texture-proofs"
def _id(package):
    p=Path(package).resolve();s=p.stat();return {"version":VERSION,"package":os.path.normcase(str(p)),"size":s.st_size,"mtime":s.st_mtime_ns}
def _short(path,root):
    """A path in one way of writing, from the folder on that the tables and the models begin with."""
    p=users.plain(path);i=("/"+p).find("/"+root) if root else 0;return p[i:] if i>0 else p
def _written(path,short):
    """The same path with the capitals of its maker: they part the words of a name."""
    p=path.replace("\\","/");i=p.lower().rfind(short);return p[i:i+len(short)] if i>=0 else short
def _pairs(b,root):
    """{name: name} of a table in which a line says what the next one is the answer to."""
    v=[x.strip() for x in b.decode("utf-8","replace").splitlines()];v=[x for x in v if x]
    if len(v)%2 or not v or len(v)>2*MOST_PAIRS:return None
    good=[(a,b) for a,b in zip(v[::2],v[1::2]) if a.lower().endswith((".phyre",".dds")) and b.lower().endswith((".phyre",".dds"))]
    return {_short(a,root):(_short(b,root),a) for a,b in good} if good and len(good)*2>=len(v)*LEAST_PAIRS else None
def tables(pack,d):
    """({name: file}, {name: name of the owner}, {name: as its maker wrote it}, {name of a table: pairs that were read, or why not})"""
    pool=d.get("pool") or {};out={"files":{},"ids":{}};said={};spelled={}
    for what in out:
        if not (name:=pool.get(what)):continue
        rows=[r for r in pack.rows if r["path"].replace("\\","/").rsplit("/",1)[-1].lower()==name and not r["problem"] and r["size"]<=MOST_TABLE]
        if len(rows)!=1:said[name]="not in this package" if not rows else "there are several";continue
        try:t=_pairs(b"".join(pack.pieces(rows[0])),pool.get("root",""))
        except (ValueError,OSError):t=None
        if t is None:said[name]="it has another form than was expected"
        else:
            out[what]={a:b for a,(b,_) in t.items()};said[name]=len(t)
            for a,(_,w) in t.items():spelled.setdefault(a,_written(w,a))
    return out["files"],out["ids"],spelled,said
def _finder(rows,files,ids):
    """Where a texture lies that a model or a table names: in its place, in the shared folder, or with its owner. Only an exact answer is one."""
    def find(name):
        for n in (name,ids.get(name)):
            for x in (n,files.get(n)) if n else ():
                if x in rows:return x
    return find
def _worn(b):
    """(({sampler: texture} of each material), None) of a model, or (None, why)."""
    if b[:4]!=phyre.MAGIC:return None,"it is no file of PhyreEngine"
    try:
        f=phyre.File(b);return (list(phyre_mesh.materials(f).values()) if f.all("PMaterial") else []),None
    except (ValueError,IndexError,OverflowError) as e:return None,str(e)[:120] or type(e).__name__
def read(package,*,game,models=True,say=lambda n,of:None,stop=lambda:False,keep=True):
    """{files: {texture as .dds: {home, material, end, map, why, object}}, read: {counts}, partial}. home: the name that its maker gave it."""
    from . import inside,modpacks,texture_kinds as kinds
    package=Path(package);d=kinds.packs().get(game)
    if d is None:raise ValueError("Unknown knowledge pack: "+", ".join(kinds.packs()))
    ident=_id(package);pack=inside.PACKS[inside.pack_kind(package)](package);root=(d.get("pool") or {}).get("root","");files,ids,spelled,said=tables(pack,d);to={_short(p,root):p for _,p in modpacks._textures(pack,None)};find=_finder(to,files,ids)
    homes=defaultdict(set)
    for name in (*files,*ids):
        if (x:=find(name)) and x!=name:homes[x].add(name)
    clean=(lambda x:texture_names.without_hashes(x)) if d.get("hashed_names") else lambda x:x
    for x in to:
        # A file with hashes in its name is called by its tables. Every other one has its own name too.
        if clean(x)==x or not homes.get(x):homes[x].add(clean(x))
    n=Counter();why=Counter();odd=Counter();use=defaultdict(Counter);wears=defaultdict(dict);began=time.monotonic();partial=False
    if models:
        rows=[r for r in pack.rows if (low:=r["path"].lower()).endswith(".phyre") and not low.endswith((".dds.phyre",".fx.phyre")) and ".fx#" not in low];n["files"]=len(rows)
        for i,r in enumerate(rows):
            if stop():partial=True;break
            say(i,len(rows))
            if r["problem"] or r["size"]>MOST_MODEL:why["damaged in the package" if r["problem"] else "larger than the limit"]+=1;continue
            try:mats,no=_worn(b"".join(pack.pieces(r)))
            except (ValueError,OSError) as e:mats,no=None,str(e)[:120]
            if mats is None:why[no]+=1;continue
            if not mats:n["without_materials"]+=1;continue
            n["models"]+=1;n["materials"]+=len(mats);k=users.kind(r["path"].replace("\\","/"),d)
            for m in mats:
                for slot,t in m.items():
                    if not t.lower().endswith((".dds",".png",".tga",".phyre")):continue
                    n["named"]+=1;x=find(_short(t,root));job=purpose.PHYRE.get(slot)
                    if job is None:odd[slot[:60]]+=1
                    if x is None:n["not_found"]+=1;continue
                    if job:use[x][job]+=1
                    wears[x][r["path"].lower()]=k and k[0]
        say(len(rows),len(rows))
    # Who belongs together: a color is the head of its material, and the other maps go to the color whose names they share the most.
    end_of=lambda h:kinds._end(d,kinds._stem(h)) or "";ends={x:({end_of(h) for h in homes[x]}) for x in to};head=defaultdict(set);base=lambda h:h[:len(h)-len(e)] if (e:=end_of(h)) and h.endswith(e) else h
    for x in to:
        if ends[x]=={""}:
            for h in homes[x]:head[h].add(x)
    out={}
    for x,p in to.items():
        end=next(iter(ends[x])) if len(ends[x])==1 else None;v=sorted({base(h) for h in homes[x]});row={"material":v[0]}
        h=min(homes[x],key=lambda h:(len(h),h))
        if h!=clean(x):row["home"]=spelled.get(h,h)
        if end:
            row["end"]=end;c=Counter(y for b in v for y in head.get(b,()))
            if c:
                most=max(c.values());best=min(y for y,k in c.items() if k==most);row["material"]=min(homes[best]);row["beside"]=True
                if (m:=(d.get("companions") or {}).get(end)) and set(use[best])=={"color"}:row["map"]=m;row["why"]=f"the game looks for it by its name, beside the color that {len(wears[best])} models wear"
        elif end is None:row["mixed"]=True  # its names say different things
        jobs=use.get(x)
        if jobs and len(jobs)==1:
            job=next(iter(jobs))
            if not end or d["endings"].get(end)==job:row["map"]=job;row["why"]=f"{sum(jobs.values())} materials of {len(wears[x])} models use it so"
            else:row["against"]=job;row.pop("map",None)
        elif jobs:row["against"]=sorted(jobs);row.pop("map",None)
        if x in wears and (o:=users.voice(wears[x])):row["object"]=list(o)
        if x in wears:row["models"]=len(wears[x])
        out[p]=row
    with_color={y for y,r in out.items() if r.get("beside")};heads={r["material"] for y,r in out.items() if y in with_color}
    for r in out.values():
        if not r.get("end") and not r.get("mixed") and r["material"] in heads:r["beside"]=True
    got={"schema_version":1,"kind":"texture-proof","id":ident,"game":game,"models_read":bool(models) and not partial,"partial":partial,"files":out,"read":{"tables":said,"textures":len(to),"with_the_name_of_the_maker":sum(homes[x]!={clean(x)} for x in to),"models":n["models"],"files_looked_at":n["files"],"without_materials":n["without_materials"],"not_read":dict(why.most_common(20)),"materials":n["materials"],"textures_named":n["named"],"named_but_not_found":n["not_found"],"samplers_not_known":dict(odd.most_common(40)),"said_by_models":sum("map" in r for r in out.values()),"seconds":round(time.monotonic()-began,1)}}
    if keep and not partial:
        at=_home();at.mkdir(parents=True,exist_ok=True);p=at/(digest_object({k:ident[k] for k in ("package",)})[:24]+".json")
        old=known(package)
        if models or old is None or not old["models_read"]:
            new=p.with_suffix(".new");new.write_text(json.dumps(got,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");os.replace(new,p)
    return got
def known(package,game=None):
    """The last whole reading of this package, if it is still the same file."""
    try:ident=_id(package);p=_home()/(digest_object({"package":ident["package"]})[:24]+".json");d=load_object(p,1024*MIB) if p.is_file() else None
    except (ValueError,OSError):return None
    return d if d and d.get("kind")=="texture-proof" and d.get("id")==ident and not d.get("partial") and game in (None,d.get("game")) else None
def of_folder(folder,game=None):
    """The reading of the package from which this folder of textures was taken (texture-packs take), if there is one."""
    from . import modpacks
    p=Path(folder)/modpacks.SOURCE
    try:n=load_object(p,64*MIB) if p.is_file() else {}
    except (ValueError,OSError):return None
    d=known(n["package"],game) if isinstance(n.get("package"),str) else None;return d
