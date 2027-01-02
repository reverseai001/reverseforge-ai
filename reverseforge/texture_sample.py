"""How right the answers about textures are, measured on textures of the real game that a person labelled.

    draw(package, project, folder)   a sample of every kind of place, ending and answer; only these are taken out, looked at and judged as all others are
    score(folder)                    coverage, precision, confidence and open answers, each on its own, out of what the person wrote

The person sees numbered pictures and an empty table: neither a name nor what the engine thinks, because both would lead the answer. What was said before is kept beside it
(amostra.json) and compared only in score(). Each part of the package (stratum) counts as much as it has textures, so a rare kind can be looked at without bending the whole.
A picture of the game never leaves this computer, and score() writes no name of a file."""
import csv
import hashlib
import json
import math
import time
from collections import Counter,defaultdict
from contextlib import closing
from pathlib import Path
from . import chainner,modpacks,texture_kinds as kinds,texture_sets as sets,texture_vectors
from .evidence import is_link,load_object
from .largefiles import MIB

RECORD="amostra.json";TABLE="rotular.csv";WORDS="palavras.txt";PICTURES="texturas";SHEETS="folhas";MOST=1000;LEAST=2;ACROSS=6;DOWN=4;SIDE=240;ENOUGH=30
OBJECT={"ground":"Chão","sky":"Céu","architecture":"Arquitetura","walls":"Parede","vegetation":"Vegetação","water":"Água","characters":"Personagem","skin":"Pele","clothes":"Roupa","weapons":"Arma","creatures":"Criatura","objects":"Objeto","interface":"Interface","effects":"Efeito","other":"Outro"}
SAY={"mapa":{**{k:v.split("/")[0] for k,v in chainner.MAP.items()},"subsurface":"Subsurface","mask":"Mascara","other":"Outro"},"material":{**chainner.MATERIAL,"sand":"Areia","earth":"Terra","water":"Água","other":"Outro"},"objeto":OBJECT,"submaterial":chainner.FINE}
ASK={"mapa":"map","material":"stuff","objeto":"object","submaterial":"fine"};NO_IDEA="nao sei"
PLAIN=str.maketrans("áàãâéêíóôõúç","aaaaeeiooouc")
def _plain(t):return " ".join(t.strip().casefold().translate(PLAIN).split())
READ={col:{_plain(x):k for k,v in t.items() for x in (v,k)} for col,t in SAY.items()}
READ["mapa"]|={"albedo":"color","cor":"color","diffuse":"color","ao":"ao","altura":"height","especular":"specular","metalico":"metallic","opacidade":"opacity","emissivo":"emissive","combinado":"packed"}

def stratum(row):
    """Where it lies, how its name ends, and what was said of it. Codes of places are no places."""
    p=row["caminho"].lower().split("/")[:-1];p=p[p.index("artdata")+1:] if "artdata" in p else p;at="/".join([x for x in p if not any(c.isdigit() for c in x)][:2]) or "raiz"
    return " | ".join((at,"final "+row["final"] if row["final"] else "sem final","mapa "+row["mapa"],"material "+("aberto" if row["material"]=="Revisar" else "dito")))
def choose(rows,count,seed=1):
    """{path: stratum}: two of each part first, the largest parts before the others, and the rest by the square root of their size. The same seed gives the same textures."""
    by=defaultdict(list)
    for r in rows:by[stratum(r)].append(r["caminho"])
    for k,v in by.items():v.sort(key=lambda p:hashlib.sha256(f"{seed}/{p}".encode()).digest())
    order=sorted(by,key=lambda k:(-len(by[k]),k));take=dict.fromkeys(order,0);left=min(count,len(rows))
    for _ in range(LEAST):
        for k in order:
            if left and take[k]<len(by[k]):take[k]+=1;left-=1
    while left:
        k=max((k for k in order if take[k]<len(by[k])),key=lambda k:(math.sqrt(len(by[k]))/(take[k]+1),k));take[k]+=1;left-=1
    return {p:k for k in order for p in by[k][:take[k]]},{k:{"textures":len(by[k]),"taken":take[k]} for k in order}
