"""How textures are looked at, and what comes of it. It is a source for the one classifier (texture_kinds.judge) and no second one: it gives hints with a reason, and judge() weighs them.

    look(what, set)       the pictures that may be colors get a vector, each only once. what: a project with a set, or a package, which is read without writing a texture to the disk
    sight(pictures)       what the vectors say: answers from public examples, sentences of SigLIP 2, and the words of the person for pictures that look the same
    pick(...)             the few pictures whose name would tell the most about the others, as numbered sheets with a table
    ask(...)              only for what is still open or contradicts itself: a model with words (texture_ask)

Cheap things first. What the package, its tables, the models and the names say was settled before a picture is opened, and only what they leave open goes further. Which map a
texture is, is never said here: a model that looks cannot tell a mask from a dark color, and a wrong word there would send data to a model for colors."""
import hashlib
import io
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from . import texture_eyes as eyes,texture_sets as sets,texture_vectors as store
from .evidence import is_link

# The small models were as right as the large ones and reached as far or further, in a fourth of the bytes (docs/BENCHMARK.md, 50). The word for a thing goes further with DINOv3; public examples of materials come with DINOv2.
ORDER=("dinov2-small","dinov2-base","dinov3-small","dinov3-base");FIRST={"object":("dinov3-small","dinov3-base")};WORDS="siglip2-base"
ASKED=("object","stuff","fine");LEAST=32;AT_ONCE=64
def _seen(shas):
    """{model: how many of these pictures it saw}, the one that saw the most first."""
    shas=set(shas)
    if not shas or not store.there():return {}
    with store.opened() as db:n={i:len(store.have(db,eyes.version(i),shas)) for i in ORDER}
    return {i:n[i] for i in sorted((i for i in n if n[i]),key=lambda i:-n[i])}
def chosen(which="auto",shas=()):
    """The models that will look: one DINOv2, one DINOv3 if the person took it, and SigLIP 2 for its sentences if it is there. None that is missing is an error when the person named it, and is told otherwise. shas: pictures; the model that saw most of them already goes on, so that one collection is seen by one model."""
    if which in (None,"none"):return []
    if which=="auto":
        r=eyes.ready();seen=_seen(shas);most=[i for i in seen if seen[i]*2>len(set(shas)) and (i in r or seen[i]==len(set(shas)))];v=most or [i for i in ORDER if i in r];return [*[next(i for i in v if i.startswith(f)) for f in ("dinov2","dinov3") if any(i.startswith(f) for i in v)],*([WORDS] if WORDS in r else [])]
    which=[which] if isinstance(which,str) else list(which)
    for i in which:eyes.spec(i)
    if miss:=[i for i in which if i not in eyes.ready()]:raise ValueError("Not ready on this computer: "+", ".join(miss)+". See texture-vision status")
    return which

# ---- looking

def _worth(map_,kind,own,vectors,side):
    """Whether a picture can show a material or a thing at all. Maps that the structure knows are left alone."""
    return not vectors and (side or LEAST)>=LEAST and (own in ("color","cutout","ui") if own else map_ in (None,"color","emissive") and kind not in ("normal","normal-xy","data"))
def _decoded(raw,side):
    from .textureforge import _read
    return eyes.prepared(_read(raw)[0],side)
def _passes(use,device,say,todo_of,read):
    """Each model in turn, so that only one is in the memory of the card. todo_of: {sha: where it is}. What is done is kept after each part, so a pass that is stopped goes on there."""
    done=[]
    for i in use:
        v=eyes.version(i)
        with store.opened() as db:todo=sorted(set(todo_of)-store.have(db,v,todo_of))
        if not todo:done.append({"eye":i,"pictures":0,"already_seen":len(todo_of)});continue
        bad=0
        with eyes.Eye(i,device=device) as e,ThreadPoolExecutor(3) as pool,store.opened() as db:
            part=max(AT_ONCE,e.batch);begun=time.perf_counter()
            def one(s):
                try:return read(s,e.e["side"])
                except (ValueError,OSError,SyntaxError,NotImplementedError,MemoryError):return None
            for k in range(0,len(todo),part):
                got=[(s,x) for s,x in zip(todo[k:k+part],pool.map(one,todo[k:k+part])) if x is not None];bad+=len(todo[k:k+part])-len(got)
                if got:store.put(db,v,[s for s,_ in got],e.see([x for _,x in got]))
                say(step=i,done=min(k+part,len(todo)),of=len(todo))
            r={**e.report(),"already_seen":len(todo_of)-len(todo),"could_not_be_read":bad,"seconds_with_reading":round(time.perf_counter()-begun,1)};store.note(db,"look",r);done.append(r)
    return done
