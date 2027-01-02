"""The engine for textures without the Studio, stage by stage, on this computer: commands, queue, worker, real models and MCP, with pictures made here.

    python scripts/verify-engine.py --list
    python scripts/verify-engine.py --device gpu --authorized                          every stage
    python scripts/verify-engine.py --device gpu --only pause crash --authorized       some of them; each stands alone
    python scripts/verify-engine.py --device cpu --models pbrify-span-v4 --authorized  without a card

It uses the Python environment and the models that the worker uses. Nothing is downloaded, nothing of yours is read or changed: project,
settings and results lie in a folder that is taken away at the end. The report (JSON, also in a ZIP) says for each stage: passed, failed, or not done and why.
It repeats no benchmark, and it proves nothing about a game.
"""
import argparse,ctypes,hashlib,json,os,platform,signal,sqlite3,subprocess,sys,tempfile,time,traceback,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
WINDOWS=os.name=="nt";FOUR=("ultrasharp-v2","pbrify-v4","pbrify-span-v4","realistic-rescaler")
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
class NotDone(Exception):pass

def read_bytes():
    """What this process has read so far, as the system counts it."""
    if WINDOWS:
        class C(ctypes.Structure):_fields_=[(n,ctypes.c_ulonglong) for n in ("a","b","c","read","written","other")]
        k=ctypes.WinDLL("kernel32");k.GetCurrentProcess.restype=ctypes.c_void_p;k.GetProcessIoCounters.argtypes=[ctypes.c_void_p,ctypes.POINTER(C)];c=C();return c.read if k.GetProcessIoCounters(k.GetCurrentProcess(),ctypes.byref(c)) else None
    p=Path("/proc/self/io");return int(next(l.split()[1] for l in p.read_text().splitlines() if l.startswith("rchar"))) if p.is_file() else None

class Bench:
    def __init__(self,a,base,python):self.a=a;self.base=base;self.python=python;self.env={**os.environ,"PYTHONPATH":str(ROOT),"PYTHONUTF8":"1","REVERSEFORGE_PIPELINE":"1"};self.n=0;self.pictures=[]
    def rf(self,*args,bad=False,timeout=1800):
        """One command of the engine, as a person or an agent types it."""
        p=subprocess.run([self.python,"-m","reverseforge.cli",*map(str,args)],env=self.env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout);t=p.stdout.decode("utf-8","replace")
        if p.returncode and not bad:raise AssertionError(f"{args[0]} {args[1] if len(args)>1 else ''} ended with {p.returncode}: "+(p.stderr.decode("utf-8","replace")[-500:] or t[-500:]))
        try:return json.loads(t)
        except ValueError:return {"text":t,"error":p.stderr.decode("utf-8","replace")[-500:]}
    def place(self,name):p=self.base/f"{name}-{self.n}";self.n+=1;p.mkdir(parents=True);return p
    def recipe(self,at,folder,**more):
        r={"schema_version":1,"kind":"texture-recipe","project":str(at/"projeto"),"title":"Conferência","source":{"folder":str(folder)},"device":self.a.device,"scales":[2],**more};p=at/f"receita-{len(list(at.glob('receita-*')))}.json";p.write_text(json.dumps(r),encoding="utf-8");return p
    def models(self):
        from reverseforge import upscale
        v=[m for m in self.a.models if m in upscale.found()]
        if not v:raise NotDone("nenhum dos modelos escolhidos está neste computador; nada foi baixado")
        return v

def picture(seed,size,tint=(150,128,104)):
    """Bricks with sharp joints and grain."""
    import numpy as np
    from PIL import Image
    r=np.random.default_rng(seed);y,x=np.mgrid[:size,:size];row=y//24;t=r.uniform(.75,1.2,(size//24+2,size//40+3))[row,(x+row%2*20)//40];t=np.where((y%24<2)|((x+row%2*20)%40<2),.5,t);return Image.fromarray(np.clip(np.array(tint)*t[...,None]+r.normal(0,5,(size,size,3)),0,255).astype(np.uint8))
def folder(at,names,size):
    f=at/"texturas";f.mkdir()
    for i,n in enumerate(names):picture(i,size).save(f/f"{n}.png")
    return f

# ---- the stages. Each makes its own project

