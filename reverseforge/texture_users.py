"""What a texture shows, from the models that use it: a folder of walls is no answer for a texture that lies elsewhere, but the wall that wears it is.

    look(root, set, sources)     {path of a texture: {"object": (kind, why)}} from the models in folders and packages of the game

A model names its textures, and the knowledge pack of the game or the words of its own path say what the model is. Each model has one voice. A texture that models of
several kinds use (a plain metal on a sword and on a lamp) gets no answer, unless four of five agree, and one model alone is no answer either: measured on eight public
mods, a lone model was wrong in 16 of 38 textures (an effect that borrows a rock or an arrow), two or more in 2 of 32 (docs/BENCHMARK.md, 41). Models are only read."""
import itertools
from collections import Counter,defaultdict
from pathlib import Path
from . import purpose,texture_kinds as kinds,texture_sets as sets
from .evidence import is_link

ENDS=(".nif",".gltf",".glb",".mesh",".phyre");BOXES=(".bsa",".ba2",".archive",".vbf");LEAST=2;AGREE=.8;NAMES=6  # folders of a model that are kept to find its kind

def names(b,end,at=""):
    """The textures that a model names, as paths with / and without the ending of a picture; None when it is no model that can be read. at: its folder, for names that begin there."""
    import json
    from . import cr2w,nif,phyre
    if end==".nif":
        try:all_={t for s in nif.shapes(nif.Nif(b))[0] for t in s.material().get("textures",{}).values()}
        except (ValueError,IndexError):return None
    elif end in (".gltf",".glb"):
        try:
            if end==".glb":
                n=int.from_bytes(b[12:16],"little")
                if b[:4]!=b"glTF" or n>purpose.MOST_TEXT:return None
                b=b[20:20+n]
            all_={at+"/"+u.replace("%20"," ") for i in json.loads(b).get("images",[]) if (u:=i.get("uri","")) and not u.startswith("data:")}
        except (ValueError,AttributeError,TypeError):return None
    elif b[:4] in (phyre.MAGIC,cr2w.MAGIC):
        if (w:=purpose.worn(b)) is None:return None
        all_={t for t,_ in w}
    else:return None
    return {plain(t) for t in all_ if t}
def plain(t):
    """A path in one way of writing: lower case, /, no . or .., and no ending, also not two (.dds.phyre)."""
    out=[]
    for x in t.replace("\\","/").lower().split("/"):
        if x==".." and out:out.pop()
        elif x not in ("",".",".."):out.append(x)
    if out and (n:=next((e for e in (".dds.phyre",".phyre",*purpose.PICTURES,".xbm") if out[-1].endswith(e)),None)):out[-1]=out[-1][:-len(n)]
    return "/".join(out)
def models(source):
    """(path, read) of every model in a folder, with the packages in it, or in one package."""
    from . import inside
    source=Path(source)
    if is_link(source) or not source.exists():raise ValueError("Name folders or packages of the game")
    seen=0
    for p in sorted(source.rglob("*")) if source.is_dir() else (source,):
        seen+=1
        if seen>purpose.MOST_FILES:raise ValueError("This folder holds too many files")
        end=p.suffix.lower()
        if end not in (*ENDS,*BOXES) or is_link(p) or not p.is_file():continue
        if end in BOXES:
            try:pack=inside.PACKS[inside.pack_kind(p)](p)
            except (ValueError,OSError,KeyError):continue
            for r in pack.rows:
                low=r["path"].lower()
                if low.endswith(ENDS) and not low.endswith(".dds.phyre") and not r["problem"] and r["size"]<=purpose.MOST_TEXT:yield r["path"].replace("\\","/"),lambda pack=pack,r=r:b"".join(pack.pieces(r))
        elif not p.name.lower().endswith(".dds.phyre") and p.stat().st_size<=purpose.MOST_TEXT:yield "/".join(p.parts[1:]).replace("\\","/"),p.read_bytes
        elif source.is_file():raise ValueError("Name folders or packages of the game")
def kind(path,pack=None):
    """What a model is, by its path: (kind, why), or None. A pack may say that its folders of models follow the ones of its textures."""
    said=[];p=path
    if pack:
        if m:=pack.get("models"):p="/".join(m[1] if x.lower()==m[0] else x for x in path.split("/"))
        if s:=kinds.by_pack(pack,p)[0].get("object"):said.append(s)
    if s:=kinds.by_words(path).get("object"):said.append(s)
    s=kinds.decide(said);return (s["value"],s["why"]) if s["value"] else None
def users(sources,pack=None,*,say=lambda n:None):
    """({texture as models write it: {model: kind}}, {"models", "unread", "no_kind"})"""
    out=defaultdict(dict);n=Counter()
    for path,read in itertools.islice((x for s in sources for x in models(s)),purpose.MOST_MODELS):
        end="."+path.rsplit(".",1)[-1].lower()
        try:w=names(read(),end,path.rpartition("/")[0])
        except (ValueError,OSError):w=None
        if w is None:n["unread"]+=1;continue
        n["models"]+=1;say(n["models"]);k=kind(path,pack);n["no_kind"]+=k is None
        for t in w:out[t][path.lower()]=(k and k[0])
    return out,{k:n[k] for k in ("models","unread","no_kind")}
def voice(by):
    """One answer from the models that use a texture, or None. Models without a kind count as doubt when they are the most."""
    c=Counter(v for v in by.values() if v);n=sum(c.values())
    if n<LEAST or n*2<len(by):return None
    best,m=c.most_common(1)[0]
    if m<n*AGREE:return None
    one=min((k for k,v in by.items() if v==best),key=lambda k:(len(k),k));return best,f"{m} of {len(by)} models that use it, as "+"/".join(one.split("/")[-NAMES:])
def match(paths,above,used):
    """{path of the set: texture as models write it}. A name that fits two textures, or none, is left out."""
    last=defaultdict(list);out=defaultdict(set)
    for p in paths:f=plain(above+"/"+p);last[f.rsplit("/",1)[-1]].append((f,p))
    for t in used:
        good=[p for f,p in last.get(t.rsplit("/",1)[-1],()) if f==t or f.endswith("/"+t) or t.endswith("/"+f)]
        if len(good)==1:out[good[0]].add(t)
    return out
def look(root,ident,sources,*,game=None,authorized,say=lambda n:None):
    if not authorized:raise ValueError("Explicit authorization required")
    d=sets.load(root,ident);known=kinds.packs()
    with sets.closing(sets._db(root,ident)) as db:paths=[r["path"] for r in db.execute("SELECT path FROM files WHERE looked=1 ORDER BY path")]
    now=game or d.get("game") or kinds.found(d["folder"],paths,known);used,n=users(sources,known.get(now),say=say);out={}
    for p,ts in match(paths,kinds._above(d["folder"]),used).items():
        if v:=voice({m:k for t in ts for m,k in used[t].items()}):out[p]={"object":v}
    return out,{**n,"textures_named":len(used),"answers":len(out)}