def look_set(root,ident,*,eye="auto",device="auto",say=lambda **k:None):
    from . import texture_kinds as kinds
    folder=Path(sets.load(root,ident)["folder"]);ask=lambda db:[dict(r) for r in db.execute("SELECT path,sha,map,kind,own,told,seen,width,height FROM files WHERE looked=1 AND problem IS NULL")]
    with closing(sets._db(root,ident)) as db:rows=ask(db)
    if any(r["told"] is None for r in rows):
        kinds.sort(root,ident)
        with closing(sets._db(root,ident)) as db:rows=ask(db)
    at={r["sha"]:r["path"] for r in rows if _worth(r["map"],r["kind"],r["own"],(json.loads(r["seen"] or "{}").get("pixels") or {}).get("vectors"),min(r["width"] or 0,r["height"] or 0))};use=chosen(eye,at)
    def read(sha,side):
        if sets._linked(folder,at[sha]):raise ValueError("Links are not followed")
        b=(folder/at[sha]).read_bytes()
        if hashlib.sha256(b).hexdigest()!=sha:raise ValueError("The file changed since it was read: texture-set scan")
        return _decoded(b,side)
    return {"textures":len(rows),"pictures_worth_looking_at":len(at),"eyes":_passes(use,device,say,at,read) if use else []}
def _facts(name,raw):
    """What sets._look says of a file, for bytes that never lie on the disk."""
    from .upscale import suggest
    from . import dds
    r=suggest(raw,mark=True,name=name,facts=True);why={"name and vectors agree":"agrees","by name":"name","by name; alpha is almost only on or off":"name"}.get(r["reason"]);kind=r["class"]
    try:form="DDS "+dds.parse(raw)["format"].upper()
    except ValueError:form="DDS"
    if kind is None and form in ("DDS BC5","DDS BC4"):kind,why={"DDS BC5":"normal-xy","DDS BC4":"data"}[form],"format"
    return {"width":r["width"],"height":r["height"],"form":form,"alpha":int(r["alpha"]),"gray":int(r["gray"]),"mark":r["mark"],"vectors":r["vectors"],"alike":r["alike"]},{"kind":kind,"why":why if kind else r["reason"][:200]}
def look_package(path,*,game=None,find=None,eye="auto",device="auto",say=lambda **k:None):
    """Textures of a package, one part after the other through the memory. Their pixels are measured once; only what may be a color is seen by a model."""
    from . import chainner,inside,modpacks,rework,texture_kinds as kinds
    use=chosen(eye);path=Path(path);rows,_=chainner._package(path,game,find);known=store.seats(path);key=store.package_id(path);names={r["caminho"]:r["_name"] for r in rows};pack=inside.PACKS[inside.pack_kind(path)](path);bad=Counter();small={}
    todo=[(r,to) for r,to in modpacks._textures(pack,find) if to not in known];side=max((eyes.spec(i)["side"] for i in use),default=224)
    def open_(x):
        r,to,b=x
        try:
            if isinstance(b,Exception):raise b
            b=rework._dds(b);sha=hashlib.sha256(b).hexdigest();f,s=_facts(names[to],b);return to,sha,f,s
        except (ValueError,IndexError,OSError,SyntaxError,NotImplementedError,MemoryError) as e:return to,None,None,{"problem":(str(e) or type(e).__name__)[:200]}
    def bytes_(r):
        if r["size"]>rework.MOST_FILE:return ValueError("too large")
        try:return b"".join(pack.pieces(r))
        except (ValueError,IndexError) as e:return e
    with store.opened() as db,ThreadPoolExecutor(3) as pool:
        for k in range(0,len(todo),AT_ONCE):
            got=list(pool.map(open_,[(r,to,bytes_(r)) for r,to in todo[k:k+AT_ONCE]]))  # one reader, in the order of the package
            def keep(d):
                d.executemany("INSERT OR REPLACE INTO looks VALUES(?,?)",[(s,json.dumps(f)) for _,s,f,_ in got if s]);d.executemany("INSERT OR REPLACE INTO seats VALUES(?,?,?,?)",[(key,to,s,json.dumps(w)) for to,s,_,w in got])
            store._all(db,keep);say(step="pixels",done=min(k+AT_ONCE,len(todo)),of=len(todo))
    known=store.seats(path);rows,_=chainner._package(path,game,find);back={to:r for r,to in modpacks._textures(pack,find)};facts=store.looks(x["sha"] for x in known.values() if x["sha"])
    at={x["sha"]:back[r["caminho"]] for r in rows if (x:=known.get(r["caminho"])) and x["sha"] and _worth(r["_told"]["map"]["value"],x["kind"] if r["_told"]["map"]["value"] is None else None,None,facts[x["sha"]]["vectors"],min(facts[x["sha"]]["width"],facts[x["sha"]]["height"]))}
    import threading
    gate=threading.Lock()
    def read(sha,side):
        with gate:b=bytes_(at[sha])
        if isinstance(b,Exception):raise b
        b=rework._dds(b)
        if hashlib.sha256(b).hexdigest()!=sha:raise ValueError("The package changed")
        return _decoded(b,side)
    bad=Counter(x["problem"] for x in (known.get(r["caminho"],{}) for r in rows) if x.get("problem"))
    return {"textures":len(rows),"pixels_measured_now":len(todo),"could_not_be_read":dict(bad.most_common(8)),"different_pictures":len({x["sha"] for x in known.values() if x["sha"]}),"pictures_worth_looking_at":len(at),"eyes":_passes(use,device,say,at,read) if use else []}