def computer(b):
    """Ambiente, placa, CUDA, formatos DDS e os modelos, cada um executado de verdade"""
    d=b.rf("doctor","--device",b.a.device,"--infer",*b.a.models,*(["--also",*b.a.also] if b.a.also else []),bad=True)
    if "problems" not in d:raise AssertionError(str(d)[:500])
    facts={"card":(d["card_check"].get("probe") or {}).get("name"),"cuda":(d["card_check"].get("probe") or {}).get("cuda"),"worker":d["python"],"environments":[{k:e[k] for k in ("worker","python","packages","missing","other_version")} for e in d["environments"]["environments"]],"formats":d["formats"],"tried_models":d["tried_models"],"problems":d["problems"],"repair":d["repair"]}
    here=[m for m in b.a.models if m not in [x["model"] for x in d["models"] if not x["here"]]];hard=[p for p in d["problems"] if not p["why"].endswith("fetched by this command")]
    assert not hard,json.dumps({"problems":hard,"repair":d["repair"]},ensure_ascii=False);return {**facts,"models_here":here}
def names(b):
    """Fila, log, linhas, resumo e manifesto com o mesmo modelo, e o perfil do dono por material"""
    have=b.models();at=b.place("nomes");f=folder(at,("stone_wall_albedo","wood_floor_albedo","grass_albedo","metal_plate_albedo","fabric_carpet_albedo"),b.a.size);d=b.rf("texture-pipeline","run",b.recipe(at,f,packs={"folder":str(at/"pacotes"),"by":"all","title":"Nomes"}),"--authorized",bad=True);assert d.get("complete"),json.dumps([x for x in d.get("steps",[d]) if x.get("state")=="failed"])[:600] or d
    root=at/"projeto";j=next(x for x in d["steps"] if x["step"]=="make")["facts"]["jobs"];from reverseforge import jobs,modpacks,texture_runs as runs,upscale
    rows=[r for x in j for r in runs.results(root,x)];used={r["model"] for r in rows};assert used and None not in used,used;about=[r["about"] for r in jobs.Queue(root).list() if r["job_id"] in j];assert {m for a in about for m in a["models"]}==used and all(a["ai"] for a in about),about
    log="".join((jobs.folder(root,x)/"log.txt").read_text(encoding="utf-8") for x in j);assert all(f"{r['path']} {r['width']} x {r['height']}, {upscale.MODELS[r['model']]['name']}, {b.a.device}" in log for r in rows),"log"
    p=next(x for x in d["steps"] if x["step"]=="pack")["facts"];m=modpacks.manifest(Path(p["folder"])/p["packs"][0]["file"]);assert set(m["methods"])==used and {f["path"].split(".")[0]:f["method"] for f in m["files"]}=={Path(r["path"]).stem:r["model"] for r in rows},m["methods"]
    a=b.rf("texture-set","check",root,d["set"]);assert a["ok"],a;return {"model_of_each":{r["path"]:r["model"] for r in rows},"models_on_this_computer":have,"device":b.a.device}
