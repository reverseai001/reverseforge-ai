"""Pilot: skeletons, weights and movements of PhyreEngine against a second reader, ed8pkg2glb (MIT), which was written for games and has no part in this project.

    python scripts/pilot-phyre-bones.py ed8pkg2glb.py FOLDER [--out RESULT.json]

The owner allowed the program in one version, for this comparison only. So it is taken by its hash, and runs apart (scripts/apart.py): without network, rights, variables or other files.
No file of a game is used: the files are written by tests/phyre_files.py. This shows that two programs agree about the form, not that a file of Final Fantasy goes through."""
import argparse,json,struct,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/"scripts")]
import apart
from reverseforge import gltf,phyre_mesh
from tests.phyre_files import model,rig
from tests.test_phyre_mesh import cornered,edit,remade,taller
HASH="456940c0819cfcb2fc9ef3a09a5899dede87ce6b4b4e0fd93d291e19084d4fa3";COMMIT="c076d638e3f978afe2bb4de0a6f911f03b2afdfd"
WAYS=((0,),(1,),(2,),(3,),(4,),(5,),(6,),(1,4,2,6,3));FORMS=((2,0x13),(3,15),(3,0x13))
def files():
    """{name: (our file, the same changed through a .glb, the same with other points and keys)}"""
    out={}
    for w in WAYS:
        k="-".join(map(str,w))
        for name,more in (("apart",{}),("wide",{"wide":True,"form":(3,15)}),("strip",{"strip":True}),("plain",{"bones":False}),("beside",{"together":True,"form":(3,15)})):out[f"{k}.{name}"]=model(ways=w,paint=3,heads=True,**more)
        for i,form in enumerate(FORMS):out[f"{k}.rig{i}"]=rig(100*len(out)+i,ways=w,heads=True,form=form)
    return out
def bent(name,what,rows):
    if what=="POSITION":rows[1]=[x+.25 for x in rows[1]]
    elif what=="WEIGHTS_0":
        i,(j,k)=next((i,some[:2]) for i,x in enumerate(rows) if len(some:=[j for j,w in enumerate(x) if w>0])>1);all_=rows[i][j]+rows[i][k];rows[i][j]=.25*all_;rows[i][k]=.75*all_
    elif what=="translation":rows[:]=[[x+.125 for x in v] for v in rows]
    else:return None
    return rows
def changed(b):
    g=phyre_mesh.to_glb(b)[0];out={"changed":phyre_mesh.from_glb(b,edit(g,bent))[0]};m=phyre_mesh.Model(b);turned=[(0,(0,0,0,1)),(.3,(0,0,.6,.8)),(1.1,(0,0,-.6,.8)),(2,(0,0,0,1))]
    clip=phyre_mesh.clips(m.f)[0];one=next(t for t in clip.tracks if t.kind=="turn" and not t.step);return {**out,"anew":phyre_mesh.from_glb(b,remade(g,{"Board#0":cornered,"Pole#1":taller} if m.parts[0].name=="Board#0" else {},{(one.name,"rotation"):(False,turned)}))[0]}
def package(b,name=b"own.dae.phyre"):return struct.pack("<II",0,1)+struct.pack("<64s4I",name,len(b),len(b),88,0)+b
def mine(b):
    """What we read, in plain words: nothing of this comes from the .glb that we write."""
    m=phyre_mesh.Model(b);name=[x.text("m_name") for x in m.nodes];bodies=[]
    for p in m.parts:
        k=m.skeletons.get(p.mesh) if p.skin else None;held=[]
        for j,w in zip(p.joints,p.weights):
            h={}
            for a,x in zip(j,w):
                if x>0:n=k.names[p.bones[a]];h[n]=h.get(n,0)+x
            held.append(h)
        # A strip keeps its own order of points there, so triangles are held by what they join.
        bodies.append({"points":p.at,"normals":p.normals,"uv":p.uv,"faces":sorted(tuple(sorted(f)) for f in p.faces),"held":held,"bones":[k.names[i] for i in k.at] if k else [],"bind":[gltf.back(k.world[i]) for i in k.at] if k else []})
    return {"nodes":{n:(name[u] if u is not None else None,m.local[i]) for i,(n,u) in enumerate(zip(name,m.above))},"bodies":bodies,"curves":{(t.name,t.kind):(t.step,t.keys) for c in phyre_mesh.clips(m.f) for t in c.tracks}}
