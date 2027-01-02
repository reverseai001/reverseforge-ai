"""Where the time goes when models look at the textures of a package: reading, decoding, making ready, the model, the store. And whether another way would be faster on this card.

    python scripts/bench-eyes.py PACKAGE --out FOLDER                       about 1500 textures; some minutes
    python scripts/bench-eyes.py PACKAGE --out FOLDER --precisions          also fp32, fp16 and bf16 with 8, 16, 32, 64 and 128 pictures at once, and what that does to the answers
    python scripts/bench-eyes.py PACKAGE --out FOLDER --precisions --labels FOLDER_OF_THE_SAMPLE    also how many answers are right in each precision

Only reads: the package, the models, and eyes.db (opened for reading, for how long the real passes took). What it stores to measure the store goes into a temporary file. No texture is written and no name of
the game is in the result, FOLDER/medida.json. "today" calls the very functions of texture-vision look in the order in which it calls them; "once" is reverseforge/texture_fast.py, which the engine does not use yet."""
import argparse,hashlib,json,os,platform,random,sqlite3,subprocess,sys,tempfile,threading,time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from reverseforge import inside,modpacks,rework,texture_eyes as eyes,texture_fast as fast,texture_learn as learn,texture_vectors as store,texture_vision as vision
WINDOW=50
def say(*a):print(*a,file=sys.stderr,flush=True)
def real_passes():
    """What the passes of texture-vision look noted themselves. Read only."""
    p=store.place()
    if not p.is_file():return []
    with closing(sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=30)) as db:v=[json.loads(x) for x, in db.execute("SELECT said FROM runs WHERE what='look' ORDER BY at")]
    keep=("eye","device","precision","batch","pictures","seconds","pictures_per_second","seconds_with_reading","could_not_be_read","card_memory_peak_mb");return [{k:x.get(k) for k in keep}|{"seconds_outside_the_model":round(x["seconds_with_reading"]-x["seconds"],1)} for x in v[-12:] if x.get("seconds_with_reading") is not None]
def working():
    """Seconds since somebody wrote to the store, or None."""
    p=store.place();v=[q.stat().st_mtime for q in (p,p.with_name(p.name+"-wal")) if q.is_file()];return time.time()-max(v) if v else None
