"""What a texture shows, what kind of map it is and what it is made of: three answers, each with how sure it is, who says so and why.

    sort(root, set)                     answers for every texture of a folder (texture_sets), from everything that is known without a model
    correct(root, set, object=...)      the person says it. The same bytes get the same answer later; the same folder of the same game only as a hint
    packs() / bring(file)               knowledge about the files of one game, engine or family of games: paths, endings, names, where a mod goes
    tell(path, ...)                     the same for one path

Who speaks, the strongest first: the person; the same bytes, answered before; the knowledge pack of the game; the materials of the project the models that
use the texture, and a copy of the picture in another size; then words of the path, the other maps of the same material, words that the person gave a meaning by correcting others, and, when it was asked, a model that looks at the picture. Two of the same strength that disagree leave the
answer open, and both are shown. Nothing is forced: an open answer is an answer. A wish of a person is kept for that game and never becomes a rule for all."""
import json
import re
import time
from collections import Counter,defaultdict
from contextlib import closing
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path
from . import memory,purpose,texture_names,texture_proof,texture_sets as sets
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB

OBJECTS=("ground","sky","architecture","walls","vegetation","water","characters","skin","clothes","weapons","creatures","objects","interface","effects","other")
MAPS=("color","normal","roughness","metallic","ao","height","specular","emissive","opacity","subsurface","packed","mask","other")
STUFF=("stone","wood","fabric","metal","skin","hair","leather","glass","sand","earth","water","plant","other")
# A finer word for the material. It belongs to one material each, so it can never say another one than the material itself does.
FINE={"stone":("brick","concrete","plaster","marble","tiles","paving","asphalt","rock","rooftiles","terrazzo","gravel"),"wood":("planks","grain","bark","wicker"),"metal":("plain","painted","plates","corrugated","rust"),"fabric":("cloth","carpet","knit"),"plant":("grass","leaves","moss"),"earth":("soil","mud"),"other":("snow","plastic","paper")}
FINE_OF={w:k for k,v in FINE.items() for w in v}
NAMED={"albedo":("color","albedo"),"diffuse":("color","diffuse"),"basecolor":("color","base color"),"metalness":("metallic",None),"gloss":("roughness","gloss"),"displacement":("height","displacement"),"bump":("height","bump")}  # narrower words for a map
ASKS={"object":OBJECTS,"map":MAPS,"stuff":STUFF};LEVELS=("likely","sure")
# Words of folders and names. A word is a hint; a name with words of two kinds says nothing.
WORDS={"object":{"ground":"ground terrain landscape dirt road floor pavement paving chao terreno mud gravel","sky":"sky skybox skydome cloud clouds sun moon stars ceu nuvem nuvens","architecture":"architecture building buildings house houses roof door doors window windows brick bricks interior castle dungeon dungeons arquitetura","walls":"wall walls parede paredes muro muros","vegetation":"plant plants tree trees grass leaf leaves foliage bush flower flowers bark vegetation planta arvore folha","water":"water river ocean sea lake waterfall agua",
    "characters":"character characters char chars chara npc npcs player hero human personagem personagens","skin":"face faces eye eyes skin hair brow eyebrow eyelash hand hands rosto olho olhos pele cabelo","clothes":"clothes clothing cloth armor armour outfit boots gloves helmet shirt pants roupa roupas armadura","weapons":"weapon weapons wpn gun guns sword swords rifle pistol bow axe dagger spear arma armas espada","creatures":"creature creatures monster monsters enemy enemies beast animal animals dragon criatura monstro",
    "objects":"prop props clutter furniture item items object objects chest crate barrel objeto objetos","interface":"ui hud icon icons menu menus font fonts cursor interface","effects":"effect effects fx vfx smoke fire particle particles spark sparks glow efeito efeitos"},
  "stuff":{"stone":"stone rock rocks brick bricks cobblestone pebble concrete plaster marble granite cliff pedra rocha","wood":"wood wooden oak timber plank planks bark madeira","fabric":"fabric cloth linen wool cotton denim silk velvet carpet hessian tecido","metal":"metal steel iron copper bronze gold silver brass rust ferro aco","skin":"skin face pele","hair":"hair fur beard cabelo","leather":"leather suede couro","glass":"glass window vidro","sand":"sand desert dune areia","earth":"dirt soil mud earth ground terra","water":"water ocean river agua","plant":"grass leaf leaves foliage moss ivy folha"}}