def theirs(b):
    d,column=gltf._open(b);nodes=d["nodes"];up={c:i for i,x in enumerate(nodes) for c in x.get("children",())};bodies=[];skin={x["mesh"]:d["skins"][x["skin"]] for x in nodes if "skin" in x};curves={};loose=0
    for i,m in enumerate(d["meshes"]):
        s=skin.get(i);bones=[nodes[j]["name"] for j in s["joints"]] if s else []
        for p in m["primitives"]:
            a=p["attributes"];x=[v for v in column(p["indices"])];x=[v[0] if isinstance(v,(tuple,list)) else v for v in x];faces=[x[j:j+3] for j in range(0,len(x),3)] if p["mode"]==4 else [x[j:j+3] for j in range(len(x)-2)];held=[]
            if "JOINTS_0" in a:
                w=column(a["WEIGHTS_0"]);acc=d["accessors"][a["WEIGHTS_0"]];one=255 if acc["componentType"]==5121 and not acc.get("normalized") and max(map(max,w))>1 else 1
                for j,v in zip(column(a["JOINTS_0"]),w):
                    h={}
                    for q,z in zip(j,v):
                        if z>0:h[bones[q]]=h.get(bones[q],0)+z/one
                    held.append(h)
            bodies.append({"points":column(a["POSITION"]),"normals":column(a["NORMAL"]),"uv":[x[:2] for x in column(a["TEXCOORD_0"])],"faces":sorted(tuple(sorted(f)) for f in faces if len(set(f))==3),"held":held,"bones":bones,"bind":column(s["inverseBindMatrices"]) if s else []})
    for a in d["animations"]:
        for c in a["channels"]:
            if "node" not in c["target"]:loose+=1;continue
            s=a["samplers"][c["sampler"]];t=column(s["input"]);curves[nodes[c["target"]["node"]]["name"],{"translation":"at","rotation":"turn","scale":"scale"}[c["target"]["path"]]]=(s["interpolation"]=="STEP",list(zip([x[0] if isinstance(x,(tuple,list)) else x for x in t],column(s["output"]))))
    return {"nodes":{x["name"]:(nodes[up[i]]["name"] if i in up else None,x["matrix"]) for i,x in enumerate(nodes)},"bodies":bodies,"curves":curves,"loose":loose}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("folder",type=Path);a.add_argument("--out",type=Path);a=a.parse_args();a.folder.mkdir(parents=True);count={};bad=[];far={};walls=[];rows=[]
    def seen(ok,what,file,*more,n=1):
        count[what]=count.get(what,0)+n
        if not ok:bad.append([what,file,*(str(x)[:300] for x in more)])
    def near(what,file,x,y,limit=2e-6):
        x,y=([v for r in z for v in r] for z in (x,y));d=max((abs(p-q)/max(1,abs(p)) for p,q in zip(x,y)),default=0);far[what]=max(far.get(what,0),d);return len(x)==len(y) and d<=limit
    todo=[(f"{name}.{how}",x) for name,b in files().items() for how,x in {"own":b,**changed(b)}.items()]
    def one(job):f,x=job;at=a.folder/f;at.mkdir();(at/"own.pkg").write_bytes(package(x));return apart.run(a.tool,HASH,at,"own.pkg")
    with ThreadPoolExecutor(3) as pool:
        for (f,x),(ended,said,held) in zip(todo,pool.map(one,todo)):
            at=a.folder/f;walls.append({k for k,v in held.items() if v});ok=ended==0 and (at/"own.glb").is_file();seen(ok,"read by the other program",f,said[-300:])
            if not ok:continue
            p,q=mine(x),theirs((at/"own.glb").read_bytes())
            # The comparison itself: the change that was asked for has to show in what the other program says.
            if f.endswith(".own"):first=q
            elif f.endswith(".changed"):seen(any(u["held"]!=v["held"] or not u["held"] and u["points"]!=v["points"] for u,v in zip(first["bodies"],q["bodies"])) and first["curves"]!=q["curves"],"a change is noticed",f)
            rows.append({"file":f,"nodes":len(p["nodes"]),"points":[len(z["points"]) for z in p["bodies"]],"bones":[len(z["bones"]) for z in p["bodies"]],"curves":len(p["curves"]),"keys":sum(len(k) for _,k in p["curves"].values())})
            seen({k:v[0] for k,v in p["nodes"].items()}=={k:v[0] for k,v in q["nodes"].items()},"nodes and what hangs on what",f,n=len(p["nodes"]))
            seen(p["nodes"].keys()==q["nodes"].keys() and near("places of nodes",f,[v[1] for v in p["nodes"].values()],[q["nodes"][k][1] for k in p["nodes"]]),"places of nodes",f,n=len(p["nodes"]));seen(len(p["bodies"])==len(q["bodies"]),"parts",f)
            for u,v in zip(p["bodies"],q["bodies"]):
                seen(u["bones"]==v["bones"],"bones of a skeleton, in order",f,u["bones"],v["bones"],n=len(u["bones"]));seen(near("matrices that bind bones",f,u["bind"],v["bind"],1e-5),"matrices that bind bones",f,n=len(u["bind"]));seen(u["faces"]==v["faces"],"triangles",f,u["faces"][:3],v["faces"][:3],n=len(u["faces"]))
                for k in ("points","normals","uv"):seen(near(k,f,u[k],v[k]),k,f,u[k][:2],v[k][:2],n=len(u[k]))
                same=len(u["held"])==len(v["held"]);wrong=[i for i,(g,h) in enumerate(zip(u["held"],v["held"])) if g.keys()!=h.keys() or any(abs(g[k]-h[k])>2e-6 for k in g)];seen(same and not wrong,"points held by the same bones with the same weight",f,wrong[:5],len(u["held"]),len(v["held"]),n=len(u["held"]))
            # A curve may move a bone that this file does not hold, as a movement beside its model does. The other program leaves it without a target.
            lost=[k for k in p["curves"] if k[0] not in p["nodes"]];seen(len(lost)==q["loose"],"curves of bones that are not in the file",f,lost,q["loose"],n=len(lost))
            for k in lost:del p["curves"][k]
            seen(p["curves"].keys()==q["curves"].keys(),"curves: of which bone, and what they move",f,sorted(p["curves"]),sorted(q["curves"]),n=len(p["curves"]))
            for k in p["curves"].keys()&q["curves"].keys():
                (s,x1),(t,y1)=p["curves"][k],q["curves"][k];seen(s==t,"curves: glide or jump",f,k);seen(near("moments",f,[[z] for z,_ in x1],[[z] for z,_ in y1]),"moments",f,k,n=len(x1));seen(near("values of keys",f,[z for _,z in x1],[z for _,z in y1],1e-5),"values of keys",f,k,x1[:2],y1[:2],n=len(x1))
    result={"schema_version":1,"kind":"phyre-bones","witness":f"ed8pkg2glb {COMMIT[:8]} (MIT)","witness_sha256":HASH,"ran":"apart, on the computer of the project: Landlock and seccomp, no network, no rights, no variables","walls_that_held":sorted(set.intersection(*walls)),"files":len(rows),"checked":sum(count.values()),"wrong":len(bad),"by_kind":count,"largest_difference":far,"first_wrong":bad[:10],"not_compared":["the pose at rest of a skeleton (m_defaultPose): the other program does not read it","textures and colors: see the other pilot"],"rows":rows,"scope":"Files of the tests. No file of a game was opened."}
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=1))
    if a.out:a.out.write_text(json.dumps(result,indent=1)+"\n",encoding="utf-8",newline="\n")
    return bool(bad)
if __name__=="__main__":sys.exit(main())
