"""How right the answers from vectors are, on public textures (benchmarks/vision-set.json, fetched by scripts/vision-set.py), for each model that looks.

    python scripts/bench-vision.py see FOLDER --eye dinov2-small [...]      looks at every picture, as it is and as an old game keeps it (128 pixels, BC1), and keeps the vectors in FOLDER/seen
    python scripts/bench-vision.py tell FOLDER [--to RESULT.json]           learns from ambientCG, sets the limits with one part of Poly Haven, measures with the other part and with a real game (0 A.D.)
    python scripts/bench-vision.py read FOLDER --model qwen3-vl-4b          asks a model with words about a few of them (slow without a card)
    python scripts/bench-vision.py try FOLDER --style describe             compares ways to put the question to it, on pictures that do not measure
    python scripts/bench-vision.py bank FOLDER --eye dinov2-small           writes the examples and limits that the engine uses: vectors, words and sources, no picture

The result has counts only. Nothing here says how right an answer is for another game: texture-sample measures that."""
import argparse,io,json,re,sys,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from PIL import Image
from reverseforge import dds,texture_eyes as eyes,texture_learn as learn
LIST=ROOT/"benchmarks"/"vision-set.json";FORMS=("clean","game")
def rows_of(folder):return [r for r in json.loads(LIST.read_text(encoding="utf-8"))["rows"] if (folder/r["from"]/(re.sub(r"[^\w-]","_",r["id"])+".png")).is_file()]
def picture(folder,r,form,side):
    im=Image.open(folder/r["from"]/(re.sub(r"[^\w-]","_",r["id"])+".png")).convert("RGB")
    if form=="game":
        k=128/max(im.size);im=im.resize(tuple(max(4,round(x*k/4)*4) for x in im.size),Image.Resampling.BOX) if k<1 else im
        if all(x%4==0 for x in im.size):im=Image.fromarray(dds.decode(dds.parse(dds.build([np.asarray(im.convert("RGBA"))],"bc1")))[...,:3])
    return eyes.prepared(im,side)
def see(folder,names,forms,device):
    rows=rows_of(folder);(folder/"seen").mkdir(exist_ok=True)
    for n in names:
        with eyes.Eye(n,device=device) as e,ThreadPoolExecutor(3) as pool:
            for form in forms:
                to=folder/"seen"/f"{n}-{form}.npz";old=dict(zip(*(lambda z:(z["ids"].tolist(),z["rows"]))(np.load(to)))) if to.is_file() else {};todo=[r for r in rows if r["from"]+"/"+r["id"] not in old]
                for i in range(0,len(todo),64):
                    v=todo[i:i+64]
                    for r,x in zip(v,e.see(list(pool.map(lambda r:picture(folder,r,form,e.e["side"]),v)))):old[r["from"]+"/"+r["id"]]=x
                    if i//64%8==7 or i+64>=len(todo):np.savez(to.with_name("."+to.name),ids=list(old),rows=np.stack(list(old.values())).astype(np.float16));to.with_name("."+to.name).replace(to)
            print(json.dumps(e.report()),flush=True)
def seen(folder,name,form,rows):
    z=np.load(folder/"seen"/f"{name}-{form}.npz");at={k:i for i,k in enumerate(z["ids"].tolist())};return eyes.unit(z["rows"][[at[r["from"]+"/"+r["id"]] for r in rows]].astype(np.float32))
def rate(told,truth):
    """Coverage and precision of answers; None is no answer."""
    from reverseforge.texture_sample import wilson
    got=[(a,b) for a,b in zip(told,truth) if a is not None];ok=sum(a==b for a,b in got);return {"textures":len(truth),"answered":len(got),"coverage_percent":round(100*len(got)/len(truth),1) if truth else None,"right":ok,"precision_percent":round(100*ok/len(got),1) if got else None,"between":wilson(ok,len(got))}
def each_(told,truth):
    out={}
    for n in sorted({*filter(None,told),*truth}):
        got=[b for a,b in zip(told,truth) if a==n];out[n]={"there_are":sum(b==n for b in truth),"said":len(got),"right":sum(b==n for b in got)}
    return out
def finer(r):return r["stuff"]+"/"+r["fine"] if r.get("fine") else None
def game_part(r):
    """The real game in two parts by the words of its names: one sets limits, the other measures."""
    import hashlib
    return "limits" if int(hashlib.sha256(("part"+re.sub(r"[\d_]+","",r["id"])).encode()).hexdigest()[:8],16)%100<50 else "measures"
