"""Pilot: the guided specialist on published games of Unreal that others made, from a wish to a package that lies in the game.

    python scripts/pilot-specialist.py UNREAL_MODELS.dll FOLDER --oodle LIBRARY [--retoc retoc] [--out RESULT.json]     FOLDER: the one of pilot-unreal-models.py, after it ran; needs: numpy, pillow

The games are the simulator of an excavator of MathWorks (BSD-3-Clause, Unreal 5.1), whole, with its program file, which is never started, and two of Unreal 4 out of benchmarks/samples.json: FirstGame
(GPL-3.0, 4.7) and VRnetzer (MIT, 4.2x). Of these two the program files are not fetched, so the version is told. A script does here what a person would do: it changes the file that was
taken out, and copies the result into the game. Nobody looked at a screen, so each case has to stop at the step "see", and nothing is told to it. What does not come from the program under test:
the classes that CUE4Parse (Apache-2.0) gives the files that were found, the changed model as it reads it, and what retoc (MIT) says about the hashes of the new container."""
import argparse,importlib.util,json,os,shutil,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import assets,inside,specialist
spec=importlib.util.spec_from_file_location("back",ROOT/"scripts/pilot-unreal-back.py");back=importlib.util.module_from_spec(spec);spec.loader.exec_module(back)
def names(box):
    """How often a name alone says what a file is: {what the name says: {what the class says: files}}."""
    pack=inside.PACKS["UTOC"](box);known=assets.classes(box);out={}
    for r in pack.rows:
        if not r["path"].endswith(".uasset") or r["problem"]:continue
        c=(assets.zen(b"".join(pack.pieces(r)),known) or {}).get("class") or "not read";says=assets.called(r["path"])[0] or "nothing";is_=next((k for k,v in specialist.CLASS.items() if c in v),"movement" if c=="AnimSequence" else "not read" if c=="not read" else "something else")
        out.setdefault(says,Counter())[is_]+=1
    return {k:dict(v) for k,v in sorted(out.items())}
