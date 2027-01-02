"""chaiNNer as the program that enlarges, and this engine for everything around it.

    rf chainner env                                  which chaiNNer is here, its own Python, the card, and the numbers it will use
    rf chainner inventory FFXII_TZA.vbf --game ffxii what a package holds, by names alone. Nothing is taken out
    rf chainner inventory PROJECT T-...              the same of a folder that was read, with what a person should look at
    rf chainner engines --authorized                 TensorRT: each model once, compared with fp32, for all batches
    rf chainner adopt X.engine --model pbrify-v4 --precision bf16 --authorized   an engine that you made yourself: compared, then used where it lies
    rf chainner speed --models pbrify-v4 --authorized   PyTorch against the engine, by stages and in a batch. --engine auto then takes the faster one
    rf chainner go PROJECT T-... --authorized        everything below, batch after batch, and again from where it was stopped
    rf chainner prepare PROJECT T-... --authorized   the next batch: pictures, a chain and lote.json
    rf chainner run BATCH --authorized               chaiNNer without its window. Opening chain.chn in the window does the same
    rf chainner take BATCH --authorized              checks what came back and keeps it as results, ready for texture-packs
    rf chainner clean BATCH --authorized             takes away only what the three steps above wrote
    rf chainner show PROJECT T-... --out FOLDER      original and result side by side, numbered, for the eyes of a person
    rf chainner go PROJECT T-... --find PATH --again --edges wrap --authorized   one result that came out badly, made once more

Only 2x. The models are four times larger and chaiNNer halves their result with its box filter. Models are used where they lie.
chaiNNer is GPL-3.0 and stays a program of its own: this file only writes its documents. What is known of their format was read in
the source of 0.26.1 (commit 4c4ca34ae8a2), and scripts/verify-chainner.py runs every template in the real program.
"""
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections import Counter
from pathlib import Path
from . import projects,texture_kinds as kinds,texture_runs as runs,texture_sets as sets
from .evidence import is_link,load_object
from .largefiles import MIB,stream_hash

VERSION="0.26.1";MIGRATION=45  # the number of changes of the format up to this version
SCALE=2;RECORD="lote.json";CHAIN="chain.chn";IN="entrada";OUT="saida";MOST=2000
TILES=(0,128,192,256,384,512,768,1024,2048,4096)  # 0: chaiNNer measures the memory itself
TEMPLATES={"albedo":"Cor sem transparência","rgba":"Cor com transparência tratada à parte","normal":"Normal map: sem modelo de cor","escalar":"Mapa de valores: sem modelo de cor","personagens":"Personagens, NPCs e monstros"}
PEOPLE=("personagens","npcs","monstros")
MOST_OFF=40  # of 255 on the average after shrinking back. The four models stay below 10 on what was measured; another picture, or red and blue exchanged, does not
MATERIAL={"stone":"Pedra","wood":"Madeira","metal":"Metal","fabric":"Tecido","leather":"Couro","skin":"Pele","hair":"Cabelo","plant":"Vegetação","glass":"Vidro"}
FINE={"brick":"Tijolo","concrete":"Concreto","plaster":"Reboco","marble":"Mármore","tiles":"Ladrilho","paving":"Calçamento","asphalt":"Asfalto","rock":"Rocha","rooftiles":"Telha","terrazzo":"Granilite","gravel":"Cascalho","planks":"Tábuas","grain":"Veio de madeira","bark":"Casca de árvore","wicker":"Vime","plain":"Metal liso","painted":"Metal pintado","plates":"Chapa","corrugated":"Metal corrugado","rust":"Ferrugem","cloth":"Pano","carpet":"Tapete","knit":"Tricô","grass":"Grama","leaves":"Folhas","moss":"Musgo","soil":"Solo","mud":"Lama","snow":"Neve","plastic":"Plástico","paper":"Papel"}
MAP={"color":"Diffuse/albedo","normal":"Normal","specular":"Specular","roughness":"Roughness","ao":"Ambient occlusion","height":"Height/displacement","metallic":"Metalness","opacity":"Opacity/alpha","emissive":"Emissive","packed":"Mapas combinados"}

# ---- the document of a chain

def _id(*v):return str(uuid.uuid5(uuid.NAMESPACE_URL,"reverseforge/chainner/"+"/".join(v)))
def _words(v):return json.dumps(v,ensure_ascii=False,separators=(",",":"))
def chain(template,*,source,out,model=None,engine=None,edges="mirror",tile=0):
    """The text of a .chn. Values that the window would fill in are all written, because a chain that runs without the window gets nothing filled in."""
    if template not in TEMPLATES:raise ValueError("Templates: "+", ".join(TEMPLATES))
    if edges not in ("mirror","wrap") or type(tile) is not int or tile not in TILES:raise ValueError("edges: mirror or wrap. tile: "+", ".join(map(str,TILES)))
    net=template not in ("normal","escalar")
    if net!=((model or engine) is not None):raise ValueError("This template needs a model" if net else "No model for colors touches normal maps and maps of values")
    nodes=[];edges_=[];n=lambda k:_id(template,k)
    def node(k,schema,at,values,type="regularNode"):nodes.append({"data":{"schemaId":schema,"inputData":{str(a):v for a,v in sorted(values.items())},"id":n(k)},"id":n(k),"position":{"x":int(at[0]*320),"y":int(at[1]*320)},"type":type,"selected":False})
    def wire(a,i,b,j):edges_.append({"id":_id(template,a,str(i),b,str(j)),"sourceHandle":f"{n(a)}-{i}","targetHandle":f"{n(b)}-{j}","source":n(a),"target":n(b),"type":"main","animated":False,"data":{}})
    cubic={1:0,2:200,3:1,4:1,5:3,6:0}  # 200 %, Catmull-Rom. Never "Auto", which is Lanczos when it enlarges
    node("load","chainner:image:load_images",(0,0),{0:str(source),1:0,2:0,3:"**/*",4:0,5:10,6:0},"generator")
    node("save","chainner:image:save",(4,0),{1:str(out),4:"png",5:95,6:"BC1_UNORM_SRGB",7:0,8:0,9:0,10:0,11:0x211111,12:0,13:0,14:0,15:"u8",16:"u8",17:"4:2:0",18:5,1000:1})
    wire("load",3,"save",3)
    last="upscale"
    if engine:
        # This node knows neither 2x nor borders: its 4x is halved by a box, and the pictures of the batch bring their border along.
        node("model","chainner:tensorrt:load_engine",(1,1),{0:str(engine)});node("upscale","chainner:tensorrt:upscale_image",(2,0),{2:256,3:256,4:0});node("half","chainner:image:resize",(2.5,.5),{1:0,2:50,3:1,4:1,5:4,6:0});wire("model",0,"upscale",0);wire("upscale",0,"half",0);last="half"
    elif net:
        node("model","chainner:pytorch:load_model",(1,1),{0:str(model)});node("upscale","chainner:pytorch:upscale_image",(2,0),{2:tile,3:0,4:1,5:SCALE,6:256,7:2 if edges=="wrap" else 1});wire("model",0,"upscale",0)
    if template=="albedo":wire("load",0,"upscale",1);wire(last,0,"save",0)
    elif net:
        node("split","chainner:image:split_transparency",(1,0),{});node("alpha","chainner:image:resize",(2,1),cubic);node("merge","chainner:image:merge_transparency",(3,0),{})
        for w in (("load",0,"split",0),("split",0,"upscale",1),("split",1,"alpha",0),(last,0,"merge",0),("alpha",0,"merge",1),("merge",0,"save",0)):wire(*w)
    else:
        node("resize","chainner:image:resize",(1,0),{**cubic,6:1});wire("load",0,"resize",0)
        if template=="normal":node("unit","chainner:image:normalize_normal_map",(2,0),{1:1});wire("resize",0,"unit",0);wire("unit",0,"save",0)
        else:wire("resize",0,"save",0)
    return _document(nodes,edges_)
def _document(nodes,edges):
    c={"nodes":nodes,"edges":edges,"viewport":{"x":0,"y":0,"zoom":1}};return _words({"version":VERSION,"content":c,"timestamp":time.strftime("%Y-%m-%dT%H:%M:%S.000Z",time.gmtime()),"checksum":hashlib.md5(_words(c).encode()).hexdigest(),"migration":MIGRATION})
def settings_of(path):
    """What a chain really says, also after somebody changed it in the window."""
    out={"model":None,"scale":None,"tile":None,"edges":None,"nodes":0}
    for x in load_object(Path(path),8*MIB)["content"]["nodes"]:
        d=x["data"];v=d["inputData"];out["nodes"]+=1
        if d["schemaId"] in ("chainner:pytorch:load_model","chainner:tensorrt:load_engine"):out["model"]=v.get("0")
        if d["schemaId"]=="chainner:tensorrt:upscale_image":out.update(scale=SCALE,edges="in the pictures")
        if d["schemaId"]=="chainner:pytorch:upscale_image":out.update(scale=v.get("5") if v.get("4") else None,tile=v.get("2"),edges={0:"none",1:"mirror",2:"wrap",3:"repeat"}.get(v.get("7")))
    return out
def _model(name):
    from . import upscale as u
    if name not in u.MODELS or "color" not in u.MODELS[name]["for"]:raise ValueError("No model for colors has this id. texture-models shows them")
    return u.weights(name)  # held against its hash
def chains(folder,*,model="pbrify-v4",edges="mirror",tile=0,engine="pytorch",program_at=None):
    """The five templates in a new folder, each with its own place for the results. They are for the window; prepare writes the chain of a batch."""
    if engine not in ("pytorch","tensorrt"):raise ValueError("engine: pytorch or tensorrt")
    folder=Path(folder).resolve();at=_model(model);way={"engine":engine_of(model,program_at)["file"]} if engine=="tensorrt" else {"model":at}
    if folder.exists():raise ValueError("Name a new folder")
    text={t:chain(t,source=folder/IN/t,out=folder/OUT/t,**(way if t not in ("normal","escalar") else {}),edges=edges,tile=tile) for t in TEMPLATES};made=[]
    for i,(t,x) in enumerate(text.items(),1):
        for d in (IN,OUT):(folder/d/t).mkdir(parents=True)
        p=folder/f"{i}-{t}-2x.chn";p.write_text(x,encoding="utf-8",newline="\n");made.append({"file":str(p),"what":TEMPLATES[t],"pictures":str(folder/IN/t),"results":str(folder/OUT/t),"model":str(at) if t not in ("normal","escalar") else None})
    return {"kind":"chainner-chains","version":VERSION,"through":engine,"chains":made,**({"note":"The node of TensorRT adds no border of its own, so the outermost pixels have less around them. A batch of prepare brings one along"} if engine=="tensorrt" else {})}

