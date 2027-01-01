"""Pilot: movements of Unreal read by the engine and changed by it. Does CUE4Parse (Apache-2.0) read the same keys, before and after?

    python scripts/pilot-unreal-moves.py UNREAL_MODELS.dll GAME.utoc NAMES.usmap --game GAME_UE5_0 --work FOLDER [--only TEXT] [--oodle LIBRARY] [--blender blender] [--out RESULT.json]     needs: numpy

Every movement is read twice, by the engine without any list of names and by CUE4Parse with one, and compared key by key. Then each bone that moves is turned further by a rule, every
third movement gets a key for each frame, and one small container carries all of them. With Blender each one also goes there as a .glb and back. No Unreal Engine has shown one: that is no part of this."""
import argparse,importlib,json,math,os,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/"scripts"))
import subprocess
from reverseforge import inside,nifmove,ueanim,uesmall
KINDS=ueanim.KINDS
def read(tool,paks,to,game,*more,oodle=None):
    r=subprocess.run(["dotnet",str(tool),str(paks),"--game",game,"--list","--keys","--out",str(to),*map(str,more)],capture_output=True,text=True,env={**os.environ,**({"REVERSEFORGE_OODLE":str(oodle.resolve())} if oodle else {})},timeout=900)
    if not (to/"models.json").is_file():raise SystemExit("the reader failed: "+(r.stderr or r.stdout)[-900:])
    d=json.loads((to/"models.json").read_text(encoding="utf-8"));return {x["path"]:x for x in d["models"] if x["kind"]=="AnimSequence"},[x for x in d["not_read"]]
def far(mine,x,frames):
    """The largest differences for each kind between our keys and theirs, and what does not fit at all."""
    out={k:0.0 for k in KINDS};no=Counter();n=0;theirs={t["bone"]:t for t in x["about"]["keys"] or []}
    if set(theirs)!={t["bone"] for t in mine["tracks"]}:no["other bones"]+=1
    for t in mine["tracks"]:
        y=theirs.get(t["bone"])
        if y is None:continue
        for k in KINDS:
            line=t[k]
            if line is None:continue
            want=np.array(y[k],float);have=np.array([v for _,v in line])
            if len(have)==1 and len(want)==frames>1:have=np.repeat(have,frames,0);line=[(float(i),line[0][1]) for i in range(frames)]  # a value that stays, which CUE4Parse gives again for each picture
            if want.shape!=have.shape:no[k+": other number of keys"]+=1;continue
            if k=="rotation":have=have*np.where((have*want).sum(1)<0,-1,1)[:,None]
            out[k]=max(out[k],float(np.abs(have-want).max()));n+=len(line)
            if y[k+"_times"]:
                if len(line)>1 and not np.allclose(y[k+"_times"],[a for a,_ in line]):no[k+": other times"]+=1
    return {"keys":n,"largest_difference":out,"no":dict(no)}
def mul(a,b):x,y,z,w=a;p,q,r,s=b;return (w*p+x*s+y*r-z*q,w*q-x*r+y*s+z*p,w*r+x*q-y*p+z*s,w*s-x*p-y*q-z*r)
def at(line,f):
    """A turn between two keys, straight and made whole again."""
    for (t,a),(u,b) in zip(line,line[1:]):
        if f<=u:k=(f-t)/(u-t);s=-1 if sum(x*y for x,y in zip(a,b))<0 else 1;v=[x*(1-k)+s*y*k for x,y in zip(a,b)];n=math.sqrt(sum(x*x for x in v));return tuple(x/n for x in v)
    return line[-1][1]
def changed(r,every):
    """New keys: each turn a little further as the movement goes on and back again; each place that moves half as far again."""
    new={};n=r["frames"]
    for t in r["tracks"]:
        if t["rotation"]:
            line=t["rotation"] if not every or n>4096 else [(float(f),at(t["rotation"],f) if len(t["rotation"])>1 else t["rotation"][0][1]) for f in range(n)]
            new[t["bone"],"rotation"]=[(f,mul(v,(math.sin(a:=.2*math.sin(math.pi*f/max(1,n-1))+.05),0,0,math.cos(a)))) for f,v in line]
        if t["translation"] and len(t["translation"])>1:
            a=t["translation"];new[t["bone"],"translation"]=[(f,tuple(1.5*x-.5*y for x,y in zip(v,a[0][1]))) for f,v in a]
    return new
