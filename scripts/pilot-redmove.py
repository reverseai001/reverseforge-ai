"""Movements of REDengine 4 (.anims), held against WolvenKit 9.1.1 (GPL-3.0), which runs as a program of its own, and taken through Blender.

    python scripts/pilot-redmove.py WORK RESULT.json --wolvenkit "dotnet WolvenKit.CLI.dll" [--samples FOLDER] [--oodle LIBRARY] [--blender blender]

  public   every .anims below SAMPLES: read, written again, out to a .glb and back with no change, and then with a change. Needs ooz. Their skeletons belong to the game and are not here,
           so WolvenKit cannot say anything of these
  own      small sets of ours with a skeleton of ours, laid out by tests/red_files.py, which does not use the code that is tested; then the same changed by the engine. WolvenKit turns both
           into .glb, and every key of its is held against our reader. It looks for the skeleton in the folder of a game: here that is a folder with nothing but an archive of ours
  blender  the sets of ours to an editor and back

Nothing of the public files is kept: the result holds numbers. No game has shown one: that is no part of this."""
import argparse,json,math,os,random,re,shlex,struct,subprocess,sys,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,nifmove,redmove
from tests import red_files as R
from tests.test_packs import rdar
NAMES=("at","turn","scale")
def one(q):n=math.sqrt(sum(x*x for x in q));return tuple(x/n for x in q)
def some(r):return one([r.gauss(0,1) for _ in range(4)])
def body(r,n):return [(f"bone_{i}",-1 if not i else r.randrange(max(0,i-4),i),tuple(r.uniform(-.5,.5) for _ in range(3)),some(r),(1.0,1.0,1.0)) for i in range(n)]
def three(q):
    """The three numbers for a turning, worked out here again: q = (v * sqrt(2 - |v|²), 1 - |v|²)."""
    k=1/math.sqrt(1+abs(q[3]));return [x*k for x in q[:3]],int(q[3]<0)
def clip(r,bones,name,i,even=False):
    """A movement of ours, and what it means: {(bone, kind): [(second, value)]}. even: its keys lie on pictures, as in a movement that came out of an editor."""
    seconds=r.choice((.5,1.0,2.4,7.0));frames=round(seconds*30)+1;plain=i%3==2;raw=[];keys=[];still=[];means={}
    for b in range(bones):
        for k in range(3):
            n=1 if r.random()<.5 or k==2 and i%4 else r.randrange(2,12);times=[0] if n==1 else sorted({0,65535,*(round(r.randrange(1,frames-1)/(frames-1)*65535) if even else r.randrange(1,65535) for _ in range(n-2))});rows=means[b,NAMES[k]]=[]
            at=[r.uniform(-1,1) for _ in range(3)];turn=some(r)
            for t in times:
                if k==1:
                    turn=one([a+r.gauss(0,.15) for a in turn]);v,w=three(turn)
                    if n>1 and not plain:v=[round((x+1)/2*65535) for x in v];keys.append((t,b,1,w,*v))
                    elif n>1:raw.append((t,b,1,w,*v))
                    else:still+=[(b,1,w,e,*v) for e in (0,65535)]
                    rows.append((t/65535*seconds,turn))
                else:
                    at=[a+r.gauss(0,.2) for a in at] if k==0 else [r.uniform(.5,2) for _ in range(3)];rows.append((t/65535*seconds,tuple(at)))
                    if n>1:raw.append((t,b,k,0,*at))
                    else:still+=[(b,k,0,e,*at) for e in (0,65535)]
    raw.sort(key=lambda x:(x[1],x[2],x[0]));return {"name":name,"seconds":seconds,"frames":frames,"bones":bones,"raw":raw,"keys":keys,"still":still,"flags":[*(["hasRawRotations"] if plain else []),*(["isScaleConstant"] if not any(x[2]==2 for x in raw) else [])]},means