def taught(folder,name,rows,forms=FORMS):
    """Examples and limits: learned from one maker; the limits have to hold for another maker and for one part of a real game, as the pictures are and as an old game keeps them."""
    L=[r for r in rows if r["use"]=="learn"];out={}
    for ask,of in (("stuff",lambda r:r.get("stuff")),("fine",finer)):
        l=[r for r in L if of(r)];K=np.concatenate([seen(folder,name,f,l) for f in forms]);A=[of(r) for r in l]*len(forms);many=[]
        for C in ([r for r in rows if r["use"]=="calibrate"],[r for r in rows if r["use"]=="game" and game_part(r)=="limits"]):
            if c:=[r for r in C if of(r) or r.get("no_surface")]:told=[t for f in forms for t in learn.nearest(K,A,seen(folder,name,f,c))];many.append((learn.limits(told,[of(r) for r in c]*len(forms)),Counter(t[0] for t in told)))
        out[ask]={"rows":K,"answers":A,"limits":learn.strictest(*many),"one_maker":many[0][0],"from":[r["from"]+"/"+r["id"] for r in l]*len(forms)}
    return out
def few(folder,name,form,rows,ask="object",counts=(15,30,60,120),seeds=(1,2,3,4,5),public=None):
    """The same with other parts of the pictures each time, and all together."""
    from reverseforge.texture_sample import wilson
    runs=[_few(folder,name,form,rows,ask,counts,s,public) for s in seeds];out={k:[r[k] for r in runs] for k in ("to_choose_from","measured_on")}
    for k in runs[0]:
        if k in out or not all(k in r for r in runs):continue
        v=[r[k] for r in runs];n,a,ok=(sum(x[y] for x in v) for y in ("textures","answered","right"));out[k]={"coverage_percent":round(100*a/n,1),"precision_percent":round(100*ok/a,1) if a else None,"precision_of_each_part":[x["precision_percent"] for x in v],"lead":[x["limit"] for x in v],"in_conflict":sum(x["in_conflict"] for x in v),"if_it_always_answered_percent":round(sum(x["if_it_always_answered_percent"] for x in v)/len(v),1)}
    return out
def _few(folder,name,form,rows,ask,counts,seed,public=None):
    """A person names a few pictures of a game; what is said of the others. The others never help to choose, and the pictures that measure are of other names than the ones to choose from."""
    import hashlib
    G=[r for r in rows if r["use"]=="game" and r.get(ask)];of=lambda r:int(hashlib.sha256((str(seed)+re.sub(r"[\d_]+","",r["id"])).encode()).hexdigest()[:8],16)%100<60
    pool=[r for r in G if of(r)];test=[r for r in G if not of(r)];P=seen(folder,name,form,pool);T=seen(folder,name,form,test);truth=[r[ask] for r in test];out={"to_choose_from":len(pool),"measured_on":len(test)};rng=np.random.default_rng(seed)
    for n in counts:
        if n>=len(pool):continue
        for how,ids in (("chosen",[i for i,_ in learn.choose(P,n,learn.GROUP)]),("by_chance",rng.permutation(len(pool))[:n].tolist())):
            a=[pool[i][ask] for i in ids];rule,check=learn.own_limit(P[ids],a,ask);given,conflict=learn.spread(P[ids],a,T,rule=rule,public=public);free=learn.spread(P[ids],a,T,rule=(-2,0),most=10**9)[0]
            out[f"{n} {how}"]={**rate([given[i][0] if i in given else None for i in range(len(test))],truth),"limit":rule and round(rule[1],2),"in_conflict":len(conflict),"if_it_always_answered_percent":round(100*np.mean([free[i][0]==t for i,t in enumerate(truth)]),1)}
    return out