# ---- what the vectors say

_BANKS={}
SHIPPED=Path(__file__).with_name("vision")  # of models with a free license only
def bank(ident):
    """Public examples with their words and the limits that were measured for them: {ask: (rows, answers, limits)}. One that was made on this computer goes first. None: this model says nothing by itself, and only carries the words of the person."""
    import numpy as np
    for d in (store.place().parent/"banks",SHIPPED):
        a,b=d/f"{ident}.npz",d/f"{ident}.json"
        if not a.is_file() or not b.is_file() or is_link(a) or is_link(b):continue
        key=(str(a),a.stat().st_mtime_ns)
        if key not in _BANKS:
            z=np.load(a,allow_pickle=False);j=json.loads(b.read_text(encoding="utf-8"))
            if j.get("version")!=eyes.version(ident):continue  # made for other bytes of the model
            r=eyes.unit(z["rows"].astype(np.float32));_BANKS[key]={k:(r[v],[j["words"][k][i] for i in z[k][v]],{n:tuple(x) for n,x in j["limits"][k].items()}) for k in ("stuff","fine") for v in [np.flatnonzero(z[k]>=0)]}
        return _BANKS[key]
    return None
def _words_of_person():
    """{picture: {question: answer}}: what the person said of pictures, in every game. Pictures that measure are left out."""
    from . import memory,texture_kinds as kinds
    out={};no=store.kept_out()
    with memory._open() as db:db.execute(kinds._TABLE);rows=db.execute("SELECT key,ask,value FROM texture_answers WHERE key LIKE 'sha:%' ORDER BY at").fetchall()
    for k,ask,v in rows:
        if ask in ASKED and k[4:] not in no:out.setdefault(k[4:],{})[ask]=v
    return out