def _sheets(folder,rows,to):
    """Numbered pictures on gray, without a name."""
    from PIL import Image,ImageDraw,ImageFont
    from .textureforge import _read
    font=ImageFont.load_default(size=18);to.mkdir();each=ACROSS*DOWN
    for s in range(0,len(rows),each):
        page=Image.new("RGB",(ACROSS*(SIDE+16)+16,DOWN*(SIDE+44)+16),(96,96,96));d=ImageDraw.Draw(page)
        for i,r in enumerate(rows[s:s+each]):
            x,y=16+i%ACROSS*(SIDE+16),16+i//ACROSS*(SIDE+44);d.text((x,y),f"{r['number']}   {r['width']}x{r['height']}"+("   com alfa" if r["alpha"] else ""),fill=(255,255,255),font=font)
            try:im=_read(folder/r["path"])[0].convert("RGB");im.thumbnail((SIDE,SIDE));page.paste(im,(x,y+24))
            except (ValueError,OSError,SyntaxError,NotImplementedError):d.text((x,y+60),"nao abre",fill=(255,210,120),font=font)
        page.save(to/f"folha-{s//each+1:02}.png")
def _rows(root,ident,order,stratum_of,before=None):
    """What is known of the textures of a set, in an order that says nothing."""
    with closing(sets._db(root,ident)) as db:v=[dict(r) for r in db.execute("SELECT * FROM files WHERE looked=1 ORDER BY path") if r["path"] in stratum_of]
    v.sort(key=lambda r:hashlib.sha256(f"{order}#{r['path']}".encode()).digest());out=[];short=lambda a:{k:a.get(k) for k in ("value","trust","by")}
    for i,r in enumerate(v,1):
        told=json.loads(r["told"] or "{}");seen=json.loads(r["seen"] or "{}").get("pixels") or {};now=_answers(r,told);b=before and before[r["path"]]
        out.append({"number":i,"path":r["path"],"sha":r["sha"],"stratum":stratum_of[r["path"]],"width":r["width"],"height":r["height"],"form":r["form"],"alpha":bool(r["alpha"]),"gray":bool(r["gray"]),"problem":r["problem"],"vectors":seen.get("vectors"),"alike":seen.get("alike"),"kind":r["kind"],"why":r["why"],
            "names":{ask:short(b["_told"].get(ask) or {}) for ask in ASK.values()} if b else now,"pixels":now})
    return out
def _answers(r,told):return {ask:{**{k:(told.get(ask) or {}).get(k) for k in ("trust","by")},"value":r[ask] if ask in kinds.ASKS else (told.get(ask) or {}).get("value")} for ask in ASK.values()}
def _with_eyes(d,say=lambda text:None,eye="auto"):
    """The same textures once more, now with what the models saw. Nothing was learned from these pictures: they are kept out of it."""
    from . import texture_vision
    use=texture_vision.chosen(eye,[r["sha"] for r in d["files"] if r["sha"]])
    if use:say("Models look at them: "+", ".join(use));texture_vision.look_set(Path(d["project"]),d["set"],eye=use)
    kinds.sort(Path(d["project"]),d["set"],game=d["game"] or "none",look=True if eye=="auto" else use)
    with closing(sets._db(Path(d["project"]),d["set"])) as db:now={r["path"]:_answers(r,json.loads(r["told"] or "{}")) for r in db.execute("SELECT path,object,map,stuff,told FROM files WHERE looked=1")}
    for r in d["files"]:r["sight"]=now.get(r["path"],r["pixels"])
    d["eyes"]=use
