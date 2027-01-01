"""Models of REDengine 4 with bones: public ones and ours, as they are and changed, held against WolvenKit, and through Blender.

WolvenKit (GPL-3.0) runs as a program of its own and only reads. Every model goes into one archive of ours; what it makes of each is compared with what the engine makes, with the
numbers that our files were written from, and with the change that was asked for. The public models come from mods whose authors made them and gave them a licence.

python scripts/pilot-redmesh.py WORK OUT.json --wolvenkit "dotnet …/WolvenKit.CLI.dll" [--samples DIR --oodle LIBRARY] [--blender blender]"""
import argparse,json,math,os,random,re,shlex,struct,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
from reverseforge import cr2w,gltf,redmesh,redmove,repack
from tests import red_files as R
from tests.test_phyre_mesh import edit,remade
def place(r):
    """(the 16 numbers by rows of the opposite of a random standing, its place, its turning) of a bone. Worked out here again, with rows, as the engine keeps them."""
    q=[r.gauss(0,1) for _ in range(4)];n=math.sqrt(sum(x*x for x in q));x,y,z,w=(v/n for v in q);t=[r.uniform(-1,1) for _ in range(3)]
    rows=[[1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w)],[2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w)],[2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y)]]  # a row is where an axis points to
    back=[[rows[c][k] for c in range(3)] for k in range(3)];away=[-sum(t[i]*back[i][k] for i in range(3)) for k in range(3)]
    return [*back[0],0,*back[1],0,*back[2],0,*away,1],t,(x,y,z,w)
def grid(r,w,h):
    at=[(2*x/(w-1)-1,2*y/(h-1)-1,round(r.uniform(-.3,.3),4)) for y in range(h) for x in range(w)];uv=[(x/(w-1),y/(h-1)) for y in range(h) for x in range(w)];f=[]
    for y in range(h-1):
        for x in range(w-1):a=y*w+x;f+=[(a,a+w,a+1),(a+1,a+w,a+w+1)]
    return at,uv,f
def row(r,n,most):
    k=min(n,r.randrange(1,most+1));bones=r.sample(range(n),k);cut=sorted(r.sample(range(1,255),k-1));w=[b-a for a,b in zip([0,*cut],[*cut,255])];return [*zip(bones,w),*[(0,0)]*(8 if most>4 else 4)][:8 if most>4 else 4]
def own(r,i):
    n=r.choice((1,2,7,30,90));eight=i%3==2;bones=[(f"bone_{j}",*place(r)) for j in range(n)];parts=[grid(r,r.randrange(2,12),r.randrange(2,12)) for _ in range(1+i%3)];held=[[row(r,n,8 if eight else 4) for _ in p[0]] for p in parts]
    return R.mesh(parts,own=[R.material({})],bones=[(a,m) for a,m,*_ in bones],held=held,eight=eight),[{bones[j][0]:w/255 for j,w in x if w} for p in held for x in p],bones
def held_far(a,b):return max((abs(a.get(k,0)-b.get(k,0)) for k in a.keys()|b.keys()),default=0)
def four(x):best=sorted(x.items(),key=lambda q:-q[1])[:4];t=sum(w for _,w in best);return {k:w/t for k,w in best}
def asked(r,g):
    """A .glb with other weights for some vertices of each part: {part: {vertex: weights}}."""
    names=[gltf._open(g)[0]["nodes"][j]["name"] for j in next(iter(gltf._open(g)[0]["skins"]))["joints"]];want={}
    for m in gltf.read(g):
        if m["held"]:want[m["node"]]={i:{names[j]:w/255 for j,w in row(r,len(names),4) if w} for i in r.sample(range(len(m["at"])),min(10,len(m["at"])))}
    def change(name,what,x):
        if what not in("JOINTS_0","WEIGHTS_0") or name not in want:return None
        for i,h in want[name].items():x[i]=[(names.index(k) if what=="JOINTS_0" else w) for k,w in [*h.items(),*[(names[0],0.0)]*4][:4]]
        return x
    return edit(g,change),want
def finer(m):
    """One more vertex in the middle of the first face, with what its three corners have."""
    for k in ("at","uv","normals","held","colors","faces"):m[k]=list(m[k])
    a,b,c=m["faces"][0];n=len(m["at"]);mid=lambda rows:tuple(sum(v)/3 for v in zip(*(rows[i] for i in (a,b,c))));one=lambda v:tuple(x/(math.hypot(*v) or 1) for x in v);h={}
    for i in (a,b,c):
        for k,w in m["held"][i].items():h[k]=h.get(k,0)+w/3
    m["at"].append(mid(m["at"]));m["normals"].append(one(mid(m["normals"])));m["held"].append(four(h))
    for k in ("uv","colors"):m[k]+=[mid(m[k])] if m[k] else []
    m["faces"][0:1]=[(a,b,n),(b,c,n),(c,a,n)];m["numbers"]=[]