# ---- the program

def program(path=None):
    """{path, version, settings, python} of the chaiNNer of this computer, or None. The one of the installer lies in a folder with its version."""
    if path:
        p=Path(path)
        if not p.is_file():raise ValueError("chaiNNer is not at this place")
    else:
        v=sorted((Path(os.environ["LOCALAPPDATA"])/"chaiNNer").glob("app-*/chaiNNer.exe"),key=lambda p:[int(x) for x in re.findall(r"\d+",p.parent.name)]) if os.environ.get("LOCALAPPDATA") else []
        if not v:return None
        p=v[-1]
    data=p.parent if (p.parent/"portable").exists() else Path(os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")/"chaiNNer"
    m=re.search(r"\d+\.\d+\.\d+",p.parent.name);s={}
    try:s=load_object(data/"settings.json",4*MIB)
    except (OSError,ValueError):pass
    own=next((x for x in (data/"python/python/python.exe",data/"python/python/bin/python3.11") if x.is_file()),None);python=Path(s["systemPythonLocation"]) if s.get("useSystemPython") and s.get("systemPythonLocation") else own
    return {"path":str(p),"version":m[0] if m else None,"settings":str(data/"settings.json"),"settings_found":bool(s),"python":str(python) if python else None,"own_python":not s.get("useSystemPython"),"pytorch":s.get("packageSettings",{}).get("chaiNNer_pytorch",{})}
def precision(model,found):
    """The numbers that chaiNNer 0.26.1 calculates with. One switch, FP16, for all models; a model that cannot use them gets fp32 without a word; bf16 is not offered. The switch counts only once it is in settings.json."""
    from .upscale import MODELS
    if not model:return None
    if found is None:return "unknown"
    p=found["pytorch"];return "fp16" if p.get("use_fp16") is True and not p.get("use_cpu") and not MODELS[model]["architecture"].startswith("DAT") else "fp32"
QUIET=(10,300)  # seconds without a word after an error: when a value of the chain is wrong, and when it may still go on with other pictures
def _go(found,chain,log,seconds,watch=lambda:None,patient=False):
    """Run a chain and give its exit code, or why it was stopped. After an error chaiNNer 0.26.1 may neither go on nor end, so its words are read while it works. patient: silence is part of the work, as while TensorRT builds an engine for many minutes."""
    from .worker import _end_tree
    with Path(log).open("ab") as f:
        start=f.tell();p=subprocess.Popen([found["path"],"run",str(chain)],cwd=Path(found["path"]).parent,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=os.name!="nt");end=time.monotonic()+seconds;size=start;since=time.monotonic();said=""
        try:
            while True:
                try:return p.wait(1)
                except subprocess.TimeoutExpired:pass
                now=time.monotonic();n=Path(log).stat().st_size;watch()
                if n!=size:
                    size=n;since=now
                    with Path(log).open("rb") as r:r.seek(max(start,n-MIB));said=r.read().decode("utf-8","replace").partition("Read chain file")[2]
                if now>end:return "stopped after the longest time"
                wrong="Error enforcing input" in said
                if (wrong or "Error" in said and not patient) and now-since>QUIET[0 if wrong else 1]:return "stopped: an error inside chaiNNer, and nothing came after it"
        finally:
            if p.poll() is None:_end_tree(p.pid);p.wait()
SIDE=Path(__file__).with_name("chainner_side.py")
def _side(found,*args,minutes=3):
    """Ask the Python of chaiNNer. It is the one of the owner, and nothing is installed there."""
    if not found or not found["python"]:raise ValueError("chaiNNer has no Python yet. It gets its own at the first start")
    try:x=subprocess.run([found["python"],"-I",str(SIDE),*map(str,args)],stdin=subprocess.DEVNULL,capture_output=True,timeout=minutes*60)
    except subprocess.TimeoutExpired:return {"problem":f"not ready after {minutes} minutes"}
    try:return json.loads(x.stdout.decode("utf-8","replace").strip().splitlines()[-1])
    except (ValueError,IndexError):return {"problem":x.stderr.decode("utf-8","replace")[-500:] or f"ended with {x.returncode}"}
def env(path=None,*,authorized=False):
    """What is here. authorized: also ask the Python of chaiNNer itself, which loads PyTorch and tries the card."""
    from .upscale import MODELS,at,found
    p=program(path);have=set(found());r={"kind":"chainner-env","program":p,"tested_version":VERSION,"models":[{"id":m,"file":str(at(m)),"chaiNNer_uses":precision(m,p)} for m in ("pbrify-v4","ultrasharp-v2","pbrify-span-v4","realistic-rescaler") if m in have],"missing_models":[m for m in ("pbrify-v4","ultrasharp-v2","pbrify-span-v4","realistic-rescaler") if m not in have],"notes":[]}
    say=r["notes"].append
    if p is None:say("chaiNNer was not found where its installer puts it. Say where: --program .../chaiNNer.exe")
    else:
        if p["version"] not in (VERSION,None):say(f"The templates were tried with {VERSION}, and this is {p['version']}")
        if "use_fp16" not in p["pytorch"]:say("FP16 is not written in the settings of chaiNNer, and then it calculates in fp32, whatever the window shows. Opening Settings > PyTorch once writes it")
        if not p["python"]:say("chaiNNer has no Python yet. It gets its own at the first start")
        elif authorized:
            r["inside"]=_side(p,"probe")
            if r["inside"].get("usable") is False:say("PyTorch of chaiNNer finds no card, so it would calculate on the processor")
            if r["inside"].get("torch") is None:say("PyTorch is not installed in the Python of chaiNNer: Dependency Manager > PyTorch > Install")
            for k,n in (("onnx","ONNX"),("tensorrt","TensorRT")):
                if r["inside"].get(k) is None:say(f"{n} is not ready in the Python of chaiNNer, and engines need it"+(": "+r["inside"]["tensorrt_problem"] if k=="tensorrt" and r["inside"].get("tensorrt_problem") else ""))
    return r

# ---- what there is

def _level(t):return "alta" if t.get("trust")=="sure" else "média" if t.get("trust")=="likely" else "nenhuma"
def _row(path,size,object,stuff,map_,told,**more):
    """One line of the inventory. revisar: why a person should look, never a guess in its place."""
    t=kinds.theme(path,object,told);why=[]
    if t=="nao-identificados":why.append("categoria")
    if map_ is None or map_ not in MAP:why.append("mapa")
    if stuff is None:why.append("material")
    for a,w in (("object","categoria"),("stuff","material"),("map","mapa")):
        # A model that looked never outweighs a name or a table, but the person is told that it saw something else.
        if x:=(told.get(a) or {}).get("against"):why.append("a visão discorda: "+w if told[a].get("by") and all(s["by"] in kinds._LOOKS for s in x) else w+" em conflito")
        if value:=(told.get(a) or {}).get("suggested",{}).get("value"):
            if not told[a].get("value"):why.append(f"sugestão de {w}: "+(MATERIAL.get(value,"Outros").lower() if a=="stuff" else kinds.THEMES[kinds.theme("",value,{})].lower()))
    return {"caminho":path,"bytes":size,"categoria":kinds.THEMES[t],"material":MATERIAL.get(stuff,"Outros" if stuff else "Revisar"),"mapa":MAP.get(map_,"Desconhecido"),"grupo":told.get("group") or "","confianca_categoria":"nenhuma" if t=="nao-identificados" else _level(told["object"]) if object else "média","confianca_material":_level(told.get("stuff") or {}) if stuff else "nenhuma","confianca_mapa":_level(told.get("map") or {}) if map_ in MAP else "nenhuma","revisar":"; ".join(why),"fonte_categoria":(told.get("object") or {}).get("by") or "","fonte_material":(told.get("stuff") or {}).get("by") or "","fonte_mapa":(told.get("map") or {}).get("by") or "","submaterial":FINE.get((told.get("fine") or {}).get("value"),""),"fonte_submaterial":(told.get("fine") or {}).get("by") or "",**more}
def _count(rows):
    """Numbers, and the folders where a person decides most with one answer."""
    n={k:dict(Counter(r[k] for r in rows).most_common()) for k in ("categoria","material","mapa")};look=Counter((str(Path(r["caminho"]).parent.as_posix()),r["revisar"]) for r in rows if r["revisar"])
    return {"textures":len(rows),"bytes":sum(r["bytes"] for r in rows),"categorias":n["categoria"],"materiais":n["material"],"mapas":n["mapa"],"revisar":{"total":sum(bool(r["revisar"]) for r in rows),"motivos":dict(Counter(w for r in rows for w in r["revisar"].split("; ") if w)),"pastas":[{"pasta":p,"motivo":w,"texturas":c} for (p,w),c in look.most_common(15)]}}
def _write_csv(path,rows):
    path=Path(path)
    with path.open("x",encoding="utf-8-sig",newline="") as f:w=csv.DictWriter(f,[k for k in rows[0] if k[0]!="_"],delimiter=";",extrasaction="ignore");w.writeheader();w.writerows(rows)
    return str(path)
def _together(rows):
    """The maps of one material, by their names. Several files for one map in a set (other hashes) are counted apart: which belongs to which is not known from names."""
    by={};[by.setdefault(r["conjunto"],[]).append(r) for r in rows];whole=Counter(" + ".join(sorted({r["mapa"] for r in v})) for v in by.values())
    return {"material_sets":{"total":len(by),"with_several_maps":sum(len({r["mapa"] for r in v})>1 for v in by.values()),"with_one_map_twice":sum(len({r["mapa"] for r in v})<len(v) for v in by.values()),"maps_together":dict(whole.most_common(12))}}
def first(rows,n):
    """A small first batch: materials known by a word of their name, of several kinds, with a color and its other maps, and each map once. Of the smallest sets first."""
    by={};[by.setdefault(r["conjunto"],[]).append(r) for r in rows];kinds_={}
    for v in by.values():
        maps=[r["mapa"] for r in v];stuff={r["material"] for r in v}-{"Revisar","Outros"}
        if len(v)>1 and len(set(maps))==len(v) and MAP["color"] in maps and len(stuff)==1 and not any("conflito" in r["revisar"] for r in v):kinds_.setdefault(stuff.pop(),[]).append(v)
    for v in kinds_.values():v.sort(key=lambda s:(-len(s),sum(r["bytes"] for r in s),s[0]["caminho"]))
    out=[]
    while len(out)<n and any(kinds_.values()):
        for k in sorted(kinds_):
            if kinds_[k] and len(out)<n:out.append((k,kinds_[k].pop(0)))
    return {"materials":[{"material":k,"maps":{r["mapa"]:r["caminho"] for r in v}} for k,v in out],"find":[r["caminho"] for _,v in out for r in v],"scope":"By names alone. Only the colors go through a model; the other maps keep their original."}
def _package(path,game,find,models=True,say=lambda n,of:None):
    """Everything that is known without taking a texture out: names, what the package says of its own files, and what a person said before. The same judge as for a folder (texture_kinds)."""
    from . import inside,modpacks,texture_proof,texture_vectors
    pack=inside.PACKS[inside.pack_kind(path)](path);v=list(modpacks._textures(pack,find));names=[to for _,to in v];told_game=game
    if not v:raise ValueError("No texture of this package fits")
    if game is None:game=kinds.found(Path("/"),names[:4000])
    d=kinds.packs().get(game);proof=None
    if game not in (None,"none") and d is None:raise ValueError("Unknown knowledge pack: "+", ".join(kinds.packs()))
    if d and d.get("pool"):
        proof=texture_proof.known(path,game)
        if proof is None or models and not proof["models_read"]:proof=texture_proof.read(path,game=game,models=models,say=say)
    # What was measured and seen of these pictures before (texture-vision look): the same judge gets it, in the same form as from a folder.
    seats=texture_vectors.seats(path);facts=texture_vectors.looks(x["sha"] for x in seats.values() if x["sha"]) if seats else {};given=[]
    for p in names:
        r=kinds.listed_only(p)
        if (s:=seats.get(p)) and s["sha"] in facts:f=facts[s["sha"]];r|={"sha":s["sha"],"kind":s["kind"],"why":s["why"],**{k:f[k] for k in ("gray","form","alpha")},"seen":json.dumps({"pixels":{"sha":s["sha"],"vectors":f["vectors"],"alike":f["alike"]}})}
        elif s:r["problem"]=s.get("problem")
        given.append(r)
    sight,vision=kinds._sight(given) if seats else (None,None);looked=sum(bool(r["sha"]) for r in given)
    told,answers,ends=kinds.judge(given,pack=d,sight=sight,sure=bool(told_game or proof and any(isinstance(n,int) for n in proof["read"]["tables"].values())),proof=proof and proof["files"]);rows=[];here=(proof or {}).get("files",{})
    for r,to in v:
        x=answers[to];rows.append(_row(to,r["size"],x["object"]["value"],x["stuff"]["value"],x["map"]["value"],{**x,"group":told[to]["group"]},final=ends[to]["end"] or "",conjunto=ends[to]["material"],nome_do_autor=here.get(to,{}).get("home",""),modelos=here.get(to,{}).get("models","")));rows[-1]|={"_told":x,"_name":ends[to]["name"]}
    folders=Counter("/".join(r["caminho"].split("/")[:-1][:7]) for r in rows)
    return rows,{"game":game,"from":"names, what the package says of its own files, and what a person said before"+(f"; {looked} of {len(rows)} pictures were measured, and what models saw in them counts as the weakest hint" if looked else "; no picture was looked at, so equal files and sizes in pixels are not known yet: texture-vision look"),"looked_at_pixels":looked or False,"vision":vision,"package_says":proof["read"] if proof else None,"measures":kinds.measures(answers.values()),"open_words":kinds.open_words(answers,ends),"folders":[{"pasta":k,"texturas":n} for k,n in folders.most_common(40)],**_together(rows)}
def _set(root,ident):
    d=sets.load(root,ident)
    with sets.closing(sets._db(root,ident)) as db:v=[dict(r) for r in db.execute("SELECT * FROM files WHERE looked=1 AND problem IS NULL ORDER BY path")]
    if not v:raise ValueError("This folder was not read yet: texture-set scan")
    if any(r["told"] is None for r in v):raise ValueError("These textures were not sorted yet: texture-kinds sort")
    rows=[_row(r["path"],r["size"],r["object"],r["stuff"],r["map"],json.loads(r["told"]),largura=r["width"],altura=r["height"],formato=r["form"] or "",mipmaps=r["mips"],alfa="sim" if r["alpha"] else "nao",conjunto=r["material"] or "",sha256=r["sha"]) for r in v]
    same={};[same.setdefault(r["sha256"],[]).append(r) for r in rows];twice=[g for g in same.values() if len(g)>1];across=[g for g in twice if len({r["categoria"] for r in g})>1]
    for g in twice:
        for r in g:r["copias"]=len(g);r["compartilhada"]="entre categorias" if g in across else "na mesma categoria"
    rows=[{**r,"copias":r.get("copias",1),"compartilhada":r.get("compartilhada","")} for r in rows];groups=Counter(r["conjunto"] for r in rows)
    return rows,{"game":d.get("game"),"from":"names, folders, pixels, equal bytes, and what a person said","looked_at_pixels":True,"measures":kinds.measures({a:{**json.loads(r["told"]).get(a,{}),"value":r[a]} for a in kinds.ASKS}|{"fine":json.loads(r["told"]).get("fine")} for r in v),"material_sets":{"total":len(groups),"with_several_maps":sum(n>1 for n in groups.values())},"equal_files":{"groups":len(twice),"bytes_twice":sum(g[0]["bytes"]*(len(g)-1) for g in twice),"across_categories":[[r["caminho"] for r in g][:6] for g in across[:20]]}}
def inventory(what,ident=None,*,game=None,find=None,to=None,pick=0,models=True,say=lambda n,of:None):
    """Three answers that do not depend on each other for every texture, and a list for a person where they are not sure."""
    what=Path(what);rows,more=_set(what,ident) if ident else _package(what,game,find,models,say)
    return {"kind":"chainner-inventory",**more,**_count(rows),**({"csv":_write_csv(to,rows)} if to else {}),**({"first_batch":first(rows,pick)} if pick else {}),"correct_with":"texture-kinds correct PROJECT SET --where path=FOLDER/** --to object=... stuff=... map=...","scope":"'Revisar' is no class: nobody knows it yet. How many answers there are says nothing about how many are right."}

# ---- a batch

def home():
    from .diagnostics import home as h
    return h()/"chainner"
def _safe(path):return re.sub(r"[^0-9A-Za-z_-]+","-",Path(path).stem)[:60].strip("-") or "textura"
def load(batch):
    p=Path(batch);p=p.parent if p.name==RECORD else p
    if is_link(p) or not (p/RECORD).is_file():raise ValueError("This folder holds no batch (lote.json)")
    d=load_object(p/RECORD,64*MIB)
    if d.get("schema_version")!=1 or d.get("kind")!="chainner-batch" or not isinstance(d.get("files"),list) or any(not re.fullmatch(r"[0-9A-Za-z_-]{1,100}",str(r.get("name"))) for r in d["files"]):raise ValueError("The record of this batch is damaged")
    return p.resolve(),d
def _save(p,d):
    new=p/(RECORD+".new");new.write_text(json.dumps(d,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");os.replace(new,p/RECORD)
def _note(root,ident,batch,**k):
    """The project knows its batches: only from these folders does it take pictures."""
    with projects._lock(root):
        d=sets.load(root,ident);v=d.setdefault("batches",[]);x=next((b for b in v if b["folder"]==batch),None)
        if x is None:v.append({"folder":batch,**k})
        else:x.update(k)
        sets._save(root,d)
def listing(root,ident=None):
    out=[]
    for i in [ident] if ident else [x["id"] for x in sets.listing(root)["sets"]]:
        for b in sets.load(root,i).get("batches",[]):
            p=Path(b["folder"]);out.append({"set":i,**b,"here":(p/RECORD).is_file(),"made":len(list((p/OUT).glob("*.png"))) if (p/OUT).is_dir() else 0})
    return {"kind":"chainner-batches","batches":out}
class Nothing(ValueError):
    """No batch is left. wait: how many textures wait for an engine, by model."""
    def __init__(self,text,**k):super().__init__(text);self.about=k
def _held(d):
    """Textures of batches that ended with gaps. They are tried again only when somebody asks."""
    out=set()
    for b in d.get("batches",[]):
        if b["state"]=="partial" and (Path(b["folder"])/RECORD).is_file():out|={(r["path"],r["sha"]) for r in load(b["folder"])[1]["files"] if not r.get("taken")}
    return out
def _open(d):return [b["folder"] for b in d.get("batches",[]) if b["state"]=="prepared" and (Path(b["folder"])/RECORD).is_file()]
def _template(s,row,alpha):
    """(template, or None with the reason)"""
    if s["class"] in ("normal","normal-xy","data"):
        if s["backend"]!="lanczos":return None,"the engine makes it itself, because its values are held to the original: texture-set run"
        return (None,"its alpha holds data: texture-set run keeps each channel") if alpha else ("normal" if s["class"]!="data" else "escalar",None)
    if s["backend"]=="lanczos":return None,"the plan names no model for it"
    return ("personagens" if kinds.theme(row["path"],row["object"],json.loads(row["told"] or "{}")) in PEOPLE else "rgba" if alpha else "albedo"),None
def prepare(root,ident,*,out=None,where=None,find=None,template=None,model=None,limit=200,edges="mirror",tile=0,maps=False,engine="pytorch",program_at=None,retry=False,again=False,but=(),authorized):
    """Write the next batch: textures of one template and one model that the plan asks for and that are not ready. again: the named ones (find) also when they are ready; the newest result counts, and the old one counts until then. but: keys that were just made again."""
    import numpy as np
    from PIL import Image
    from . import tiles,upscale as u
    from .textureforge import _read
    if not authorized:raise ValueError("Explicit authorization required")
    if engine not in ("pytorch","tensorrt","auto"):raise ValueError("engine: pytorch, tensorrt, or auto for the faster one of what was measured here")
    if type(limit) is not int or not 1<=limit<=MOST:raise ValueError(f"limit: 1 to {MOST}")
    if again and not find:raise ValueError("Say which textures are to be made again: --find PATH")
    root=Path(root).resolve();d=sets.load(root,ident)
    if v:=_open(d):raise ValueError(f"One batch at a time. This one waits: {v[0]} (chainner run and take, or clean gives it up)")
    if where:kinds.check_choice(where)
    with sets.closing(sets._db(root,ident)) as db:rows={r["path"]:dict(r) for r in db.execute("SELECT * FROM files WHERE looked=1")}
    if any(r["told"] is None for r in rows.values()):raise ValueError("These textures were not sorted yet: texture-kinds sort")
    only=[p for p,r in rows.items() if (not where or kinds.match(r,where)) and (not find or any(kinds.fits(p,g) for g in find))]
    if not only:raise ValueError("No texture fits this choice")
    that=runs.at_scale(d,SCALE);have=runs.made(root,that);groups={};no=Counter();ready=0;held=set() if retry or again else _held(d)
    for k,r in runs._wanted(root,that,True,only).items():
        if k in but or k in have and not again:ready+=1;continue
        if (r["path"],r["sha"]) in held:no["ended with a problem in an earlier batch: --retry tries again"]+=1;continue
        if r["scale"]!=SCALE:no["the plan only changes its format: texture-set run"]+=1;continue
        t,why=_template(r,rows[r["path"]],rows[r["path"]]["alpha"])
        if t is None:no[why]+=1;continue
        if t in ("normal","escalar") and not maps:no["normal maps and values are not for chaiNNer unless --maps says so; texture-set run makes them"]+=1;continue
        if t not in ("normal","escalar") and rows[r["path"]]["map"] not in ("color","emissive") and not rows[r["path"]]["own"]:no["nobody knows that this map is a color: texture-kinds correct"]+=1;continue
        if template in (None,t) and model in (None,r.get("model")):groups.setdefault((t,r.get("model")),[]).append(r)
    kept=Counter(why for r,s,why in runs._all(root,that,True) if s is None and r["path"] in set(only))
    wait={};lack={};ready_engines={}
    if engine=="tensorrt" and any(m for _,m in groups):
        found,here=_card(program_at)
        for m in sorted({m for _,m in groups if m}):
            try:ready_engines[m]=engine_of(m,here=here)
            except ValueError as e:lack[m]=str(e)
        for g in [g for g in groups if g[1] in lack]:wait[g[1]]=wait.get(g[1],0)+len(groups.pop(g))
        if wait and not groups:raise Nothing("No engine is ready for what is left: "+"; ".join(f"{m} ({n}): {lack[m]}" for m,n in wait.items()),ready=ready,wait=wait,no=dict(no),kept=dict(kept))
    if not groups:raise Nothing("Nothing is left for chaiNNer in this choice. Ready: "+str(ready)+"".join(f". {w}: {n}" for w,n in [*no.items(),*((f"keeps its original ({w})",n) for w,n in kept.items())]),ready=ready,wait=wait,no=dict(no),kept=dict(kept))
    (t,m),take=max(groups.items(),key=lambda x:len(x[1]));rest={f"{a} · {b or 'sem modelo'}":len(v)-(min(len(v),limit) if (a,b)==(t,m) else 0) for (a,b),v in groups.items()};take=take[:limit];because=None
    if engine=="auto":
        engine,tile,because=faster(m,sum(r["pixels"] for r in take),tile,program_at)
        if engine=="tensorrt":ready_engines[m]=because.pop("engine")
    weights=_model(m) if m else None;trt=ready_engines.get(m);pad=PAD if trt else 0;base=Path(out).resolve() if out else home()/ident
    if base.is_relative_to(root) or base.is_relative_to(Path(d["folder"]).resolve()):raise ValueError("Choose a folder outside of the project and of the textures")
    base.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(base).free<sum(r["pixels"] for r in take)*5+1024*MIB:raise ValueError("Not enough free disk space for this batch. A smaller --limit needs less")
    n=1+max([int(x[1]) for p in base.glob("lote-*") if (x:=re.fullmatch(r"lote-(\d{4,})",p.name))],default=0);p=base/f"lote-{n:04}";p.mkdir();files=[];bad=[]
    try:
        (p/IN).mkdir();(p/OUT).mkdir()
        for i,r in enumerate(take,1):
            src=Path(d["folder"])/r["path"]
            try:
                if sets._linked(Path(d["folder"]),r["path"]):raise ValueError("Links are not followed")
                if stream_hash(src)["sha256"]!=r["sha"]:raise ValueError("The texture changed since the folder was read")
                im,meta=_read(src)
                if meta["embedded_icc"]:raise ValueError("The file has a color profile. Convert it to plain sRGB first")
                a=np.asarray(im);alpha=a.shape[2]==4 and bool(a[...,3].min()<255)
                if t in ("normal","escalar") and alpha:raise ValueError("Its alpha holds data: texture-set run keeps each channel")
                rgb=u._fill(a[...,:3],a[...,3]) if r["class"]=="cutout" and alpha else a[...,:3];a=np.dstack([rgb,a[...,3]]) if alpha else rgb
            except (ValueError,OSError,SyntaxError,NotImplementedError) as e:bad.append({"path":r["path"],"why":str(e)[:300]});continue
            name=f"{i:04}-{_safe(r['path'])}";q=p/IN/(name+".png");Image.fromarray(tiles.extend(a,pad,pad,edges) if pad else a).save(q,compress_level=1);files.append({"name":name,**{k:r.get(k) for k in ("path","sha","class","scale","backend","format","model","tones","to","pixels")},"width":a.shape[1],"height":a.shape[0],"alpha":alpha,"in_sha":stream_hash(q)["sha256"]})
        if not files:raise ValueError("No texture of this batch could be read. The first: "+bad[0]["why"])
        (p/CHAIN).write_text(chain(t,source=p/IN,out=p/OUT,**({"engine":trt["file"]} if trt else {"model":weights}),edges=edges,tile=tile),encoding="utf-8",newline="\n")
        x=u.MODELS.get(m,{});record={"schema_version":1,"kind":"chainner-batch","made":int(time.time()),"project":str(root),"set":ident,**({"again":True} if again else {}),"template":t,"what":TEMPLATES[t],"settings":{"scale":SCALE,"model":{"id":m,"name":x["name"],"file":str(weights),"sha256":x["sha256"],"architecture":x["architecture"],"license":x["license"],"native_scale":x["scale"]} if m else None,"reduced_by":"chaiNNer, box filter, from 4x" if m else None,"without_model":None if m else "200 %, Catmull-Rom"+(", then unit vectors" if t=="normal" else ""),"alpha":"apart, 200 %, Catmull-Rom" if t in ("rgba","personagens") else None,"edges":edges,"tile":trt["tile"] if trt else tile,"border":pad,"engine":{k:trt[k] for k in ("file","sha256","precision","tile","card","compute","tensorrt")} if trt else None,"chosen":because},"chainner":{"made_for":VERSION},"chain_sha":stream_hash(p/CHAIN)["sha256"],"files":files,"left_out":bad,"runs":[]};_save(p,record)
        _note(root,ident,str(p),state="prepared",at=record["made"],files=len(files),template=t,model=m)
    except BaseException:shutil.rmtree(p,ignore_errors=True);raise  # made here, a moment ago
    now=program(program_at) if program_at or program() else None
    return {"kind":"chainner-prepared","batch":str(p),"chain":str(p/CHAIN),"template":t,"model":m,"files":len(files),"left_out":bad[:20],"through":engine if m else None,**({"chosen":because} if because else {}),"chaiNNer_will_use":trt["precision"] if trt else precision(m,now),**({"note":"No preference was seen by the owner for characters yet: look at a small batch first (--limit 4)"} if t=="personagens" else {}),**({"waiting_for_an_engine":wait} if wait else {}),"waiting_for_other_batches":{k:n for k,n in rest.items() if n},"already_ready":ready,"not_for_chainner":dict(no),"keep_their_original":dict(kept),"next":[f'chainner run "{p}" --authorized',f'chainner take "{p}" --authorized']}
PAD=16
# Of 255, against fp32 of the same model. Measured with the real models: bf16 stays below 0.3, 0.7, 0.3 and 0.6; another model is above 3.5, 8 and 13 (BENCHMARK 48).
LIMIT={"mean":1.0,"worst_square":3.0,"shift":.5,"line":1.5}
TILE={"DAT2":256}  # the others: 512. One size for each engine; chaiNNer cuts larger pictures with 16 pixels in common and fills smaller ones up
def _engines():
    p=home()/"engines"/"engines.json"
    try:return load_object(p,8*MIB)["engines"] if p.is_file() else []
    except (ValueError,KeyError):raise ValueError("The list of engines is damaged: "+str(p)) from None
def _keep(rows):
    p=home()/"engines"/"engines.json";new=p.with_suffix(".new");new.write_text(json.dumps({"schema_version":1,"kind":"chainner-engines","engines":rows},ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");os.replace(new,p)
def engine_of(model,path=None,*,here=None):
    """The engine of a model that was compared on this computer, made here or brought. Nothing else takes its place."""
    from .upscale import MODELS
    mine=[e for e in _engines() if e["model"]==model and e["weights_sha256"]==MODELS[model]["sha256"]];v=[e for e in mine if e["state"]=="ready"]
    if not v:raise ValueError(f"{model} has no engine that passed"+(f" ({mine[-1]['state']}: {mine[-1].get('why','')})"[:400] if mine else "")+f". chainner adopt brings one that you made, chainner engines --models {model} --authorized makes one (--again after a failure), or prepare without --engine tensorrt")
    now=here or _side(program(path),"probe");fit=[e for e in v if (now.get("compute"),now.get("tensorrt"))==(e["compute"],e["tensorrt"])]
    if not fit:e=v[-1];raise ValueError(f"The engine of {model} was made for {e['card']} with TensorRT {e['tensorrt']}, and here is {now.get('card')} with {now.get('tensorrt')}. Make it again: chainner engines")
    e=fit[-1]
    if not Path(e["file"]).is_file() or stream_hash(e["file"])["sha256"]!=e["sha256"]:raise ValueError("The engine is not there or was changed: "+e["file"])
    return e
def _build(onnx,folder,name,numbers,side):
    """A chain that makes one engine. Shape "dynamic" with one size three times: the same engine as "fixed", and its size is written into the file, from where the node that loads it reads it."""
    n=lambda k:_id("engine",k);node=lambda k,schema,x,v:{"data":{"schemaId":schema,"inputData":{str(a):b for a,b in sorted(v.items())},"id":n(k)},"id":n(k),"position":{"x":x*320,"y":0},"type":"regularNode","selected":False};wire=lambda a,b:{"id":_id("engine",a,b),"sourceHandle":n(a)+"-0","targetHandle":n(b)+"-0","source":n(a),"target":n(b),"type":"main","animated":False,"data":{}}
    return _document([node("load","chainner:onnx:load_model",0,{0:str(onnx)}),node("build","chainner:tensorrt:build_engine",1,{1:numbers,2:"dynamic",**dict.fromkeys(range(3,11),side),11:4}),node("save","chainner:tensorrt:save_engine",2,{1:str(folder),2:name})],[wire("load","build"),wire("build","save")])
FOUR=("pbrify-v4","ultrasharp-v2","pbrify-span-v4","realistic-rescaler")
def _card(path):
    found=program(path)
    if found is None:raise ValueError("chaiNNer was not found. Say where: --program .../chaiNNer.exe")
    here=_side(found,"probe");lost=[n for k,n in (("torch","PyTorch"),("onnx","ONNX"),("tensorrt","TensorRT")) if not here.get(k)]
    if lost or not here.get("usable"):raise ValueError(("The Python of chaiNNer lacks "+", ".join(lost)+". Dependency Manager installs it" if lost else "PyTorch of chaiNNer finds no card")+". "+str(here.get("tensorrt_problem") or here.get("torch_problem") or here.get("problem") or ""))
    return found,here
def tiles(found,weights,side,way):
    """Pictures that need several tiles, and one smaller than a tile, go through a chain of chaiNNer with the border of a batch. What comes back is held against fp32 of the same model, cut in the same places."""
    from PIL import Image
    from . import defects
    import numpy as np
    with tempfile.TemporaryDirectory(prefix="rf-tiles-",ignore_cleanup_errors=True) as t:
        t=Path(t).resolve()
        for x in ("in","out"):(t/x).mkdir()
        r=_side(found,"scene",t/"in",side)
        if r.get("problem"):raise ValueError("Tiles: "+r["problem"])
        c=t/CHAIN;c.write_text(chain("albedo",source=t/"in",out=t/"out",**way),encoding="utf-8",newline="\n");code=_go(found,c,t/"log",1800)
        if code!=0 or len(list((t/"out").glob("*.png")))!=len(r["pictures"]):raise ValueError(f"Tiles: chaiNNer ended with {code}. "+(t/"log").read_text(encoding="utf-8",errors="replace")[-400:])
        r=_side(found,"seams",weights,t,side,minutes=30)
        if r.get("problem"):raise ValueError("Tiles: "+r["problem"])
        for x in r["pictures"]:
            # The marks that every result gets when it is taken. Those that fp32 has too belong to the model and its tiles, and not to the engine.
            own=Image.open(t/"in"/(x["picture"]+".png")).convert("RGB");own=own.crop((PAD,PAD,own.width-PAD,own.height-PAD));mine=Image.open(t/"out"/(x["picture"]+".png")).convert("RGB");mine=mine.crop((2*PAD,2*PAD,mine.width-2*PAD,mine.height-2*PAD));a,b=({d["defect"] for d in defects.look(np.asarray(own),np.asarray(y)) if d["defect"] in ("seam","edge","blank")} for y in (mine,Image.open(t/"fp32"/(x["picture"]+".png")).convert("RGB")))
            x["only_the_engine"]=sorted(a-b);x["the_model_too"]=sorted(a&b)
        return r
def _prove(e,found,weights,picture):
    """Compare an engine, first alone and then inside chaiNNer with tiles and borders. state says what came of it."""
    r=_side(found,"compare",weights,e["file"],picture,minutes=20)
    if r.get("problem"):raise ValueError("Comparison: "+r["problem"])
    e["measured"]={**r,"picture":str(picture)};why=judge(r)
    if not why:e["tiles"]=tiles(found,weights,e["tile"],{"engine":e["file"]});why=judge(e["tiles"],"with several tiles, ")
    e["state"]="refused" if why else "ready";e.pop("why",None)
    if why:e["why"]=why
def _place():p=home()/"engines";p.mkdir(parents=True,exist_ok=True);return p
def adopt(file,model,*,numbers,path=None,again=False,authorized):
    """An engine that the person made, for example in the window of chaiNNer. It stays where it is, is never changed, and counts only after the same comparison as one made here."""
    from .upscale import MODELS
    if not authorized:raise ValueError("Explicit authorization required")
    if model not in FOUR:raise ValueError("Say which model it was made from, --model: "+", ".join(FOUR))
    if numbers not in ("fp32","fp16","bf16"):raise ValueError("Say what it was built with: --precision bf16, fp16 or fp32. An engine does not tell it")
    file=Path(file)
    if is_link(file) or not file.is_file() or file.suffix.lower() not in (".engine",".trt",".plan"):raise ValueError("Name the file of an engine: .engine, .trt or .plan")
    file=file.resolve();weights=_model(model);found,here=_card(path);got=stream_hash(file);rows=_engines();now={"model":model,"weights_sha256":MODELS[model]["sha256"],"sha256":got["sha256"],"compute":here["compute"],"tensorrt":here["tensorrt"]};old=next((e for e in reversed(rows) if all(e.get(k)==v for k,v in now.items())),None)
    if old and not again and old["state"]=="ready" and old["precision"]==numbers and Path(old["file"])==file:return {"kind":"chainner-engine","ok":True,**old,"again":False}
    e={**now,"precision":numbers,"precision_from":"what the person said","state":"refused","card":here["card"],"chainner":found["version"],"made":int(time.time()),"origin":"brought","file":str(file),"size":got["size"]}
    try:
        r=_side(found,"info",file)
        if r.get("problem"):raise ValueError(r["problem"])
        e["tile"]=r["side"]
        if r["scale"]!=MODELS[model]["scale"]:raise ValueError(f"It enlarges {r['scale']} times, and {MODELS[model]['name']} {MODELS[model]['scale']} times")
        _prove(e,found,weights,_place()/f"{model}-{got['sha256'][:12]}.png")
        if stream_hash(file)["sha256"]!=got["sha256"]:raise ValueError("The file changed while it was compared")
    except (ValueError,OSError) as x:e.update(state="refused",why=str(x)[:600])
    _place();_keep([r for r in _engines() if not all(r.get(k)==v for k,v in now.items())]+[e]);return {"kind":"chainner-engine","ok":e["state"]=="ready",**e,"again":True}
def engines(models=None,*,tile=0,numbers=None,path=None,again=False,authorized):
    """Make an engine of each model once, compare it with fp32, and keep it for all batches. Without asking for it, DAT2 gets bf16 and the others fp16. Nothing goes on in other numbers by itself."""
    from .upscale import MODELS
    if not authorized:raise ValueError("Explicit authorization required")
    if tile not in TILES or numbers not in (None,"fp32","fp16","bf16"):raise ValueError("tile: "+", ".join(map(str,TILES))+". precision: fp32, fp16 or bf16")
    found,here=_card(path)
    place=_place();rows=_engines();out=[]
    for m in models or FOUR:
        weights=_model(m);x=MODELS[m];dat=x["architecture"].startswith("DAT");p=numbers or ("bf16" if dat else "fp16");side=tile or TILE.get(x["architecture"],512);same={"model":m,"weights_sha256":x["sha256"],"precision":p,"tile":side,"compute":here["compute"],"tensorrt":here["tensorrt"]}
        ask={k:same[k] for k in same if (k!="precision" or numbers) and (k!="tile" or tile)};hit=[e for e in reversed(rows) if all(e.get(k)==v for k,v in ask.items())];old=next((e for e in hit if e["state"]=="ready" and Path(e["file"]).is_file() and stream_hash(e["file"])["sha256"]==e["sha256"]),None) or next((e for e in hit if e["state"]!="ready" and all(e.get(k)==v for k,v in same.items())),None)
        if old and not again:out.append({**old,"again":False});continue  # also one that the person brought, whatever its tile is
        name=f"{m}-{p}-{side}-{hashlib.sha256(_words(same).encode()).hexdigest()[:8]}";e={**same,"state":"not convertible","card":here["card"],"chainner":found["version"],"made":int(time.time())};on=place/(name+".onnx");ch=place/(name+".chn");file=place/(name+".engine");log=place/(name+".log")
        try:
            if p=="fp16" and dat:raise ValueError("fp16 is not for this kind of model. Use bf16")
            if p not in here["tensorrt_numbers"]:raise ValueError(f"TensorRT or the card has no {p}. chaiNNer would go on in fp32 with no more than a line in its log, so nothing was made")
            r=_side(found,"onnx",weights,on,side,minutes=30)
            if r.get("problem"):raise ValueError("ONNX: "+r["problem"])
            e["onnx"]=r;ch.write_text(_build(on,place,name,p,side),encoding="utf-8",newline="\n");begun=time.time()
            if file.exists():file.unlink()  # an engine of this very name, made by this function
            code=_go(found,ch,log,7200,patient=True)
            if code!=0 or not file.is_file():raise ValueError(f"TensorRT made no engine (chaiNNer ended with {code}). Its log: {log} and the folder logs beside {found['settings']}")
            e.update(origin="made here",file=str(file),sha256=stream_hash(file)["sha256"],size=file.stat().st_size,build_seconds=round(time.time()-begun,1),state="refused");_prove(e,found,weights,place/(name+".png"))
        except (ValueError,OSError) as x_:e["why"]=str(x_)[:600]
        finally:
            for q in (on,ch):q.unlink(missing_ok=True)
        if e["state"]=="ready":log.unlink(missing_ok=True)
        rows=[r for r in rows if r.get("origin")=="brought" or not all(r.get(k)==v for k,v in same.items())]+[e];_keep(rows);out.append({**e,"again":True})
    return {"kind":"chainner-engines","ok":all(e["state"]=="ready" for e in out),"card":here["card"],"engines":out,"place":str(place),"scope":"Each engine against fp32 of the same model on pictures made here. A texture of the game is held against its original when it is taken."}
SIZES="256,512";COUNT=8  # what most textures of the first game have
def _paced(found,way,pixels,source,out,log):
    """A batch that only counts for its time. When each picture was written tells the start, with the program, the model and the first picture, from the steady rest."""
    for x in out.glob("*.png"):x.unlink()  # of the way before, in a folder made here
    c=out.parent/CHAIN;c.write_text(chain("albedo",source=source,out=out,**way),encoding="utf-8",newline="\n");begun=time.time();code=_go(found,c,log,3600);at=sorted((x.stat().st_mtime,x.stem) for x in out.glob("*.png"))
    if code!=0 or {n for _,n in at}!=set(pixels):raise ValueError(f"Speed: chaiNNer ended with {code}. "+log.read_text(encoding="utf-8",errors="replace")[-400:])
    rest=sum(pixels[n] for _,n in at[1:]);steady=max(at[-1][0]-at[0][0],1e-3);return {"start_seconds":round(at[0][0]-begun,2),"steady_seconds":round(steady,2),"all_seconds":round(time.time()-begun,2),"pictures":len(at),"seconds_per_megapixel":round(steady/(rest/1e6),4)}
def paces(found,ways,sizes=SIZES,count=COUNT):
    """The same textures through chaiNNer itself, each way as a batch is really made: an engine gets the border that its node does not add."""
    with tempfile.TemporaryDirectory(prefix="rf-speed-",ignore_cleanup_errors=True) as t:
        t=Path(t).resolve();pixels={};r={};(t/"out").mkdir()
        for name,(way,border) in ways.items():
            d=t/str(border)
            if border not in pixels:
                d.mkdir();x=_side(found,"many",d,sizes,count,border)
                if x.get("problem"):raise ValueError("Speed: "+x["problem"])
                pixels[border]=x["pixels"]
            r[name]=_paced(found,way,pixels[border],d,t/"out",t/"log")
        return r
def speed(models=None,*,path=None,authorized):
    """PyTorch against the approved engine of a model. inside: each stage apart, with the same pictures, tiles and reduction. in_chainner: whole batches, where PyTorch may also choose its tiles itself. Kept with the engine, and --engine auto reads it."""
    if not authorized:raise ValueError("Explicit authorization required")
    found,here=_card(path);out=[]
    for m in models or [m for m in FOUR if any(e["model"]==m and e["state"]=="ready" for e in _engines())]:
        try:
            e=engine_of(m,here=here);weights=_model(m);numbers=precision(m,found)
            with tempfile.TemporaryDirectory(prefix="rf-speed-",ignore_cleanup_errors=True) as t:inside=_side(found,"speed",weights,e["file"],t,numbers,minutes=30)
            if inside.get("problem"):raise ValueError("Speed: "+inside["problem"])
            r={"at":int(time.time()),"chainner":found["version"],"pytorch_numbers":numbers,"engine_numbers":e["precision"],"inside":inside,"in_chainner":paces(found,{"tensorrt":({"engine":e["file"]},PAD),"pytorch":({"model":weights,"tile":0},0),**({f"pytorch tile {e['tile']}":({"model":weights,"tile":e["tile"]},0)} if e["tile"] in TILES else {})})}
        except (ValueError,OSError) as x:out.append({"model":m,"ok":False,"why":str(x)[:800]});continue
        rows=_engines()
        for x in rows:
            if all(x.get(k)==e[k] for k in ("model","sha256","compute","tensorrt")):x["speed"]=r
        _keep(rows);v=r["in_chainner"];trt=v["tensorrt"];best=min((k for k in v if k!="tensorrt"),key=lambda k:v[k]["seconds_per_megapixel"]);a,b=trt["seconds_per_megapixel"],v[best]["seconds_per_megapixel"]
        out.append({"model":m,"ok":True,**r,"faster_in_a_long_batch":"tensorrt" if a<b else best,"times":round(max(a,b)/min(a,b),2),"tensorrt_pays_from_megapixels":round(max(0,(trt["start_seconds"]-v[best]["start_seconds"])/(b-a)),1) if a<b else None})
    if not out:raise ValueError("No engine was approved here yet: chainner adopt or chainner engines. Without one, batches go through PyTorch")
    return {"kind":"chainner-speed","ok":all(x["ok"] for x in out),"card":here["card"],"models":out,"scope":"Synthetic pictures of 256 and 512 pixels. Megapixels are those of the originals."}
def faster(model,pixels,tile=0,path=None):
    """(pytorch or tensorrt, tile, why) for a batch. TensorRT only after it was measured here, and only where it wins; the way is written into the record of the batch."""
    mine=[e for e in _engines() if e["model"]==model and e["state"]=="ready" and e.get("speed")] if model else []
    if not mine:return "pytorch",tile,{"way":"pytorch","why":"this template has no model" if not model else "no approved engine was timed on this computer: chainner speed"}
    try:e=engine_of(model,path)
    except (ValueError,OSError) as x:return "pytorch",tile,{"way":"pytorch","why":str(x)[:300]}
    if not e.get("speed"):return "pytorch",tile,{"way":"pytorch","why":"the engine for this card was not timed: chainner speed"}
    v=e["speed"]["in_chainner"];guess={k:round(x["start_seconds"]+x["seconds_per_megapixel"]*pixels/1e6,1) for k,x in v.items() if not (tile and k!="tensorrt" and k!=f"pytorch tile {tile}")}
    if len(guess)<2:return "pytorch",tile,{"way":"pytorch","why":f"PyTorch was not timed with tiles of {tile}"}
    best=min(guess,key=guess.get);why={"way":best,"why":"the shortest time by what was measured here","seconds_expected":guess}
    return ("tensorrt",tile,{**why,"engine":e}) if best=="tensorrt" else ("pytorch",e["tile"] if best.startswith("pytorch tile") else tile,why)
def judge(r,where=""):
    """Why an engine may not be used, or None."""
    v=r["pictures"];most=lambda k:max((x[k] for x in v if x.get(k) is not None),default=0)
    if not all(x.get("finite",True) for x in v):return "it returns invalid numbers (NaN or infinite)"
    if (x:=most("mean"))>LIMIT["mean"]:return f"{where}its pictures are {x} of 255 away from fp32, more than {LIMIT['mean']}"
    if (x:=max(abs(c) for y in v for c in y["shift_red_green_blue"]))>LIMIT["shift"]:return f"{where}it moves a color by {x} of 255, more than {LIMIT['shift']}"
    if (x:=most("worst_square"))>LIMIT["worst_square"]:return f"{where}one square of its pictures is {x} of 255 away from fp32, more than {LIMIT['worst_square']}"
    if (x:=most("line"))>LIMIT["line"]:return f"{where}it has a line of {x} of 255 that fp32 does not have, more than {LIMIT['line']}"
    if x:=sorted({d for y in v for d in y.get("only_the_engine",[])}):return f"{where}it has marks that fp32 does not have: {', '.join(x)}"
def _numbers(p):
    found=program(p);return found,(found or {}).get("version") or VERSION+"?"
def run(batch,*,path=None,hours=12,watch=lambda n,of:None,authorized):
    """chaiNNer without its window. What is there already is not made again."""
    if not authorized:raise ValueError("Explicit authorization required")
    p,d=load(batch);found=program(path)
    if found is None:raise ValueError("chaiNNer was not found. Say where: --program .../chaiNNer.exe, or open chain.chn in its window and press Run")
    if stream_hash(p/CHAIN)["sha256"]!=d["chain_sha"]:raise ValueError("The chain of this batch was changed. Run it in the window; take reads what it says")
    m=(d["settings"]["model"] or {});begun=time.time();want={r["name"] for r in d["files"]};ready=lambda:{x.stem for x in (p/OUT).glob("*.png")}&want;before=len(ready())
    _unfinished(p,want)
    log=p/"chainner.log";code=_go(found,p/CHAIN,log,hours*3600,lambda:watch(len(ready()),len(want)))
    have=ready();r={"at":int(begun),"seconds":round(time.time()-begun,1),"code":code,"program":found["path"],"version":found["version"],"precision":eng["precision"] if (eng:=d["settings"].get("engine")) else precision(m.get("id"),found),"made":len(have)-before};d["runs"].append(r);_save(p,d);ok=code==0 and have==want
    return {"kind":"chainner-run","ok":ok,**r,"ready":len(have),"missing":sorted(want-have)[:20],**({} if ok else {"log":log.read_text(encoding="utf-8",errors="replace")[-1500:],"more":"The log of chaiNNer itself: folder logs beside "+found["settings"]}),"next":f'chainner take "{p}" --authorized'}
def _unfinished(p,want):
    """A run that was stopped may leave half a picture of this batch, and Skip existing would keep it."""
    for x in (p/OUT).glob("*.png"):
        if x.stem in want and not _whole(x):x.unlink()
def _whole(path):
    from PIL import Image
    try:
        with Image.open(path) as im:im.load();return True
    except (OSError,ValueError,SyntaxError):return False

class Given:
    """A picture that chaiNNer made, in the place of a model (upscale.enlarge): it must be the one of this texture, twice as large, with the channels that were asked for."""
    def __init__(self,batch,row):
        import numpy as np
        from PIL import Image
        p=Path(batch["folder"])/OUT/row["given"];self.scale=row["scale"];self.border=batch.get("border",0);self.ai=row["backend"]!="lanczos";self.backend=row["backend"];self.about={"id":row.get("model"),"program":batch["by"],"precision":batch["precision"],"native_scale":4 if self.ai else self.scale};self.alpha=None
        if is_link(p) or not p.is_file():raise ValueError("The picture of chaiNNer is not there")
        if stream_hash(p)["sha256"]!=row["given_sha"]:raise ValueError("The picture of chaiNNer changed while it was taken")
        with Image.open(p) as im:
            im.load()
            if im.format!="PNG" or im.mode not in ("RGB","RGBA","L","LA"):raise ValueError(f"Expected a PNG with 8 bits for each channel, and this is {im.format} {im.mode}")
            self.has=im.mode in ("RGBA","LA");self.pixels=np.asarray(im.convert("RGBA" if self.has else "RGB"))
        self.source=None
    def fit(self,a,kind):
        """Hold it against the original, and give its colors and its alpha to the engine."""
        import numpy as np
        from .upscale import _bytes,_shrink
        h,w=a.shape[:2];k=self.scale;b=self.pixels;n=self.border
        if b.shape[:2]==((h+2*n)*4,(w+2*n)*4) and self.ai:b=_bytes(_shrink(b.astype(np.float32),4//k));self.about["reduced_here"]=True  # the window was told to keep 4x
        if n and b.shape[:2]==((h+2*n)*k,(w+2*n)*k):b=b[n*k:-n*k,n*k:-n*k]
        elif n:raise ValueError(f"Expected {(w+2*n)*k} x {(h+2*n)*k} pixels with the border of the batch, and the picture has {b.shape[1]} x {b.shape[0]}")
        if b.shape[:2]!=(h*k,w*k):raise ValueError(f"Expected {w*k} x {h*k} pixels, and the picture has {b.shape[1]} x {b.shape[0]}")
        alpha=a[...,3] if a.shape[2]==4 else None;varies=alpha is not None and alpha.min()<255
        if varies and not self.has:raise ValueError("The transparency was lost")
        if self.has and not varies and b[...,3].min()<255:raise ValueError("The picture has holes that the original does not have")
        see=slice(None) if not varies else alpha>0;off=abs(_shrink(b[...,:3].astype(np.float32),k)-a[...,:3])[see];off=float(off.mean()) if off.size else 0
        if off>MOST_OFF:raise ValueError(f"The picture is {off:.0f} of 255 away from the original on the average, more than {MOST_OFF}: another texture, exchanged channels or a broken result")
        if varies and (x:=float(abs(_shrink(b[...,3:].astype(np.float32),k)[...,0]-alpha).mean()))>12:raise ValueError(f"The transparency moved by {x:.0f} of 255 on the average")
        self.picture=b[...,:3];self.alpha=b[...,3:] if varies else None if alpha is None else np.full((h*k,w*k,1),255,np.uint8);return self
def take(batch,*,path=None,authorized):
    """Check the pictures, write them as the plan says (DDS, mipmaps) and keep them as results of the project."""
    from . import pipeline
    if not authorized:raise ValueError("Explicit authorization required")
    p,d=load(batch);root=Path(d["project"]);ident=d["set"];s=sets.load(root,ident)
    if str(p) not in [b["folder"] for b in s.get("batches",[])]:raise ValueError("The project does not know this batch")
    now=settings_of(p/CHAIN);m=d["settings"]["model"];changed=stream_hash(p/CHAIN)["sha256"]!=d["chain_sha"]
    if changed:
        if (now["model"] or None)!=((d["settings"].get("engine") or m or {}).get("file")):raise ValueError("The chain of this batch names another model now. The record would be wrong: give the batch up (clean), change the plan (texture-set settle) and prepare it again")
        d["changed_in_window"]=now
    if d["runs"]:last=d["runs"][-1];numbers,version=last["precision"],last["version"] or VERSION+"?"
    else:found,version=_numbers(path);numbers=precision((m or {}).get("id"),found)
    if eng:=d["settings"].get("engine"):numbers=eng["precision"]
    have=runs.made(root,s);rows=[];missing=[]
    for r in d["files"]:
        q=p/OUT/(r["name"]+".png")
        if r.get("taken") or not d.get("again") and runs._key(r) in have:r["taken"]=True;continue
        if not q.is_file():missing.append(r["path"]);continue
        r["out_sha"]=stream_hash(q)["sha256"];rows.append({**r,"given":q.name,"given_sha":r["out_sha"]})
    done=[]
    if rows:
        by="chaiNNer "+version.rstrip("?")+(" with TensorRT" if eng else "");e=(now if changed and not eng else d["settings"])["edges"];j=runs.receive(root,ident,rows,{"folder":str(p),"edges":e if e in ("mirror","wrap") else "mirror","by":by,"precision":numbers,"border":d["settings"].get("border",0)},sorted({r["model"] for r in rows if r.get("model")}))
        w=pipeline.Run({"project":str(root),"device":"cpu"});state=w._work([j])[j];done=runs.results(root,j)
        if not done:
            # A job in which nothing was good has no result, but it wrote down why for each texture.
            log=runs._inside(root,f"private/jobs/{j}/work/out/{runs.ROWS}")[1];done=runs._lines(log) if log.is_file() else []
            if not done or any(not r.get("problem") for r in done):raise ValueError("Nothing of this batch could be taken: "+str(state.get("error") or state["state"]))
    bad={r["path"]:r["problem"] for r in done if r.get("problem")};good={r["path"]:r for r in done if not r.get("problem")}
    for r in d["files"]:
        r.pop("problem",None)
        if r["path"] in good:r["taken"]=True
        elif r["path"] in bad:r["problem"]=bad[r["path"]]
    old={r["path"]:x[1]["output_sha"] for r in d["files"] if d.get("again") and (x:=have.get(runs._key(r)))};alike=[q for q,r in good.items() if old.get(q)==r["output_sha"]]
    n=sum(bool(r.get("taken")) for r in d["files"]);whole=n==len(d["files"]);_save(p,d);_note(root,ident,str(p),state="taken" if whole else "prepared",taken=n)
    marks=Counter(x["defect"] for r in good.values() for x in (r.get("measured") or {}).get("defects") or [])
    return {"kind":"chainner-taken","ok":whole,"batch":str(p),"taken_now":len(good),"taken":n,"of":len(d["files"]),"missing":missing[:50],"refused":[{"path":a,"why":b} for a,b in bad.items()][:50],**({"same_as_before":alike[:50]} if alike else {}),"precision":numbers,"precision_from":"the engine, which may keep single layers in fp32" if eng else "the settings of chaiNNer when it ran" if d["runs"] else "the settings of chaiNNer now; it ran in its window","to_look_at":{"defects":dict(marks),"textures":[r["path"] for r in good.values() if (r.get("measured") or {}).get("defects")][:20]},"formats":dict(Counter(r["format"] for r in good.values())),"next":f'texture-packs plan "{root}" {ident} --by theme' if whole else "Run the batch again for what is missing. What was refused needs another model or keeps its original; clean gives the rest up"}
def clean(batch,*,authorized=False):
    """Take away what these steps wrote in a batch, and nothing else: each file must still be the one that was written. Results stay in the project. Pictures that were not taken, and files of somebody else, stay."""
    p,d=load(batch);root=Path(d["project"]);go=[];stay=[];same=lambda q,h:bool(h) and not is_link(q) and stream_hash(q)["sha256"]==h;have=runs.made(root,sets.load(root,d["set"]));mine=set()
    for r in d["files"]:
        for q,h,ok in ((p/IN/(r["name"]+".png"),r["in_sha"],True),(p/OUT/(r["name"]+".png"),r.get("out_sha"),bool(r.get("taken")) if d.get("again") else runs._key(r) in have)):
            if q.is_file():mine.add(q);(go if ok and same(q,h) else stay).append(q)
    for q,h in ((p/CHAIN,d["chain_sha"]),):
        if q.is_file():mine.add(q);(go if same(q,h) else stay).append(q)
    stay+=[q for q in p.rglob("*") if q.is_file() and q not in mine and q.name!=RECORD];size=sum(q.stat().st_size for q in go);r={"kind":"chainner-clean","files":len(go),"bytes":size,"stays":[str(q.relative_to(p)) for q in stay][:50],"record":str(p/RECORD)}
    if not authorized:return {**r,"status":"would_remove"}
    for q in go:q.unlink()
    for x in (p/IN,p/OUT):
        try:x.rmdir()
        except OSError:pass  # something of somebody else is in it
    whole=all(x.get("taken") for x in d["files"]);d["cleaned"]=int(time.time());_save(p,d);_note(root,d["set"],str(p),state="taken" if whole else "given up");return {**r,"status":"removed"}

KEPT={"unknown":"ninguém sabe que mapa é, e o original fica (texture-kinds correct)","map_kept":"mapa que o plano mantém como no original"}
def _outside(rest):
    """What the end of a sequence leaves as it was, in words: nothing may be missing without being named."""
    return [(KEPT.get(w,f"o original fica ({w})"),n) for w,n in rest["keep_their_original"].items()]+[*rest["not_for_chainner"].items()]+[(f"sem engine aprovada para {m}",n) for m,n in rest["waiting_for_an_engine"].items()]
STATE="producao.json";EVENTS="producao.jsonl"
def go(root,ident,*,out=None,batches=None,path=None,hours=12,say=lambda text:None,authorized,**k):
    """Inventory, and then batch after batch: prepare, run, take, clean. Stopped at any moment, the same call goes on: what came back is not made again.
    A batch with gaps is tried twice, then it stays as it is, and its textures are named. Only what a batch wrote itself and what is already a result is taken away."""
    if not authorized:raise ValueError("Explicit authorization required")
    if batches is not None and (type(batches) is not int or batches<1):raise ValueError("batches: 1 or more")
    root=Path(root).resolve();base=Path(out).resolve() if out else home()/ident;base.mkdir(parents=True,exist_ok=True);lock=projects.open_lock(base/".lock")
    if not projects.lock_file(lock,wait=False):os.close(lock);raise ValueError("This sequence runs already, in another window")
    s={"schema_version":1,"kind":"chainner-production","state":"running","set":ident,"project":str(root),"started":int(time.time()),"step":None,"batch":None,"in_batch":None,"batches":0,"taken":0,"seconds":{},"refused":[],"missing":[],"same_as_before":[],"errors":[],"left_as_they_are":[]};begun=time.monotonic();told=[0]
    def save():
        s["updated"]=int(time.time());new=base/(STATE+".new");new.write_text(json.dumps(s,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n")
        for _ in range(20):  # somebody may be reading it, and Windows then refuses
            try:os.replace(new,base/STATE);return
            except PermissionError:time.sleep(.05)
    def event(step,**k):
        with (base/EVENTS).open("a",encoding="utf-8",newline="\n") as f:f.write(json.dumps({"at":int(time.time()),"step":step,**k},ensure_ascii=False)+"\n")
    def step(name,what,f):
        s.update(step=name,batch=what and Path(what).name);save();t=time.monotonic()
        try:r=f()
        except Nothing:raise
        except (ValueError,OSError) as e:event(name,batch=s["batch"],ok=False,seconds=round(time.monotonic()-t,1),error=str(e)[:1000]);raise
        n=round(time.monotonic()-t,1);s["seconds"][name]=round(s["seconds"].get(name,0)+n,1);event(name,batch=s["batch"],ok=r.get("ok",True),seconds=n,**{x:r[x] for x in ("files","template","model","through","chosen","chaiNNer_will_use","made","ready","missing","precision","taken_now","taken","of","refused","bytes","log","code","waiting_for_an_engine") if r.get(x)});return r
    def watch(n,of):
        if s["in_batch"]!=[n,of] or time.monotonic()-told[0]>30:s["in_batch"]=[n,of];told[0]=time.monotonic();save();say(f"  {n} de {of}")
    def inventory_():
        new=base/"inventario.new";new.unlink(missing_ok=True);r=inventory(root,ident,to=new);os.replace(new,base/"inventario.csv");return r
    redone=set()
    try:
        i=step("inventory",None,inventory_);s["inventory"]={"textures":i["textures"],"to_look_at":i["revisar"]["total"],"csv":str(base/"inventario.csv")};say(f"inventário: {i['textures']} texturas, {i['revisar']['total']} para revisar")
        while batches is None or s["batches"]<batches:
            waits=_open(sets.load(root,ident))
            if waits:b=waits[0];event("resume",batch=Path(b).name);say(f"{Path(b).name}: continua")
            else:
                try:r=step("prepare",None,lambda:prepare(root,ident,out=out,program_at=path,but=redone,authorized=True,**k))
                except Nothing as e:s["state"]="waiting for engines" if e.about["wait"] else "finished";s["rest"]={"ready":e.about["ready"],"waiting_for_an_engine":e.about["wait"],"not_for_chainner":e.about["no"],"keep_their_original":e.about["kept"],"says":str(e)[:1500]};[say(f"fora dos lotes: {n}, {w}") for w,n in _outside(s["rest"])];break
                b=r["batch"];s["rest"]={"waiting_for_other_batches":r["waiting_for_other_batches"],"waiting_for_an_engine":r.get("waiting_for_an_engine",{})};say(f"{Path(b).name}: {r['files']} texturas, {r['template']}, {r['model'] or 'sem modelo'}, {r['chaiNNer_will_use'] or '-'}")
            p,d=load(b);whole=False;s["in_batch"]=None;redone|={runs._key(r) for r in d["files"]} if d.get("again") else set();touched=stream_hash(p/CHAIN)["sha256"]!=d["chain_sha"];want={r["name"] for r in d["files"]};full=lambda:want<={x.stem for x in (p/OUT).glob("*.png")}
            if touched and not full():raise ValueError(f"The chain of {p.name} was changed. Press Run in the window of chaiNNer, and then start this again: {p/CHAIN}")
            before=sum(bool(r.get("taken")) for r in d["files"]);_unfinished(p,want);t={"ok":False}
            for turn in range(2):
                if not full():
                    r=step("run",b,lambda:run(b,path=path,hours=hours,watch=watch,authorized=True))
                    if not r["ok"]:s["errors"].append({"batch":p.name,"step":"run","code":r["code"],"log":r.get("log","")[-600:]})
                    if not r["ready"]:
                        if turn:raise ValueError(f"chaiNNer made no picture of {p.name}, twice. {r['code']}. Its words: {p/'chainner.log'}")
                        continue
                t=step("take",b,lambda:take(b,path=path,authorized=True))
                if t["ok"] or not t["missing"]:break  # what was refused would be made the same again
            s["batches"]+=1;s["taken"]+=t["taken"]-before;s["in_batch"]=None;s["same_as_before"]+=t.get("same_as_before",[])
            if t["ok"]:step("clean",b,lambda:clean(b,authorized=True))
            else:_note(root,ident,str(p),state="partial");s["left_as_they_are"].append(str(p));s["refused"]+=[{**x,"batch":p.name} for x in t["refused"]];s["missing"]+=[{"path":x,"batch":p.name} for x in t["missing"]]
            say(f"{p.name}: {t['taken']} de {t['of']} prontas"+("" if t["ok"] else f", {len(t['refused'])} recusadas, {len(t['missing'])} faltando"))
        else:s["state"]="stopped after the number of batches"
    except KeyboardInterrupt:s["state"]="stopped by the person"
    except (ValueError,OSError) as e:s["state"]="failed";s["errors"].append({"batch":s["batch"],"step":s["step"],"error":str(e)[:1500]})
    finally:
        if s["state"]=="running":s["state"]="failed"
        s["seconds"]["all"]=round(time.monotonic()-begun,1);made=s["seconds"].get("run")
        if made and s["taken"]:s["seconds_for_each_texture"]=round(made/s["taken"],2)
        save();event("end",state=s["state"],batches=s["batches"],taken=s["taken"],seconds=s["seconds"]["all"]);os.close(lock)
    return {**s,"ok":s["state"] in ("finished","stopped after the number of batches") and not s["refused"] and not s["missing"] and not s["errors"],"record":str(base/STATE),"events":str(base/EVENTS),"next":f'texture-packs plan "{root}" {ident} --by theme' if s["state"]=="finished" else "The same command goes on from here"}

REVIEW="conferir.csv"
def show(root,ident,out,*,find=None):
    """The newest results beside their originals, for the eyes of a person: the whole picture, and its middle at full size, where seams, halos and false detail are seen. conferir.csv says which number is which texture."""
    from PIL import Image,ImageDraw,ImageFont
    from .textureforge import _read
    root=Path(root).resolve();d=sets.load(root,ident);out=Path(out);folder=Path(d["folder"])
    if out.exists() or not out.parent.is_dir():raise ValueError("Name a new folder in one that is there")
    if out.resolve().is_relative_to(root) or out.resolve().is_relative_to(folder.resolve()):raise ValueError("Choose a folder outside of the project and of the textures")
    have=runs.made(root,d);rows=[(r,have[k]) for k,r in runs._wanted(root,d,True).items() if k in have and (not find or any(kinds.fits(r["path"],g) for g in find))];rows.sort(key=lambda x:x[0]["path"])
    if not rows:raise ValueError("Nothing of this choice is ready yet")
    with sets.closing(sets._db(root,ident)) as db:about={r["path"]:dict(r) for r in db.execute("SELECT * FROM files")}
    work=out.with_name(out.name+".part-"+uuid.uuid4().hex[:8]);work.mkdir();S=400;G=12;DOWN=3;font=ImageFont.load_default(size=16);table=[]
    def put(page,im,x,y):
        """Holes are seen as holes: on a checkerboard."""
        if im.mode=="RGBA":
            b=Image.new("RGB",im.size,(150,150,150));c=ImageDraw.Draw(b);[c.rectangle((i,j,i+15,j+15),fill=(105,105,105)) for j in range(0,im.height,16) for i in range(0,im.width,16) if (i//16+j//16)%2];b.paste(im,mask=im.getchannel("A"));im=b
        page.paste(im.convert("RGB"),(x,y))
    try:
        for s in range(0,len(rows),DOWN):
            page=Image.new("RGB",(4*(S+G)+G,DOWN*(S+G+46)+G),(64,64,64));c=ImageDraw.Draw(page)
            for i,(r,(job,x)) in enumerate(rows[s:s+DOWN]):
                n=s+i+1;y=G+i*(S+G+46);a=about[r["path"]];c.text((G,y),f"{n}   {a['width']}x{a['height']} -> {x['width']}x{x['height']}   {x.get('model') or 'sem modelo'}",fill=(255,255,255),font=font);[c.text((G+j*(S+G),y+20),t,fill=(190,190,190),font=font) for j,t in enumerate(("original","resultado","original, meio","resultado, meio"))];why=""
                try:
                    was=_read(folder/r["path"])[0];new=_read(runs._inside(root,f"runs/jobs/{job}/out/files/{x['to'][0]}")[1])[0];big=was.resize(new.size,Image.Resampling.NEAREST);w,h=min(S,new.width),min(S,new.height);l,t=(new.width-w)//2,(new.height-h)//2
                    for j,im in enumerate((big,new,big.crop((l,t,l+w,t+h)),new.crop((l,t,l+w,t+h)))):
                        z=S//max(im.size);im=im.resize((im.width*z,im.height*z),Image.Resampling.NEAREST) if z>1 else im.copy();im.thumbnail((S,S));put(page,im,G+j*(S+G),y+42)
                except (ValueError,OSError,SyntaxError,NotImplementedError) as e:why="não abre: "+str(e)[:200];c.text((G,y+60),"nao abre",fill=(255,210,120),font=font)
                table.append([n,f"folha-{s//DOWN+1:03}.png",r["path"],MAP.get(a["map"] or "unknown",a["map"] or ""),x.get("model") or "",", ".join(z["defect"] for z in (x.get("measured") or {}).get("defects") or []) or why,""])
            page.save(work/f"folha-{s//DOWN+1:03}.png")
        with (work/REVIEW).open("w",encoding="utf-8-sig",newline="") as f:v=csv.writer(f,delimiter=";");v.writerow(["numero","folha","caminho","mapa","modelo","olhar primeiro","sua nota"]);v.writerows([[("'"+str(z) if str(z)[:1] in tuple("=+-@") else z) for z in t] for t in table])
        work.rename(out)
    except BaseException:shutil.rmtree(work,ignore_errors=True);raise  # made here, a moment ago
    return {"kind":"chainner-show","folder":str(out),"textures":len(rows),"sheets":-(-len(rows)//DOWN),"marked":sum(bool(t[5]) for t in table),"table":str(out/REVIEW),"scope":"Numbers and marks are hints. Only a person, and the game, say whether a result is good."}

def main(args):
    a=args.action
    if a=="engines":return engines(args.models,tile=args.tile,numbers=args.precision,path=args.program,again=args.again,authorized=args.authorized)
    if a=="speed":return speed(args.models,path=args.program,authorized=args.authorized)
    if a=="env":return env(args.program,authorized=args.authorized)
    if args.what is None:raise ValueError("Say which folder or file")
    if a=="adopt":return adopt(args.what,args.model,numbers=args.precision,path=args.program,again=args.again,authorized=args.authorized)
    if a=="inventory":
        import sys,time
        last=[0.0]
        def say(n,of):
            if time.monotonic()-last[0]>5 or n==of:last[0]=time.monotonic();print(f"models read: {n} of {of}",file=sys.stderr,flush=True)
        return inventory(args.what,args.set,game=args.game,find=args.find,to=args.csv,pick=args.first,models=not args.names_only,say=say)
    if a=="chains":return chains(args.what,model=args.model or "pbrify-v4",edges=args.edges,tile=args.tile,engine=args.engine,program_at=args.program)
    if a=="list":return listing(args.what,args.set)
    if a=="show":
        if not args.set or not args.out:raise ValueError("Name the ID of the texture folder and a new folder, --out")
        return show(args.what,args.set,args.out,find=args.find)
    if a in ("prepare","go"):
        if not args.set:raise ValueError("Name the ID of the texture folder")
        k=dict(out=args.out,where=kinds._pairs(args.where) or None,find=args.find,template=args.template,model=args.model,limit=args.limit,edges=args.edges,tile=args.tile,maps=args.maps,engine=args.engine,retry=args.retry,again=args.again,authorized=args.authorized)
        if a=="prepare":return prepare(args.what,args.set,program_at=args.program,**k)
        import sys
        return go(args.what,args.set,batches=args.batches,path=args.program,hours=args.hours,say=lambda x:print(x,file=sys.stderr,flush=True),**k)
    if a=="run":return run(args.what,path=args.program,hours=args.hours,authorized=args.authorized)
    if a=="take":return take(args.what,path=args.program,authorized=args.authorized)
    return clean(args.what,authorized=args.authorized)