def sight(shas,use=None):
    """{picture: [(question, answer, by, why)]} and how it came. Only reads what is kept, so it costs no model and runs at every sort. use: only what these models saw, to compare them."""
    from . import texture_ask,texture_eye,texture_learn as learn
    shas=sorted({s for s in shas if s});out={};about={"eyes":[],"examples_of_the_person":{},"in_conflict":0}
    if not shas or not store.there():return out,None
    add=lambda s,*x:out.setdefault(s,[]).append(x);saw={}
    for i in (*_seen(shas),WORDS):
        if use is not None and i not in use:continue
        v=eyes.version(i);keys,rows=store.vectors(v,shas)
        if not keys:continue
        name=eyes.spec(i)["name"];about["eyes"].append({"eye":i,"pictures":len(keys)})
        if b:=bank(i):
            for ask,(K,A,limit) in b.items():
                for s,t in zip(keys,learn.nearest(K,A,rows)):
                    if a:=learn.clear(t,limit):add(s,ask,a.rpartition("/")[2],"eye",f"{name}: looks like public examples of it ({round(100*t[1])} of 100 votes; the limit was measured)")
        if i==WORDS and not b and (w:=eyes.words(rows)):
            for s,(n,lead) in zip(keys,w):
                if a:=texture_eye.answer(n,lead):add(s,"stuff",a,"eye",f"{name}: the sentence for it fits best (ahead by {lead:.3f}; the limit was measured)")
        if i!=WORDS:saw[i]=(keys,rows,b or {})
    # The words of the person go on through the model that saw the most and was measured as the best for the question; another one only where that one saw nothing.
    said=_words_of_person() if saw else {};known={i:store.vectors(eyes.version(i),said) for i in saw};most=max((len(x[0]) for x in saw.values()),default=0)
    for ask in ASKED:
        reached=set()
        for i in sorted(saw,key=lambda i:(len(saw[i][0])<.9*most,i not in FIRST.get(ask,()),-len(saw[i][0]))):
            keys,rows,b=saw[i];ks,K=known[i];have=[j for j,s in enumerate(ks) if ask in said[s]];new=[j for j,s in enumerate(keys) if s not in reached]
            if not have or not new:continue
            # Without public examples nobody can contradict, so a material goes only to what looks the same.
            public=(b[ask][0],[w.rpartition("/")[2] for w in b[ask][1]]) if ask in b else None;reached|={keys[j] for j in new};free=[j for j in new if ask not in said.get(keys[j],{})];A=[said[ks[j]][ask] for j in have];rule,check=learn.own_limit(K[have],A,ask)
            if rule and ask!="object" and not public:rule=(max(rule[0],learn.SAME),rule[1])
            given,conflict=learn.spread(K[have],A,rows[free],rule=rule,public=public)
            for r,(a,like,_) in given.items():add(keys[free[r]],ask,a,"alike",f"looks like a picture that you named ({like:.2f}, clearly ahead of every other word)")
            # Two words of the person for what looks the same: both are kept, so judge() leaves it open and says why.
            for r,(x,y,p,q) in conflict.items():add(keys[free[r]],ask,x,"alike",f"looks like a picture that you named ({p:.2f})");add(keys[free[r]],ask,y,"alike",f"looks as much like another one that you named ({q:.2f})")
            old=about["examples_of_the_person"].get(ask);now={"eye":i,"examples":len(have),"different_words":len(set(A)),"carried_to":len(given),"in_conflict":len(conflict),**({} if rule else {"not_carried_because":"your examples with different words look too much alike"}),**({"agree_with_each_other_percent":round(100*check[0],1)} if check else {})}
            about["examples_of_the_person"][ask]={**old,"carried_to":old["carried_to"]+len(given),"in_conflict":old["in_conflict"]+len(conflict)} if old else now;about["in_conflict"]+=len(conflict)
    for s,a in (texture_ask.kept(shas) if use is None else {}).items():
        for ask,(v,who) in a.items():add(s,ask,v,"reader",f"{who} said it twice, with the choices in another order")
    return out,about if about["eyes"] or out else None

# ---- what is still open, and what would help most

def _open_rows(what,ident,game=None,find=None):
    """[{path, sha, object, stuff, in_conflict}] of what may be a color, from a set or from a package."""
    from . import chainner
    if ident:
        with closing(sets._db(what,ident)) as db:v=[dict(r) for r in db.execute("SELECT path,sha,object,map,stuff,told,kind,own,seen FROM files WHERE looked=1 AND problem IS NULL AND skip=0")]
        return [{"path":r["path"],"sha":r["sha"],"object":r["object"],"stuff":r["stuff"],"fight":any((json.loads(r["told"] or "{}").get(a) or {}).get("against") and r[a] is None for a in ("object","stuff"))} for r in v if _worth(r["map"],r["kind"],r["own"],(json.loads(r["seen"] or "{}").get("pixels") or {}).get("vectors"),None)]
    rows,_=chainner._package(Path(what),game,find);seats=store.seats(what)
    return [{"path":r["caminho"],"sha":seats[r["caminho"]]["sha"],**{a:r["_told"][a]["value"] for a in ("object","stuff")},"fight":any(r["_told"][a].get("against") and r["_told"][a]["value"] is None for a in ("object","stuff"))} for r in rows if r["_told"]["map"]["value"] in (None,"color","emissive") and (seats.get(r["caminho"]) or {}).get("sha")]
