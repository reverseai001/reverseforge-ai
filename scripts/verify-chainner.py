"""The way of a texture through the real chaiNNer and back, on this computer, with small pictures made here.

    python scripts/verify-chainner.py --authorized                                       chaiNNer where its installer puts it, PyTorch
    python scripts/verify-chainner.py --engine tensorrt --authorized                     makes the TensorRT engines first, if they are not there yet
    python scripts/verify-chainner.py --program .../chaiNNer.exe --models pbrify-span-v4 --authorized

Every template goes through "chaiNNer run": color, color with transparency, characters, a normal map and a map of values. Each result is
checked, written as the plan says, packed in ZIPs by category and the ZIPs are checked. Nothing is installed in chaiNNer and nothing of a game
is read. Everything lies in a folder that is taken away at the end, except the engines, which stay for the real batches. The report is a ZIP with
the numbers and one picture. It proves nothing about a game.
"""
import argparse,hashlib,json,os,platform,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
FOUR=("pbrify-v4","ultrasharp-v2","pbrify-span-v4","realistic-rescaler")

def textures(folder,size):
    """One texture for each template, with names as FFXII has them. The block texture has the format that the game reads."""
    import numpy as np
    from PIL import Image
    from reverseforge import dds
    r=np.random.default_rng(7);y,x=np.mgrid[:size,:size];row=y//24;bricks=np.where((y%24<2)|((x+row%2*20)%40<2),.5,r.uniform(.75,1.2,(size//24+2,size//40+3))[row,(x+row%2*20)//40])
    def look(tint,light):return np.clip(np.array(tint)*light[...,None]+r.normal(0,5,(size,size,3)),0,255).astype(np.uint8)
    weave=.8+.25*np.sin(x*np.pi/4)*np.sin(y*np.pi/4);holes=np.where((x%32<6)|(y%32<6),255,0).astype(np.uint8);n=np.dstack([np.cos(x/9)*.35,np.sin(y/9)*.35,np.ones_like(x,float)]);n/=np.linalg.norm(n,axis=2,keepdims=True)
    for name,a in {"map/sav01/stone_wall_albedo":look((150,128,104),bricks),"map/sav01/fabric_flag_albedo":look((70,90,150),weave),"map/sav01/iron_fence_albedo":np.dstack([look((120,120,125),bricks),holes]),"chr/npc/n1001/body":look((170,120,95),weave),"map/sav01/stone_wall_n":((n*.5+.5)*255).round().astype(np.uint8),"map/sav01/stone_wall_spec":(bricks*160+r.normal(0,5,(size,size))).clip(0,255).astype(np.uint8)}.items():
        p=folder/"gamedata/artdata"/(name+".png");p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(a).save(p)
    p=folder/"gamedata/artdata/map/shared/stone_block_albedo.dds";p.parent.mkdir(parents=True,exist_ok=True);dds.write(Image.fromarray(look((110,120,130),bricks)),p,kind="color",format="bc1");return folder

