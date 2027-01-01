"""Pilot: movements in files of their own (.kf) against PyFFI (BSD), a reader and writer of others.

    python scripts/pilot-kf.py RESULT.json [FILE.kf ...]     needs: pip install PyFFI==2.2.3

PyFFI writes files with random movements of Fallout 3 (B-splines in steps of 16 bits, lists of keys, poses), and the engine has to find every value in them. Then the engine changes
some of them, and PyFFI reads the result: what was asked has to be there, and all other parts as they were. Files given besides are only opened by both. No game file is used or kept."""
import io,json,math,random,struct,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,kf,nifmove
from tests.test_kf import smooth
def pyffi(b=None):
    # It is from 2018, and asks for names that Python has dropped since.
    import collections,collections.abc,logging,time;logging.disable(logging.WARNING);time.clock=time.perf_counter
    for k in ("Mapping","MutableMapping","Sequence","MutableSequence","Iterable","Callable","Hashable"):setattr(collections,k,getattr(collections.abc,k))
    from pyffi.formats.nif import NifFormat as N
    if b is None:return N
    d=N.Data();d.read(io.BytesIO(b));return d
def made(seed):
    """(a file by PyFFI, what is in it: {name: {what: the points or keys}})"""
    N=pyffi();rnd=random.Random(seed);d=N.Data(version=0x14020007,user_version=11,user_version_2=34);d.header.endian_type=1
    s=N.NiControllerSequence();s.name=b"Seq%d"%seed;s.start_time=0.0;s.stop_time=rnd.uniform(.5,4);s.frequency=1.0;s.weight=1.0;s.cycle_type=rnd.choice((0,2));keys=N.NiTextKeyExtraData();keys.num_text_keys=2;keys.text_keys.update_size()
    for k,(t,v) in zip(keys.text_keys,((0.0,b"start"),(s.stop_time,b"end"))):k.time=t;k.value=v
    s.text_keys=keys;want={};bones=rnd.randint(2,12);points=rnd.randint(4,40);shared=N.NiBSplineData();basis=N.NiBSplineBasisData();basis.num_control_points=points;shorts=[]
    s.num_controlled_blocks=bones;s.controlled_blocks.update_size()
    def turn(a):return (math.cos(a[0]/2),*(math.sin(a[0]/2)*x for x in a[1]))
    def axis():v=[rnd.gauss(0,1) for _ in range(3)];n=math.hypot(*v);return [x/n for x in v]
    for i,c in enumerate(s.controlled_blocks):
        name=b"Bip01 Bone%d"%i;kind=rnd.choice(("spline","keys","pose"));x=want[name.decode()]={"kind":kind};c.node_name=name;c.controller_type=b"NiTransformController";c.priority=rnd.randint(0,90)
        if kind=="spline":
            p=N.NiBSplineCompTransformInterpolator();p.start_time=0.0;p.stop_time=s.stop_time;p.spline_data=shared;p.basis_data=basis;a=axis();w=rnd.uniform(0,2)
            rows={"at":[[rnd.uniform(-50,50) for _ in range(3)] for _ in range(points)],"turn":[turn((w+rnd.uniform(-.3,.3),a)) for _ in range(points)]}
            if rnd.random()<.4:rows["scale"]=[[rnd.uniform(.5,2)] for _ in range(points)]
            # PyFFI calls the numbers of the description by other names in other versions. They are found by what they are called for each of the three.
            for k,word in (("at","translation"),("turn","rotation"),("scale","scale")):
                if k not in rows:setattr(p,word+"_offset",0xffff);setattr(p,word+"_bias",-3.4028234663852886e38);setattr(p,word+"_multiplier",-3.4028234663852886e38);continue
                flat=[v for r in rows[k] for v in r];mid=(max(flat)+min(flat))/2;half=(max(flat)-min(flat))/2 or 1;setattr(p,word+"_offset",len(shorts));setattr(p,word+"_bias",mid);setattr(p,word+"_multiplier",half);q=[round((v-mid)/half*32767) for v in flat];shorts+=q
                back=[mid+v/32767*half for v in q];wide=len(rows[k][0]);x[k]=[back[j:j+wide] for j in range(0,len(back),wide)]
        else:
            p=N.NiTransformInterpolator();at=[rnd.uniform(-50,50) for _ in range(3)];q=turn((rnd.uniform(0,3),axis()));p.translation.x,p.translation.y,p.translation.z=at;p.rotation.w,p.rotation.x,p.rotation.y,p.rotation.z=q;p.scale=1.0;x.update(at=[at],turn=[q],scale=[[1.0]])
            if kind=="keys":
                e=p.data=N.NiTransformData();n=rnd.randint(2,20);times=sorted(rnd.uniform(0,s.stop_time) for _ in range(n-2));times=[0.0,*times,s.stop_time];a=axis();x["times"]=times;x["at"]=[[rnd.uniform(-50,50) for _ in range(3)] for _ in times];x["turn"]=[turn((rnd.uniform(0,2),a)) for _ in times]
                e.num_rotation_keys=n;e.rotation_type=1;e.quaternion_keys.update_size();e.translations.num_keys=n;e.translations.interpolation=1;e.translations.keys.update_size()
                for k,t,v in zip(e.quaternion_keys,times,x["turn"]):k.time=t;k.value.w,k.value.x,k.value.y,k.value.z=v
                for k,t,v in zip(e.translations.keys,times,x["at"]):k.time=t;k.value.x,k.value.y,k.value.z=v
        c.interpolator=p
    shared.num_short_control_points=len(shorts);shared.short_control_points.update_size()
    for i,v in enumerate(shorts):shared.short_control_points[i]=v
    d.roots=[s];o=io.BytesIO();d.write(o);b=o.getvalue()
    if b[39:44]!=b"\x07\x00\x02\x14\x01":raise SystemExit("PyFFI wrote another head: "+repr(b[:80]))
    return b,want,struct.unpack("<f",struct.pack("<f",s.stop_time))[0]