def case(game,wish,folder,change,choose=None,**told):
    """One wish as far as it goes without a person who looks."""
    t=time.monotonic();r=specialist.start(game,wish,folder,authorized=True);r=specialist.go(folder,authorized=True,**told);out={"wish":wish}
    if r["next"]["step"]=="take" and choose and (rows:=r["next"].get("choose_from")):out["asked_to_choose_from"]=len(rows);pick=next(n for n in rows if choose(n));r=specialist.go(folder,pick=[pick],authorized=True,**told)
    find=next(s for s in r["steps"] if s["step"]=="find");out["found"]=find.get("found")
    if r["next"]["step"]=="change":
        files=r["next"]["files"];out["taken"]=len(files);out["changed"]=change([folder/f for f in files]);r=specialist.go(folder,authorized=True)
    if r["next"]["step"]=="install":
        new=Path(r["result"]["package"]);to=game/specialist.load(folder)["package"]["path"]
        for p in new.parent.iterdir():
            if p.suffix in (".utoc",".ucas",".pak"):shutil.copy(p,to.parent)
        out["package"]=str(to.parent/new.name);r=specialist.go(folder,authorized=True)
    out.update(stopped_at=r["next"]["step"],by=r["next"]["who"],not_possible=r["not_possible"],states={s["step"]:s["state"] for s in r["steps"]},seconds=round(time.monotonic()-t,1));return out
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("folder",type=Path);a.add_argument("--oodle",type=Path,required=True);a.add_argument("--retoc");a.add_argument("--out",type=Path,default=Path("pilot-specialist.json"));o=a.parse_args()
    from PIL import Image,ImageOps
    here=(o.folder/"specialist").absolute();here.mkdir();os.environ.update(REVERSEFORGE_HOME=str(here/"home"),REVERSEFORGE_UNREAL_MODELS=str(o.tool.resolve()));(here/"home").mkdir();game=here/"game"
    for p in (o.folder/"game").rglob("*"):
        # The pilots before this one left packages of their own there.
        if p.is_file() and not p.stem.endswith("_P"):to=game/p.relative_to(o.folder/"game");to.parent.mkdir(parents=True,exist_ok=True);os.link(p,to)
    box=next(game.rglob("AutonomousExcavator-Windows.utoc"));end={"game":"mathworks-robotics/autonomous-excavator","files":sum(p.is_file() for p in game.rglob("*"))}
    os.environ.pop("REVERSEFORGE_OODLE",None);end["without_a_reader_of_oodle"]=case(game,"change a 3D model of the excavator",here/"a",None)
    os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve());end["names_against_classes"]=names(box);want={}
    # The case that stopped goes on by itself once the reader is there.
    r=specialist.go(here/"a",authorized=True);end["the_same_case_with_the_reader"]={"stopped_at":r["next"]["step"],"files":len(r["next"].get("files",[])),"not_possible":r["not_possible"]}
    def higher(files):
        f=next(f for f in files if "Bucket" in f.name);b=back.moved(f.read_bytes(),lambda v:(v[0],v[1]*1.2,v[2]));f.write_bytes(b);want["model"]=b;return f.name
    def dark(files):
        f=files[0];i=Image.open(f).convert("RGBA");i.load();c=i.split();Image.merge("RGBA",(*ImageOps.invert(Image.merge("RGB",c[:3])).split(),c[3])).save(f);return f.name
    def checked(x):
        if not (p:=x.get("package")):return x
        if o.retoc:q=subprocess.run([o.retoc,"verify",p],capture_output=True,text=True);x["retoc"]={"ended":q.returncode,"said":(q.stdout+q.stderr).strip()[-200:]}
        return x
    end["a_model"]=x=checked(case(game,"change a 3D model of the excavator",here/"b",higher))
    if "package" in x:
        m=next(n for n in json.loads((here/"b"/specialist.CASE).read_text(encoding="utf-8"))["files"] if "Bucket" in n);usmap=next((here/"home"/"unreal-names").glob("*.usmap"),None);got=back.read(o.tool,box.parent,here/"read","GAME_UE5_1",*(["--mappings",usmap] if usmap else []),"--exact",m,oodle=o.oodle).get(m)
        x["cue4parse_reads_what_was_asked"]=back.agree((here/"read"/next(f for f in got["files"] if f.endswith(".glb"))).read_bytes(),want["model"]) if got and got["files"] else got
        for p in Path(x["package"]).parent.glob("ReverseForge_P.*"):p.unlink()
    end["a_texture"]=checked(case(game,"edit the scaffolding texture",here/"c",dark,lambda n:n.endswith("_BC.uasset")));end["larger"]=case(game,"textures of the ground 2x",here/"d",None);end["a_movement"]=case(game,"change an animation",here/"e",None)
    for name,part,version,wishes in (("unreal_4_7","SwiftMJ","4.7",(("edit the texture of the background",lambda n:n.endswith("blue_desert.uasset")),)),("unreal_4_2x","menchelab","4.24",(("edit the texture of the controller",lambda n:True),("change the 3D model of the controller",lambda n:True)))):
        subprocess.run([sys.executable,str(ROOT/"scripts/samples.py"),"get",str(o.folder),"--only",part],check=True);source=next(p for p in o.folder.glob(part+"__*"))
        for i,(wish,choose) in enumerate(wishes):
            own=here/f"{name}-{i}";own.mkdir()
            for p in source.rglob("*.pak"):to=own/"game"/p.relative_to(source);to.parent.mkdir(parents=True,exist_ok=True);os.link(p,to)
            model="model" in wish;x=end[name+("_model" if model else "_texture")]=case(own/"game",wish,own/"case",(lambda files:[f.write_bytes(back.moved(f.read_bytes(),lambda v:(v[0],v[1]*1.2,v[2]))) for f in files] and files[0].name) if model else dark,choose,**({"engine":version} if model else {}))
            if model and "package" in x:
                m=specialist.load(own/"case")["files"][0];got=back.read(o.tool,Path(x["package"]).parent,own/"read","GAME_UE4_24","--exact",m).get(m);x["cue4parse_reads_what_was_asked"]=back.agree((own/"read"/next(f for f in got["files"] if f.endswith(".glb"))).read_bytes(),next((own/"case/edit").rglob("*.glb")).read_bytes()) if got and got["files"] else got
    for x in end.values():
        if isinstance(x,dict):x.pop("package",None)
    o.out.write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(end,indent=1))
    good=all(end[k]["stopped_at"]=="see" and end[k].get("retoc",{"ended":0})["ended"]==0 for k in ("a_model","a_texture","unreal_4_7_texture","unreal_4_2x_texture")) and (d:=end["a_model"].get("cue4parse_reads_what_was_asked")) and d.get("places",1)<1e-4 and end["without_a_reader_of_oodle"]["stopped_at"]=="find" and end["the_same_case_with_the_reader"]["stopped_at"]=="change"
    raise SystemExit(0 if good else 1)
if __name__=="__main__":main()
