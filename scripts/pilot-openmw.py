"""One graphic change from end to end, shown by a real engine: OpenMW (GPL-3.0, from the packages of Ubuntu) and its own open game, the Example Suite (assets CC0).

    python scripts/pilot-openmw.py WORK [--out RESULT.json] [--no-run]

WORK is a folder outside of the repository. Needs git with git-lfs, openmw and bsatool (openmw-cs), and for the run xvfb and ffmpeg. No file of a commercial game is used.
Each step says who did it, so that our own word is not the only one: the archive before and after is also opened by bsatool, which shares no code with us,
and the picture comes from the engine. The same place is also drawn without any archive of ours, and once more with the old archive at the end: that is how much two pictures differ by themselves."""
import argparse,hashlib,json,os,shutil,signal,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
SUITE="https://gitlab.com/OpenMW/example-suite.git";REF="5cfb3cf53db4e744ef7a2f0b37f59e53719f2ad9";TEXTURE="textures/ground/grass_01.dds"
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def call(*a,**k):return subprocess.run([str(x) for x in a],check=True,capture_output=True,text=True,timeout=900,**k).stdout
def get(work):
    repo=work/"suite"
    if not repo.is_dir():call("git","clone","-q",SUITE,repo,env={**os.environ,"GIT_LFS_SKIP_SMUDGE":"1"});call("git","-C",repo,"checkout","-q",REF)
    if (repo/"the_hub/data"/TEXTURE).stat().st_size<1000:call("git","-C",repo,"lfs","pull","-I","game_template/data,the_hub/data")
    return repo
def folders(repo,work):
    """(what goes into the archive, what stays loose): textures and models in the archive, as games of this engine do it."""
    inside,loose=work/"inside",work/"loose"
    for d in (inside,loose):shutil.rmtree(d,ignore_errors=True);d.mkdir()
    for part in ("game_template","the_hub"):
        base=repo/part/"data"
        for p in base.rglob("*"):
            if not p.is_file():continue
            r=p.relative_to(base);packs=r.parts[0].lower() in ("textures","icons") or r.parts[0].lower()=="meshes" and part=="the_hub";to=(inside/str(r).lower()) if packs else loose/r
            to.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,to)
    return inside,loose
def other(archive,to):
    """{path: SHA-256} of everything that bsatool takes out."""
    shutil.rmtree(to,ignore_errors=True);to.mkdir();call("bsatool","extractall",archive,to);return {str(p.relative_to(to)).replace("\\","/").lower():sha(p) for p in to.rglob("*") if p.is_file()}