def tell(folder,names,to):
    rows=rows_of(folder);E=[r for r in rows if r["use"]=="evaluate"];G=[r for r in rows if r["use"]=="game"];M=[r for r in G if game_part(r)=="measures"];out={"kind":"vision-benchmark","pictures":dict(Counter(r["use"] for r in rows)),"eyes":{}}
    for name in names:
        if not all((folder/"seen"/f"{name}-{f}.npz").is_file() for f in FORMS):continue
        t=taught(folder,name,rows);o=out["eyes"][name]={"limits":{a:{k:[round(y,3) for y in v] for k,v in x["limits"].items()} for a,x in t.items()}}
        for form in FORMS:
            q=o[form]={}
            for ask,of in (("stuff",lambda r:r.get("stuff")),("fine",finer)):
                for where,v in (("other_maker",E),("real_game",M)):
                    v=[r for r in v if of(r)];truth=[of(r) for r in v]
                    if not v:continue
                    told=learn.nearest(t[ask]["rows"],t[ask]["answers"],seen(folder,name,form,v));said=[learn.clear(x,t[ask]["limits"]) for x in told]
                    q[f"{ask} {where}"]={**rate(said,truth),"with_limits_of_one_maker":rate([learn.clear(x,t[ask]["one_maker"]) for x in told],truth),"if_it_always_answered_percent":round(100*np.mean([a[0]==b for a,b in zip(told,truth)]),1),"each":each_(said,truth)}
            v=[r for r in M if r.get("no_surface")];said=[learn.clear(x,t["stuff"]["limits"]) for x in learn.nearest(t["stuff"]["rows"],t["stuff"]["answers"],seen(folder,name,form,v))] if v else []
            q["no_surface"]={"pictures":len(v),"got_a_material":sum(s is not None for s in said),"each":{k:f"{sum(s is not None for s,r in zip(said,v) if r['object']==k)} of {sum(r['object']==k for r in v)}" for k in sorted({r['object'] for r in v})}}
            # The engine never carries the words of a person through SigLIP 2: its likenesses have another scale, and with these rules 69 of 100 were right.
            if G and name!="siglip2-base":q["few_examples object"]=few(folder,name,form,rows);q["few_examples stuff"]=few(folder,name,form,rows,"stuff",(15,30,60),public=(t["stuff"]["rows"],t["stuff"]["answers"]));q["few_examples stuff other_maker"]=few(folder,name,form,[{**r,"use":"game"} for r in rows if r["from"]=="polyhaven"],"stuff",(15,30,60,120),public=(t["stuff"]["rows"],t["stuff"]["answers"]))
            if name=="siglip2-base":
                from reverseforge import texture_eye
                for where,v in (("other_maker",E),("real_game",[r for r in M if r.get("stuff")]),("no_surface",v)):
                    said=[texture_eye.answer(*x) for x in eyes.words(seen(folder,name,form,v))];q["sentences "+where]=rate(said,[r.get("stuff") for r in v])
    s=json.dumps(out,indent=1)+"\n"
    if to:to.write_text(s,encoding="utf-8",newline="\n")
    return out
def bank(folder,names,to):
    """What the engine reads (texture_vision.bank): numbers of public pictures, rounded to one byte each, and the limits measured with exactly those numbers. From pictures in the public domain only."""
    rows=rows_of(folder);to.mkdir(parents=True,exist_ok=True)
    for name in names:
        L=[r for r in rows if r["use"]=="learn" and (r.get("stuff") or r.get("fine"))]
        if bad:={r["from"] for r in L}-{"ambientcg"}:raise SystemExit(f"only pictures in the public domain go in: {bad}")
        t=taught(folder,name,rows);at=lambda of,words:np.array([words.index(of(r)) if of(r) else -1 for r in L]*len(FORMS),np.int16);ways={"stuff":lambda r:r.get("stuff"),"fine":finer};words={a:sorted({f(r) for r in L if f(r)}) for a,f in ways.items()}
        v=np.concatenate([seen(folder,name,f,L) for f in FORMS]);v=np.round(v/np.abs(v).max(1,keepdims=True)*127).astype(np.int8);np.savez_compressed(to/f"{name}.npz",rows=v,**{a:at(f,words[a]) for a,f in ways.items()})
        about={"version":eyes.version(name),"words":words,"limits":{a:{k:[float(y) for y in x] for k,x in t[a]["limits"].items()} for a in ways},"examples":{"from":"ambientCG (ambientcg.com), CC0 1.0","pictures":len(L),"each_seen_as":["it is","128 pixels, BC1"]},"limits_hold_for":"Poly Haven (one part, CC0 1.0) and one part of 0 A.D.; counts only, nothing of those pictures is in here","made_by":"scripts/bench-vision.py bank","list":"benchmarks/vision-set.json"}
        (to/f"{name}.json").write_text(json.dumps(about,indent=1)+"\n",encoding="utf-8",newline="\n");print(name,len(L),{a:len(x) for a,x in about["limits"].items()},(to/f"{name}.npz").stat().st_size)