def far(a,b,turn):return nifmove._angle(a,b) if turn else max(abs(x-y) for x,y in zip(a,b))
def new_keys(r,c):
    """A change for a few lines of a movement: one that moves gets other keys, one that stands still begins to move, and one comes to rest."""
    lines=c.lines();out={};some_=lambda f:r.sample(f,min(len(f),2))
    for (b,k),(_,keys) in [*some_([x for x in lines.items() if len(x[1][1])>1]),*some_([x for x in lines.items() if len(x[1][1])==1 and x[0][1]!="scale"])]:
        n=r.randrange(2,9);out[b,k]=[(c.seconds*i/(n-1),some(r) if k=="turn" else tuple(r.uniform(-2,2) for _ in range(3))) for i in range(n)]
    for (b,k),(_,keys) in some_([x for x in lines.items() if len(x[1][1])>1 and x[0] not in out]):out[b,k]=[(0.0,keys[0][1])]
    return out
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("work",type=Path);a.add_argument("out",type=Path);a.add_argument("--wolvenkit",required=True);a.add_argument("--samples",type=Path);a.add_argument("--oodle",type=Path);a.add_argument("--blender");a.add_argument("--sets",type=int,default=24);o=a.parse_args();began=time.monotonic()
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    o.work.mkdir(parents=True,exist_ok=True);r=random.Random(20270101);e={"schema_version":1,"kind":"redengine-movements"};wrong=[]
    def bad(*x):wrong.append(x)
    # ---- public files
    if o.samples:
        n=Counter();worst={"turn":0.0,"at":0.0,"scale":0.0};t=time.monotonic()
        for p in sorted(o.samples.rglob("*.anims")):
            b=p.read_bytes();name=p.parent.name+"/"+p.name;n["files"]+=1
            try:s=redmove.Set(b)
            except ValueError as x:bad(name,str(x));continue
            whole=bytes(s);n["movements"]+=len(s.clips);n["bones"]+=sum(c.bones for c in s.clips);n["keys of bones"]+=sum(len(x) for c in s.clips for x in c.lists[:3]);n["keys of other numbers"]+=sum(len(x) for c in s.clips for x in c.lists[3:]);n["movements in the other form"]+=sum(s.odd.values())
            n["lists that give the same bytes"]+=sum(c.bytes()==s.f.buffers[c.where][1][c.start:c.start+c.size] for c in s.clips);g,_=redmove.to_glb(whole);back,_=redmove.from_glb(whole,g);n["files the same after a .glb"]+=back==whole
            for c in s.clips:
                new=new_keys(r,c);before=c.lines();c.put(new);c.asked=new;c.before=before
            again=redmove.Set(bytes(s))
            for c,z in zip(s.clips,again.clips):
                now=z.lines();n["movements changed"]+=1
                for k,v in c.before.items():
                    if k not in c.asked:n["other lines kept" if now[k]==v else "other lines that changed"]+=1;continue
                    for (_,x),(_,y) in zip(now[k][1],c.asked[k]):worst[k[1]]=max(worst[k[1]],far(x,y,k[1]=="turn"))
                    if len(now[k][1])!=len(c.asked[k]):bad(name,c.called,k,"another number of keys")
                if z.lists[3:]!=c.lists[3:]:bad(name,c.called,"its own numbers changed")
        if n["other lines that changed"] or n["lists that give the same bytes"]!=n["movements"] or n["files the same after a .glb"]!=n["files"]:bad("public",dict(n))
        e["public"]={**n,"farthest_from_the_asked":worst,"seconds":round(time.monotonic()-t,1)}
    # ---- ours, and WolvenKit
    t=time.monotonic();sets=[];game=o.work/"game";content=game/"archive/pc/content";content.mkdir(parents=True,exist_ok=True);(game/"bin/x64").mkdir(parents=True,exist_ok=True);(game/"bin/x64/Cyberpunk2077.exe").write_bytes(b"");source=o.work/"in";source.mkdir(exist_ok=True);rigs=[]
    for i in range(o.sets):
        bones=r.choice((1,3,12,40,90));rig=body(r,bones);path=f"own\\rig_{i}.rig";made=[clip(r,bones,f"move_{i}_{j}",i+j) for j in range(1+i%4)];b=R.anims([c for c,_ in made],path,together=i%2==1);s=redmove.Set(b);rigs.append((path,[R.rig(rig)]))
        for c in s.clips:c.put(new_keys(r,c))
        z=bytes(s)
        for what,x in (("as it is",b),("changed",z)):f=source/f"set_{i}_{what.split()[0]}.anims";f.write_bytes(x);sets.append((what,f,x,rig,[m for _,m in made] if x is b else None))
    (content/"basegame_1_engine.archive").write_bytes(rdar(rigs));to=o.work/"out";to.mkdir(exist_ok=True);
    def turn_out(f):q=subprocess.run([*shlex.split(o.wolvenkit),"export",str(f),"-o",str(to),"-gp",str(game)],capture_output=True,text=True,timeout=120);return q.stdout+q.stderr
    with ThreadPoolExecutor(4) as pool:said="\n".join(pool.map(turn_out,[f for _,f,*_ in sets]))  # one file each, four at a time
    n=Counter();worst={"place":0.0,"turning in degrees":0.0,"scale":0.0,"second":0.0};theirs={p.name.split(".")[0]:p for p in to.rglob("*.glb")};kinds=dict(zip(NAMES,("place","turning in degrees","scale")))
    # glTF has y up. WolvenKit turns every bone: (x, y, z) becomes (x, z, -y), a turning goes the same way, and a scale only changes its places.
    turned={"at":lambda v:(v[0],v[2],-v[1]),"turn":lambda v:(v[0],v[2],-v[1],v[3]),"scale":lambda v:(v[0],v[2],v[1])}
    for what,f,b,rig,means in sets:
        g=theirs.get(f.stem)
        if g is None:bad(f.name,"WolvenKit made no .glb");continue
        n[f"files {what}"]+=1;come=gltf.motions(g.read_bytes());up=dict(gltf.nodes(g.read_bytes()))
        for i,(name,above,*_) in enumerate(rig):
            if name not in up or above>=0 and up[name]!=rig[above][0]:bad(f.name,name,"another skeleton")
        for j,c in enumerate(redmove.Set(b).clips):
            x=come.get(c.name)
            if x is None:bad(f.name,c.name,"WolvenKit has no such movement",list(come)[:3]);continue
            n[f"movements {what}"]+=1;ours=c.lines()
            for (bone,k),line in ours.items():
                y=x.get(rig[bone][0],{"lines":{}})["lines"].get(k)
                if y is None:bad(f.name,c.name,bone,k,"not in its .glb");continue
                if len(line[1])>1 and len(y[1])!=len(line[1]):bad(f.name,c.name,bone,k,"another number of keys",len(line[1]),len(y[1]));continue
                for q,(second,v) in enumerate(y[1]):
                    u,mine=line[1][min(q,len(line[1])-1)];d=far(turned[k](mine),v,k=="turn");n["keys compared"]+=1;worst[kinds[k]]=max(worst[kinds[k]],d)
                    if len(line[1])>1:worst["second"]=max(worst["second"],abs(u-second))
                    if d>(.01 if k=="turn" else 1e-5):bad(f.name,c.name,bone,k,q,d)
                if means:
                    for (_,v),(_,m) in zip(line[1],means[j][bone,k]):
                        n["keys as they were meant"]+=1
                        if far(v,m,k=="turn")>(.01 if k=="turn" else 1e-6):bad(f.name,c.name,bone,k,"not as it was meant")
    if not theirs:
        # Which of its steps does not like what it gets.
        rig_=o.work/"rigs";rig_.mkdir();[(rig_/Path(p.replace("\\","/")).name).write_bytes(b[0]) for p,b in rigs[:2]]
        for what,c in (("the archive",["archive",str(content/"basegame_1_engine.archive"),"--list"]),("a skeleton",["convert","serialize",str(rig_),"-o",str(to)]),("a set",["convert","serialize",str(source/"set_0_as.anims"),"-o",str(to)]),("a set without a game",["export",str(source/"set_0_as.anims"),"-o",str(to)])):q=subprocess.run([*shlex.split(o.wolvenkit),*c],capture_output=True,text=True,timeout=120);e.setdefault("step_by_step",{})[what]=(q.stdout+q.stderr)[-900:]
    e["wolvenkit"]={**n,"farthest":worst,"says":[f"{k} times: {x}" for x,k in Counter(re.sub(r"\d+","N",x)[:300] for x in said.splitlines() if "Error" in x or "Warning" in x or "xception" in x).most_common(12)],"seconds":round(time.monotonic()-t,1)}
    # ---- Blender
    if o.blender:
        t=time.monotonic();n=Counter();jobs=[];bl=o.work/"b";bl.mkdir(exist_ok=True);mine=[]
        for i in range(10):rig=body(r,r.choice((3,12,40,90)));mine.append((bl/f"set_{i}",R.anims([clip(r,len(rig),f"move_{i}_{j}",i+j,True)[0] for j in range(1+i%3)],"own\\rig.rig"),rig))
        worst=[9e9,0.0];off=dict.fromkeys(NAMES,0.0);seen=[]
        for f,b,rig in mine:
            (bl/f"{f.stem}.glb").write_bytes(redmove.to_glb(b,R.rig(rig))[0])
            for do in ("nothing","bones"):jobs.append({"in":str(bl/f"{f.stem}.glb"),"out":str(bl/f"{f.stem}-{do}.glb"),"do":do,"rate":30})
        job=o.work/"job.json";job.write_text(json.dumps(jobs));subprocess.run([o.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-moves.py"),"--",str(job)],capture_output=True,timeout=900);said=json.loads(Path(str(job)+".out.json").read_text());why=Counter()
        for f,b,rig in mine:
            for do in ("nothing","bones"):
                try:now,x=redmove.from_glb(b,(bl/f"{f.stem}-{do}.glb").read_bytes())
                except (ValueError,OSError) as w:why[f"{do}: {w}"[:200]]+=1;bad(f.name,do,str(w)[:200]);continue
                if do=="nothing":n["files"]+=1;n["the same bytes"]+=now==b;n["lists that changed though nobody touched them"]+=sum(y.get("changed_lists",0) for y in x);n.update({f"touched {c['what']}":1 for y in x for c in y.get("changed",[])})
                if do=="nothing":
                    for c,z in zip(redmove.Set(b).clips,redmove.Set(now).clips):
                        p,q=c.lines(),z.lines()
                        for k,line in p.items():
                            d=max(far(v,nifmove.value(q[k],second,k[1]=="turn"),k[1]=="turn") for second,v in line[1]);off[k[1]]=max(off[k[1]],d)
                            if d>(.1 if k[1]=="turn" else 1e-3):n["lines that differ by more than a thousandth or a tenth of a degree"]+=1;seen.append([f.name,c.name,c.seconds,*k,len(line[1]),len(q[k][1]),round(d,5)])
                    continue
                old=redmove.Set(b)
                for c,z in zip(old.clips,redmove.Set(now).clips):
                    p,q=c.lines(),z.lines();n["movements with bones moved"]+=1
                    for (bone,k),line in q.items():
                        if k!="at":continue
                        for second,v in line[1]:d=math.dist(v,nifmove.value(p[bone,k],second,False));worst=[min(worst[0],d),max(worst[1],d)];n["places"]+=1
        e["blender"]={"version":said["blender"],**n,"moved_by":worst,"farthest_when_untouched":off,"examples":seen[:20],"errors":[x["error"] for x in said["rows"] if x.get("error")][:5],"why_not":dict(why),"seconds":round(time.monotonic()-t,1)}
    e.update(ok=not wrong,wrong=wrong[:30],how_many_wrong=len(wrong),seconds=round(time.monotonic()-began,1));o.out.write_text(json.dumps(e,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(e,indent=1)[:6000]);return 0 if e["ok"] else 1
if __name__=="__main__":raise SystemExit(main())