def tree(r,names):
    """(a skeleton of ours in a .rig's words, {bone: the one above}) with bones in it that the model does not have."""
    names=list(names);r.shuffle(names);rig=[];want={};under={}
    for i,n in enumerate(names):
        up=r.choice(names[:i]) if i and r.random()<.85 else None;at=-1 if up is None else under[up]
        if r.random()<.3:rig.append((f"between_{i}",at));at=len(rig)-1
        rig.append((n,at));under[n]=len(rig)-1
        if up:want[n]=up
    return rig,want
def above(g):
    """{bone: the one it hangs on} as a .glb says it."""
    nodes=gltf._open(g)[0]["nodes"];joints={j for s in gltf._open(g)[0].get("skins",[]) for j in s["joints"]};return {nodes[c]["name"]:nodes[i]["name"] for i in joints for c in nodes[i].get("children",[]) if c in joints}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("work",type=Path);a.add_argument("out",type=Path);a.add_argument("--wolvenkit");a.add_argument("--samples",type=Path);a.add_argument("--oodle",type=Path);a.add_argument("--blender");a.add_argument("--sets",type=int,default=30);a.add_argument("--plain",type=Path,help="keep the public models with their buffers opened here, to look at");o=a.parse_args();began=time.monotonic()
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    o.work.mkdir(parents=True,exist_ok=True);r=random.Random(20270102);wrong=[];bad=lambda *x:wrong.append(x);e={"schema_version":1,"kind":"redengine-models-with-bones","public":[]};all_={};n=Counter()
    def add(name,b,truth=None,bones=None):
        """The model as it is, with painted weights, and with one more vertex in each part that takes one."""
        g,said=redmesh.to_glb(b);n["models that come back byte for byte"]+=redmesh.from_glb(b,g)[0]==b;n["models"]+=1;mine=gltf.read(g);flat=[h for m in mine for h in m["held"]];all_[name+"_as"]=b,None,truth,bones
        if truth:
            far=max(held_far(x,four(y)) for x,y in zip(flat,truth));n["vertices of ours whose weights are as they were written"]+=len(truth)
            if far>1e-5 or len(flat)!=len(truth):bad(name,"weights",far)
        if not any(m["held"] for m in mine):return said
        q,want=asked(r,g);z,told=redmesh.from_glb(b,q);n["vertices painted"]+=sum(x.get("weights",0) for x in told);all_[name+"_painted"]=z,want,None,bones
        keep={}
        try:z,told=redmesh.from_glb(b,remade(g,{m["node"]:(lambda m:(finer(m),keep.update({m["node"]:m}))) for m in mine if m["held"]}));n["parts built anew"]+=sum(x["state"]=="built anew" for x in told);all_[name+"_finer"]=z,{k:dict(enumerate(m["held"])) for k,m in keep.items()},None,bones
        except ValueError as x:said["no_other_vertices"]=str(x)[:160];n["models that take no other vertices"]+=1
        return said
    for p in sorted(o.samples.rglob("*.mesh")) if o.samples else ():
        b=p.read_bytes()
        if o.plain:o.plain.mkdir(exist_ok=True)
        try:b=cr2w.ready(b);[(o.plain/f"{len(e['public'])}_{p.name}").write_bytes(b)] if o.plain else None;said=add(f"public_{len(e['public'])}",b)
        except ValueError as x:e["public"].append({"model":p.name,"size":p.stat().st_size,"not_read":str(x)[:160]});n["public models that are not read"]+=1;bad(p.name,str(x)[:160]) if "Oodle" not in str(x) else None;continue
        e["public"].append({"model":p.relative_to(o.samples).as_posix(),"parts":len(said["shapes"]),"vertices":sum(x["vertices"] for x in said["shapes"]),"bones":max((x.get("bones",0) for x in said["shapes"] if not isinstance(x.get("bones"),str)),default=0),**({"no_other_vertices":said["no_other_vertices"]} if "no_other_vertices" in said else {})})
    for i in range(o.sets):add(f"own_{i}",*own(r,i))
    e["engine"]=dict(n)
    if n["models that come back byte for byte"]!=n["models"]:bad("models",dict(n))
    if o.wolvenkit:
        t=time.monotonic();game=o.work/"game";(game/"archive/pc/content").mkdir(parents=True);box=o.work/"models.archive";repack.make(box,{f"pilot\\{k}.mesh":v[0] for k,v in all_.items()},"archive-12");to=o.work/"theirs";to.mkdir()
        q=subprocess.run([*shlex.split(o.wolvenkit),"uncook",str(box),"-w","*.mesh","--mesh-export-type","MeshOnly","-gp",str(game),"-o",str(to)],capture_output=True,text=True,timeout=600);said=q.stdout+q.stderr;theirs={p.stem:p for p in to.rglob("*.glb")};lost=[];c=Counter();worst=dict.fromkeys(("place","uv","normal","weight","weight_asked","bone_place","bone_turn"),0.0)
        def most(k,v,limit,*who):
            worst[k]=max(worst[k],v)
            if v>limit:bad(*who,k,v)
        for name,(b,want,truth,bones) in all_.items():
            p=theirs.get(name)
            if p is None:lost.append(name);continue
            g=p.read_bytes();ours=redmesh.to_glb(b)[0];x=gltf.read(ours);y={int(re.search(r"submesh_(\d+)_LOD",m["name"])[1]):m for m in gltf.read(g)};c["models"]+=1;at=0
            for j,m in enumerate(x):
                w=y.get(j)
                if w is None:
                    # It shows only the parts that are seen from near.
                    if m["node"].endswith("lod 1"):bad(name,m["node"],"a part that WolvenKit does not have")
                    c["parts for further away, which it leaves out"]+=1;at+=len(m["held"]);continue
                c["parts"]+=1
                if len(m["at"])!=len(w["at"]) or m["faces"]!=w["faces"]:bad(name,m["node"],"another geometry",len(m["at"]),len(w["at"]));continue
                size=max(1,*(abs(v) for q in m["at"] for v in q))
                for key,k,limit in (("place","at",1e-6*size),("uv","uv",1e-6),("normal","normals",2e-6)):most(key,max((abs(s-u) for p_,q_ in zip(m[k],w[k]) for s,u in zip(p_,q_)),default=0),limit,name,m["node"])
                if bool(m["held"])!=bool(w["held"]):bad(name,m["node"],"only one of both has weights");continue
                for i,(s,u) in enumerate(zip(m["held"],w["held"])):
                    c["vertices on bones"]+=1;u={k:v for k,v in u.items() if v};most("weight",held_far(s,four(u)),1e-5,name,m["node"],i)
                    if truth:c["vertices as they were written"]+=1;most("weight",held_far(truth[at+i],u),1e-5,name,m["node"],i)
                    if want and i in want.get(m["node"],{}):c["vertices as asked"]+=1;d=held_far(want[m["node"]][i],u);c["vertices as asked to a step of 255"]+=d<=2.01/255;most("weight_asked",d,.0201,name,m["node"],i)  # less than two parts of a hundred are no change: an editor computes
                at+=len(m["held"])
            stands=lambda g:{d["name"]:gltf.placed(d) for d in gltf._open(g)[0]["nodes"] if "mesh" not in d};s,u=stands(ours),stands(g)
            for k in ({d for d in s} if any(m["held"] for m in x) else set())-{"Skeleton"}:
                if k not in u:bad(name,k,"a bone that WolvenKit does not have");continue
                c["bones"]+=1;most("bone_place",max(abs(v-w) for v,w in zip(s[k][0],u[k][0])),1e-5,name,k);most("bone_turn",1-abs(sum(v*w for v,w in zip(s[k][1],u[k][1]))),1e-6,name,k)
            if bones:
                for k,_,t_,q_ in bones:most("bone_place",max(abs(v-w) for v,w in zip(s[k][0],(t_[0],t_[2],-t_[1]))),1e-5,name,k);most("bone_turn",1-abs(sum(v*w for v,w in zip(s[k][1],(q_[0],q_[2],-q_[1],q_[3])))),1e-6,name,k)
        # A public model that it does not open is asked for again as its author left it: then the reason lies not in what we wrote.
        for name in lost:
            i=int(name.split("_")[1]) if name.startswith("public") else None
            if i is None:bad(name,"WolvenKit made no .glb");continue
            if "without" not in e["public"][i]:
                one=o.work/f"one_{i}";one.mkdir();q=subprocess.run([*shlex.split(o.wolvenkit),"export",str(o.samples/e["public"][i]["model"]),"-o",str(one),"-gp",str(game)],capture_output=True,text=True,timeout=300);e["public"][i]["without"]="WolvenKit does not open the file of its author either" if not list(one.rglob("*.glb")) else "WolvenKit opens the file of its author";e["public"][i]["says"]=[x[:200] for x in (q.stdout+q.stderr).splitlines() if "rror" in x][:3]
            if "either" not in e["public"][i]["without"]:bad(name,"WolvenKit made no .glb")
        e["wolvenkit"]={"no_glb_from_it":lost[:20],**c,"farthest":worst,"says":[x[:200] for x in said.splitlines() if "rror" in x or "xception" in x][:8],"seconds":round(time.monotonic()-t,1)}
    if o.blender:
        t=time.monotonic();c=Counter();bl=o.work/"b";bl.mkdir();jobs=[];pick=[k for k in all_ if k.endswith("_as") and (k.startswith("public") or int(k.split("_")[1])<12) and redmesh.Model(all_[k][0]).parts[0].skin];far=0.0;rigs={};hang={}
        for p in sorted(o.samples.rglob("*.rig")) if o.samples else ():
            try:rigs[p]=redmove.skeleton(p.read_bytes())
            except ValueError as x:c["public skeletons that are not read"]+=1;bad(p.name,str(x)[:160])
        for k in pick:
            b=all_[k][0];names=redmesh.bones(b)
            if k.startswith("own"):hang[k]=tree(r,names)
            else:
                # The author's own skeleton: the one above is written out here by stepping over what the model lacks.
                n,_,rig=max(((len(set(names)&{x[0] for x in q}),str(p),q) for p,q in rigs.items()),key=lambda x:x[:2],default=(0,"",[]));want={}
                for x in rig:
                    i=x[1]
                    while i>=0 and rig[i][0] not in names:i=rig[i][1]
                    if x[0] in names and i>=0:want[x[0]]=rig[i][0]
                hang[k]=(rig,want) if n>1 else (None,{})
            g=redmesh.to_glb(b,rig=hang[k][0])[0];(bl/f"{k}.glb").write_bytes(g)
            for do in ("nothing","paint"):jobs.append({"in":str(bl/f"{k}.glb"),"out":str(bl/f"{k}-{do}.glb"),"do":do,"bone":gltf._open(g)[0]["nodes"][1]["name"]})
        job=o.work/"job.json";job.write_text(json.dumps(jobs));subprocess.run([o.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(job)],capture_output=True,timeout=900);said=json.loads(Path(str(job)+".out.json").read_text());why=Counter()
        for k in pick:
            b=all_[k][0];was=gltf.read(redmesh.to_glb(b)[0]);first=gltf._open(redmesh.to_glb(b)[0])[0]["nodes"][1]["name"]
            for do in ("nothing","paint"):
                try:z,x=redmesh.from_glb(b,(bl/f"{k}-{do}.glb").read_bytes())
                except (ValueError,OSError) as w:why[f"{do}: {w}"[:200]]+=1;bad(k,do,str(w)[:200]);continue
                c[f"{do}: models"]+=1;there=above((bl/f"{k}-{do}.glb").read_bytes());want=hang[k][1];c[f"{do}: {'public' if k.startswith('public') else 'own'} bones that hang on the one asked for"]+=sum(there.get(x)==y for x,y in want.items())
                if there!=want:bad(k,do,"another tree",{x:(y,there.get(x)) for x,y in want.items() if there.get(x)!=y},[x for x in there if x not in want])
                if do=="nothing":
                    c["nothing: the same bytes"]+=z==b
                    if z!=b:
                        # It works a few normals out again where a face has no size to speak of.
                        few=sum(y.get("normals",0) for y in x);c["nothing: normals that it changed"]+=few
                        if few>1e-3*sum(y["vertices"] for y in x) or any(y.get(j) for y in x for j in ("moved","uv","colors","weights")) or any(y["state"]=="built anew" for y in x):why[json.dumps(x)[:300]]+=1;bad(k,do,"changed")
                    continue
                for m,w in zip(was,gltf.read(redmesh.to_glb(z)[0])):
                    for i,(s,u) in enumerate(zip(m["held"],w["held"])):
                        h=four({q:v/2+(.5 if q==first else 0) for q,v in {first:0.0,**s}.items()}) if i%5==0 else s;d=held_far(h,u);far=max(far,d);c["paint: vertices"]+=1
                        if d>.03:bad(k,m["node"],i,d)
        e["blender"]={"version":said["blender"],**c,"farthest_weight":far,"errors":[x["error"] for x in said["rows"] if x.get("error")][:5],"why":dict(why),"seconds":round(time.monotonic()-t,1)}
    e.update(ok=not wrong,wrong=wrong[:30],how_many_wrong=len(wrong),seconds=round(time.monotonic()-began,1));o.out.write_text(json.dumps(e,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(e,indent=1)[:6000]);return 0 if e["ok"] else 1
if __name__=="__main__":raise SystemExit(main())
