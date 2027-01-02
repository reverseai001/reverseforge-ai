"""Check the whole way of textures on this computer, with pictures made here: kinds, materials, profiles, the four models at 2x and 4x, DDS, a stop and its continuation, packs and taking results away.

    python scripts/verify-textures-local.py --device gpu --download --authorized
    python scripts/verify-textures-local.py --device cpu --size 64 --authorized      (without a card; slow models take minutes)

--download fetches the models of the list that are missing. Each license is printed first: UltraSharp V2 is for non-commercial use, with credit.
--folder DIR uses the models that lie in a folder of yours, without copying or downloading them.
--import FILE takes a model that you already have; one that is not in the list also needs --license.
Nothing is read from a game and no texture of yours is used. The report says for every point: passed, failed, or not done and why. It proves nothing about a game.
"""
import argparse
import hashlib
import json
import os
import platform
import struct
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
FOUR=("pbrify-v4","pbrify-span-v4","ultrasharp-v2","realistic-rescaler")
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def header(path):
    """What a DDS file says, and whether its length fits. Read here on purpose, not with the module that wrote it."""
    b=Path(path).read_bytes();assert b[:4]==b"DDS " and struct.unpack_from("<I",b,4)[0]==124 and struct.unpack_from("<I",b,76)[0]==32,"no DDS header"
    h,w=struct.unpack_from("<2I",b,12);mips=max(1,struct.unpack_from("<I",b,28)[0]);four=b[84:88];at=128;srgb=None
    if four==b"DX10":n=struct.unpack_from("<I",b,128)[0];at=148;name={71:"bc1",72:"bc1",77:"bc3",78:"bc3",80:"bc4",83:"bc5",98:"bc7",99:"bc7"}[n];srgb=n in (72,78,99)
    else:name={b"DXT1":"bc1",b"DXT5":"bc3",b"ATI1":"bc4",b"BC4U":"bc4",b"ATI2":"bc5",b"BC5U":"bc5"}[four]
    want=sum(max(1,((w>>i)+3)//4)*max(1,((h>>i)+3)//4)*(8 if name in ("bc1","bc4") else 16) for i in range(mips))
    return {"width":w,"height":h,"format":name,"header":"dx10" if four==b"DX10" else "legacy","srgb":srgb,"mips":mips,"length_fits":len(b)-at==want}

def pictures(size):
    """One material of stone with six maps, and a leaf with holes. Made of waves and noise from a fixed start."""
    import numpy as np
    from PIL import Image
    r=np.random.default_rng(7);y,x=np.mgrid[:size,:size]*2*np.pi/size;h=sum(np.sin(x*a+np.cos(y*b)*2)*np.cos(y*b+a)/a for a,b in ((3,2),(5,4),(9,7),(17,13)));h=(h-h.min())/np.ptp(h);joint=((x*4%6.28<.3)|(y*4%6.28<.3));h=np.where(joint,h*.3,h);grain=r.normal(0,8,(size,size,1))
    color=np.clip(np.array([150,128,104])*(.45+.7*h[...,None])+grain,0,255);dx,dy=(np.roll(h,-1,i)-np.roll(h,1,i) for i in (1,0));n=np.stack([-dx*size/85,-dy*size/85,np.ones_like(h)],2);n/=np.linalg.norm(n,axis=2,keepdims=True)
    gray=lambda a:Image.fromarray(np.clip(a,0,255).astype(np.uint8)).convert("RGB");leaf=np.hypot((x-np.pi)/2.6,(y-np.pi)/1.5)+.12*np.sin(x*9)<1
    return {"stone_wall_albedo":Image.fromarray(color.astype(np.uint8)),"stone_wall_normal":Image.fromarray(np.round(n*127.5+127.5).astype(np.uint8)),"stone_wall_roughness":gray(200-60*h),"stone_wall_metalness":gray(20+10*h),"stone_wall_ao":gray(140+110*h),"stone_wall_height":gray(h*255),"leaf_plant_diffuse":Image.fromarray(np.dstack([np.clip(np.array([60,120,40])*(.6+.6*h[...,None])+grain,0,255),np.where(leaf,255,0)]).astype(np.uint8),"RGBA")}

class Report:
    def __init__(self):self.rows=[]
    def point(self,name,run):
        start=time.monotonic()
        try:v=run();state,facts=("not done",v[1]) if isinstance(v,tuple) and v[0]=="not done" else ("passed",v)
        except Exception as e:state,facts="failed",{"problem":(str(e) or type(e).__name__)[:600],"where":[f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:]]}
        self.rows.append({"point":name,"state":state,"seconds":round(time.monotonic()-start,2),"facts":facts});print(f"{ {'passed':'OK  ','failed':'FALHOU','not done':'PENDENTE'}[state]} {name}"+(f": {facts if isinstance(facts,str) else facts.get('problem')}" if state!="passed" else ""),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--device",choices=("cpu","gpu"),required=True);p.add_argument("--size",type=int,choices=(64,128,256,512),default=512);p.add_argument("--models",nargs="+",default=list(FOUR));p.add_argument("--download",action="store_true");p.add_argument("--import",dest="bring",type=Path);p.add_argument("--folder",type=Path);p.add_argument("--license");p.add_argument("--scale",type=int,choices=(2,4),help="Own scale of the model of --import");p.add_argument("--out",type=Path,default=Path.home()/"ReverseForge"/"validation");p.add_argument("--authorized",action="store_true");a=p.parse_args()
    if not a.authorized:p.error("Add --authorized")
    from reverseforge import __version__,upscale as u
    os.environ["REVERSEFORGE_MODELS"]=str(u.models_home())
    if a.bring:r=u.bring(a.bring,authorized=True,license=a.license,scale=a.scale);print("modelo importado:",r["id"],"-",r["license"])
    if a.folder:r=u.folder(a.folder,authorized=True);print("modelos usados na própria pasta:",", ".join(r["files"]) or "nenhum da lista")
    here=u.found()
    for m in u.models()["models"]:
        if m["id"] in a.models:print(f"{m['name']}: {m['license']}, {m['size']/2**20:.0f} MB, {'presente' if m['present'] else 'falta'}")
    if a.download and (lost:=[m for m in a.models if m not in here]):u.download(authorized=True,only=lost);here=u.found()
    stamp=time.strftime("%Y%m%d-%H%M%S");out=a.out/f"textures-{stamp}";out.mkdir(parents=True);rep=Report()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        os.environ["REVERSEFORGE_HOME"]=str(Path(t)/"home");check(Path(t),a,here,rep,out)  # profiles and corrections of the person stay untouched
    import importlib.metadata as im
    have=lambda n:next((x.version for x in im.distributions() if (x.metadata["Name"] or "").lower()==n),None);card=None
    try:
        import torch
        card=torch.cuda.get_device_name(0) if a.device=="gpu" and torch.cuda.is_available() else None
    except ImportError:pass
    n={s:sum(r["state"]==s for r in rep.rows) for s in ("passed","failed","not done")}
    d={"made_with":f"ReverseForge {__version__}","device":a.device,"card":card,"system":platform.system(),"python":platform.python_version(),"packages":{k:have(k) for k in ("torch","spandrel","pillow","numpy","etcpak")},"size":a.size,"points":rep.rows,**{"count":n},"says_nothing_about":"any game: these pictures were made by the script, and no game was started"}
    (out/"report.json").write_text(json.dumps(d,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    z=a.out/f"textures-{stamp}.zip"
    with zipfile.ZipFile(z,"w",zipfile.ZIP_DEFLATED) as f:
        for x in sorted(out.rglob("*")):
            if x.is_file():f.write(x,x.relative_to(out).as_posix())
    print(f"\n{'TEXTURES_LOCAL_FAILED' if n['failed'] else 'TEXTURES_LOCAL_OK'}: {n['passed']} passaram, {n['failed']} falharam, {n['not done']} pendentes. Mande este arquivo: {z}");return 1 if n["failed"] else 0

def check(t,a,here,rep,out):
    import numpy as np
    from PIL import Image
    from reverseforge.textureforge import _read
    from reverseforge import dds,jobs,modpacks,projects,texture_kinds as kinds,texture_profiles as profiles,texture_runs as runs,texture_sets as sets,texture_trial,upscale as u,worker
    src=t/"game";src.mkdir();pics=pictures(a.size);gpu=a.device=="gpu";torch_=bool(here) and not [m for m in ("torch","spandrel") if not __import__("importlib.util").util.find_spec(m)]
    form={"stone_wall_albedo":("color","bc3","legacy",True),"stone_wall_normal":("normal","bc5","dx10",True),"stone_wall_roughness":("data","bc4","legacy",True),"stone_wall_metalness":("data","bc3","legacy",True),"stone_wall_ao":("data","bc3","dx10",True),"stone_wall_height":("data","bc3","legacy",5),"leaf_plant_diffuse":("cutout","bc3","dx10",True)}
    for n,(k,f,h,m) in form.items():dds.write(pics[n],src/f"{n}.dds",kind=k,format=f,header=h,mips=m)
    first={p.name:sha(p) for p in src.iterdir()};old={p.stem:header(p) for p in src.iterdir()};was_={p.stem:_read(p)[0] for p in src.iterdir()};root=t/"p";projects.init(root,"check","Texture check",authorized=True);i=sets.add(root,src,authorized=True)["id"];sets.scan(root,i,authorized=True)
    rows=lambda:{Path(x["path"]).stem:x for x in kinds.listed(root,i)["files"]}
    def work():
        """Another program may hold the memory for a moment: three tries, and then the reason of the worker."""
        for n in range(3):
            r=worker.work(root,location="local",authorized=True,keep_free=0,probe=gpu)
            if r["ended"]=="stopped":raise KeyboardInterrupt  # somebody ended this program
            if not (w:=r["not_for_this_worker"]):return r
            time.sleep(5*(n<2))
        raise AssertionError("The worker could not take the task: "+json.dumps(w,default=str)[:400])
    def go(**k):
        r=runs.begin(root,i,authorized=True,device=a.device,ai=torch_,**k);work()
        for j in r["jobs"]:q=jobs.Queue(root).show(j);assert q["state"]=="done",q.get("error")
        return r
    def made(job):return [(r,root/"runs/jobs"/job/"out/files"/r["to"][0]) for r in runs.results(root,job)]
    def fault_1():
        got={k:(v["map"]["value"],v["as"]) for k,v in rows().items()};want={"stone_wall_albedo":("color","albedo"),"stone_wall_roughness":("roughness","roughness"),"stone_wall_metalness":("metallic","metalness"),"stone_wall_ao":("ao","ambient occlusion"),"stone_wall_height":("height","height"),"leaf_plant_diffuse":("color","diffuse")};assert got["stone_wall_normal"][0]=="normal",got
        for k,v in want.items():assert got[k]==v,(k,got[k])
        return {k:v[1] for k,v in got.items()}
    def fault_2():
        with sets.closing(sets._db(root,i)) as db:n=sorted(x for x, in db.execute("SELECT count(*) FROM files GROUP BY material"))
        assert n==[1,6],n;return {"maps_of_each_material":n}
    def three():
        v=rows()["stone_wall_albedo"];got=tuple(v[k]["value"] for k in ("map","stuff","object"));assert got==("color","stone","walls"),got;return dict(zip(("purpose","material","content"),got))
    def fault_3():
        p=sets.load(root,i)["plan"];assert "x4plus" not in json.dumps(p) and p["model"]=="auto" and p["maps"]=="keep",p;return {"profile":p["profile"]["id"],"order":p["profile"]["models"],"normals_and_data":p["maps"]}
    def fault_4():
        v=u.models()["models"];assert {m["id"] for m in v[:4]}==set(FOUR);assert next(m for m in v if m["id"]=="pbrify-normal-v3")["group"]=="makes a map";return {m["id"]:"here" if m["present"] else "not on this computer" for m in v[:4]}
    def silent():
        keep=os.environ["REVERSEFORGE_MODELS"];os.environ["REVERSEFORGE_MODELS"]=str(t/"no-models")
        try:
            p=sets.plan(root,i,ai=True);assert not p["groups"],p["groups"];why={x["why"]:x["files"] for x in p["left_out"]};before=len(jobs.Queue(root).list()) if hasattr(jobs.Queue(root),"list") else None
            try:runs.begin(root,i,authorized=True,device="cpu",ai=True)
            except ValueError as e:said=str(e)
            else:raise AssertionError("something was started without a model")
            return {"kept_original":why,"told":said}
        finally:os.environ["REVERSEFORGE_MODELS"]=keep
    def own_profile():
        profiles.edit("meu-perfil",models=["realistic-rescaler"],scale=2);profiles.edit("meu-perfil",where={"stuff":"stone"},rule={"models":["ultrasharp-v2"]});sets.settle(root,i,profile="meu-perfil");p=sets.load(root,i)["plan"]["profile"];assert p["id"]=="meu-perfil" and len(p["rules"])==1
        got={e:g["model"] for g in sets.plan(root,i,ai=torch_)["groups"] for e in g["examples"]};want={f"{k}.dds":m for k,m in (("stone_wall_albedo","ultrasharp-v2"),("leaf_plant_diffuse","realistic-rescaler")) if torch_ and m in here};assert got==want,(got,want);sets.settle(root,i,profile="remaster");return {"took":got,"without_their_model":2-len(got)}
    def model(m,k):
        if m not in here:return "not done","este modelo não está no computador (use --download ou --import)"
        if not torch_:return "not done","faltam PyTorch e spandrel neste Python"
        sets.settle(root,i,model=m,scale=k,maps="keep");g=sets.plan(root,i,ai=True)["groups"];assert g and {x["model"] for x in g}=={m},g;r=go();st=next(x for x in runs.state(root,i,ai=True,device=a.device)["runs"] if x["jobs"][0]["job"]==r["jobs"][0]);files={}
        for x,p in made(r["jobs"][0]):
            n=p.stem;assert not x.get("problem"),x.get("problem");now=header(p);was=old[n];assert (now["width"],now["height"])==(a.size*k,)*2 and now["length_fits"] and all(now[q]==was[q] for q in ("format","header","srgb")),(n,was,now);assert now["mips"]==(a.size*k).bit_length(),now
            big=np.asarray(_read(p)[0].convert("RGBA")).astype(float);small=big.reshape(a.size,k,a.size,k,4).mean((1,3));o=np.asarray(was_[n].convert("RGBA")).astype(float);solid=o[...,3]>0;shift=float(abs(small[solid][:,:3].mean(0)-o[solid][:,:3].mean(0)).max());alpha=float(abs(small[...,3]-o[...,3]).mean());assert shift<4 and alpha<4,(n,shift,alpha)
            assert x["model"]==m and x["backend"]!="lanczos" and x["device"]==a.device,x;files[n]={**now,"seconds":round(x["seconds"],3),"color_shift":round(shift,2),"alpha_difference":round(alpha,2)};to=out/"dds"/f"{m}-{k}x";to.mkdir(parents=True,exist_ok=True);(to/p.name).write_bytes(p.read_bytes())
        assert set(files)=={"stone_wall_albedo","leaf_plant_diffuse"},files.keys();own=u.MODELS[m]["scale"];j=st["jobs"][0];return {"native_scale":own,"made":f"{own}x by the model"+(f", then reduced to {k}x" if own>k else ""),"gpu_memory_peak_bytes":j.get("gpu_memory_peak_bytes"),"files":files}
    def exact():
        sets.settle(root,i,profile="remaster");sets.settle(root,i,maps="exact",scale=2,off=["color","cutout"]);got={}
        try:r=go()
        finally:sets.settle(root,i,off=[],maps="keep")
        for x,p in made(r["jobs"][0]):
            n=p.stem;assert not x.get("problem"),x.get("problem");now=header(p);was=old[n];assert now["length_fits"] and all(now[q]==was[q] for q in ("format","header","srgb")),(was,now);assert now["mips"]==(6 if n=="stone_wall_height" else (a.size*2).bit_length()),(n,now);assert x["backend"]=="lanczos" and not x.get("model"),x
            im=np.asarray(_read(p)[0].convert("RGB")).astype(float);o=np.asarray(was_[n].convert("RGB")).astype(float);s=im.reshape(a.size,2,a.size,2,3).mean((1,3))
            if n.endswith("normal"):q=s[...,:2]/127.5-1;w=o[...,:2]/127.5-1;d=float(abs(q-w).mean());assert d<.03,d;got[n]={**now,"direction_difference":round(d,4)}
            else:d=float(abs(s[...,0]-o[...,0]).mean());loss=float(abs(o[...,0]-np.asarray(pics[n].convert("RGB")).astype(float)[...,0]).mean());assert d<loss+1.5,(n,d,loss);got[n]={**now,"value_difference":round(d,2),"what_the_format_alone_loses":round(loss,2)}
        assert set(got)=={"stone_wall_normal","stone_wall_roughness","stone_wall_metalness","stone_wall_ao","stone_wall_height"},got.keys();return got
    def values():
        """Maps of one value with each model, as a person can ask for it: held to the values of the original, or refused. Normal maps and packed channels are never in it."""
        v=[m for m in a.models if m in here]
        if not v or not torch_:return "not done","nenhum dos quatro modelos está pronto"
        got={};sets.settle(root,i,profile="remaster");sets.settle(root,i,maps="ai",scale=2,off=["color","cutout"])
        try:
            for m in v:
                sets.plan_rule(root,i,{"map":["roughness","ao","height","metallic"]},{"models":[m]});g=sets.plan(root,i,ai=True)["groups"];assert g and {x["class"] for x in g}=={"data"} and {x["model"] for x in g}=={m},g;r=go();one=got.setdefault(m,{})
                for x in runs.results(root,r["jobs"][0]):
                    n=Path(x["path"]).stem
                    if x.get("problem"):assert "original stays" in x["problem"],x["problem"];one[n]="refused: the original stays";continue
                    p=root/"runs/jobs"/r["jobs"][0]/"out/files"/x["to"][0];s=np.asarray(_read(p)[0].convert("RGB")).astype(float).reshape(a.size,2,a.size,2,3).mean((1,3))[...,0];o=np.asarray(was_[n].convert("RGB")).astype(float)[...,0];d=float(abs(s-o).mean());lost=float(abs(o-np.asarray(pics[n].convert("RGB")).astype(float)[...,0]).mean());assert d<2+lost+1.5,(m,n,d,lost);one[n]={"value_difference":round(d,2),"seconds":round(x["seconds"],3)}
                assert one,"no map was tried"
        finally:sets.plan_rule(root,i,{"map":["roughness","ao","height","metallic"]},None);sets.settle(root,i,off=[],maps="keep")
        return got
    def resume():
        f=t/"many";f.mkdir();r=np.random.default_rng(1);side=256
        for n in range(24):Image.fromarray(r.integers(0,255,(side,side,3),np.uint8)).save(f/f"part{n:02d}_roughness.png")
        q=sets.add(root,f,authorized=True)["id"];sets.scan(root,q,authorized=True);sets.settle(root,q,maps="exact",scale=2,format="dds");j=runs.begin(root,q,authorized=True,device="cpu",ai=False)["jobs"];ready=lambda:sum(1 for _ in (root/"private/jobs"/j[0]).rglob("*.dds"));stop={}
        def watch():
            end=time.monotonic()+120
            while time.monotonic()<end:
                if ready()>=2:
                    try:runs.pause(root,q);stop["at"]=ready()
                    except ValueError:pass
                    return
                time.sleep(.01)
        w=threading.Thread(target=watch);w.start();work();w.join();s=jobs.Queue(root).show(j[0])["state"]
        if s=="done":return "not done","o lote terminou antes da pausa neste computador; nada a continuar"
        assert s=="cancelled",s;assert runs.state(root,q)["missing"]>0;runs.go_on(root,q);work();e=runs.state(root,q);assert (e["ready"],e["missing"],e["failed_count"])==(24,0,0),e;return {"files":24,"stopped_with":stop.get("at"),"after_it_went_on":e["ready"]}
    def packs():
        m=next((m for m in a.models if m in here),None)
        if not m or not torch_:return "not done","nenhum dos quatro modelos está pronto, então não há resultado de cor para empacotar"
        sets.settle(root,i,model=m,scale=2,maps="keep")
        if runs.state(root,i,ai=True,device=a.device)["missing"]:go()
        to=out/"packs";est=sets.plan(root,i,ai=True)["disk_bytes_at_most"];modpacks.build(root,i,to,by="object",title="Check",authorized=True);z=sorted(to.glob("*.zip"));assert len(z)==2,[x.name for x in z];both=[modpacks.manifest(x) for x in z];c=modpacks.check(z);(t/"twin").mkdir();twin=t/"twin"/z[0].name;twin.write_bytes(z[0].read_bytes());clash=modpacks.check([z[0],twin]);assert all(x["ok"] for x in c["packs"]) and not c["overlaps"] and clash["overlaps"],(c,clash)
        return {"zips":[x.name for x in z],"models":sorted({f["method"] for d in both for f in d["files"]}),"estimated_bytes_at_most":est,"conflicts_between_them":0,"conflict_found_with_a_copy":len(clash["overlaps"]),"zip_paths":[str(x.relative_to(out)) for x in z]}
    def clean():
        if not torch_ or not any(m in here for m in a.models):return "not done","nenhum dos quatro modelos está pronto, então não há resultado de cor para apagar"
        old_=runs.clean(root,i,["old"])
        if old_["status"]=="nothing":return "not done","não havia resultados antigos"
        n=old_["results"];r=runs.clean(root,i,["old"],approve=old_["approve"],authorized=True);assert r["status"]=="removed" and runs.clean(root,i,["old"])["status"]=="nothing",r;return {"results":n,"bytes":r["bytes"]}
    def eyes():
        v=[m for m in a.models if m in here]
        if not v or not torch_:return "not done","nenhum modelo pronto"
        f=t/"eyes";f.mkdir();pics["stone_wall_albedo"].save(f/"albedo.png");pics["stone_wall_normal"].save(f/"normal.png");r=texture_trial.run(f/"albedo.png",out/"compare",scale=2,models=v,form="bc3",device=a.device,normal=f/"normal.png",green="up",authorized=True);s=json.dumps(r);assert "lanczos" not in {x.get("method") for x in r.get("rows",r.get("methods",[]))},s[:300];return {"models":v,"page":"compare/preview.html"}
    def untouched():
        assert {p.name:sha(p) for p in src.iterdir()}==first;return {"files":len(first),"sha256":first}
    for n,f in (("1. Finalidade de cada mapa, sem a classe genérica data",fault_1),("2. Seis mapas em um só material",fault_2),("Finalidade, material e conteúdo separados",three),("3. Plano padrão sem x4plus",fault_3),("4. Os quatro modelos no mesmo fluxo; Normal V3 à parte",fault_4),("Sem modelo: original preservado e aviso",silent),("Perfil próprio, com regra por material",own_profile),
        *((f"{m} em {k}x",lambda m=m,k=k:model(m,k)) for m in a.models for k in (2,4)),("Normais e dados por cálculo, só quando pedido",exact),("Mapas de valores com IA, em teste e presos ao original",values),("Lote parado e continuado",resume),("Pacotes ZIP, manifesto e conflitos",packs),("Exclusão dos resultados antigos",clean),("5. Comparação sem Lanczos",eyes),("SHA-256 dos originais",untouched)):rep.point(n,f)

if __name__=="__main__":raise SystemExit(main())