def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("--program");a.add_argument("--engine",choices=("pytorch","tensorrt"),default="pytorch");a.add_argument("--models",nargs="+",choices=FOUR,default=list(FOUR));a.add_argument("--size",type=int,choices=(64,128,256,512),default=256);a.add_argument("--tile",type=int,default=0);a.add_argument("--minutes",type=float,default=180,help="The longest time for one command");a.add_argument("--out",type=Path,default=Path.cwd());a.add_argument("--authorized",action="store_true");a=a.parse_args()
    if not a.authorized:print(__doc__);return 2
    from reverseforge import chainner,needs,upscale
    python=needs.worker_python()
    if not os.environ.get("RF_VERIFY_INSIDE") and not os.path.samefile(python,sys.executable):return subprocess.run([python,*sys.argv],env={**os.environ,"RF_VERIFY_INSIDE":"1","PYTHONPATH":str(ROOT),"PYTHONUTF8":"1"}).returncode
    env={**os.environ,"PYTHONPATH":str(ROOT),"PYTHONUTF8":"1","REVERSEFORGE_MODELS":str(upscale.models_home())};place=Path(needs.chosen() or needs.home()/"venv");where=["--program",a.program] if a.program else [];steps=[];begun=time.strftime("%Y%m%d-%H%M%S");picture=None;problem=None;report={}
    def rf(*args,ok=True):
        print("...",*map(str,args[:2]),flush=True)
        try:p=subprocess.run([sys.executable,"-m","reverseforge.cli",*map(str,args)],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=a.minutes*60)
        except subprocess.TimeoutExpired:raise AssertionError(f"{' '.join(map(str,args[:2]))} took longer than {a.minutes} minutes") from None
        t=p.stdout.decode("utf-8","replace")
        try:d=json.loads(t)
        except ValueError:d={"error":(p.stderr.decode("utf-8","replace") or t)[-1500:]}
        if ok and ("error" in d or p.returncode):raise AssertionError(f"{' '.join(map(str,args[:2]))}: "+json.dumps(d,ensure_ascii=False)[:2500])
        return d
    def step(name,**facts):steps.append({"step":name,**facts});print("OK",name,json.dumps(facts,ensure_ascii=False)[:600],flush=True)
    sums=lambda:{m:hashlib.sha256(upscale.at(m).read_bytes()).hexdigest() for m in a.models}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True,prefix="rf-chainner-") as t:
        base=Path(t).resolve()/"Lote com ação";base.mkdir()
        try:
            e=rf("chainner","env",*where,"--authorized");assert e["program"],e["notes"];step("env",version=e["program"]["version"],python=e["program"]["own_python"] and "integrated" or "system",inside=e.get("inside"),notes=e["notes"],precision={m["id"]:m["chaiNNer_uses"] for m in e["models"]})
            lost=[m for m in a.models if m not in upscale.found()];assert not lost,"Models that are not here: "+", ".join(lost);before=sums();mine=chainner.home()/"engines/engines.json"
            if a.engine=="tensorrt":
                x=rf("chainner","engines",*where,"--models",*a.models,"--authorized",ok=False);assert "engines" in x,x;print(json.dumps(x,ensure_ascii=False,indent=1));step("engines",ok=x["ok"],engines=[{k:v for k,v in y.items() if k not in ("file","onnx")} for y in x["engines"]]);assert x["ok"],"Some model has no engine that passed. Use PyTorch for it: prepare without --engine tensorrt"
            home=base/"home";home.mkdir();env["REVERSEFORGE_HOME"]=str(home)
            if needs._python(place).is_file():(home/"tools.json").write_text(json.dumps({"environment":str(place)}),encoding="utf-8")
            if a.engine=="tensorrt":(home/"chainner/engines").mkdir(parents=True);(home/"chainner/engines/engines.json").write_bytes(mine.read_bytes())
            f=textures(base/"texturas",a.size);root=base/"projeto";rec=base/"receita.json";rec.write_text(json.dumps({"schema_version":1,"kind":"texture-recipe","project":str(root),"title":"Conferência","source":{"folder":str(f)},"game":"ffxii","device":"cpu","scales":[2]}),encoding="utf-8")
            d=rf("texture-pipeline","run",rec,"--until","sort","--authorized");ident=d["set"];rf("texture-set","settle",root,ident,"--maps","exact",*(["--model",a.models[0]] if len(a.models)==1 else []));i=rf("chainner","inventory",root,ident);step("inventory",textures=i["textures"],categories=i["categorias"],materials=i["materiais"],maps=i["mapas"],to_look_at=i["revisar"]["total"])
            batches=[];shown=[]
            while len(batches)<20:
                b=rf("chainner","prepare",root,ident,"--out",base/"lotes","--maps","--engine",a.engine,"--tile",a.tile,*where,"--authorized",ok=False)
                if "batch" not in b:assert "Nothing is left" in json.dumps(b),b;break
                try:r=rf("chainner","run",b["batch"],*where,"--hours",a.minutes/75,"--authorized")
                except AssertionError:
                    report["said"]=(Path(b["batch"])/"chainner.log").read_text(encoding="utf-8",errors="replace")[-4000:]
                    logs=sorted((Path(e["program"]["settings"]).parent/"logs").glob("*"),key=lambda p:p.stat().st_mtime);report["logs"]={p.name:p.read_text(encoding="utf-8",errors="replace")[-4000:] for p in logs[-3:] if p.is_file()};raise
                k=rf("chainner","take",b["batch"],*where,"--authorized");rec_=json.loads((Path(b["batch"])/"lote.json").read_text(encoding="utf-8"))
                from PIL import Image
                one=rec_["files"][0];shown.append((Image.open(f/one["path"]).convert("RGBA").resize((a.size*2,)*2,Image.NEAREST),Image.open(Path(b["batch"])/"saida"/(one["name"]+".png")).convert("RGBA")))
                c=rf("chainner","clean",b["batch"],"--authorized");assert c["stays"] in ([],["chainner.log"]),c;batches.append(b["template"]);step("batch "+b["template"],model=b["model"],files=b["files"],seconds=r["seconds"],precision=k["precision"],formats=k["formats"],defects=k["to_look_at"]["defects"])
            assert set(batches)==set(chainner.TEMPLATES),f"templates that ran: {batches}"
            s=rf("texture-set","status",root,ident);c=rf("texture-set","check",root,ident);assert c["ok"],c
            p=rf("texture-packs","build",root,ident,"--out",base/"pacotes","--by","theme","--game","none","--title","Teste","--authorized",ok=False);assert "packs" in p,p;z=sorted((base/"pacotes").glob("*.zip"));v=rf("texture-packs","check",z[0],"--more",*z[1:]);assert v["any_order"] and not v["overlaps"],v
            with zipfile.ZipFile(sorted((base/"pacotes").glob("*.zip"))[0]) as z:inside=z.namelist()[:6]
            step("packs",packs=[x["file"] for x in p["packs"]],any_order=v["any_order"],paths_of_the_first=inside);assert sums()==before,"a model file changed";step("models",unchanged=True)
            # The sequence in one command, stopped after one batch and started again.
            if a.engine=="pytorch":
                two=base/"projeto2";rec.write_text(json.dumps({**json.loads(rec.read_text(encoding="utf-8")),"project":str(two)}),encoding="utf-8");i2=rf("texture-pipeline","run",rec,"--until","sort","--authorized")["set"];rf("texture-set","settle",two,i2,"--model",a.models[0]);more=[two,i2,"--out",base/"lotes2","--template","albedo","--limit",2,*where,"--hours",a.minutes/75,"--authorized"]
                g=rf("chainner","go",*more,"--batches",1);assert (g["ok"],g["state"],g["taken"])==(True,"stopped after the number of batches",2),g;h=rf("chainner","go",*more,"--engine","auto");assert h["ok"] and h["state"]=="finished" and h["batches"]>=1,h;left=[p.name for p in (base/"lotes2").rglob("*.png")];assert not left,left;step("go",first=g["taken"],then=h["taken"],seconds=h["seconds"],events=sum(1 for _ in open(h["events"],encoding="utf-8")))
                # What is asked of an engine, asked of PyTorch with small tiles: the pictures, the cuts and the limits themselves are tried in the real program.
                small=min(a.models,key=lambda m:upscale.at(m).stat().st_size);found=chainner.program(a.program);w=upscale.at(small);r=chainner.tiles(found,w,128,{"model":w,"tile":128});step("tiles",model=small,why=chainner.judge(r),pictures=r["pictures"]);assert chainner.judge(r) is None,chainner.judge(r)
                step("speed",model=small,ways=chainner.paces(found,{"pytorch":({"model":w,"tile":0},0),"pytorch tile 128":({"model":w,"tile":128},0),"with the border of an engine":({"model":w,"tile":128},chainner.PAD)},"64,128",2))
            else:
                x=rf("chainner","speed",*where,"--models",*a.models,"--authorized",ok=False);step("speed",ok=x.get("ok"),models=x.get("models",x));assert x.get("ok"),x
            side=a.size*2;sheet=Image.new("RGBA",(side*2,side*len(shown)),(90,90,90,255))
            for n,(o,m) in enumerate(shown):m=m.crop(((m.width-side)//2,(m.height-side)//2,(m.width+side)//2,(m.height+side)//2));sheet.paste(o,(0,n*side),o);sheet.paste(m,(side,n*side),m)  # as it is seen: what is transparent has a color too
            picture=base/"folha.png";sheet.convert("RGB").save(picture);picture=picture.read_bytes()
        except Exception as x:problem=f"{type(x).__name__}: {x}"[:3000]
    report={"schema_version":1,"kind":"verify-chainner","ok":problem is None,"system":platform.platform(),"engine":a.engine,"models":a.models,"size":a.size,"steps":steps,**report,**({"problem":problem} if problem else {}),"picture":"left: the original, twice as large without a filter; right: what came back","says_nothing_about":"any game"};text=json.dumps(report,ensure_ascii=False,indent=1)
    for x in (str(Path.home()),str(Path.home()).replace("\\","\\\\")):text=text.replace(x,"$HOME")
    z=a.out/f"chainner-{begun}.zip"
    with zipfile.ZipFile(z,"w",zipfile.ZIP_DEFLATED) as f:
        f.writestr("report.json",text)
        if picture:f.writestr("folha.png",picture)
        for m in {s["measured"]["picture"] for x in steps if x["step"]=="engines" for s in x["engines"] if s.get("measured")}:
            if Path(m).is_file():f.write(m,"motores/"+Path(m).name)
    if problem:print(problem);print(report.get("said",""));print(json.dumps(report.get("logs",{}),ensure_ascii=False,indent=1))
    print(f"\n{'CHAINNER_FAILED' if problem else 'CHAINNER_OK'}. Mande este arquivo: {z}");return 1 if problem else 0
if __name__=="__main__":sys.exit(main())