def _half(b,name,stop):
    """A batch that is ended in the middle. What was ready then must be the same file afterwards."""
    from reverseforge import jobs,texture_runs as runs
    m=next((x for x in ("pbrify-span-v4",*FOUR) if x in b.models()));at=b.place(name);n=b.a.batch;f=folder(at,[f"stone{i:03}_albedo" for i in range(n)],b.a.size);r=b.recipe(at,f,plan={"model":m},scales=[4]);args=[b.python,"-m","reverseforge.cli","texture-pipeline","run",str(r),"--authorized"];extra={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session":True};root=at/"projeto"
    with (at/"saida.txt").open("wb") as o:
        p=subprocess.Popen(args,env=b.env,stdin=subprocess.DEVNULL,stdout=o,stderr=subprocess.STDOUT,**extra);end=time.monotonic()+600;rows=[]
        try:
            while time.monotonic()<end and p.poll() is None and len(rows)<3:
                rows=[x for q in root.glob("private/jobs/*/work/out/results.jsonl") for x in runs._lines(q)];time.sleep(.01)
            if p.poll() is not None:raise NotDone(f"o lote de {n} terminou antes da interrupção; use --batch maior") if len(list(root.glob("runs/jobs/*"))) else AssertionError((at/"saida.txt").read_text(errors="replace")[-500:])
            how=stop(b,root,p)
        finally:
            if p.poll() is None:p.kill()
            p.wait()
    time.sleep(1);work=next(root.glob("private/jobs/*/work/out"));rows=runs._lines(work/"results.jsonl");assert 3<=len(rows)<n,len(rows)
    look=lambda base:{x["to"][0]:(sha(base/"files"/x["to"][0]),(base/"files"/x["to"][0]).stat().st_mtime_ns) for x in rows};was=look(work);job=work.parents[1].name;d=b.rf("texture-pipeline","run",r,"--authorized");assert d["complete"],d["steps"][-1]
    assert next(x for x in d["steps"] if x["step"]=="make")["facts"]["jobs"]==[job],"another job began";final=root/"runs/jobs"/job/"out";all_=runs.results(root,job);assert len(all_)==n and {x["model"] for x in all_}=={m} and {x["device"] for x in all_}=={b.a.device},len(all_);assert look(final)==was,"a finished file was made or written again"
    log=(jobs.folder(root,job)/"log.txt").read_text(encoding="utf-8");assert sum(f"{x['path']} " in l and m and " x " in l for x in all_ for l in log.splitlines() if l.startswith(x["path"]))==n,"a texture was made twice"
    again=b.rf("texture-pipeline","run",r,"--authorized");assert next(x for x in again["steps"] if x["step"]=="make")["state"]=="already",again;return {"model":m,"device":b.a.device,"textures":n,"ready_when_it_ended":len(rows),"made_after":n-len(rows),"finished_files":"same bytes and same time","third_run":"nothing made",**how}
def pause(b):
    """Lote com IA pausado pelo comando e retomado: o que estava pronto fica intacto"""
    def stop(b,root,p):
        from reverseforge import texture_sets
        i=texture_sets.listing(root)["sets"][0]["id"];s=b.rf("texture-set","pause",root,i);p.wait(120);return {"ended_by":"texture-set pause","states":s["states"]}
    return _half(b,"pausa",stop)
def crash(b):
    """Processo derrubado sem aviso no meio do lote, e retomada pelo ponto salvo"""
    def stop(b,root,p):
        p.kill();p.wait();time.sleep(1)  # the job process ends with its worker
        c=sqlite3.connect(root/"private/queue.db")
        with c:c.execute("UPDATE jobs SET expires=0 WHERE state='running'")
        c.close();return {"ended_by":"the process was killed","note":"the minutes that the queue waits for a lost worker were cut short here"}
    return _half(b,"queda",stop)
def scales(b):
    """Cada modelo em 2x e 4x, em DDS, com o mesmo formato e tamanho certo"""
    from reverseforge import dds,texture_runs as runs
    out={}
    for m in b.models():
        at=b.place("escalas");f=at/"texturas";f.mkdir();dds.write(picture(3,b.a.size),f/"stone_wall_albedo.dds",kind="color",format="bc7",header="dx10");d=b.rf("texture-pipeline","run",b.recipe(at,f,plan={"model":m},scales=[2,4]),"--authorized");root=at/"projeto";rows=[(x,root/"runs/jobs"/j/"out/files"/x["to"][0]) for j in next(s for s in d["steps"] if s["step"]=="make")["facts"]["jobs"] for x in runs.results(root,j)];assert {x["scale"] for x,_ in rows}=={2,4},rows
        for x,p in rows:i=dds.read(p);assert (i["format"],i["width"],len(i["levels"]))==("bc7",b.a.size*x["scale"],(b.a.size*x["scale"]).bit_length()) and x["model"]==m and x["device"]==b.a.device,(x,i["format"],i["width"])
        out[m]={f"{x['scale']}x":{"seconds":x["seconds"],"size":x["size"]} for x,_ in rows}
    return out
def speed(b):
    """Cálculo rápido (fp16 ou bf16) contra fp32: tempo, memória da placa e diferença na imagem, em cada modelo"""
    import gc,statistics
    import numpy as np
    from PIL import Image
    from reverseforge import defects,texture_runs as runs,upscale
    have=b.models();gpu=b.a.device=="gpu";side=min(b.a.size,256) if gpu else 32;a=np.stack([np.asarray(picture(7,side))]);out={};bad=[]
    for m in have:
        got={}
        for p in ("fp32","fast" if gpu else "bf16"):
            net=upscale.Model(m,4,device=b.a.device,precision=p);y=net.infer(a);net.again();took=[]
            for _ in range(7 if gpu else 1):s=time.perf_counter();again=net.infer(a);took.append(time.perf_counter()-s)
            # infer refuses NaN and infinite numbers, so a picture that is here has none.
            got[p]={"used":net.about["precision"],"seconds":round(statistics.median(took),4),"slowest":round(max(took),4),"same_each_time":bool((again==y).all()),"card_peak_mib":round(net.peak()/2**20) if gpu else None,"defects":[x["defect"] for x in defects.look(a[0],y[0],"color")]};got[p+"_"]=y[0].astype(int);del net;gc.collect()
            if gpu:import torch;torch.cuda.empty_cache()
        x,y=[got.pop(k) for k in list(got) if k.endswith("_")];d=abs(x-y);one,two=got.values();colors=[round(float(v),3) for v in (y-x).mean((0,1))]
        out[m]={"fp32":one,"small":two,**({"times_faster":round(one["seconds"]/two["seconds"],2)} if gpu else {"note":"no speed on a processor, which only imitates these numbers"}),"difference_of_255":{"mean":round(float(d.mean()),3),"p99":float(np.percentile(d,99)),"max":int(d.max()),"shift_red_green_blue":colors}}
        i=Image.fromarray(np.concatenate([x,y,np.clip(d*32,0,255)],1).astype(np.uint8));q=b.base/f"{m}-fp32-{two['used']}-diferenca-x32.png";i.save(q);b.pictures.append(q)
        if d.mean()>1 or max(map(abs,colors))>.5 or set(two["defects"])-set(one["defects"]):bad.append(m)
    if gpu:
        at=b.place("rapido");f=folder(at,("stone_wall_albedo","metal_plate_albedo"),b.a.size);d=b.rf("texture-pipeline","run",b.recipe(at,f,precision="fast"),"--authorized");root=at/"projeto";rows=[r for j in next(x for x in d["steps"] if x["step"]=="make")["facts"]["jobs"] for r in runs.results(root,j)];assert d["complete"] and rows and all(r["precision"] in ("fp16","bf16") for r in rows),rows;assert b.rf("texture-set","check",root,d["set"])["ok"]
    assert not bad,json.dumps({"too different, shifted in color, or with a new defect":bad,"models":out});return out
def formats(b):
    """Erro de BC4, BC5 e do alfa de BC3 contra o melhor que o formato permite"""
    import numpy as np
    from PIL import Image
    from reverseforge import dds
    def best(g):q=g.reshape(g.shape[0]//4,4,-1,4).transpose(0,2,1,3).reshape(-1,16).astype(float);lo,hi=q.min(1,keepdims=True),q.max(1,keepdims=True);return float(abs(q[:,:,None]-(lo+(hi-lo)*np.arange(8)/7)[:,None,:]).min(2).mean())
    a=np.asarray(picture(1,256));g=a[...,0];out={};at=b.place("formatos")
    for f,im,c in (("bc4",np.dstack([g]*3),0),("bc3",np.dstack([a,g]),3)):
        p=at/f"{f}.dds";dds.write(Image.fromarray(im),p,kind="data",format=f);o=np.asarray(Image.open(p).convert("RGBA" if c else "RGB"))[...,c].astype(int);e=float(abs(o-g).mean());assert e<best(g)*1.1+.1,(f,e,best(g));out[f]={"error":round(e,3),"possible":round(best(g),3)}
    return out
def classify(b):
    """Classificação por nomes e correções anteriores, com o motivo de cada resposta"""
    at=b.place("nomes-de-jogo");f=folder(at,("zorblat_one_albedo","zorblat_two_albedo","zorblat_three_albedo","stone_wall_albedo"),32);r=b.recipe(at,f,corrections=[{"where":{"path":"zorblat_one*"},"to":{"object":"weapons"}},{"where":{"path":"zorblat_two*"},"to":{"object":"weapons"}}]);d=b.rf("texture-pipeline","run",r,"--until","sort","--authorized");v={x["path"]:x["object"] for x in b.rf("texture-kinds","list",at/"projeto",d["set"])["files"]};x=v["zorblat_three_albedo.png"];assert (x["value"],x["trust"],x["by"])==("weapons","likely","same-word"),x;assert v["stone_wall_albedo.png"]["value"]=="walls";return {p:{k:y[k] for k in ("value","trust","by","why")} for p,y in v.items()}
def selective(b):
    """Só as texturas pedidas saem de um pacote grande, e pacotes modulares voltam sem reconstruí-lo"""
    import numpy as np
    from phyre_files import texture
    from test_packs import vbf
    from PIL import Image
    from reverseforge import assets,dds,modpacks
    at=b.place("pacote")
    def phyre(i):p=at/f"{i}.dds";dds.write(picture(i,64),p,kind="color",format="bc3",header="legacy");x=assets.dds(p.read_bytes());return texture("DXT5",x["width"],x["height"],x["mips"],p.read_bytes()[128:])
    top="gamedata/d3d11/artdata/";game=at/"jogo.vbf";game.write_bytes(vbf([(top+"map/sav01/sav0101/wall_a.dds.phyre",phyre(1)),(top+"chr/chara/c10/c1004/body.dds.phyre",phyre(2)),(top+"map/sav02/other.dds.phyre",phyre(3)),("movie/opening.bin",os.urandom(24*2**20))]));was=(game.stat().st_size,game.stat().st_mtime_ns)
    start=read_bytes();r=modpacks.take(game,at/"fora",find=["**/map/sav01/**","**/c1004/**"],authorized=True);n=None if start is None else read_bytes()-start;assert r["textures"]==2 and (n is None or n<3*2**20),(r,n)
    d=b.rf("texture-pipeline","run",b.recipe(at,at/"fora",source={"package":str(game),"find":["**/map/sav01/**","**/c1004/**"],"folder":str(at/"fora2")},game="ffxii",plan={"method":"classic"},scales=[2],device="cpu",packs={"folder":str(at/"pacotes"),"by":"category","title":"Teste"}),"--authorized");p=next(x for x in d["steps"] if x["step"]=="pack")["facts"];v=next(x for x in d["steps"] if x["step"]=="verify")["facts"];assert d["complete"] and len(p["packs"])==2 and v["any_order"],p;assert was==(game.stat().st_size,game.stat().st_mtime_ns);return {"package_bytes":was[0],"bytes_read_to_take_two":n,"packs":[{k:x[k] for k in ("file","size","files")} for x in p["packs"]],"any_order":v["any_order"]}
def mcp(b):
    """Um agente conduz tudo pelo MCP: plano, execução, estado, conferência e pacotes"""
    have=b.models();at=b.place("agente");f=folder(at,("stone_wall_albedo","wood_floor_albedo"),b.a.size);d=b.rf("texture-pipeline","run",b.recipe(at,f),"--until","sort","--authorized");root=at/"projeto";b.rf("mcp-allow",root,"--data","--work","--authorized");ident=json.loads((root/"project.json").read_text(encoding="utf-8"))["project_id"]
    p=subprocess.Popen([b.python,"-m","reverseforge.cli","mcp-serve","--project",ident],env=b.env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL);n=[0]
    def say(method,**k):n[0]+=1;p.stdin.write((json.dumps({"jsonrpc":"2.0","id":n[0],"method":method,"params":k})+"\n").encode());p.stdin.flush();return json.loads(p.stdout.readline())["result"]
    def tool(**k):r=say("tools/call",name="texture_work",arguments=k);assert not r["isError"],r["content"][0]["text"];return json.loads(r["content"][0]["text"])
    try:
        say("initialize",protocolVersion="2025-11-25");tools=[t["name"] for t in say("tools/list")["tools"]];assert "texture_work" in tools,tools;first=tool();tool(action="plan",plan={"scale":2});tool(action="start",make={"scales":[2],"device":b.a.device,"packs":{"by":"category","title":"Agente"}});end=time.monotonic()+900;seen=set()
        while (s:=tool())["pass_at_work"] and time.monotonic()<end:seen.add((s.get("now") or {}).get("step"));time.sleep(.5)
        c=tool(action="check")
    finally:p.stdin.close();p.wait(20)
    assert s["last_pass"]["complete"],s["last_pass"];assert c["ok"];assert s["sizes"]["2x"]=={**s["sizes"]["2x"],"wanted":2,"ready":2,"missing":0};return {"made_by":s["made_by"],"packs":[x["file"] for x in s["packs"]],"steps_seen":sorted(x for x in seen if x),"models_on_this_computer":have}
STAGES={f.__name__:f for f in (computer,names,pause,crash,scales,speed,formats,classify,selective,mcp)}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--list",action="store_true");p.add_argument("--device",choices=("cpu","gpu"));p.add_argument("--only",nargs="+",choices=STAGES);p.add_argument("--models",nargs="+",choices=FOUR,default=list(FOUR));p.add_argument("--size",type=int,choices=(64,128,256,512),default=256);p.add_argument("--batch",type=int,default=40,help="Textures in the batch that is interrupted");p.add_argument("--also",nargs="+",metavar="FOLDER",help="computer: compare these Python environments too");p.add_argument("--out",type=Path,default=Path.cwd());p.add_argument("--authorized",action="store_true");a=p.parse_args()
    if a.list:print("\n".join(f"{n:10} {f.__doc__}" for n,f in STAGES.items()));return 0
    if not a.device or not a.authorized:p.error("Say --device cpu or gpu, and --authorized")
    from reverseforge import __version__,needs,upscale
    python=needs.worker_python()
    if not os.environ.get("RF_VERIFY_INSIDE") and not os.path.samefile(python,sys.executable):return subprocess.run([python,*sys.argv],env={**os.environ,"RF_VERIFY_INSIDE":"1","PYTHONPATH":str(ROOT),"PYTHONUTF8":"1"}).returncode
    env=Path(needs.chosen() or needs.home()/"venv");os.environ["REVERSEFORGE_MODELS"]=str(upscale.models_home());rows=[];seen=[];begun=f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}";tools=str(needs.tools_home())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True,prefix="rf-verify-") as t:
        base=Path(t).resolve();home=base/"home";home.mkdir();os.environ["REVERSEFORGE_HOME"]=str(home)
        if needs._python(env).is_file():(home/"tools.json").write_text(json.dumps({"environment":str(env)}),encoding="utf-8")
        b=Bench(a,base,sys.executable)
        for n in a.only or STAGES:
            start=time.monotonic();print(f"... {n}: {STAGES[n].__doc__}",flush=True)
            try:state,facts="passed",STAGES[n](b)
            except NotDone as e:state,facts="not done",{"why":str(e)}
            except Exception as e:state,facts="failed",{"problem":(str(e) or type(e).__name__)[:1200],"where":[f"{Path(x.filename).name}:{x.lineno}" for x in traceback.extract_tb(e.__traceback__)[-4:]]}
            rows.append({"stage":n,"state":state,"seconds":round(time.monotonic()-start,1),"facts":facts});print(f"{ {'passed':'OK','failed':'FALHOU','not done':'PENDENTE'}[state]} {n} ({rows[-1]['seconds']} s)"+(": "+str(facts.get("problem") or facts.get("why")) if state!="passed" else ""),flush=True)
        seen=[(p.name,p.read_bytes()) for p in b.pictures]
    count={s:sum(r["state"]==s for r in rows) for s in ("passed","failed","not done")};rev=subprocess.run(["git","-C",str(ROOT),"rev-parse","--short","HEAD"],capture_output=True,text=True).stdout.strip()
    text=json.dumps({"schema_version":1,"kind":"verify-engine","engine":__version__,"commit":rev,"device":a.device,"system":platform.system(),"python":platform.python_version(),"size":a.size,"batch":a.batch,"count":count,"stages":rows,"says_nothing_about":"any game, and how a texture looks"},indent=1,ensure_ascii=False)
    for x in (str(Path.home()),str(Path.home()).replace("\\","\\\\")):text=text.replace(x,"$HOME")
    z=a.out/f"motor-{begun}.zip";(a.out/f"motor-{begun}.json").write_text(text+"\n",encoding="utf-8",newline="\n")
    with zipfile.ZipFile(z,"w",zipfile.ZIP_DEFLATED) as f:
        f.writestr("report.json",text)
        for n,x in seen:f.writestr(n,x)
    print(f"\n{'ENGINE_FAILED' if count['failed'] else 'ENGINE_OK'}: {count['passed']} passaram, {count['failed']} falharam, {count['not done']} pendentes. Mande este arquivo: {z}");return 1 if count["failed"] else 0
if __name__=="__main__":sys.exit(main())