def _write(folder,pictures,d,cols):
    (folder/RECORD).write_text(json.dumps(d,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n")
    with (folder/TABLE).open("x",encoding="utf-8-sig",newline="") as f:
        w=csv.writer(f,delimiter=";");w.writerow(["numero","folha",*cols,"observacao"])
        for r in d["files"]:w.writerow([r["number"],f"folha-{(r['number']-1)//(ACROSS*DOWN)+1:02}.png",*[""]*len(cols),""])
    (folder/WORDS).write_text("Escreva uma destas palavras em cada coluna de rotular.csv. Deixe vazio o que nao quiser responder.\nSe a figura nao permite saber, escreva: "+NO_IDEA+"\n"+("Cada figura representa muitas parecidas: o que voce disser vale como pista para elas.\n" if d["use"]=="learn" else "")+"\n"+"\n".join(f"{c}: "+", ".join(SAY[c].values()) for c in cols)+"\n",encoding="utf-8-sig",newline="\n")
    _sheets(pictures,d["files"],folder/SHEETS)
def draw(package,root,folder,*,game,count=200,seed=1,find=None,authorized,only=None,say=lambda text:None):
    """only: {path: what it stands for}: these textures, for learning (texture_vision.pick). Without it a sample that measures: its pictures are kept out of all learning from then on."""
    if not authorized:raise ValueError("Explicit authorization required")
    if type(count) is not int or not 1<=count<=MOST:raise ValueError(f"Choose 1 to {MOST} textures")
    folder=Path(folder)
    if folder.exists():raise ValueError("Name a new folder")
    say("What the package says of its textures");rows,more=chainner._package(Path(package),game,find);before={r["caminho"]:r for r in rows};chosen,parts=(only,{}) if only else choose(rows,count,seed);folder.mkdir(parents=True)
    say(f"{len(chosen)} textures of {len(rows)} are taken out");got=modpacks.take(package,folder/PICTURES,only=set(chosen),authorized=True);ident=sets.add(root,folder/PICTURES,authorized=True)["id"];say("Their pixels are looked at");sets.scan(root,ident,authorized=True);kinds.sort(root,ident,game=game,look=False)
    out=_rows(root,ident,seed,chosen,before);d={"schema_version":1,"kind":"texture-sample","use":"learn" if only else "measure","made":int(time.time()),"game":game,"project":str(Path(root).resolve()),"set":ident,"seed":seed,"textures":len(rows),"strata":parts,"left_out":got["left_out"],"package_says":more["package_says"],"names_measures":more["measures"],"files":out}
    if not only:
        try:texture_vectors.keep_out([r["sha"] for r in out if r["sha"]],"sample "+folder.name);_with_eyes(d,say)
        except ImportError:pass
    _write(folder,folder/PICTURES,d,list(ASK))
    return {"status":"drawn","folder":str(folder.resolve()),"set":ident,"textures":len(rows),"taken":len(out),"bytes":got["bytes"],"parts":len(parts),"parts_not_in_the_sample":sum(not x["taken"] for x in parts.values()),"left_out":got["left_out_examples"],"pixels_against_names":checks(out),"looked":d.get("eyes",[]),"label":str(folder/TABLE),"words":str(folder/WORDS),"then":f"texture-vision teach {folder}" if only else f"texture-sample score {folder}"}
def of_set(root,ident,folder,only):
    """The same sheets for textures that already lie in a folder of a project."""
    folder=Path(folder)
    if folder.exists():raise ValueError("Name a new folder")
    s=sets.load(root,ident);folder.mkdir(parents=True);out=_rows(root,ident,1,only);_write(folder,Path(s["folder"]),{"schema_version":1,"kind":"texture-sample","use":"learn","made":int(time.time()),"game":s.get("game"),"project":str(Path(root).resolve()),"set":ident,"seed":1,"textures":len(out),"strata":{},"files":out},list(ASK))
    return {"status":"drawn","folder":str(folder.resolve()),"set":ident,"taken":len(out),"label":str(folder/TABLE),"words":str(folder/WORDS),"then":f"texture-vision teach {folder}"}
def teach(d,said):
    """What the person wrote becomes their corrections: {textures, answers}."""
    where={r["number"]:r["path"] for r in d["files"] if not r["problem"]};same=defaultdict(list);done=Counter();refused=[]
    for n,v in said.items():
        if n in where and (a:={k:x for k,x in v.items() if x!=NO_IDEA}):
            if "fine" in a and a.setdefault("stuff",kinds.FINE_OF[a["fine"]])!=kinds.FINE_OF[a["fine"]]:refused.append(n);continue
            same[json.dumps(a,sort_keys=True)].append(where[n])
    for i,(a,paths) in enumerate(same.items(),1):kinds.correct(Path(d["project"]),d["set"],json.loads(a),paths=paths,again=i==len(same));done["textures"]+=len(paths)
    return {**done,**({"submaterial_of_another_material":refused} if refused else {})}
def checks(rows):
    """What can be held against each other without a person: what was said from names alone, and what the pixels show. It is no proof that an answer is right."""
    out={}
    for r in rows:
        if r["problem"]:continue
        x=out.setdefault(r["names"]["map"]["value"] or "unknown",Counter());x["textures"]+=1;x["unit_vectors"]+=bool(r["vectors"]);x["channels_move_together"]+=(r["alike"] or 0)>=kinds.ALIKE;x["gray"]+=r["gray"];x["goes_to_a_color_model"]+=r["kind"] in ("color","cutout");x["format "+str(r["form"] or "?")]+=1
    return {k:dict(v) for k,v in out.items()}
def _load(folder):
    folder=Path(folder)
    if is_link(folder) or not (folder/RECORD).is_file():raise ValueError("This folder holds no sample (amostra.json)")
    d=load_object(folder/RECORD,64*MIB)
    if d.get("schema_version")!=1 or d.get("kind")!="texture-sample" or not isinstance(d.get("files"),list):raise ValueError("The record of this sample is damaged")
    return folder,d
def labels(folder,d):
    """{number: {ask: value, or NO_IDEA}} of what the person wrote. A word that is not in the lists is an error, never a guess."""
    raw=(folder/TABLE).read_bytes()
    try:text=raw.decode("utf-8-sig")
    except UnicodeDecodeError:text=raw.decode("cp1252","replace")  # as Excel saves it in Windows
    lines=text.splitlines();have={r["number"] for r in d["files"]};out={};bad=[]
    if not lines:raise ValueError(f"{TABLE} is empty")
    for row in csv.DictReader(lines,delimiter=max(";,\t",key=lines[0].count)):
        try:n=int(row.get("numero") or "")
        except ValueError:continue
        if n not in have or n in out:bad.append(f"line of number {n}: "+("twice" if n in out else "not of this sample"));continue
        out[n]={}
        for col,ask in ASK.items():
            if t:=_plain(row.get(col) or ""):
                if t==NO_IDEA:out[n][ask]=NO_IDEA
                elif t in READ[col]:out[n][ask]=READ[col][t]
                else:bad.append(f"number {n}, {col}: {(row.get(col) or '')[:40]}")
    if bad:raise ValueError(f"These words are not in {WORDS}: "+"; ".join(bad[:20]))
    return out
def wilson(k,n,z=1.96):
    """From where to where the true share lies, 19 times out of 20."""
    if not n:return None
    p=k/n;m=1+z*z/n;c=(p+z*z/2/n)/m;h=z*math.sqrt(p*(1-p)/n+z*z/4/n/n)/m;return [round(100*max(0,c-h),1),round(100*min(1,c+h),1)]
def _rate(k,n):return {"right":k,"of":n,"percent":round(100*k/n,1) if n else None,"between":wilson(k,n)}
_NONE={"value":None}  # a sample from before there were finer materials
def _way(rows,said,way,ask,weight):
    """One question, by one way of looking: what is answered, and what of it is right."""
    answered=[r for r in rows if r[way].get(ask,_NONE)["value"]];seen=[(r,said[r["number"]][ask]) for r in rows if said.get(r["number"],{}).get(ask) not in (None,NO_IDEA)];hit=[(r,l,r[way][ask]["value"]==l) for r,l in seen if r[way].get(ask,_NONE)["value"]]
    w=sum(weight[r["number"]] for r in rows);by=defaultdict(list);src=defaultdict(list);mix=Counter()
    for r,l,ok in hit:
        by[r[way][ask]["trust"]].append(ok);src[(r[way][ask]["by"] or "").split(":")[0]].append(ok)
        if not ok:mix[f"said {r[way][ask]['value']}, is {l}"]+=1
    ww=sum(weight[r["number"]] for r,_,_ in hit)
    return {"coverage_percent":round(100*sum(weight[r["number"]] for r in answered)/w,1) if w else None,"unknown_percent":round(100-100*sum(weight[r["number"]] for r in answered)/w,1) if w else None,"labelled":len(seen),"precision":{**_rate(sum(ok for *_,ok in hit),len(hit)),"percent_for_the_whole_package":round(100*sum(weight[r["number"]] for r,_,ok in hit if ok)/ww,1) if ww else None},
        "by_confidence":{k:_rate(sum(v),len(v)) for k,v in sorted(by.items())},"by_source":{k:_rate(sum(v),len(v)) for k,v in sorted(src.items())},"wrong":dict(mix.most_common(12)),"enough":len(hit)>=ENOUGH}
def _hints(rows,said):
    """How right the suggestions of a model with words would have been. They are never answers, so they are in no other number."""
    from . import texture_ask
    got=texture_ask.kept({r["sha"] for r in rows if r["sha"]});out={}
    for ask in ("object","stuff","fine"):
        v=[(got[r["sha"]][ask][0],said[r["number"]][ask]) for r in rows if ask in got.get(r["sha"],{}) and said.get(r["number"],{}).get(ask) not in (None,NO_IDEA)]
        if v:out[ask]={**_rate(sum(a==b for a,b in v),len(v)),"wrong":dict(Counter(f"said {a}, is {b}" for a,b in v if a!=b).most_common(8)),"enough":len(v)>=ENOUGH}
    return {"suggestions_of_a_model_with_words":out} if out else {}
def score(folder,*,learn=False,again=False,eye="auto",authorized=False):
    """Four things that are never one number: how much is answered, how much of it is right, how sure it said it was, and what stays open. And the one that must be zero: maps that are no color and would go to a model for colors.
    again: judge the sample anew with what was learned since. Its pictures taught nothing, so the numbers stay honest. eye: only these models, to compare them on the same pictures."""
    folder,d=_load(folder)
    if d.get("use")=="learn":raise ValueError("These pictures were chosen for learning, so they cannot measure anything: texture-vision teach")
    if again:
        if d.get("taught"):raise ValueError("This sample was learned from (--learn), so it measures nothing any more. Draw a new one with another --seed")
        _with_eyes(d,eye=eye)
    said=labels(folder,d);rows=[r for r in d["files"] if not r["problem"]];part=Counter(r["stratum"] for r in rows);weight={r["number"]:d["strata"][r["stratum"]]["textures"]/part[r["stratum"]] for r in rows}
    known=[r for r in rows if said.get(r["number"],{}).get("map") not in (None,NO_IDEA)];is_=lambda r:said[r["number"]]["map"];color=("color","emissive");goes=[r for r in known if r["kind"] in ("color","cutout")];harm=[r["number"] for r in goes if is_(r) not in color];left=[r for r in known if is_(r)=="color" and r["kind"] not in ("color","cutout")]
    out={"kind":"texture-sample-score","game":d["game"],"textures_in_the_package":d["textures"],"in_the_sample":len(rows),"labelled":sum(bool(v) for v in said.values()),"person_could_not_say":{ask:sum(v.get(ask)==NO_IDEA for v in said.values()) for ask in ASK.values()},"parts_of_the_package_not_looked_at":sum(x["textures"] for k,x in d["strata"].items() if not part[k]),
        **{name:{ask:_way(rows,said,way,ask,weight) for ask in ASK.values()} for name,way in (("names_and_package","names"),("with_pixels","pixels"),*((("with_models_that_look","sight"),) if rows and "sight" in rows[0] else ()))},
        **_hints(rows,said),"eyes":d.get("eyes",[]),"learned_from":bool(d.get("taught")),
        "safety":{"go_to_a_color_model":len(goes),"and_are_no_color":harm,"between_percent":wilson(len(harm),len(goes)),"colors_that_keep_their_original":len(left)},
        "scope":"Of the textures that were labelled. enough: at least "+str(ENOUGH)+" answers with a label; with fewer the numbers say little. Nothing here says how a texture looks in the game."}
    if learn:
        if not authorized:raise ValueError("Explicit authorization required")
        done=teach(d,said);d["taught"]=True;(folder/RECORD).write_text(json.dumps(d,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n")
        out["learned"]=done;out["scope"]+=" What was learned changes later answers: the numbers above are from before, and this sample cannot measure again."
    (folder/"resultado.json").write_text(json.dumps(out,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");return out
def main(args):
    import sys
    if args.action=="draw":
        if args.package is None or args.out is None:raise ValueError("Say the project, the package and a new folder (--out)")
        return draw(args.package,args.what,args.out,game=args.game,count=args.count,seed=args.seed,find=args.find,authorized=args.authorized,say=lambda t:print(t,file=sys.stderr,flush=True))
    return score(args.what,learn=args.learn,again=args.again,eye=args.eye,authorized=args.authorized)