def try_(folder,model,each,to,style):
    """How a question is best put, on pictures that nothing is measured with (ambientCG), with all that the model says."""
    import importlib.util
    from reverseforge import texture_ask as reader
    s=importlib.util.spec_from_file_location("vision_set",ROOT/"scripts"/"vision-set.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);here={r["from"]+"/"+r["id"] for r in rows_of(folder)};rows=[r for r in m.part(json.loads(LIST.read_text(encoding="utf-8"))["rows"],each,("learn",)) if r["from"]+"/"+r["id"] in here];told=[];heard=reader.read
    def keep(text):told.append(text);return heard(text)
    reader.read=keep;out=[]
    with reader.Program(model,device="cpu") as p:
        for r in rows:
            png=io.BytesIO();Image.fromarray(picture(folder,r,"clean",reader.SIDE)).save(png,"PNG");told.clear();a=[reader._one(p.url,p.key,model,png.getvalue(),t,600,style) for t in (False,True)];out.append({"id":r["id"],"stuff":r["stuff"],"fine":r.get("fine"),"said":a,"text":list(told)});print(json.dumps(out[-1]),flush=True)
    d={"style":style}
    for k in ("stuff","fine"):
        v=[r for r in out if r[k]];truth=[r[k] for r in v]
        for how,f in (("twice",lambda a:a[0][k] if a[0] and a[1] and a[0][k]==a[1][k] else None),("first",lambda a:(a[0] or {}).get(k))):d[k+" "+how]=rate([(lambda x:None if x=="unknown" else x)(f(r["said"])) for r in v],truth)
    print("TRIED "+json.dumps(d))
def read(folder,model,each,to,server=None):
    """A model with words, asked by the code of the engine about a few pictures that no other step learned from."""
    import importlib.util,platform
    from reverseforge import texture_ask as reader
    s=importlib.util.spec_from_file_location("vision_set",ROOT/"scripts"/"vision-set.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);here={r["from"]+"/"+r["id"] for r in rows_of(folder)};rows=[r for r in m.part(json.loads(LIST.read_text(encoding="utf-8"))["rows"],each) if r["from"]+"/"+r["id"] in here];key=lambda r:"bench/"+r["sha256"]
    pictures={key(r):(lambda r=r:picture(folder,r,"clean" if r["from"]=="0ad" else "game",reader.SIDE)) for r in rows};begun=time.perf_counter()
    with reader.Program(model,device="cpu") as p:start=time.perf_counter()-begun;report=reader.ask(pictures,p.url,model=model,key=p.key,say=lambda **k:print(k,file=sys.stderr,flush=True))
    got=reader.store.heard(reader.version(model),pictures);out={"kind":"reader-benchmark","model":model,"prompt":reader.PROMPT,"system":platform.system(),"start_seconds":round(start,1),**report,"answers":{r["from"]+"/"+r["id"]:{"same":got[key(r)]["same"],"said":got[key(r)]["said"]} for r in rows if key(r) in got}}
    for how,pick in (("said_twice",lambda a,k:a["same"].get(k)),("first_word",lambda a,k:(a["said"][0] or {}).get(k))):
        o=out[how]={}
        for name,v,of,k in (("stuff other_maker",[r for r in rows if r["use"]=="evaluate"],lambda r:r["stuff"],"stuff"),("fine other_maker",[r for r in rows if r["use"]=="evaluate" and r.get("fine")],lambda r:r["fine"],"fine"),("stuff real_game",[r for r in rows if r["use"]=="game" and r.get("stuff")],lambda r:r["stuff"],"stuff"),("object real_game",[r for r in rows if r["use"]=="game"],lambda r:r["object"],"object")):
            if v:
                said=[(lambda x:None if x=="unknown" else x)(pick(got[key(r)],k)) for r in v];truth=[of(r) for r in v];o[name]={**rate(said,truth),"each":each_(said,truth),"wrong":dict(Counter(f"said {a}, is {b}" for a,b in zip(said,truth) if a and a!=b).most_common(15))}
    s=json.dumps(out,indent=1)+"\n"
    if to:to.write_text(s,encoding="utf-8",newline="\n")
    print(s)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("do",choices=("see","tell","bank","read","try"));a.add_argument("folder",type=Path);a.add_argument("--eye",nargs="+",default=["dinov2-small"]);a.add_argument("--form",nargs="+",default=list(FORMS),choices=FORMS);a.add_argument("--device",default="auto");a.add_argument("--to",type=Path);a.add_argument("--model",default="qwen3-vl-4b");a.add_argument("--each",type=int,default=6);a.add_argument("--style",default="words-first")
    x=a.parse_args()
    if x.do=="see":see(x.folder,x.eye,x.form,x.device)
    elif x.do=="tell":print(json.dumps(tell(x.folder,x.eye,x.to),indent=1))
    elif x.do=="read":read(x.folder,x.model,x.each,x.to)
    elif x.do=="try":try_(x.folder,x.model,x.each,x.to,x.style)
    elif x.do=="bank":bank(x.folder,x.eye,x.to or ROOT/"reverseforge"/"vision")