def near(k,a,b):return nifmove._angle(a,b) if k=="turn" else max(abs(x-y) for x,y in zip(a,b))
def held(x,k,t,stop):
    """What the file has at a moment, from the numbers that PyFFI was given. A smooth curve by its definition."""
    rows=x[k]
    if len(rows)==1:v=rows[0]
    elif x["kind"]=="spline":v=smooth(rows,t/stop)
    else:return nifmove.value((False,[(a,nifmove._one((*b[1:],b[0])) if k=="turn" else tuple(b)) for a,b in zip(x["times"],rows)]),t,k=="turn")
    return nifmove._one((*v[1:],v[0])) if k=="turn" else tuple(v)
def own(seeds):
    out=Counter();far={"at":0.0,"turn":0.0,"scale":0.0};wrong=[]
    def check(what,k,a,b,limit):
        out[what]+=1;d=near(k,a,b);far[k]=max(far[k],d)
        if d>limit:wrong.append([what,k,round(d,4)])
    for seed in seeds:
        b,want,stop=made(seed);n=kf.Kf(b);m,=kf._Moves(n).moves;names=n.who;lines={names[i]:t["lines"] for i,t in m["tracks"].items()};out["files"]+=1
        if set(lines)!=set(want):wrong.append([seed,"other bones",sorted(set(lines)^set(want))])
        moments=[stop*i/23 for i in range(24)]
        for who,x in want.items():
            out["bones"]+=1;out[x["kind"]]+=1
            for k in ("at","turn","scale"):
                if k in x:
                    for t in moments:check("values read",k,nifmove.value(lines[who][k],t,k=="turn"),held(x,k,t,stop),{"at":.15,"turn":.15,"scale":.003}[k])
        g,_=kf.to_glb(b);out["untouched, the same bytes"]+=kf.from_glb(b,g)[0]==b;come=next(iter(gltf.motions(g).values()));who=sorted(want)[seed%len(want)];old=lines[who]["at"];G=gltf.Glb({});G.d["nodes"].append({"name":who});G.motion(m["name"],[(0,"translation",False,[t for t in moments],[tuple(a+c*t for a,c in zip(nifmove.value(old,t,False),(3,0,-2))) for t in moments])])
        r,said=kf.from_glb(b,bytes(G));d=pyffi(r);s=d.roots[0];first=pyffi(b).roots[0];out["changed, opened by PyFFI"]+=1
        for c,c0 in zip(s.controlled_blocks,first.controlled_blocks):
            p,q=c.interpolator,c0.interpolator;name=c.node_name.decode()
            if (c.node_name,c.priority,c.controller_type)!=(c0.node_name,c0.priority,c0.controller_type):wrong.append([seed,name,"another head"])
            if name!=who:
                a,z=io.BytesIO(),io.BytesIO();same=type(p).__name__==type(q).__name__ and str(p.get_hash() if hasattr(p,"get_hash") else p)==str(q.get_hash() if hasattr(q,"get_hash") else q);out["other bones, as they were"]+=same
                if not same:wrong.append([seed,name,"is another one"])
                continue
            if type(p).__name__!="NiTransformInterpolator" or not p.data:wrong.append([seed,name,type(p).__name__]);continue
            keys=[(k.time,(k.value.x,k.value.y,k.value.z)) for k in p.data.translations.keys]
            for t in moments:check("values that PyFFI finds after the change","at",nifmove.value((False,keys),t,False),tuple(a+c*t for a,c in zip(nifmove.value(old,t,False),(3,0,-2))),.01)
            turns=[(k.time,nifmove._one((k.value.x,k.value.y,k.value.z,k.value.w))) for k in p.data.quaternion_keys] or [(0.0,nifmove._one((p.rotation.x,p.rotation.y,p.rotation.z,p.rotation.w)))]
            for t in moments:check("turnings that PyFFI finds beside it","turn",nifmove.value((False,turns),t,True),nifmove.value(lines[name]["turn"],t,True),.1)
    return {**out,"farthest":{k:round(v,5) for k,v in far.items()},"wrong":len(wrong),"first_wrong":wrong[:20]}
def given(files):
    out=[]
    for p in files:
        b=Path(p).read_bytes();e={"file":Path(p).name,"size":len(b),"head":b[:40].decode("latin-1").split("\n")[0]};out.append(e)
        try:e["pyffi"]=[type(x).__name__ for x in pyffi(b).blocks]
        except Exception as x:e["pyffi"]=repr(x)[:200]
        try:g,d=kf.to_glb(b);e["ours"]={k:v for k,v in d.items() if k!="note"}
        except ValueError as x:e["ours"]=str(x)
    return out
def main():
    import importlib.metadata as m
    r={"schema_version":1,"kind":"kf","tool":"PyFFI "+m.version("PyFFI"),"own":own(range(120)),"given":given(sys.argv[2:])};Path(sys.argv[1]).write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(r,indent=1));return 1 if r["own"]["wrong"] else 0
if __name__=="__main__":sys.exit(main())