def representatives(rows,count,*,ask=("object","stuff")):
    """([(path, how many textures it stands for)], facts) of what nobody knows. Each picture counts as often as a texture has it, and pictures that measure are never shown for learning."""
    import numpy as np
    from . import texture_learn as learn
    no=store.kept_out();open_=[r for r in rows if r["sha"] not in no and any(r[a] is None for a in ask)];many=Counter(r["sha"] for r in open_);path={}
    for r in open_:path.setdefault(r["sha"],r["path"])
    if not open_:return [],{"textures_open":0,"chosen":0}
    if not (i:=next(iter(_seen(many)),None)):raise ValueError("No picture of these was looked at yet: texture-vision look")
    keys,V=store.vectors(eyes.version(i),many)
    fight={r["sha"] for r in open_ if r["fight"]};said=_words_of_person();known=store.vectors(eyes.version(i),[s for s,a in said.items() if all(x in a for x in ask)])[1]
    w=np.array([many[s]*(1.5 if s in fight else 1) for s in keys],np.float32);v=learn.choose(V,count,learn.GROUP,known=known if len(known) else None,weight=w);reach=sum(n for _,n in v)
    return [(path[keys[j]],n) for j,n in v],{"eye":i,"textures_open":len(open_),"different_pictures":len(many),"looked_at":len(keys),"chosen":len(v),"pictures_they_stand_for":reach,"like":learn.GROUP}
def status():
    use=chosen();return {"kind":"texture-vision","providers":eyes.listed(),"used_by_itself":use,"why_none":None if use else "No model that looks is ready. Names, tables, models and pixels still answer. texture-vision get dinov2-small --authorized","answers_by_itself":{i:{"limits":{a:dict(x[2]) for a,x in b.items()}} if (b:=bank(i)) else None for i in use} if use else {},"store":store.status()}

def pick(what,ident,folder,*,count=60,game=None,find=None,root=None,authorized):
    """Numbered sheets with the few pictures that stand for the most others. what: a project (with ident) or a package (with root, the project that gets the pictures)."""
    from . import texture_sample as sample
    if not authorized:raise ValueError("Explicit authorization required")
    if type(count) is not int or not 1<=count<=300:raise ValueError("Choose 1 to 300 pictures")
    if not ident and root is None:raise ValueError("For a package, name the project that gets the pictures: --project")
    v,facts=representatives(_open_rows(what,ident,game,find),count)
    if not v:return {"status":"nothing_to_name",**facts}
    only={p:f"stands for {n}" for p,n in v};r=sample.of_set(what,ident,folder,only) if ident else sample.draw(what,root,folder,game=game,only=only,authorized=True);return {**r,"chosen_from":facts}
def teach(folder,*,package=None,authorized):
    """The words of the person on such a sheet, and how far they reach."""
    from . import chainner,texture_kinds as kinds,texture_sample as sample
    if not authorized:raise ValueError("Explicit authorization required")
    folder,d=sample._load(folder)
    if d.get("use")!="learn":raise ValueError("These pictures measure how right the answers are. Learning from them would spoil the measure: texture-vision pick makes sheets for learning")
    root=Path(d["project"])
    def count():
        if package:_,m=chainner._package(Path(package),d["game"],None);return {a:m["measures"][a]["answered"] for a in ASKED}
        o=kinds.overview(root,d["set"])["kinds"];return {a:sum(x["files"] for k,x in o[a].items() if k!="unknown") for a in ("object","stuff")}
    before=count();done=sample.teach(d,sample.labels(folder,d));after=count();_,about=sight([r["sha"] for r in d["files"]])
    return {"kind":"texture-vision-taught","named":done,"answered_before":before,"answered_now":after,"carried_to_pictures_that_look_the_same":(about or {}).get("examples_of_the_person",{}) if package is None else (chainner._package(Path(package),d["game"],None)[1]["vision"] or {}).get("examples_of_the_person",{}),"scope":"How many answers there are says nothing about how many are right. texture-sample score FOLDER --again measures it on pictures that taught nothing."}