def kept(new,r):
    """How far the keys that were asked for lie from the ones that the asset holds now."""
    have={t["bone"]:t for t in r["tracks"]};most=0.0
    for (bone,k),line in new.items():
        x,y=np.array([v for _,v in line]),np.array([v for _,v in have[bone][k]])
        if x.shape!=y.shape:return None
        if k=="rotation":x=x*np.where((x*y).sum(1)<0,-1,1)[:,None]
        most=max(most,float(np.abs(x-y).max()))
    return most
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("box",type=Path);a.add_argument("names",type=Path);a.add_argument("--game",required=True);a.add_argument("--work",type=Path,required=True);a.add_argument("--only",default="");a.add_argument("--oodle",type=Path);a.add_argument("--blender");a.add_argument("--out",type=Path,default=Path("pilot-unreal-moves.json"));o=a.parse_args();t=time.monotonic()
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    o.work.mkdir(parents=True,exist_ok=True);more=["--mappings",o.names,"--only",o.only];theirs,lost=read(o.tool,o.box.parent,o.work/"first",o.game,*more,oodle=o.oodle);pack=inside.PACKS["UTOC"](o.box);root=pack.about["mount"].removeprefix("../../../");rows={root+r["path"]:r for r in pack.rows};out={"animations_cue4parse_reads":len(theirs),"not_read":lost[:5],"each":[]};files={};want={};glbs={}
    for i,(name,x) in enumerate(sorted(theirs.items())):
        e={"path":name,**({k:x["about"][k] for k in ("frames","seconds","packed","form","additive","skeleton")} if x["about"] else {}),"error":x["error"]};out["each"].append(e)
        if name not in rows or not x["about"]:e["ours"]="not in this container";continue
        b=b"".join(pack.pieces(rows[name]));e["bytes"]=len(b)
        try:r=ueanim.read(b)
        except ValueError as w:e["ours"]=str(w);continue
        e.update(bones=len(r["tracks"]),kept_as=r["form"],frames_here=r["frames"],compared=far(r,x,r["frames"]),moving={k:sum(t[k] is not None and len(t[k])>1 for t in r["tracks"]) for k in KINDS},same_bytes_when_nothing_changed=ueanim.put(b,{})==b)
        try:g,facts=ueanim.glb(b,x["name"],x["about"]);e["glb"]={k:facts[k] for k in ("seconds","bones","bones_moved")};glbs[name]=(b,g,x["about"])
        except (ValueError,KeyError,TypeError) as w:e["glb"]=str(w)
        new=changed(r,i%3==0)
        if not new:continue
        try:now=ueanim.put(b,new,grow=ueanim.longer)
        except ValueError as w:e["change"]=str(w);e["front"]=importlib.import_module("pilot-unreal-acl").front(name,b);continue
        e["bytes_after"]=len(now);files[name.removeprefix(root)]=now;want[name]=ueanim.read(now);e["kept_to"]=kept(new,want[name])
    if o.blender and glbs:
        (o.work/"b").mkdir(exist_ok=True);jobs=[]
        for i,(name,(b,g,about)) in enumerate(glbs.items()):
            (o.work/f"b/{i}.glb").write_bytes(g)
            for do in ("nothing","bones","slow"):jobs.append({"in":str(o.work/f"b/{i}.glb"),"out":str(o.work/f"b/{i}-{do}.glb"),"do":do,"rate":max(1,round((about["frames"]-1)/about["seconds"]))})
        job=o.work/"job.json";job.write_text(json.dumps(jobs));subprocess.run([o.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-moves.py"),"--",str(job)],capture_output=True,timeout=900);said=json.loads(Path(str(job)+".out.json").read_text());out["blender"]={"version":said["blender"],"errors":[x.get("error") for x in said["rows"] if x.get("error")],"each":[]}
        for i,(name,(b,_,about)) in enumerate(glbs.items()):
            for do in ("nothing","bones","slow"):
                e={"path":name,"do":do};out["blender"]["each"].append(e)
                try:
                    now,x=ueanim.back(b,(o.work/f"b/{i}-{do}.glb").read_bytes());e.update({k:v for k,v in x.items() if k!="changed"},what=dict(Counter(c["what"] for c in x.get("changed",[]))),first=x.get("changed",[])[:3],same_bytes=now==b)
                    if do=="bones":
                        # a tenth of a metre is ten of the centimetres of Unreal, for every key of every bone that was moved; below a root that is a hundred times larger it is a hundredth of that
                        was={t["bone"]:t for t in ueanim.read(b)["tracks"]};by=ueanim._even({i:q["scale"][0] for i,q in enumerate(about["rest"]) if abs(q["scale"][0]-1)>1e-3},{i:q["parent"] for i,q in enumerate(about["bones"]) if q["parent"]>=0});steps=[by(t["bone"],"translation")*math.dist(v,nifmove.value((False,was[t["bone"]]["translation"]),f,False)) for t in ueanim.read(now)["tracks"] if t["translation"] and t["translation"]!=was[t["bone"]]["translation"] for f,v in t["translation"]];e["moved_by_centimetres"]=[min(steps),max(steps)] if steps else None;e["turns_off_by"]=max((min(max(abs(x-s*y) for x,y in zip(v,w)) for s in (1,-1)) for t in ueanim.read(now)["tracks"] if t["rotation"] for (_,v),(_,w) in zip(t["rotation"],was[t["bone"]]["rotation"])),default=0.0)
                except (ValueError,OSError) as w:e["refused"]=str(w)[:200]
    if files:
        box=o.box.parent/"own_moves_P.utoc"
        for p in uesmall.beside(box):p.unlink(missing_ok=True)
        out["written"]=uesmall.make(o.box,box,files)
        for how,extra in (("the_container_alone",["--container",box]),("as_the_game_would_pick",[])):
            got,_=read(o.tool,o.box.parent,o.work/how,o.game,*more,*extra,oodle=o.oodle);out[how]=[{"path":n,**(far(w,got[n],w["frames"]) if n in got and got[n]["about"] else {"no":"not read"})} for n,w in want.items()]
        for p in uesmall.beside(box):p.unlink()
    out["seconds"]=round(time.monotonic()-t,1);o.out.write_text(json.dumps(out,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(out,indent=1)[:6000])
if __name__=="__main__":main()