def card():
    try:x=subprocess.run(["nvidia-smi","--query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu,clocks.max.graphics,power.limit","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=20).stdout.strip().splitlines()[0].split(", ")
    except (OSError,subprocess.SubprocessError,IndexError):return None
    return dict(zip(("name","driver","memory_mb","memory_used_mb","busy_percent","most_mhz","watts"),x))
def windows(rows,count,seed):
    """Runs of textures that lie side by side, as a whole pass meets them, from all over the package: (the sample, others of the same kind that nobody has read here yet)."""
    w=[rows[i:i+WINDOW] for i in range(0,len(rows),WINDOW)];random.Random(seed).shuffle(w);n=max(1,-(-count//WINDOW));put=lambda v:[x for y in sorted(v,key=lambda y:y[0][0]["offset"] if "offset" in y[0][0] else 0) for x in y]
    return put(w[:n])[:count],put(w[n:2*n])[:count],put(w[2*n:3*n])[:count]
class Store:
    def __init__(self,folder):
        self.db=sqlite3.connect(Path(folder)/"try.db",isolation_level=None);self.db.execute("PRAGMA journal_mode=WAL");self.db.execute("PRAGMA synchronous=NORMAL");self.seconds=0.
        for s in store._SQL.split(";"):self.db.execute(s)
    def timed(self,f,*a):t=time.perf_counter();f(self.db,*a);self.seconds+=time.perf_counter()-t
def disk(pack,rows):
    """Only the bytes, as they lie in the package."""
    n=[0];t=time.perf_counter();old=pack.path;pack.path=fast._Path(old,lambda s:n.__setitem__(0,n[0]+s))
    try:
        for r,_ in rows:
            for _ in pack.pieces(r):pass
    finally:pack.path=old
    return {"textures":len(rows),"packed_mb":round(sum(r.get("packed") or 0 for r,_ in rows)/2**20,1),"seconds_waiting_for_the_disk":round(n[0],3),"seconds_with_unpacking":round(time.perf_counter()-t,3)}
def today(pack,rows,use,device,folder):
    """texture_vision.look_package: the pass over the pixels, then each model with its own reading, in the order of the SHA-256. Three threads."""
    c=fast.Clock();out={"passes":{}};at={};gate=threading.Lock();kept=Store(folder);wall=time.perf_counter();old=pack.path
    if hasattr(old,"open"):pack.path=fast._Path(old,lambda s:c.add("read",s))
    def raw(r):
        t=time.perf_counter()
        try:return b"".join(pack.pieces(r)) if r["size"]<=rework.MOST_FILE else ValueError("too large")
        except (ValueError,IndexError) as e:return e
        finally:c.add("read_and_unpack",time.perf_counter()-t)
    def first(x):
        r,to,b=x;t=time.perf_counter()
        def lap(k):nonlocal t;n=time.perf_counter();c.add(k,n-t);t=n
        try:
            if isinstance(b,Exception):raise b
            b=rework._dds(b);lap("to_dds");s=hashlib.sha256(b).hexdigest();lap("sha256");f=vision._facts(to,b);lap("facts");return r,to,s,f[0]
        except fast.WRONG:return r,to,None,None
    try:
        with ThreadPoolExecutor(3) as pool:
            for k in range(0,len(rows),vision.AT_ONCE):
                got=list(pool.map(first,[(r,to,raw(r)) for r,to in rows[k:k+vision.AT_ONCE]]))
                kept.timed(lambda db:store._all(db,lambda d:(d.executemany("INSERT OR REPLACE INTO looks VALUES(?,?)",[(s,json.dumps(f)) for _,_,s,f in got if s]),d.executemany("INSERT OR REPLACE INTO seats VALUES(?,?,?,?)",[("try",to,s,"{}") for _,to,s,_ in got]))))
                at|={s:r for r,_,s,f in got if s and not f["vectors"] and min(f["width"],f["height"])>=vision.LEAST}
        c.add("store",kept.seconds);out["passes"]["pixels"]={"seconds":round(time.perf_counter()-wall,2),"textures":len(rows),"work":{k:round(v,2) for k,v in c.spent.items()}};pictures={}
        for i in use:
            c.spent.clear();kept.seconds=0.;t0=time.perf_counter()
            with eyes.Eye(i,device=device) as e,ThreadPoolExecutor(3) as pool:
                loaded=time.perf_counter()-t0;todo=sorted(at);part=max(vision.AT_ONCE,e.batch)
                def one(s):
                    with gate:b=raw(at[s])
                    try:
                        if isinstance(b,Exception):raise b
                        return s,fast.look(lambda:b,"",e.e["side"],clock=c)[2]
                    except fast.WRONG:return s,None
                for k in range(0,len(todo),part):
                    got=[x for x in pool.map(one,todo[k:k+part]) if x[1] is not None];pictures|=dict(got)
                    if got:v=e.see([p for _,p in got]);kept.timed(store.put,eyes.version(i),[s for s,_ in got],v)
                c.add("model",e.seconds);c.add("store",kept.seconds);rep=e.report()
            out["passes"][i]={"seconds":round(time.perf_counter()-t0,2),"start":round(loaded,2),"pictures":e.seen,"device":rep["device"],"precision":rep["precision"],"batch":rep["batch"],"model_pictures_per_second":rep["pictures_per_second"],"card_memory_peak_mb":rep["card_memory_peak_mb"],"work":{k:round(v,2) for k,v in c.spent.items() if v>=.005}}
        out["seconds"]=round(time.perf_counter()-wall,2);out["different_pictures_for_the_models"]=len(at);return out,pictures
    finally:pack.path=old;kept.db.close()
def once(pack,kind,rows,use,device,workers,folder):
    """texture_fast.stream: each texture read once for the pixels and for all models."""
    c=fast.Clock();kept=Store(folder);old=pack.path;wall=time.perf_counter();pack.path=fast._Path(old,lambda s:c.add("read",s));run={}
    try:
        for i in use:run[i]=fast.Runner(i,device=device)
        loaded=time.perf_counter()-wall;vec={i:{} for i in use}
        def keep(i,shas,v):kept.timed(store.put,eyes.version(i),shas,v);vec[i].update(zip(shas,v))
        r=fast.stream(pack,rows,run,keep,kind=kind,workers=workers,facts=lambda n,b:vision._facts(n,b)[0],wanted=lambda f:not f["vectors"] and min(f["width"],f["height"])>=vision.LEAST,clock=c,most=rework.MOST_FILE);c.add("store",kept.seconds)
        return {"threads":workers,"seconds":round(time.perf_counter()-wall,2),"start":round(loaded,2),**{k:r[k] for k in ("textures","seen","same_picture_or_seen_before","not_for_the_models")},"could_not_be_read":sum(r["could_not_be_read"].values()),"work":{k:round(v,2) for k,v in c.spent.items()}},vec
    finally:
        pack.path=old;kept.db.close()
        for x in run.values():x.close()
def told(ident,rows):
    """What the public examples say of each picture, through the limits of the engine. None: this model has none."""
    b=vision.bank(ident);return b and {ask:[learn.clear(t,limit) for t in learn.nearest(K,A,rows)] for ask,(K,A,limit) in b.items()}
def precisions(ident,pictures,device,truth=None):
    """Each precision and batch on the same pictures. truth: the material that the person wrote, or None, for each picture."""
    out=[];ref=first=None
    for p in fast.PRECISIONS:
        r=fast.Runner(ident,precision=p,device=device);t=r.torch;gpu=r.device=="cuda"
        try:
            now=time.perf_counter();r.see(pictures[:8 if gpu else 2]);begin=time.perf_counter()-now;rest=t.cuda.memory_allocated() if gpu else 0;few=pictures[:256 if gpu else 2]
            def measure(n):
                if gpu:t.cuda.reset_peak_memory_stats()
                try:
                    r.see(few[:n],n);done=0;now=time.perf_counter();much=1.5 if gpu else 0
                    while done==0 or time.perf_counter()-now<much:r.see(few,n);done+=len(few)
                except t.OutOfMemoryError:t.cuda.empty_cache();raise MemoryError from None
                return done/(time.perf_counter()-now),t.cuda.max_memory_allocated() if gpu else 0,rest
            best,tried=fast.fit(measure,lambda:t.cuda.mem_get_info()[0] if gpu else 1<<40,sizes=(*fast.BATCHES,128) if gpu else (2,));v=r.see(pictures if gpu else pictures[:4],best or 1)
            x={"precision":p,"weights":r.where(),"start":{**{k:round(s,2) for k,s in r.took.items()},"first_pictures":round(begin,2)},"batches":[{**{k:y for k,y in z.items() if k!="peak"},**({"card_memory_peak_mb":round(z["peak"]/2**20)} if "peak" in z and gpu else {})} for z in tried],"smallest_batch_as_fast_as_the_best":best}
        finally:r.close()
        a=told(ident,v)
        if ref is None:ref,first=v,a
        else:x["against_fp32"]={**fast.same(ref,v),**({"answers":{ask:{"said":sum(y is not None for y in a[ask]),"other_than_fp32":sum(y!=z for y,z in zip(a[ask],first[ask]))} for ask in a}} if a else {})}
        if truth and a:
            pairs=[(y,z) for y,z in zip(a["stuff"],truth) if z];got=[(y,z) for y,z in pairs if y];x["material_by_your_labels"]={"labels":len(pairs),"answered":len(got),"right":sum(y==z for y,z in got)}
        out.append(x)
    return out
def labelled(folder,pack,rows):
    """The pictures of the sample that have a material in rotular.csv, read out of the package again."""
    from reverseforge import texture_sample as sample
    folder,d=sample._load(folder);said=sample.labels(folder,d);back={to:r for r,to in rows};out=[]
    for f in d["files"]:
        w=said.get(f["number"],{}).get("stuff");r=back.get(f["path"])
        if w and w!=sample.NO_IDEA and r:
            try:out.append((fast.look(lambda:b"".join(pack.pieces(r)),"",224)[2],w))
            except fast.WRONG:pass
    return out
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("package",type=Path);a.add_argument("--out",type=Path,required=True);a.add_argument("--textures",type=int,default=1500);a.add_argument("--eye",nargs="+",default=["dinov2-small","dinov3-small"],choices=list(eyes.EYES));a.add_argument("--device",choices=("cuda","cpu"),default="cuda");a.add_argument("--threads",nargs="+",type=int);a.add_argument("--precisions",action="store_true");a.add_argument("--labels",type=Path);a.add_argument("--seed",type=int,default=1);a.add_argument("--anyway",action="store_true",help="also while something else uses the card or writes to the store");o=a.parse_args()
    t=time.perf_counter()
    import torch
    started=time.perf_counter()-t;gpu=o.device=="cuda"
    if gpu and not torch.cuda.is_available():sys.exit("PyTorch finds no card. Nothing was measured: numbers of the processor would say nothing about it")
    c=card();last=working()
    if not o.anyway and last is not None and last<120:sys.exit("The store of the vectors was written less than two minutes ago: texture-vision may be at work. Wait for it, or say --anyway")
    if not o.anyway and c and float(c["busy_percent"] or 0)>25:sys.exit(f"The card is {c['busy_percent']}% busy with something else. Close it, or say --anyway")
    o.out.mkdir(parents=True,exist_ok=True);to=o.out/"medida.json";kind=inside.pack_kind(o.package);pack=inside.PACKS[kind](o.package);allrows=list(modpacks._textures(pack,None));sample,cold,odd=windows(allrows,o.textures,o.seed)
    from reverseforge.texture_eyes import lacking
    import PIL
    r={"kind":"bench-eyes","schema_version":1,"where":{"system":platform.platform(),"processors":os.cpu_count(),"python":platform.python_version(),"torch":torch.__version__,"numpy":np.__version__,"pillow":PIL.__version__,"card":torch.cuda.get_device_name(0) if gpu else None,"card_says":c,"built_for":torch.cuda.get_arch_list() if gpu else None,"bf16":torch.cuda.is_bf16_supported() if gpu else None},"seconds_to_load_pytorch":round(started,2),"package":{"kind":kind,"textures":len(allrows)},"your_real_passes":real_passes()}
    if not gpu:r["warning"]="measured on the processor: says nothing about a card"
    def write():to.write_text(json.dumps(r,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n")
    if cold and odd:
        say("Disco: partes do pacote que esta medida ainda nao leu");mix=sorted(odd,key=lambda x:hashlib.sha256(x[1].encode()).digest());r["disk"]={"note":"first reading here; Windows may still have had parts in memory","in_the_order_of_the_package":disk(pack,cold),"in_a_mixed_order_as_the_models_read_today":disk(pack,mix)};write()
    disk(pack,sample)  # so that every way below finds the same files in the memory of the system
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        d=Path(tmp);(d/"a").mkdir();say("O caminho de hoje");r["today"],pictures=today(pack,sample,o.eye,o.device,d/"a");write();r["once"]=[]
        n=os.cpu_count() or 4
        for w in o.threads or sorted({3,min(6,n),min(12,n)}):
            (d/str(w)).mkdir();say(f"Uma leitura so, {w} threads");x,vec=once(pack,kind,sample,o.eye,o.device,w,d/str(w));r["once"].append(x);write()
    keys=sorted(pictures);P=[pictures[s] for s in keys]
    r["once_gives_the_same_vectors"]={}
    for i in o.eye:
        with eyes.Eye(i,device="gpu" if gpu else "cpu") as e:v=e.see(P)
        r["once_gives_the_same_vectors"][i]={**fast.same(v,np.stack([vec[i][s] for s in keys])),"same_pictures":set(vec[i])==set(keys)}
    write()
    if o.precisions:
        L=labelled(o.labels,pack,allrows) if o.labels else [];Q=[*(p for p,_ in L),*P];truth=[w for _,w in L]+[None]*len(P);r["precisions"]={}
        for i in o.eye:say(f"Precisoes de {i}");r["precisions"][i]=precisions(i,Q,o.device,truth if L else None);write()
    b=min(r["once"],key=lambda x:x["seconds"]);r["summary"]={"today_seconds":r["today"]["seconds"],"once_seconds":b["seconds"],"once_threads":b["threads"],"times_as_fast":round(r["today"]["seconds"]/b["seconds"],2)};write()
    say("");say(f"{len(sample)} texturas, {len(keys)} imagens diferentes para os modelos")
    for k,x in r["today"]["passes"].items():say(f"  hoje  {k:<14}{x['seconds']:>8.1f} s   "+", ".join(f"{a} {s:.1f}" for a,s in sorted(x["work"].items(),key=lambda y:-y[1])))
    for x in r["once"]:say(f"  uma leitura, {x['threads']:>2} threads{x['seconds']:>8.1f} s   "+", ".join(f"{a} {s:.1f}" for a,s in sorted(x["work"].items(),key=lambda y:-y[1])))
    say("  (o trabalho por etapa soma todas as threads, por isso passa do tempo total; read e parte de read_and_unpack)");print(json.dumps(r["summary"]|{"result":str(to)},ensure_ascii=False))
if __name__=="__main__":main()