# Words of a name for the finer material: only the ones that mean one thing.
_FINE_WORD={w:k for k,v in {"brick":"brick bricks","concrete":"concrete concreto","plaster":"plaster stucco","marble":"marble granite marmore","paving":"cobblestone cobble pavement paving","asphalt":"asphalt asfalto","rock":"cliff rock rocks boulder","gravel":"gravel pebble pebbles","planks":"plank planks","bark":"bark","carpet":"carpet","rust":"rust rusty","grass":"grass","leaves":"leaf leaves foliage folha","moss":"moss","mud":"mud","soil":"dirt soil"}.items() for w in v.split()}
def _fine_word(name):
    w=[w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",name.rsplit("/",1)[-1].split(".",1)[0])];hit={_FINE_WORD[x]:x for x in w if x in _FINE_WORD}
    return next(iter(hit.items())) if len(hit)==1 else None
_WORD={ask:{w:k for k,v in t.items() for w in v.split()} for ask,t in WORDS.items()}
PLACE=Path(__file__).with_name("texture_packs");_IDENT=re.compile(r"[a-z0-9][a-z0-9-]{0,40}");_PARTS=re.compile(r"[a-z0-9_.#*?{} \[\]()+&'!,-]{1,80}")
_TABLE="CREATE TABLE IF NOT EXISTS texture_answers(game TEXT NOT NULL,key TEXT NOT NULL,ask TEXT NOT NULL,value TEXT NOT NULL,files INTEGER NOT NULL,at INTEGER NOT NULL,PRIMARY KEY(game,key,ask,value))"

# ---- knowledge packs

def _pool(x):
    """The tables in which a game says whose texture a shared file is: names of files, and the folder that the paths in them begin with."""
    return x is None or isinstance(x,dict) and set(x)<={"files","ids","root"} and "files" in x and all(isinstance(v,str) and v==v.lower() and (_PARTS.fullmatch(v) if k!="root" else re.fullmatch(r"(?:[a-z0-9_-]{1,40}/){0,4}",v)) for k,v in x.items())
def check_pack(d):
    """A pack is data from somebody: words of fixed lists and patterns with * and # only, so it can neither run nor hang anything."""
    if not isinstance(d,dict) or d.get("schema_version")!=1 or d.get("kind")!="texture-pack" or not isinstance(d.get("id"),str) or not _IDENT.fullmatch(d["id"]) or not isinstance(d.get("name"),str) or not 0<len(d["name"])<=120 or not d["name"].isprintable():raise ValueError("This is not a knowledge pack for textures")
    src=d.get("sources");rules=d.get("rules",[]);ends=d.get("endings",{});names=d.get("names",{})
    if not isinstance(src,list) or not src or any(not isinstance(s,dict) or not all(isinstance(s.get(k),str) and 0<len(s[k])<=400 for k in ("what","license")) for s in src):raise ValueError("Each pack names its sources and their licenses")
    def glob(g):
        if not isinstance(g,str) or not g or len(g)>240 or g.count("*")>16 or any(x!="**" and not _PARTS.fullmatch(x.lower()) or x in (".","..") for x in g.split("/")):raise ValueError(f"A pattern of this pack cannot be read: {str(g)[:80]}")
    if not isinstance(rules,list) or len(rules)>2000 or not isinstance(ends,dict) or len(ends)>200 or not isinstance(names,dict) or len(names)>20000 or not isinstance(d.get("marks",[]),list) or len(d.get("marks",[]))>40:raise ValueError("This pack is too large, or a part of it has another form")
    for r in rules:
        if not isinstance(r,dict) or not (set(r)&set(ASKS) or "group" in r) or any(k in r and r[k] not in v for k,v in ASKS.items()) or r.get("trust","likely") not in LEVELS or not isinstance(r.get("source",0),int) or not 0<=r.get("source",0)<len(src) or not isinstance(r.get("group",""),str) or len(r.get("group",""))>60:raise ValueError("A rule of this pack says something that is not known here")
        glob(r.get("path"))
    for g in (*d.get("marks",[]),*(d.get("mixed") if isinstance(d.get("mixed"),list) else ())):glob(g)
    if any(not isinstance(k,str) or not 0<len(k)<=30 or v not in MAPS for k,v in ends.items()) or d.get("plain") not in (None,*MAPS) or d.get("plain_with_evidence") not in (None,*MAPS) or type(d.get("hashed_names",False)) is not bool or not isinstance(d.get("companions",{}),dict) or any(ends.get(k)!=v for k,v in d.get("companions",{}).items()) or not _pool(d.get("pool")) or not isinstance(d.get("mixed",[]),list) or len(d.get("mixed",[]))>40 or any(not isinstance(k,str) or not isinstance(v,str) or len(k)>60 or len(v)>120 or not v.isprintable() for k,v in names.items()):raise ValueError("An ending or a name of this pack cannot be used")
    if (m:=d.get("models")) is not None and (not isinstance(m,list) or len(m)!=2 or any(not isinstance(x,str) or "/" in x or not _PARTS.fullmatch(x) for x in m)):raise ValueError("The folder of the models in this pack cannot be used")
    if (i:=d.get("install")) is not None:
        if not isinstance(i,dict) or not isinstance(i.get("to"),str) or not isinstance(i.get("from"),list) or not all(isinstance(x,str) and _PARTS.fullmatch(x.lower()) for x in i["from"]) or i.get("files") not in ("dds","phyre","any") or any(not isinstance(t,str) or t.startswith("/") or any(x in ("..",".") or ":" in x or "\\" in x for x in t.split("/")) for t in (i["to"],i.get("root",""))) or not isinstance(i.get("needs",[]),list) or not isinstance(i.get("note",""),str):raise ValueError("The place for mods in this pack cannot be used")
    return d
def _own():return memory._place().parent/"texture-packs"
def packs():
    """{id: pack}: the ones of the engine, and the ones that a person brought. One of a person never takes the place of one of the engine."""
    out={}
    for where,at in (("engine",PLACE),("person",_own())):
        for p in sorted(at.glob("*.json")) if at.is_dir() else []:
            if is_link(p):continue
            try:d=check_pack(load_object(p,4*MIB))
            except (ValueError,OSError):
                if where=="engine":raise
                continue
            out.setdefault(d["id"],{**d,"from":where})
    return out
def bring(file,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    d=check_pack(load_object(Path(file),4*MIB))
    if (PLACE/(d["id"]+".json")).is_file():raise ValueError("The engine has a pack with this id. Give yours another one")
    at=_own();at.mkdir(parents=True,exist_ok=True);p=at/(d["id"]+".json");new=not p.exists();p.write_text(json.dumps(d,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");return {"status":"added" if new else "replaced","id":d["id"],"rules":len(d.get("rules",[])),"names":len(d.get("names",{}))}

@lru_cache(maxsize=4096)
def _glob(g):return tuple(x.replace("[","[[]").replace("#","[0-9]") for x in g.lower().split("/"))
@lru_cache(maxsize=256)
def _parts(path):return tuple(path.lower().split("/"))
def fits(path,g):
    """Whether a path is the one of a pattern: * inside of one name, ** for any folders, # for a digit."""
    a=_parts(path);b=_glob(g);now={0}
    for i,part in enumerate(b):
        if part=="**":now=set(range(min(now),len(a)+1)) if i<len(b)-1 else {len(a)} if min(now)<len(a) else set()
        else:now={n+1 for n in now if n<len(a) and (a[n]==part or ("*" in part or "[" in part or "?" in part) and fnmatchcase(a[n],part))}
        if not now:return False
    return len(a) in now
def _stem(rel):return rel.rsplit("/",1)[-1].split(".",1)[0].lower()

# ---- what each source says

def _say(value,trust,by,why):return {"value":value,"trust":trust,"by":by,"why":why}
ALIKE=.8  # how much the channels of a picture without an ending have to move together before it counts as a color: 150 of 199 public colors do, 0 of 100 packed maps, 1 of 200 normal maps (BENCHMARK 49)
def read_names(d,paths,proof=None):
    """{path: {name, end, material, beside}} by the rules of a pack. proof: what the package says of its own files (texture_proof): the name of the maker, and which maps belong together. name: what is read, without the hashes that the game puts behind it. beside: another map of the same material is there. Files keep their names."""
    proof=proof or {};clean={p:h+Path(p).suffix if (h:=(proof.get(p) or {}).get("home")) else texture_names.without_hashes(p) if d.get("hashed_names") else p for p in paths};far=texture_names.groups(sorted(set(clean.values())));out={}
    for p,n in clean.items():
        end=_end(d,_stem(n));x=far[n]
        # An ending that only this game has belongs to the material too.
        if end and _stem(n).endswith(end):x={**x,"material":(n.rpartition("/")[0]+"/"+_stem(n)[:-len(end)]).casefold()}
        out[p]={**x,"name":n,"end":end}
    for x in out.values():
        if not x["end"] and not x["map"]:x["material"]=(x["name"].rpartition("/")[0]+"/"+_stem(x["name"])).casefold()
    ends=defaultdict(set)
    for x in out.values():ends[x["material"]].add(x["end"] or x["map"] or "")
    for x in out.values():x["beside"]=len(ends[x["material"]])>1
    for p,x in out.items():
        if f:=proof.get(p):x["material"]=f["material"];x["beside"]=bool(f.get("beside"))
    return out
def _end(d,stem):
    bare=re.sub(r"(?<=[a-z])\d{1,2}$","",stem);return max((e for e in d.get("endings",{}) for n in (stem,bare) if n.endswith(e) and len(n)>len(e)),key=len,default=None)
def by_pack(d,path,*,sure=True,beside=False,alike=None):
    """beside and alike: what speaks for a color when the name has no ending (read_names, upscale.suggest). path: without hashes. {ask: what the pack says}, the group of the texture, and the name of the thing when the pack knows it. sure: a person said that it is this game."""
    out={};group=None;src=d["sources"];stem=_stem(path)
    for r in d.get("rules",[]):
        if fits(path,r["path"]):
            group=group or r.get("group")
            for ask in ASKS:
                if ask in r and ask not in out:out[ask]=_say(r[ask],r.get("trust","likely") if sure else "likely","pack:"+d["id"],f"{r['path']} ({src[r.get('source',0)]['what']})")
    end=_end(d,stem)
    if "map" not in out:
        if end:out["map"]=_say(d["endings"][end],"sure" if sure and d.get("endings_sure") else "likely","pack:"+d["id"],"the ending "+end)
        elif d.get("plain"):out["map"]=_say(d["plain"],"likely","pack:"+d["id"],"no ending, which means this here")
        elif (k:=d.get("plain_with_evidence")) and beside:out["map"]=_say(k,"likely","pack:"+d["id"],"no ending, beside other maps of the same material")
        elif k and alike is not None and alike>=ALIKE:out["map"]=_say(k,"likely","pack:"+d["id"],f"no ending, and the channels move together as in a color ({alike})")
    known=d.get("names",{});what=next((known[w] for x in reversed(path.lower().split("/")) for w in (x.split(".",1)[0],*re.split(r"[_.]",x)) if w in known),None)
    return out,group,what
def by_words(rel):
    """Words of the path, the nearest to the name first: the first part that has words of one kind only decides. A name that has two kinds says nothing."""
    out={}
    for ask,t in _WORD.items():
        for depth,x in enumerate(reversed(rel.split("/"))):
            w=[w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",x.split(".",1)[0])];hit={t[v]:v for w_ in w for v in (w_,w_.removesuffix("s")) if v in t}
            if len(hit)>1 and ask=="object" and len(hit)==2 and "characters" in hit:hit.pop("characters")  # the face of a character is a face
            if ask=="object" and set(hit)=={"architecture","walls"}:hit.pop("architecture")  # a brick wall is a wall
            if len(hit)==1:k,v=next(iter(hit.items()));out[ask]=_say(k,"likely","name" if not depth else "folder",f"the word {v}");break
            if hit:break
    return out
def by_end(x,*,shows=None,gray=False,many=1,vectors=True):
    """What the end of a name says about the map (texture_names.groups), unless the pixels say that it cannot be."""
    m=x["map"] or x.get("hint")
    if not m or shows=="vectors" and m!="normal" or m=="normal" and not vectors:return None
    if (x["tail"] in texture_names.WEAK or x.get("hint")) and m not in ("color","normal") and not (gray or many>1 and x["map"]) :return None
    return _say(m,"likely","name","the end "+x["tail"]+(": "+x["as"] if x["as"] else ", beside other maps of the material"))
def apart(rows):
    """For files outside of a project: {material, as, channels, object, map, stuff} of each. rows: what upscale.suggest says, with path."""
    far=texture_names.groups([r["path"] for r in rows]);many=Counter(x["material"] for x in far.values());out=[]
    for r in rows:
        x=far[r["path"]];said={k:[v] for k,v in by_words(r["path"]).items()};odd=r["reason"];e=by_end(x,shows="vectors" if "look like a normal map" in odd else None,gray=r.get("gray"),many=many[x["material"]],vectors="not unit vectors" not in odd)
        if r["class"] in ("normal","normal-xy"):e=_say("normal","sure","pixels","its name and its vectors agree")
        out.append({"material":x["material"],**({k:x[k] for k in ("as","channels") if x[k]} if e and e["value"]==x["map"] else {}),**{k:decide(([e] if e else []) if k=="map" else said.get(k,[])) for k in ASKS}})
    for ask in ("object","stuff"):
        have={}
        for x in out:
            if x[ask]["value"]:have.setdefault(x["material"],set()).add(x[ask]["value"])
        for x in out:
            if x[ask]["value"] is None and len(v:=have.get(x["material"],()))==1:x[ask]=_say(next(iter(v)),"likely","same-material","as another map of the material")
    return out
# Who only looked comes last: first the word of the person for a picture that looks the same, then a model with words, then vectors and their examples.
_LOOKS={"alike":7,"eye":8}
def decide(said):
    """One answer from all that was said, the strongest first. Two equally strong that disagree leave it open. What a model with words says (reader) is no answer: on public pictures 62 of 100 of its
    materials were right, and 44 of 100 of its things (docs/BENCHMARK.md, 51). It is shown as a suggestion, for a person, and what is open stays open."""
    if hint:=[s for s in said if s["by"]=="reader"]:k=decide([s for s in said if s["by"]!="reader"]);return {**k,"suggested":{a:hint[0][a] for a in ("value","why")}} if k["value"]!=hint[0]["value"] else k
    rank=lambda s:(0 if s["by"]=="person" else 1 if s["by"]=="same-bytes" else 2 if s["trust"]=="sure" else 3 if s["by"].startswith("pack:") else 4 if s["by"] in ("material","same-folder","model","same-picture","agent") else 6 if s["by"]=="same-word" else _LOOKS.get(s["by"],5))
    if not said:return {"value":None,"trust":"unknown","by":None,"why":"nothing says it"}
    top=min(map(rank,said));first=[s for s in said if rank(s)==top];values={s["value"] for s in first};rest=[s for s in said if s["value"]!=first[0]["value"]]
    if len(values)>1:return {"value":None,"trust":"unknown","by":None,"why":"two sources disagree","against":first}
    s=first[0];agree=sorted({x["by"] for x in said if x["value"]==s["value"] and x is not s})
    return {**s,**({"agree":agree} if agree else {}),**({"against":rest} if rest else {})}
def tell(path,*,game=None,above="",beside=False):
    """What is known about one path alone. game: id of a pack. beside: other maps of its material are there (read_names)."""
    d=packs().get(game) if game else None
    if game and d is None:raise ValueError("Unknown knowledge pack: "+", ".join(packs()))
    said=defaultdict(list);group=what=None;whole=path
    if d:
        if d.get("hashed_names"):path=texture_names.without_hashes(path)
        a,group,what=by_pack(d,"/".join(x for x in (above,path) if x),beside=beside)
        for k,v in a.items():said[k].append(v)
    for k,v in by_words(path).items():said[k].append(v)
    x=texture_names.part(path)
    if x["map"] and x["tail"] not in texture_names.WEAK or len(x["tail"])==1 and x["map"]:said["map"].append(by_end(x))
    return {"path":whole,**{k:decide(said[k]) for k in ASKS},"group":group,"what":what}

# ---- a whole folder

def _above(folder):
    """The last folders of the chosen place, for patterns that begin above it, in the way of a pack."""
    return "/".join(Path(folder).parts[1:][-8:]).replace("\\","/")
def found(folder,paths,known=None):
    """The one pack whose own marks fit at least half of these paths. None when none or several do."""
    up=_above(folder);v=paths if len(paths)<=400 else paths[::len(paths)//400];hit=[]
    for d in (known or packs()).values():
        if d.get("marks") and v and sum(any(fits(up+"/"+p,g) for g in d["marks"]) for p in v)*2>=len(v):hit.append(d["id"])
    return hit[0] if len(hit)==1 else None
def _remembered(game):
    """What was answered before: by bytes, in every game, and by folder, only in this game."""
    with memory._open() as db:db.execute(_TABLE);rows=db.execute("SELECT * FROM texture_answers WHERE game=? OR key LIKE 'sha:%'",(game or "",)).fetchall()
    sha={};at=defaultdict(Counter)
    for r in sorted(rows,key=lambda r:r["at"]):
        if r["key"].startswith("sha:"):sha[(r["key"][4:],r["ask"])]=r["value"]
        elif r["key"].startswith("at:"):at[(r["key"][3:],r["ask"])][r["value"]]+=r["files"]
    return sha,{k:next(iter(c)) for k,c in at.items() if len(c)==1 and sum(c.values())>=3}
def _seat(above,path):
    """The folder of a texture with every number as #, so that what was said of one thing counts for its neighbours. Without the place on this computer: only the folders below the chosen one and its own name."""
    v=(above.rsplit("/",1)[-1]+"/"+path).lower().split("/")[:-1];return re.sub(r"\d","#","/".join(v[-4:]))
def _mixed(pack,path):
    """Folders in which a game keeps things of every kind: what was said of three of them says nothing about the others."""
    return any(fits(path,g) for g in (pack or {}).get("mixed",()))
def _codes(names):
    """Words that are only the code of a place: rbn in map/rbn01/rbn0104. They name where, never what."""
    return {m[1] for n in names for x in n.lower().split("/")[:-1] if (m:=re.fullmatch(r"([a-z]+)\d+[a-z]?",x))}
def _own_words(path):
    """Words of a name that could teach something: not the end that says the map, and none that the engine knows already."""
    stem=path.rsplit("/",1)[-1].split(".",1)[0];find=lambda t:{w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",t or "")};return {w for w in find(stem)-find(texture_names.part(path)["tail"]) if len(w)>2}
def _thing(material):return digest_object(material)[:12]
def _taught(game):
    """{ask: {word: {value: materials}}} from the corrections of this game, in every project."""
    out={ask:defaultdict(lambda:defaultdict(set)) for ask in ("object","stuff")}
    if game:
        with memory._open() as db:
            db.execute(_TABLE)
            for r in db.execute("SELECT key,ask,value FROM texture_answers WHERE game=? AND key LIKE 'word:%'",(game,)):
                _,w,m=r["key"].split(":",2)
                if r["ask"] in out:out[r["ask"]][w][r["value"]].add(m)
    return out
MOST_SHARE=.05;SHARE_FROM=40  # a word that more than one of 20 materials have is a habit of this folder, not a property of a thing
def _learn_words(taught,said,rows,ends):
    """A word that the person gave one meaning, on two materials at least, is a hint for other names with it. One texture of this folder that is known to be something else takes the word away again.
    Measured on 880 public names: with a tenth corrected, 31 % of the open materials got an answer and 98.8 % of these were right (docs/BENCHMARK.md, 45). Without the second look, 93 %."""
    own={p:_own_words(x["name"]) for p,x in ends.items()};codes=_codes({x["name"] for x in ends.values()});of=defaultdict(set)
    for p,w in own.items():
        for x in w:of[x].add(ends[p]["material"])
    all_=len({x["material"] for x in ends.values()});codes|={w for w,v in of.items() if all_>=SHARE_FROM and len(v)>all_*MOST_SHARE}
    for ask,t in taught.items():
        for r in rows:
            if v:=json.loads(r["own_kinds"] or "{}").get(ask):
                for w in own[r["path"]]:t[w][v].add(_thing(ends[r["path"]]["material"]))
        sure={w:(next(iter(v)),len(next(iter(v.values())))) for w,v in t.items() if w not in _WORD[ask] and w not in codes and len(v)==1 and len(next(iter(v.values())))>=2}
        words={p:w&sure.keys() for p,w in own.items()} if sure else {}
        for p,w in words.items():
            if w and (v:=decide(said[p]["said"][ask])["value"]):
                for x in [x for x in w if x in sure and sure[x][0]!=v]:del sure[x]
        for p,w in words.items():
            v={sure[x][0]:x for x in sorted(w) if x in sure}
            if len(v)==1:k,x=next(iter(v.items()));said[p]["said"][ask].append(_say(k,"likely","same-word",f"you said it of {sure[x][1]} others with the word {x}"))

def _look_again(db,folder,rows,ends):
    """The first look read names with their hashes, and letters of a hash can look like an ending. Once for each picture: the same look with the name alone, and what the pixels say by themselves."""
    from .upscale import suggest
    from concurrent.futures import ThreadPoolExecutor
    import os
    todo=[r for r in rows if not r["problem"] and ((json.loads(r["seen"] or "{}").get("pixels") or {}).get("sha"),(json.loads(r["seen"] or "{}").get("pixels") or {}).get("name"))!=(r["sha"],ends[r["path"]]["name"])]
    def look(r):
        try:return suggest(folder/r["path"],name=ends[r["path"]]["name"],facts=True)
        except (ValueError,OSError,SyntaxError,NotImplementedError,MemoryError):return None
    with ThreadPoolExecutor(max(1,min(4,(os.cpu_count() or 2)//2))) as pool:
        for i in range(0,len(todo),64):
            for r,x in zip(todo[i:i+64],pool.map(look,todo[i:i+64])):
                if x is None:continue
                old=json.loads(r["seen"] or "{}");old["pixels"]={"sha":r["sha"],"name":ends[r["path"]]["name"],"vectors":x["vectors"],"alike":x["alike"]};r["seen"]=json.dumps(old,ensure_ascii=False)
                if r["why"]!="material":
                    why={"name and vectors agree":"agrees","by name":"name","by name; alpha is almost only on or off":"name"}.get(x["reason"]);kind=x["class"]
                    if kind is None and r["form"] in ("DDS BC5","DDS BC4"):kind,why={"DDS BC5":"normal-xy","DDS BC4":"data"}[r["form"]],"format"
                    r["kind"]=kind;r["why"]=why if kind else x["reason"][:200]
                    db.execute("UPDATE files SET kind=?,why=? WHERE path=?",(r["kind"],r["why"],r["path"]))
                db.execute("UPDATE files SET seen=? WHERE path=?",(r["seen"],r["path"]))
            db.commit()
def judge(rows,*,pack=None,sure=False,above="",proof=None,agent=(),eye=None,users=None,ends=None,sight=None):
    """The one place where textures get their answers, whether they lie in a folder or are only listed in a package. rows: what is known of each: path, and where the picture was looked at sha, kind, why, gray, form, problem;
    what a person said (own, own_kinds), what was seen before (seen), and the larger picture of which it is a copy (copy). sight: {picture: what was seen in it} (texture_vision), hints that lose against everything else and never say which map it is. sure: a person said which game it is, or its package proves it.
    Gives ({path: everything that was said}, {path: the answers}, {path: how its name was read})."""
    scope=pack["id"] if pack else "";sha,seats=_remembered(scope);heads={r["path"]:r["copy"] or r["path"] for r in rows};yours=defaultdict(lambda:defaultdict(dict));up=above;proof=proof or {}
    for r in rows:
        for ask,v in json.loads(r["own_kinds"] or "{}").items():yours[heads[r["path"]]][ask][v]=r["path"]
    careful=_careful(pack);ends=ends or names_of(pack,[r["path"] for r in rows],proof);many=Counter(m for _,m in {(x["name"],x["material"]) for x in ends.values()})
    habits=purpose.sources();kin=purpose.families((x["name"] for x in ends.values()),habits);told={}
    for r in rows:
        said=defaultdict(list);p=r["path"];name=ends[p]["name"];group=what=None;pixels=(json.loads(r["seen"] or "{}").get("pixels") or {}) if careful else {}
        for ask,v in json.loads(r["own_kinds"] or "{}").items():said[ask].append(_say(v,"sure","person","you said it"))
        for ask in ASKS:
            if (r["sha"],ask) in sha:said[ask].append(_say(sha[(r["sha"],ask)],"sure","same-bytes","you said it of the same picture before"))
            if scope and (v:=seats.get((_seat(up,p),ask))) and not _mixed(pack,up+"/"+p):said[ask].append(_say(v,"likely","same-folder","you said it of others in such a folder of this game"))
        for ask in ("object","stuff"):
            x=yours[heads[p]][ask]
            if len(x)==1 and p not in x.values():v,q=next(iter(x.items()));said[ask].append(_say(v,"likely","same-picture","you said it of the same picture in another size: "+q.rsplit("/",1)[-1]))
        if pack:
            a,group,what=by_pack(pack,up+"/"+name,sure=sure,beside=ends[p]["beside"] and not pixels.get("vectors"),alike=None if pixels.get("vectors") else pixels.get("alike"))
            for ask,v in a.items():said[ask].append(v)
        for ask,v in by_words(name).items():said[ask].append(v)
        # What the package says of its own file. A use that its name or its pixels deny is no answer: both are shown, and the map stays open.
        f=proof.get(p) or {};odd="not unit vectors" in (r["why"] or "");looks=pixels.get("vectors") or "look like a normal map" in (r["why"] or "")
        if f.get("map"):said["map"].append(_say(f["map"],"sure","package",f["why"]))
        for v in [f["against"]] if isinstance(f.get("against"),str) else f.get("against") or ():said["map"].append(_say(v,"sure","package","a model uses it so"))
        if isinstance(f.get("against"),str) and ends[p]["end"]:said["map"].append(_say(pack["endings"][ends[p]["end"]],"sure","package","its name says so"))
        if f.get("map") and (f["map"]=="normal" and odd or f["map"]!="normal" and looks):said["map"].append(_say("other" if odd else "normal","sure","pixels","the pixels are not unit vectors" if odd else "the pixels look like a normal map"))
        # The kind of map: what the pixels and the habits of names say. A material of the project is an answer.
        t=purpose.tell(Path(name).name,shows=None if not r["sha"] else "vectors" if r["why"]=="agrees" or "look like a normal map" in (r["why"] or "") else "gray" if r["gray"] else "colored",format={"DDS BC5":"bc5","DDS BC4":"bc4"}.get(r["form"]),known=habits,family=purpose.plain(name) in kin) if not r["problem"] else {"trust":"unknown"}
        e=None if r["problem"] else by_end(ends[p],shows="vectors" if "look like a normal map" in (r["why"] or "") else None,gray=r["gray"],many=many[ends[p]["material"]],vectors="not unit vectors" not in (r["why"] or ""))
        if e:said["map"].append(e)
        elif t["trust"]=="likely":said["map"].append(_say(t["purpose"],"likely","pixels" if t["by"] and not any(b.startswith("name") for b in t["by"]) else "name","; ".join(t["by"])))
        if r["why"]=="material" and r["kind"] in ("color","cutout"):said["map"].append(_say("color","sure","material","a material of the project uses it so"))
        if r["why"] in ("agrees","material") and r["kind"] in ("normal","normal-xy"):said["map"].append(_say("normal","sure","pixels","its name and its vectors agree"))
        if r["own"]:
            if r["own"] in ("normal","normal-xy"):said["map"].append(_say("normal","sure","person","you said it"))
            elif r["own"] in ("color","cutout"):said["map"].append(_say("color","sure","person","you said it"))
            elif r["own"]=="ui":said["object"].append(_say("interface","sure","person","you said it"))
        elif r["kind"]=="ui":said["object"].append(_say("interface","likely","name","a word for an interface"))
        for s in agent:
            if fits(p,s["path"]):
                for ask in ("object","stuff"):
                    if ask in s:said[ask].append(_say(s[ask],"likely","agent","an agent said it of "+s["path"]))
        if careful:
            # A habit of other games is no evidence here, and a name that the pixels deny leaves the map open.
            said["map"]=[s for s in said["map"] if s["by"] not in ("name","pixels") or s["trust"]=="sure" or ends[p]["map"]==s["value"] and not (s["value"]=="normal" and "not unit vectors" in (r["why"] or ""))]
            if "not unit vectors" in (r["why"] or "") and (x:=[s for s in said["map"] if s["value"]=="normal" and s["by"].startswith("pack:")]):said["map"]+=[_say("other",x[0]["trust"],x[0]["by"],"the pixels are not unit vectors")]
            if pixels.get("vectors") and not ends[p]["end"]:said["map"]=[s for s in said["map"] if s["trust"]=="sure"]
        old=json.loads(r["seen"] or "{}")
        if eye is not None:old["eye"]={"sha":r["sha"],"said":eye[p]} if p in eye else None
        if users is not None:old["users"]=users.get(p)
        for ask,(v,why) in (old.get("users") or ({"object":f["object"]} if f.get("object") else {})).items():said[ask].append(_say(v,"likely","model",why))
        for ask,(v,share) in ((old.get("eye") or {}).get("said") or {}).items() if (old.get("eye") or {}).get("sha")==r["sha"] else ():said[ask].append(_say(v,"likely","eye",f"a model that looked at the picture (ahead of the next answer by {share}; its limit was measured)"))
        seen=(sight or {}).get(r["sha"],()) if r["sha"] and not pixels.get("vectors") and not r["problem"] else ()
        for ask,v,by,why in seen:
            if ask!="map":said[ask].append(_say(v,"likely",by,why))
        if x:=_fine_word(name):said["fine"].append(_say(x[0],"likely","name","the word "+x[1]))
        told[p]={"seen":json.dumps(old,ensure_ascii=False) if any(old.values()) else None,"said":said,"group":group,"what":what,"material":ends[p]["material"] if careful or not r["material"] else r["material"],**{a:ends[p][a] for a in ("as","channels") if e and ends[p][a]},"end":e and e["value"]}
    _learn_words(_taught(scope),told,rows,ends)
    # Copies of one picture, and the maps of one material, show one thing: what is known of one holds for the others as a hint.
    kinds={p:{ask:decide(x["said"][ask]) for ask in ASKS} for p,x in told.items()};by=defaultdict(list)
    for p in told:by[("same-picture",heads[p])].append(p)  # first: a smaller copy shows the same
    for p,x in told.items():by[("same-material",x["material"])].append(p)
    for (how,_),v in by.items():
        for ask in ("object","stuff"):
            have={kinds[p][ask]["value"]:p for p in v if kinds[p][ask]["value"]}
            if len(have)==1 and len(v)>1:
                value,who=next(iter(have.items()))
                for p in v:
                    if kinds[p][ask]["value"] is None and not kinds[p][ask].get("against"):kinds[p][ask]=_say(value,"likely",how,"as "+who.rsplit("/",1)[-1])
    for p,k in kinds.items():k["fine"]=_finer(told[p]["said"]["fine"],k)
    return told,kinds,ends
def _finer(said,k):
    """The finer material, held against the material. One that belongs to another material is no answer, and both words are kept. Where nothing says the material, the finer word does."""
    f=decide(said);s=k["stuff"]
    if not f["value"]:return f
    of=FINE_OF[f["value"]]
    if s["value"] is None and not s.get("against"):k["stuff"]=_say(of,f["trust"],f["by"],f["why"]);return f
    if s["value"]!=of:return {"value":None,"trust":"unknown","by":None,"why":"it belongs to another material","against":[{a:f[a] for a in ("value","trust","by","why")}]}
    return f
def _careful(pack):return bool(pack and pack.get("plain_with_evidence"))
def names_of(pack,paths,proof=None):
    """How the names of a folder are read: by the rules of the pack where it has some, else as they stand."""
    return read_names(pack,paths,proof) if _careful(pack) else {k:{**x,"name":k,"end":None,"beside":False} for k,x in texture_names.groups(paths).items()}
def sort(root,ident,*,game=None,eye=None,users=None,look=True,say=lambda **k:None):
    """Answers for every texture that was looked at. game: the id of a pack, or "none"; without it the marks of the packs are asked. eye: {path: {"stuff": (value, share)}} of a model that looked. users: {path: {"object": (value, why)}} of the models that wear them (texture_users).
    Both are kept, so a later sort without them still knows what they said; the eye only for the same picture.
    look: use what models saw in these pictures before (texture_vision), or only what the ones of a list saw. Nothing is looked at here."""
    d=sets.load(root,ident);known=packs();up=_above(d["folder"]);now=game or d.get("game")
    if now not in (None,"none") and now not in known:raise ValueError("Unknown knowledge pack. There are: "+", ".join(known))
    with closing(sets._db(root,ident)) as db:
        rows=[dict(r) for r in db.execute("SELECT path,sha,kind,own,why,gray,form,alpha,material,own_kinds,problem,seen,copy FROM files WHERE looked=1 ORDER BY path")];guess=None
        if now is None:guess=found(d["folder"],[r["path"] for r in rows],known)
        pack=known.get(now or guess);scope=pack["id"] if pack else "";careful=_careful(pack);proof=(texture_proof.of_folder(d["folder"],scope) or {}).get("files") if scope else None
        ends=names_of(pack,[r["path"] for r in rows],proof)
        if careful:_look_again(db,Path(d["folder"]),rows,ends)
        sight,vision=_sight(rows,look) if look else (None,None)
        told,kinds,ends=judge(rows,pack=pack,sure=bool(now or proof),above=up,proof=proof,agent=d.get("agent",()),eye=eye,users=users,ends=ends,sight=sight)
        db.execute("UPDATE files SET kind=NULL,why='the name does not say what it is' WHERE why='pack'")
        for p,k in kinds.items():
            x=told[p];db.execute("UPDATE files SET object=?,map=?,stuff=?,told=?,game=?,seen=? WHERE path=?",(*(k[a]["value"] for a in ASKS),json.dumps({**{a:{b:c for b,c in k[a].items() if b!="value"} for a in ASKS},**{a:x[a] for a in ("group","what") if x[a]},**({"fine":k["fine"]} if k["fine"]["value"] or k["fine"].get("against") else {}),**{a:x[a] for a in ("as","channels") if a in x and k["map"]["value"]==x["end"]}},ensure_ascii=False),scope or None,x["seen"],p))
            if k["map"]["by"] and (k["map"]["by"].startswith("pack:") or k["map"]["by"]=="package"):
                # What the pack knows decides how a texture is made, where nothing else did and the pixels do not say otherwise.
                t=purpose.TREAT.get(k["map"]["value"],"data");r=db.execute("SELECT kind,why,alpha FROM files WHERE path=? AND problem IS NULL",(p,)).fetchone()
                if careful and r and r["kind"] in ("color","cutout") and k["map"]["value"]!="color":r={**dict(r),"kind":None}
                if r and r["kind"] is None and not ("look like a normal map" in (r["why"] or "")) and t!="normal":db.execute("UPDATE files SET kind=?,why='pack' WHERE path=?",(t,p))
            # No model for colors gets near a picture when nobody knows that it is one.
            if careful and k["map"]["value"] not in ("color","emissive"):db.execute("UPDATE files SET kind=NULL,why='nothing says that it is a color' WHERE path=? AND own IS NULL AND kind IN ('color','cutout')",(p,))
        if careful:db.executemany("UPDATE files SET material=?,tail=? WHERE path=?",[(x["material"],(x["end"] or x["tail"]).strip("_"),p) for p,x in ends.items()])
        db.commit()
    if game:
        with sets.projects._lock(root):d=sets.load(root,ident);d["game"]=game;sets._save(root,d)
    return {"status":"sorted","pack":scope or None,"pack_by":"you" if now and pack else "the paths" if pack else None,"package_read":bool(proof),"vision":vision,**overview(root,ident)}
def _sight(rows,look=True):
    """What is kept of these pictures. Without NumPy there are no vectors, and names, tables and pixels answer alone."""
    try:from . import texture_vision
    except ImportError:return None,None
    return texture_vision.sight((r["sha"] for r in rows),None if look is True else look)
def listed_only(path):
    """What judge() takes for a texture that nobody looked at yet: its name."""
    return {"path":path,**dict.fromkeys(("sha","kind","own","why","gray","form","alpha","material","own_kinds","problem","seen","copy"))}
def measures(answers):
    """How much is answered, how sure, by whom, and what is open: four numbers that say different things, so they are never one. answers: what judge() decided, for each texture.
    coverage is no precision: whether an answer is right is only known from textures that a person labelled (texture_sample)."""
    answers=list(answers);n=len(answers);out={"textures":n}
    for ask in ASKS:
        v=[a[ask] for a in answers];known=[x for x in v if x.get("value")];trust=Counter(x["trust"] for x in known)
        out[ask]={"answered":len(known),"coverage_percent":round(100*len(known)/n,2) if n else None,"sure":trust["sure"],"likely":trust["likely"],"unknown":n-len(known),"of_these_in_conflict":sum(bool(x.get("against")) for x in v if not x.get("value")),"by":dict(Counter("pack" if x["by"].startswith("pack:") else x["by"] for x in known).most_common()),"precision":None}
    fine=[a.get("fine") or {} for a in answers];n_=sum(bool(f.get("value")) for f in fine);out["fine"]={"answered":n_,"coverage_percent":round(100*n_/n,2) if n else None,"held_back_because_of_the_material":sum(bool(f.get("against")) for f in fine)}
    return {**out,"precision_note":"Not known from here. texture-sample measures it on textures that a person labelled."}
def open_words(answers,ends,ask="stuff",most=40):
    """The words of names without an answer, the ones with the most materials first: one correction of two materials with a word counts for the others. Codes of places are left out."""
    codes=_codes({x["name"] for x in ends.values()});files=Counter();sets_=defaultdict(set)
    for p,a in answers.items():
        if not a[ask].get("value"):
            for w in _own_words(ends[p]["name"])-codes-_WORD[ask].keys():files[w]+=1;sets_[w].add(ends[p]["material"])
    return [{"word":w,"materials":len(sets_[w]),"textures":files[w]} for w in sorted(files,key=lambda w:(-len(sets_[w]),w))[:most]]
def overview(root,ident):
    """How many textures of each kind, how sure, and what is open."""
    sets.load(root,ident)
    with closing(sets._db(root,ident)) as db:rows=db.execute("SELECT object,map,stuff,told,copy FROM files WHERE looked=1 AND skip<2 AND problem IS NULL").fetchall()
    out={}
    for ask in ASKS:
        n=defaultdict(Counter)
        for r in rows:n[r[ask] or "unknown"][json.loads(r["told"] or "{}").get(ask,{}).get("trust","unknown")]+=1
        out[ask]={k:{"files":sum(c.values()),**{t:c[t] for t in ("sure","likely") if c[t]}} for k,c in sorted(n.items(),key=lambda x:-sum(x[1].values()))}
    return {"files":len(rows),"copies_in_another_size":sum(r["copy"] is not None for r in rows),"kinds":out}
def where(d=None,**which):
    """SQL for a choice of textures. object, map, stuff: a value or a list; "unknown" is an open answer. path: a pattern. group and trust too."""
    s=["1=1"];v=[]
    for ask in ASKS:
        x=which.get(ask)
        if x is None:continue
        x=[x] if isinstance(x,str) else list(x)
        if ask=="map" and x and all(a in (*MAPS,*NAMED,"unknown") for a in x) and set(x)&set(NAMED):
            t=[]
            for a in x:
                m,n=NAMED.get(a,(None if a=="unknown" else a,None));t.append("map IS ?"+(" AND json_extract(told,'$.as')=?" if n else ""));v+=[m,n] if n else [m]
            s.append("("+" OR ".join(t)+")");continue
        if not x or any(a not in (*ASKS[ask],"unknown") for a in x):raise ValueError(f"Choose {ask} from: "+", ".join((*ASKS[ask],"unknown")))
        s.append("("+" OR ".join(f"{ask} IS ?" for _ in x)+")");v+=[None if a=="unknown" else a for a in x]
    return " AND ".join(s),v
# The twelve that a player thinks in. Every texture is in exactly one, so packs by theme never hold the same file.
THEMES={"arquitetura":"Arquitetura","chao-e-terreno":"Chão e terreno","ceu-e-fundos":"Céu e fundos","vegetacao":"Vegetação","objetos":"Objetos","personagens":"Personagens","npcs":"NPCs","monstros":"Monstros","armas-e-equipamentos":"Armas e equipamentos","tesouros":"Tesouros","compartilhadas":"Texturas compartilhadas","outros":"Outros","nao-identificados":"Não identificados"}
_OF_GROUP={"npc":"npcs","monster":"monstros","esper":"monstros","weapon":"armas-e-equipamentos","treasure":"tesouros","gadget":"objetos","background":"objetos","playable":"personagens","closeup":"personagens","chr":"personagens","shared":"compartilhadas"}
_OF_OBJECT={"architecture":"arquitetura","walls":"arquitetura","ground":"chao-e-terreno","sky":"ceu-e-fundos","vegetation":"vegetacao","objects":"objetos","characters":"personagens","skin":"personagens","clothes":"armas-e-equipamentos","weapons":"armas-e-equipamentos","creatures":"monstros","water":"outros","interface":"outros","effects":"outros","other":"outros"}
def theme(path,object,told):
    """What a person said of the object first, then the group that the pack knows from the folder, then a folder called shared, then the object."""
    told=told or {};own=(told.get("object") or {}).get("by")=="person"
    if not own:
        if (g:=told.get("group")) in _OF_GROUP:return _OF_GROUP[g]
        if {"shared","common"}&set(path.lower().split("/")[:-1]):return "compartilhadas"
    return _OF_OBJECT.get(object,"nao-identificados")
def match(r,w):
    """Whether a row of the list belongs to a choice {object, map, stuff, path, group, theme}."""
    if (x:=w.get("theme")) is not None and theme(r["path"],r["object"],json.loads(r["told"] or "{}")) not in ([x] if isinstance(x,str) else x):return False
    for ask in ASKS:
        if (x:=w.get(ask)) is None:continue
        x=[x] if isinstance(x,str) else x;v=r[ask] or "unknown"
        if v not in x and not (ask=="map" and any(a in NAMED and NAMED[a][0]==v and NAMED[a][1] in (None,json.loads(r["told"] or "{}").get("as")) for a in x)):return False
    if (x:=w.get("group")) is not None and (json.loads(r["told"] or "{}").get("group") or "unknown")!=x:return False
    return (x:=w.get("path")) is None or r["path"].lower()==x.lower() or fits(r["path"],x)
def check_choice(w):
    if not isinstance(w,dict) or not w or set(w)-{*ASKS,"path","group","theme"}:raise ValueError("A choice of textures names object, map, stuff, group, theme or path")
    if "theme" in w and (not (v:=[w["theme"]] if isinstance(w["theme"],str) else w["theme"]) or not isinstance(v,list) or set(map(str,v))-set(THEMES)):raise ValueError("Themes: "+", ".join(THEMES))
    where(**{k:v for k,v in w.items() if k in ASKS})
    for k in ("path","group"):
        if k in w and (not isinstance(w[k],str) or not 0<len(w[k])<=300 or w[k].count("*")>16):raise ValueError("A pattern of this choice cannot be used")
    return w
def listed(root,ident,*,limit=50,offset=0,find=None,**which):
    """Textures one by one, with every answer and its reason."""
    if type(limit) is not int or not 1<=limit<=sets.AT_ONCE or type(offset) is not int or offset<0:raise ValueError("Invalid search options")
    sets.load(root,ident);s,v=where(**which);a,b=sets._where(find=find)
    with closing(sets._db(root,ident)) as db:
        n=db.execute(f"SELECT count(*) FROM files WHERE {s} AND {a}",v+b).fetchone()[0];rows=db.execute(f"SELECT path,object,map,stuff,told,material,copy FROM files WHERE {s} AND {a} ORDER BY path LIMIT ? OFFSET ?",(*v,*b,limit,offset)).fetchall()
    out=[]
    for r in rows:
        t=json.loads(r["told"] or "{}");out.append({"path":r["path"],**{k:{"value":r[k],**t.get(k,{"trust":"unknown"})} for k in ASKS},**{k:t[k] for k in ("fine","as","channels","group","what") if k in t},"material":r["material"],**({"copy_of":r["copy"]} if r["copy"] else {})})
    return {"total":n,"files":out,**({"next_offset":offset+limit} if offset+limit<n else {})}
MOST_SAID=200
def folders(root,ident,*,object=None,find=None,limit=20,offset=0):
    """For an agent: the textures with one answer (without it: the open ones), by folder with each digit as #, with one name. One row for many files."""
    d=sets.load(root,ident);kind=object or "unknown";s,v=where(object=kind);a,b=sets._where(find=find);by=defaultdict(list)
    with closing(sets._db(root,ident)) as db:
        for r in db.execute(f"SELECT path,map,stuff FROM files WHERE looked=1 AND skip<2 AND problem IS NULL AND {s} AND {a} ORDER BY path",v+b):by[re.sub(r"\d","#",r["path"].rpartition("/")[0])+"/*"].append(r)
    rows=sorted(by.items(),key=lambda x:(-len(x[1]),x[0]));end=offset+limit;g=d.get("game")
    return {"set":d["id"],"game":g,"object":kind,"textures":sum(map(len,by.values())),"folders":[{"path":k.removeprefix("/"),"files":len(x),"such_as":[r["path"].rpartition("/")[2] for r in x[:3]],**({"made_of":dict(Counter(r["stuff"] for r in x if r["stuff"]).most_common(3))} if any(r["stuff"] for r in x) else {})} for k,x in rows[offset:end]],**({"next_offset":end} if end<len(rows) else {}),"your_suggestions":len(d.get("agent",())),**({"your_proposal":d["proposed"]} if d.get("proposed") else {})}
def suggest(root,ident,said):
    """What an agent thinks of textures: {pattern: {"object": ..., "stuff": ...}}. It counts as a hint beside names and folders, is told as the word of an agent, teaches no later project, and a null takes it back."""
    if not isinstance(said,dict) or not 0<len(said)<=MOST_SAID:raise ValueError("Say {pattern: {object, stuff}} for some textures")
    for g,x in said.items():
        check_choice({"path":g})
        if x is not None and (not isinstance(x,dict) or not x or any(k not in ("object","stuff") or v not in ASKS[k] for k,v in x.items())):raise ValueError("object: "+", ".join(OBJECTS)+". stuff: "+", ".join(STUFF))
    with sets.projects._lock(root):
        d=sets.load(root,ident);now={s["path"]:s for s in d.get("agent",())}
        for g,x in said.items():
            now.pop(g,None)
            if x:now[g]={"path":g,**x}
        if len(now)>MOST_SAID:raise ValueError(f"At most {MOST_SAID} suggestions for a folder")
        d["agent"]=list(now.values());sets._save(root,d)
    with closing(sets._db(root,ident)) as db:paths=[r[0] for r in db.execute("SELECT path FROM files WHERE looked=1")]
    k=sort(root,ident)["kinds"]["object"];return {"kept":len(d["agent"]),"fit_no_texture":[g for g,x in said.items() if x and not any(fits(p,g) for p in paths)],"still_open":k.get("unknown",{}).get("files",0),"note":"Kept as hints of an agent. The person can correct each of them."}
_SAID={**ASKS,"fine":tuple(FINE_OF)}  # what a person can say
def correct(root,ident,answers,*,paths=None,choice=None,learn=True,together=False,again=True):
    """The person says what textures are: {object, map, stuff} with a value, or "auto" to take it back. learn: the same bytes get the answer in later projects, and folders like this one of the same game a hint. together: the other maps of the same material show the same thing and are made of the same, so object and stuff count for them too. again: sort afterwards; of several corrections in a row only the last needs it."""
    if not isinstance(answers,dict) or not answers or any(k not in _SAID or v not in (*_SAID[k],"auto") for k,v in answers.items()):raise ValueError("Say object, map, stuff or fine with a word of its list, or auto")
    if of:=FINE_OF.get(answers.get("fine")):
        if answers.get("stuff",of)!=of:raise ValueError(f"{answers['fine']} is a kind of {of}")
        answers={**answers,"stuff":of}
    if bool(paths)==bool(choice):raise ValueError("Choose textures: paths, or a choice")
    d=sets.load(root,ident);up=_above(d["folder"]);now=int(time.time())
    if choice:check_choice(choice)
    with closing(sets._db(root,ident)) as db:
        rows=[r for r in db.execute("SELECT path,sha,object,map,stuff,told,own_kinds,game,material FROM files WHERE looked=1 AND problem IS NULL")];every=rows;rows=[r for r in rows if (r["path"] in paths if paths else match(r,choice))]
        if not rows:raise ValueError("No texture of this folder fits")
        chosen={r["path"] for r in rows};wide={k:v for k,v in answers.items() if k!="map"}
        if together and wide:sets_={r["material"] for r in rows};rows=[r for r in every if r["path"] in chosen or r["material"] in sets_]
        of=lambda r:answers if r["path"] in chosen else wide
        for r in rows:
            answers_=of(r);own=json.loads(r["own_kinds"] or "{}");own.update({k:v for k,v in answers_.items() if v!="auto"});[own.pop(k,None) for k,v in answers_.items() if v=="auto"];db.execute("UPDATE files SET own_kinds=? WHERE path=?",(json.dumps(own) if own else None,r["path"]))
        db.commit()
    if learn:
        every_=[r["path"] for r in every];game_=next((r["game"] for r in rows if r["game"]),None);ends=names_of(packs().get(game_),every_,(texture_proof.of_folder(d["folder"],game_) or {}).get("files") if game_ else None)
        with memory._open() as m:
            m.execute(_TABLE)
            for r in rows:
                for k,v in of(r).items():
                    for key,game in ((("sha:"+r["sha"]),""),*(((("at:"+_seat(up,r["path"])),r["game"]),) if r["game"] else ())):
                        if key[:4]=="sha:" or v=="auto":m.execute("DELETE FROM texture_answers WHERE game=? AND key=? AND ask=?",(game,key,k))
                        if v!="auto":m.execute("INSERT INTO texture_answers VALUES(?,?,?,?,1,?) ON CONFLICT(game,key,ask,value) DO UPDATE SET files=files+1,at=excluded.at",(game,key,k,v,now))
                    if k=="map" or not r["game"]:continue
                    for w in _own_words(ends[r["path"]]["name"]):
                        key=f"word:{w}:{_thing(ends[r['path']]['material'])}";m.execute("DELETE FROM texture_answers WHERE game=? AND key=? AND ask=?",(r["game"],key,k))
                        if v!="auto":m.execute("INSERT INTO texture_answers VALUES(?,?,?,?,1,?)",(r["game"],key,k,v,now))
    return {"changed":len(rows),"learned":bool(learn),**(sort(root,ident) if again else {})}

# ---- the command line

def _pairs(v):
    out={}
    for x in v or ():
        k,eq,a=x.partition("=")
        if not eq or k in out:raise ValueError("Write choices as object=ground or path=**/door_*")
        out[k]=a.split(",") if (k in ASKS or k=="theme") and "," in a else a
    return out
def main(args):
    a=args.action
    if a=="packs":
        if args.file:return bring(args.file,authorized=args.authorized)
        return {"packs":[{k:d.get(k) for k in ("id","name","from","sources","about")}|{"rules":len(d.get("rules",[])),"names":len(d.get("names",{})),"install":d.get("install")} for d in packs().values()]}
    if a=="eye":
        from . import texture_eye
        return texture_eye.download(authorized=args.authorized)
    if a=="tell":return {"files":[tell(p,game=args.game) for p in args.paths or ()]}
    if not args.root or not args.set:raise ValueError("Name the folder of the project and the ID of the texture folder")
    if a=="sort":
        seen=None
        if args.look:
            from . import texture_vision
            if not args.authorized:raise ValueError("Explicit authorization required")
            if not texture_vision.chosen():raise ValueError("No model that looks is ready on this computer. See texture-vision status")
            seen=texture_vision.look_set(args.root,args.set)
        users=about=None
        if args.models:
            from . import texture_users
            users,about=texture_users.look(args.root,args.set,args.models,game=args.game,authorized=args.authorized)
        return {**sort(args.root,args.set,game=args.game,users=users),**({"looked":seen} if seen else {}),**({"models":about} if about else {})}
    if a=="list":return listed(args.root,args.set,limit=args.limit,offset=args.offset,find=args.find,**{k:v for k,v in _pairs(args.where).items() if k in ASKS})
    return correct(args.root,args.set,_pairs(args.to),paths=args.paths,choice=_pairs(args.where) or None,learn=not args.only_here)