def scene(work,name,archive,loose):
    """A picture of the open game with this archive. The time, the weather and the place are set, so that two pictures can be compared."""
    home=work/("run-"+name);shutil.rmtree(home,ignore_errors=True);conf=home/".config/openmw";conf.mkdir(parents=True);data=home/"data";data.mkdir();line=""
    if archive.is_dir():data=archive
    else:shutil.copyfile(archive,data/"hub.bsa");line="fallback-archive=hub.bsa\n"
    (conf/"openmw.cfg").write_text(f'data="{loose}"\ndata="{data}"\n{line}content=template.omwgame\ncontent=the_hub.omwaddon\n',encoding="utf-8")
    shutil.copyfile(work/"suite/settings.cfg",conf/"settings.cfg");s=(conf/"settings.cfg").read_text(encoding="utf-8")
    (conf/"settings.cfg").write_text(s+"\n[Video]\nresolution x = 1280\nresolution y = 720\nfullscreen = false\nwindow mode = 2\nframerate limit = 20\n\n[Sound]\n\n[Camera]\nviewing distance = 12000\n",encoding="utf-8")
    script=home/"start.txt";script.write_text("tgm\ntcl\ntm\ndisablevanitymode\nset gamehour to 12\nset timescale to 0\nchangeweather TheHub 0\nplayer->position 15104 5376 1700 0\nplayer->setangle x 50\n",encoding="utf-8")
    env={**os.environ,"HOME":str(home),"XDG_CONFIG_HOME":str(home/".config"),"XDG_DATA_HOME":str(home/".local/share"),"LIBGL_ALWAYS_SOFTWARE":"1","SDL_AUDIODRIVER":"dummy","DISPLAY":":97"}
    x=subprocess.Popen(["Xvfb",":97","-screen","0","1280x720x24","+extension","GLX"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);log=(home/"engine.log").open("w")
    try:
        time.sleep(2);g=subprocess.Popen(["openmw","--skip-menu","--no-sound","--no-grab","--start","Hub Islands","--script-run",str(script)],env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:
            for shot in ("early","late"):
                time.sleep(22);call("ffmpeg","-y","-loglevel","error","-f","x11grab","-video_size","1280x720","-i",":97","-frames:v","1",work/f"{name}-{shot}.png",env=env)
            alive=g.poll() is None
        finally:
            if g.poll() is None:os.killpg(g.pid,signal.SIGTERM)
            try:g.wait(20)
            except subprocess.TimeoutExpired:os.killpg(g.pid,signal.SIGKILL);g.wait()
    finally:x.terminate();x.wait();log.close()
    text=(home/"engine.log").read_text(errors="replace")+"".join(p.read_text(errors="replace") for p in home.rglob("openmw.log"));(work/f"{name}.log").write_text(text,encoding="utf-8");return {"alive":alive,"errors":[l[:200] for l in text.splitlines() if "rror" in l or "ailed" in l][:15]}
def apart(a,b):
    """How far two pictures are from each other, and how much of the second one has the colour of the new texture."""
    import numpy as np
    from PIL import Image
    x,y=(np.asarray(Image.open(p).convert("RGB")).astype(int) for p in (a,b));d=abs(x-y).max(-1);warm=lambda i:float(((i[...,0]>i[...,1]*1.25)&(i[...,0]>i[...,2]*1.6)&(i[...,0]>60)).mean())
    return {"mean":round(float(d.mean()),2),"pixels_changed":round(float((d>24).mean()),4),"warm_before":round(warm(x),4),"warm_after":round(warm(y),4)}
def main():
    a=argparse.ArgumentParser();a.add_argument("work",type=Path);a.add_argument("--out",type=Path);a.add_argument("--no-run",action="store_true");q=a.parse_args();work=q.work.absolute()
    if ROOT in (work,*work.parents):a.error("The folder must lie outside of the repository")
    work.mkdir(parents=True,exist_ok=True);os.environ["REVERSEFORGE_HOME"]=str(work/"home");(work/"home").mkdir(exist_ok=True)
    from reverseforge import identify,inside,repack,rework,studies
    out={"schema_version":1,"kind":"pilot","game":{"name":"OpenMW Example Suite","address":SUITE,"commit":REF,"assets":"CC0-1.0"},"steps":{}};step=out["steps"];has=shutil.which("bsatool")
    pack,loose=folders(get(work),work);files={str(p.relative_to(pack)):p.read_bytes() for p in sorted(pack.rglob("*")) if p.is_file()};made=work/"hub.bsa";made.unlink(missing_ok=True)
    repack.make(made,files,"bsa-105");want={k.replace("\\","/"):hashlib.sha256(b).hexdigest() for k,b in files.items()}
    if has:step["the archive before, by bsatool"]={"files":len(want),"same":other(made,work/"by-bsatool")==want}
    step["1 identify"]=identify.identify(made)["format"]
    first=studies.study(made);step["2 to 4 study, nothing known"]={**first["from_memory"],"seconds":first["seconds"]}
    plan=rework.plan(made,TEXTURE,beside=[loose/"the_hub.omwaddon"]);step["2 memory, 5 dependencies"]={"from_memory":plan["package"]["from_memory"],"used_by":plan["used_by"],"file":{k:plan["file"][k] for k in ("format","width","height","mips")},"known":len(plan["known"])}
    # 6 and 7: the texture comes out as a picture, gets the colours of autumn and, what the original lacks, all its smaller levels.
    from PIL import Image
    import numpy as np
    from reverseforge import dds
    for n in ("taken","new"):shutil.rmtree(work/n,ignore_errors=True);(work/n).mkdir()
    t=inside.take(made,TEXTURE.replace("/","\\"),work/"taken",authorized=True);x=dds.decode(dds.read(t["path"])).astype(float);light=x[...,:3].mean(-1);new=x.copy();new[...,0]=light*1.55;new[...,1]=light*.78;new[...,2]=light*.22
    Image.fromarray(new.clip(0,255).astype("uint8")).save(work/"new/grass_01.png");step["6 extract"]={"sha256":t["sha256"],"same_as_the_source":t["sha256"]==want[TEXTURE]}
    edited=work/"hub-new.bsa"
    for p in (edited,Path(str(edited)+".receipt.json")):p.unlink(missing_ok=True)
    r=rework.edit(made,edited,{TEXTURE:work/"new/grass_01.png"},mips=True,authorized=True);step["7 and 8 change and pack"]={"changed":r["changed"],"checks":r["checks"],"seconds":r["seconds"]}
    if has:
        got=other(edited,work/"by-bsatool");diff=sorted(k for k in want if got.get(k)!=want[k]);step["9 the archive after, by bsatool"]={"files":len(got),"other_content":diff,"new_content_as_wanted":got.get(TEXTURE)==r["changed"][0]["after"]["sha256"]}
        step["9 pack-check --witness"]={k:v for k,v in rework.check(r["receipt"],made,"").items() if k!="files"}
    # 10 and 11: what the second look costs: the same file, the changed one, and the same with an empty memory.
    same=studies.study(made);after=r["memory"]["after"];cold=studies.study(edited,fresh=True);step["11 again"]={"same_archive":{**same["from_memory"],"seconds":same["seconds"]},"changed_archive":after,"changed_archive_without_memory":{**cold["from_memory"],"seconds":cold["seconds"]}}
    if not q.no_run:
        v=call("openmw","--version").splitlines();out["engine"]=" ".join(v[:2])
        step["9 in the engine"]={n:scene(work,n,p,loose) for n,p in (("loose",pack),("before",made),("after",edited),("undone",made))}
        step["9 pictures"]={"no archive against the old one":apart(work/"loose-late.png",work/"before-late.png"),"old against new":apart(work/"before-late.png",work/"after-late.png"),"old against the undone one":apart(work/"before-late.png",work/"undone-late.png")}
    b=json.dumps(out,indent=1,ensure_ascii=False)+"\n";print(b)
    if q.out:q.out.write_text(b,encoding="utf-8",newline="\n")
main()