def doubts(what,ident=None,*,game=None,find=None,most=100):
    """The pictures for a model with words: what is open or contradicts itself, one for each group that looks alike, the largest first. Where all fit, all are asked, also the ones that measure: an answer is no learning."""
    rows=_open_rows(what,ident,game,find);every={}
    for r in rows:
        if r["stuff"] is None:every.setdefault(r["sha"],r["path"])
    if len(every)<=most:return every,{"textures_open":sum(r["stuff"] is None for r in rows),"chosen":len(every)}
    try:v,facts=representatives(rows,most,ask=("stuff",));at={r["path"]:r["sha"] for r in rows};return {at[p]:p for p,_ in v},facts
    except ValueError:
        out={};[out.setdefault(r["sha"],r["path"]) for r in sorted(rows,key=lambda r:(not r["fight"],r["path"])) if r["stuff"] is None];return dict(list(out.items())[:most]),{"textures_open":len(rows),"chosen":min(most,len(out)),"why":"no vectors, so nothing is known of which look alike"}
def ask(what,ident=None,*,model="qwen3-vl-4b",server=None,name=None,game=None,find=None,most=100,device="auto",say=lambda **k:None):
    """Only what is left. The program is started for it and ended after it, so the card is free again."""
    from . import inside,modpacks,rework,texture_ask as reader,texture_kinds as kinds
    todo,facts=doubts(what,ident,game=game,find=find,most=most)
    if not todo:return {"status":"nothing_is_open",**facts}
    if ident:
        folder=Path(sets.load(what,ident)["folder"]);raw=lambda p:b"" if sets._linked(folder,p) else (folder/p).read_bytes()
    else:
        pack=inside.PACKS[inside.pack_kind(what)](Path(what));want=set(todo.values());at={to:r for r,to in modpacks._textures(pack,find) if to in want};raw=lambda p:rework._dds(b"".join(pack.pieces(at[p])))
    def picture(sha,p):
        b=raw(p)
        if hashlib.sha256(b).hexdigest()!=sha:raise ValueError("The file changed")
        return _decoded(b,reader.SIDE)
    pictures={s:(lambda s=s,p=p:picture(s,p)) for s,p in todo.items()}
    if server:r=reader.ask(pictures,server,model=name or model,name=name,say=say)
    else:
        with reader.Program(model,device=device) as p:r=reader.ask(pictures,p.url,model=model,key=p.key,say=say)
    if ident:kinds.sort(what,ident)
    return {"kind":"texture-vision-asked",**facts,**r}
def main(args):
    import sys
    from . import texture_ask as reader,texture_kinds as kinds
    a=args.action;last=[0.]
    def say(step,done,of):
        if time.monotonic()-last[0]>5 or done==of:last[0]=time.monotonic();print(f"{step}: {done} of {of}",file=sys.stderr,flush=True)
    if a=="status":return {**status(),"with_words":reader.listed()}
    need=lambda *v:None if all(x is not None for x in v) else (_ for _ in ()).throw(ValueError("Something is missing. texture-vision --help shows what goes with "+a))
    if a=="get":
        need(args.what);i=str(args.what);return reader.get(i,authorized=args.authorized) if i in reader.MODELS else eyes.get(i,authorized=args.authorized,accept=args.accept_license,brought=args.from_)
    need(args.what)
    if a=="teach":return teach(args.what,package=args.package,authorized=args.authorized)
    if not args.authorized:raise ValueError("Explicit authorization required")
    if a=="look":
        if not chosen(args.eye) and not args.pixels_only:raise ValueError("No model that looks is ready on this computer. See texture-vision status, or measure only the pixels with --pixels-only")
        eye=None if args.pixels_only else args.eye;r=look_set(args.what,args.set,eye=eye,device=args.device,say=say) if args.set else look_package(args.what,game=args.game,find=args.find,eye=eye,device=args.device,say=say)
        return {"kind":"texture-vision-looked",**r,**({"kinds":kinds.sort(args.what,args.set)["kinds"]} if args.set else {}),"then":"chainner inventory, texture-sample and texture-pipeline use it by themselves"}
    if a=="pick":need(args.out);return pick(args.what,args.set,args.out,count=args.count,game=args.game,find=args.find,root=args.project,authorized=True)
    return ask(args.what,args.set,model=args.model,server=args.server,name=args.name,game=args.game,find=args.find,most=args.count,device=args.device,say=say)
