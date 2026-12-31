"""Pilot: animations of characters of Skyrim and Fallout 4 (.hkx) that authors published with a licence, read, changed, and held against readers of others.

    python scripts/pilot-hkx.py FOLDER_WITH_hkx --work FOLDER --pynifly FOLDER_OF_io_scene_nifly/hkx [--hkxc PROGRAM] [--blender PROGRAM] [--most NUMBER] [--out RESULT.json]

PyNifly (GPL-3.0) has a reader of its own for the frames and the splines: every frame of every bone is held against it, before and after a change. serde-hkx (MIT or Apache-2.0) knows every
class of these files: it has to turn the new file into its text form. Blender takes some of them there and back.
One difference is known: the turns of a spline are packed in 12 bits, and PyNifly takes 2049 for nothing where the engine takes 2047. The files themselves say which: the number that they hold far more often than its neighbours is the one for nothing. They run here, on the machine of a test, and the engine uses none of them. No game shows anything here."""
import argparse,hashlib,json,math,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,hkx,nifmove
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--work",type=Path,required=True);a.add_argument("--pynifly",type=Path,required=True);a.add_argument("--hkxc");a.add_argument("--blender");a.add_argument("--most",type=int,default=400);a.add_argument("--through",type=int,default=24);a.add_argument("--out",type=Path,default=Path("hkx.json"));a=a.parse_args()
    a.work.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(a.pynifly));import anim_fo4,anim_skyrim
    def far(mine,path):
        """The largest difference in degrees, places and scales between our frames and those of PyNifly."""
        z=(anim_fo4.load_fo4_animation if mine.p.new else anim_skyrim.load_skyrim_animation)(str(path))
        if z.num_frames!=mine.frames or len(z.tracks)!=mine.tracks:return {"frames":[mine.frames,z.num_frames],"bones":[mine.tracks,len(z.tracks)]}
        w={"turn":0.0,"at":0.0,"scale":0.0}
        for t,x in enumerate(z.tracks):
            for k,rows in (("turn",x.rotations),("at",x.translations),("scale",x.scales)):
                for f in range(mine.frames):
                    if not rows:continue
                    v=rows[min(f,len(rows)-1)];u=mine.rows[f][t][k];d=nifmove._angle(u,v) if k=="turn" else max(abs(p-q)/max(1,abs(q)) for p,q in zip(u,v));w[k]=max(w[k],d)
        words=sorted((round(x.time,3),x.text) for x in z.annotations);return {**{k:round(v,6) for k,v in w.items()},"same_words":sorted({(round(t,3),x) for t,x in mine.words})==sorted(set(words)),"same_names":[n.strip() for n in z.bone_names]==mine.names or not any(mine.names)}
    def turns(b,at,zero=2049):v=int.from_bytes(b[at:at+5],"little");return hkx._spread([((v>>12*i&4095)-zero)*hkx._FIFTH for i in range(3)],v>>36&3,v>>38&1)
    raw=Counter();ours=hkx._TURNS[1]
    def counted(b,at):v=int.from_bytes(b[at:at+5],"little");raw.update(v>>12*i&4095 for i in range(3));return ours[0](b,at)
    rows=[];seen=set();no=Counter();total=Counter();worst={"before":{},"after":{}};bad=[];jobs=[];kept={}
    def note(when,name,d):
        if "frames" in d:total[when+": other numbers of frames or bones"]+=1;bad.append({"file":name,"when":when,**d});return
        if when=="before with 2049 for nothing":total["before: the same as PyNifly, once the turns are read with its number for nothing" if d["turn"]<.01 and d["at"]<1e-3 and d["scale"]<1e-3 else "before: other than PyNifly in another way"]+=1;return
        good=d["turn"]<.05 and d["at"]<1e-3 and d["scale"]<1e-3 and d["same_words"] and d["same_names"];total[f"{when}: {'the same as' if good else 'other than'} PyNifly"]+=1
        for k in ("turn","at","scale"):worst[when][k]=max(worst[when].get(k,0),d[k]) if good else worst[when].get(k,0)
        if not good and when!="before":bad.append({"file":name,"when":when,**d})
    def again(name,new,out):
        """What goes back to Fallout 4 is packed, so PyNifly has to agree once its own number for nothing is taken."""
        hkx._TURNS[1]=(turns,*ours[1:])
        try:note("after",name,far(hkx.Animation(new),out))
        finally:hkx._TURNS[1]=ours
    for p in sorted(a.folder.rglob("*")):
        if p.suffix.lower()!=".hkx" or not p.is_file():continue
        b=p.read_bytes();h=hashlib.sha256(b).hexdigest();name=str(p.relative_to(a.folder)).replace("\\","/")
        if h in seen:continue
        seen.add(h)
        hkx._TURNS[1]=(counted,*ours[1:])
        try:m=hkx.Animation(b)
        except ValueError as e:no[str(e)[:90]]+=1;continue
        finally:hkx._TURNS[1]=ours
        if len(rows)>=a.most:continue
        i=len(rows);t=time.monotonic();g,d=hkx.to_glb(b);row={"file":name,"sha256":h,**{k:d[k] for k in ("packed","seconds","frames","bones","moving")},"words":len(d["words"])};rows.append(row);total["animations"]+=1;total[d["packed"]]+=1;total["of Fallout 4"]+=m.p.new;total["frames"]+=m.frames
        note("before",name,first:=far(m,p))
        if m.kind==hkx.SPLINE and "turn" in first and first["turn"]>=.05:
            hkx._TURNS[1]=(turns,*ours[1:])
            try:note("before with 2049 for nothing",name,far(hkx.Animation(b),p))
            finally:hkx._TURNS[1]=ours
        total["same bytes when nothing changed"]+=hkx.from_glb(b,g)[0]==b
        # a known change: every bone that moves goes 3 to the side, and one bone is turned
        lines=m.lines();turned=max(range(m.tracks),key=lambda t:len(lines[t]["turn"][1]));q=nifmove._about(0,.4);n=gltf.Glb({});n.d["nodes"].append({"name":"Z up","children":list(range(1,m.tracks+1))});names=m.called();n.d["nodes"]+=[{"name":x} for x in names]
        n.motion(hkx.NAME,[(t+1,{"at":"translation","turn":"rotation"}[k],False,[s for s,_ in x[k][1]],[(v[0]+3,*v[1:]) if k=="at" else nifmove._mul(q,v) for _,v in x[k][1]]) for t,x in enumerate(lines) for k in ("at","turn") if k=="at" or t==turned])
        try:new,said=hkx.from_glb(b,bytes(n))
        except ValueError as e:total["not changed: "+str(e)[:70]]+=1;continue
        out=a.work/f"{i}.hkx";out.write_bytes(new);z=hkx.Animation(new);worst_=0
        for x,y in zip(m.rows,z.rows):
            for t in range(m.tracks):worst_=max(worst_,abs(y[t]["at"][0]-x[t]["at"][0]-3),abs(y[t]["at"][1]-x[t]["at"][1]),nifmove._angle(y[t]["turn"],nifmove._mul(q,x[t]["turn"]) if t==turned else x[t]["turn"])/30)
        total["changed as asked" if worst_<2e-3*max(1,*(abs(v) for x in m.rows for y in x for v in y["at"])) else "changed in another way"]+=1;again(name,new,out) if m.p.new else note("after",name,far(z,out));row["seconds_here"]=round(time.monotonic()-t,2) if isinstance(t,float) else None
        if a.hkxc and not m.p.new:  # it knows the classes of Skyrim only
            x=a.work/f"{i}.xml";r=subprocess.run([a.hkxc,"convert","-i",str(out),"-o",str(x),"-v","xml"],capture_output=True,text=True,timeout=120);ok=x.is_file() and "hkaInterleavedUncompressedAnimation" in x.read_text(encoding="utf-8",errors="replace");total["serde-hkx writes the new one as text" if ok else "serde-hkx refuses the new one"]+=1
            if not ok:
                y=a.work/f"{i}-old.xml";s=subprocess.run([a.hkxc,"convert","-i",str(p),"-o",str(y),"-v","xml"],capture_output=True,text=True,timeout=120);total["serde-hkx refuses the old one too"]+=not y.is_file()
                if len(bad)<30:bad.append({"file":name,"when":"serde-hkx","said":(r.stdout+r.stderr)[-500:]})
            x.unlink(missing_ok=True)
        if a.blender and len(jobs)<2*a.through and i%max(1,len(rows)//a.through or 1)==0:
            f=a.work/f"{i}.glb";f.write_bytes(g)
            for do in ("nothing","shift"):jobs.append({"in":str(f),"out":str(a.work/f"{i}-{do}.glb"),"do":do,"rate":round(d["frames_each_second"] or 30)});kept[jobs[-1]["out"]]=(name,b,do)
    if jobs:
        job=a.work/"job.json";job.write_text(json.dumps(jobs));p=subprocess.run([a.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-moves.py"),"--",str(job)],capture_output=True,text=True,timeout=1200);(a.work/"blender.log").write_text(p.stdout[-100000:]+p.stderr[-100000:])
        for j,x in zip(jobs,json.loads(Path(str(job)+".out.json").read_text())["rows"]):
            name,b,do=kept[j["out"]]
            if x.get("error"):total[f"Blender, {do}: "+x["error"][:80]]+=1;continue
            try:new,said=hkx.from_glb(b,Path(j["out"]).read_bytes())
            except ValueError as e:total[f"Blender, {do}: refused, {e}"[:120]]+=1;continue
            total[f"Blender, {do}: {said['state']}"]+=1
            if do=="nothing" and said["state"]!="the same" and len(bad)<30:bad.append({"file":name,"when":"Blender, nothing","changed":said["changed"][:4],"actions":x.get("actions")})
            if do=="shift" and said["state"]=="changed":m,z=hkx.Animation(b),hkx.Animation(new);d,k=max((abs(y[t]["at"][0]-x_[t]["at"][0]-10),t) for x_,y in zip(m.rows,z.rows) for t in range(m.tracks));total["Blender, shift: every bone 10 to the side" if d<.05 else "Blender, shift: not every bone went there"]+=1
            if do=="shift" and said["state"]=="changed" and d>=.05 and len(bad)<60:bad.append({"file":name,"when":"Blender, shift","bone":m.called()[k],"apart":round(d,4),"changed_lists":said["changed_lists"],"bones":m.tracks,"rate":round(1/m.step) if m.step else None})
    end={"schema_version":1,"kind":"havok animations","different_files":len(seen),"not_animations":dict(no),"total":dict(total),"largest_difference":worst,"numbers_in_the_packed_turns":{str(k):raw[k] for k in range(2043,2052)},"not_as_wanted":bad[:60],"rows":rows};a.out.write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps({k:v for k,v in end.items() if k!="rows"},indent=1))
main()
