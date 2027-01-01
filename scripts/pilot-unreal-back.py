"""Pilot: models of Unreal changed and put back, in a small container beside the ones of the game. Is what others read out of it what was asked for?

    python scripts/pilot-unreal-back.py UNREAL_MODELS.dll FOLDER [--oodle LIBRARY] [--retoc retoc] [--blender blender] [--out RESULT.json]     FOLDER: the one of pilot-unreal-models.py, after it ran; needs: numpy, pillow

Every model that can go back is changed twice as much as a person would: all its points move by a rule. One container carries all of them, and CUE4Parse (Apache-2.0) reads it with the
game in front of it: triangles, places, uv, normals and the size have to be the ones asked for. retoc (MIT) opens the container and checks the hash of each piece. Some models go through
Blender. And what the tool of Epic wrote for a patch of its own is written again here and compared byte by byte. Nobody has Unreal here: that a game shows it is no part of this."""
import argparse,json,math,os,shutil,struct,subprocess,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,inside,nif,rework,uemesh,uenames,ueskin,uesmall,uestore
def read(tool,folder,to,game,*more,oodle=None):
    r=subprocess.run(["dotnet",str(tool),str(folder),"--game",game,"--first","--out",str(to),*map(str,more)],capture_output=True,text=True,env={**os.environ,**({"REVERSEFORGE_OODLE":str(oodle.resolve())} if oodle else {})},timeout=900)
    if not (to/"models.json").is_file():raise SystemExit("the reader failed: "+(r.stderr or r.stdout)[-900:])
    return {x["path"]:x for x in json.loads((to/"models.json").read_text(encoding="utf-8"))["models"] if x["kind"] in ("StaticMesh","SkeletalMesh")}
def moved(b,rule):
    """The .glb with every point moved by a rule, and all else as it was. An accessor that several share is moved once."""
    d,data=uemesh._doc(b);done=set()
    for m in d["meshes"]:
        for p in m["primitives"]:
            i=p["attributes"]["POSITION"]
            if i in done:continue
            done.add(i);a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]];step=v.get("byteStride") or 12;off=v.get("byteOffset",0)+a.get("byteOffset",0)
            for k in range(a["count"]):struct.pack_into("<3f",data,off+k*step,*rule(struct.unpack_from("<3f",data,off+k*step)))
    n,=struct.unpack_from("<I",b,12);return b[:28+n]+bytes(data)
def places(b):m=gltf.read(b);return np.array([p for o in m for p in o["at"]]),np.array([p for o in m for p in o["uv"]]),np.array([p for o in m for p in o["normals"]]),[len(o["faces"]) for o in m]
def corners(b):
    """Every corner of every face in the order of the file: place, uv, normal."""
    out=[]
    for o in gltf.read(b):
        for f in o["faces"]:out.append([(*o["at"][i],*(o["uv"][i] if o["uv"] else (0,0)),*o["normals"][i]) for i in f])
    a=np.array(out).reshape(-1,3,8);return a
def agree(a,b):
    """How far two models are apart, corner by corner. The reader keeps the order of the faces."""
    a,b=corners(a),corners(b)
    if a.shape!=b.shape:return None
    size=max(1e-6,float(np.ptp(a[...,:3].reshape(-1,3),axis=0).max()));return {"places":float(np.abs(a[...,:3]-b[...,:3]).max()/size),"uv":float(np.abs(a[...,3:5]-b[...,3:5]).max()),"normals":float(np.abs(a[...,5:]-b[...,5:]).max())}
def tangents(parts):
    """How well tangents that are worked out here agree with the ones that Unreal wrote: the share within 10 degrees, and the share with the same side."""
    out=[]
    for end,s in uemesh.levels(parts)[:1]:
        t,bi=nif.tangents(s.at,s.uv,s.normals,s.faces);now=bytearray(parts[end]);s.put({i:{"tangent":t[i],"bi":bi[i],"normal":s.normals[i]} for i in s.twins},now);z=uemesh.Level(bytes(now),s.start);keep=[i for i in s.twins if any(s.tangents[i][:3])]
        if keep:out=[len(keep),sum(sum(a*b for a,b in zip(gltf._unit(s.tangents[i][:3]),gltf._unit(z.tangents[i][:3])))>math.cos(math.radians(10)) for i in keep),sum((s.sign[i]>0)==(z.sign[i]>0) for i in keep)]
    return out
def off(old,now):
    """How far the first level of an asset lies from what it was, as a share of its size: the farthest point, and the middle one of those that moved."""
    a,b=(np.array(uemesh.levels(x)[0][1].at) for x in (old,now));d=np.abs(a-b).max(1)/max(float(np.ptp(a,axis=0).max()),1e-9);return {"farthest":float(d.max()),"middle":float(np.median(d[d>0])) if (d>0).any() else 0}
def stands(b):
    """How the skeleton of a .glb stands: for the first bones, its own numbers, the matrix that takes a point of the model to the scene, and what box the points fill before it."""
    d,_=uemesh._doc(b);nodes=d["nodes"];out=[]
    for x in gltf.read(b):
        q=np.array(x["at"]);w=list(x["where"].items());out.append({"node":x["node"],"low":q.min(0).round(4).tolist(),"high":q.max(0).round(4).tolist(),"bones":len(w),"where":[[k,[round(v,4) for v in m]] for k,m in w[:3]]})
    return {"meshes":out,"animations":len(d.get("animations",[])),"skins":len(d.get("skins",[])),"nodes":[{k:n[k] for k in ("name","translation","rotation","scale","matrix","skin","mesh","children") if k in n} for n in nodes[:7]]}
def painted(b):
    """The .glb with the two strongest bones of a vertex changed for each other, at every vertex that has two."""
    d,data=uemesh._doc(b);done=set();n=0
    for m in d["meshes"]:
        for p in m["primitives"]:
            i=p["attributes"].get("WEIGHTS_0")
            if i is None or i in done:continue
            done.add(i);a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]];c,top={5126:("f",1),5121:("B",255),5123:("H",65535)}[a["componentType"]];step=v.get("byteStride") or struct.calcsize("<4"+c);off=v.get("byteOffset",0)+a.get("byteOffset",0)
            for k in range(a["count"]):
                w=list(struct.unpack_from("<4"+c,data,off+k*step));o=sorted(range(4),key=lambda q:-w[q])[:2]
                if w[o[1]]>0 and w[o[0]]-w[o[1]]>top/50:w[o[0]],w[o[1]]=w[o[1]],w[o[0]];struct.pack_into("<4"+c,data,off+k*step,*w);n+=1
    at,=struct.unpack_from("<I",b,12);return b[:28+at]+bytes(data),n
def holds(a,b):
    """The largest difference between the weights of two .glb, corner by corner."""
    rows=lambda g:[{k.rpartition("#")[0] or k:w for k,w in o["held"][i].items()} for o in gltf.read(g) for f in o["faces"] for i in f]
    a,b=rows(a),rows(b);return None if len(a)!=len(b) else max((abs(x.get(k,0)-y.get(k,0)) for x,y in zip(a,b) for k in {*x,*y}),default=0)
def every(tool,box,glbs,game,work,names,shared,oodle,retoc,blender,most=10**9):
    """All models of one container there and back."""
    work.mkdir(parents=True,exist_ok=True);t=time.monotonic();row={"models":len(glbs)};no=Counter();files={};want={};old={};said={};side=[0,0,0];pack=inside.PACKS["UTOC"](box);root=pack.about["mount"].removeprefix("../../../");rows={root+r["path"]:r for r in pack.rows};stay=0;odd=[];flags=[0,0]
    for name,(x,glb) in list(glbs.items())[:most]:
        parts={"."+e:b"".join(pack.pieces(rows[name[:-6]+e])) for e in ("uasset","ubulk") if name[:-6]+e in rows};b=glb.read_bytes();mine=any(map(uemesh.nanite,parts.values()));flags[0]+=mine;flags[1]+=mine==bool(x["about"].get("nanite"))
        if mine:no["Nanite"]+=1;continue
        bones=x["about"].get("bones");b=ueskin.named(b,bones) if bones else b;n=uemesh.number(b,parts)
        if n is None:
            no["not every vertex was found"]+=1
            if len(odd)<12:odd.append({"path":name,"vertices":len(places(b)[0]),"unreal":x["about"]["levels"][:3],"levels_here":[(s.count,len(s.faces)) for _,s in uemesh.levels(parts)],"lists":sum(len(uemesh._LIST.findall(q)) for q in parts.values())})
            continue
        try:now,r=uemesh.put(parts,n)
        except ValueError as e:
            no["unchanged: "+str(e)[:90]]+=1
            if len(odd)<12:odd.append({"path":name,"unreal":x["about"]["levels"][:3],"levels_here":[(s.count,len(s.twins),len(s.faces)) for _,s in uemesh.levels(parts)],"glb":[len(o["faces"]) for o in gltf.read(n)]})
            continue
        stay+=now==parts and r["state"]=="the same";q=places(b)[0];mid=(q.max(0)+q.min(0))/2;size=np.ptp(q,axis=0);k=tangents(parts)
        if k:side=[a+c for a,c in zip(side,k)]
        # wider to the side, and bent upwards the farther out a point is
        rule=lambda p,mid=mid,size=size:(p[0]+(p[0]-mid[0])*.1,p[1]+.2*max(size)*((p[0]-mid[0])/max(size[0],1e-6))**2,p[2])
        new=moved(n,rule)
        if bones:
            skin=row.setdefault("weights",{"models":0,"vertices":0,"as_cue4parse_reads_them":0,"farthest":0,"more_than_four":0,"vertices_changed":0,"odd":[]})
            try:z=ueskin.agree(n,parts);new,k=painted(new);skin["models"]+=1;skin["vertices"]+=z["vertices"];skin["as_cue4parse_reads_them"]+=z["as_here"];skin["more_than_four"]+=z["more_than_four"];skin["farthest"]=max(skin["farthest"],z["farthest"]);skin["vertices_changed"]+=k
            except ValueError as e:skin["odd"].append([name,str(e)])
        try:now,r=uemesh.put(parts,new)
        except ValueError as e:no[str(e)[:120]]+=1;continue
        said[name]=r;want[name]=new;old[name]=parts;files.update({name[:-6]+k[1:]:v for k,v in now.items() if v!=parts[k]})
    row.update(numbered=len(want),not_possible=dict(no),odd=odd,nanite_here=flags[0],nanite_as_cue4parse_says=flags[1],same_bytes_when_nothing_changed=stay,tangents={"vertices":side[0],"within_10_degrees":side[1],"same_side":side[2]},vertices_moved=sum(r.get("moved",0) for r in said.values()),size_not_found=sum("note" in r for r in said.values()),with_other_levels=sum("other_levels" in r for r in said.values()),seconds_change=round(time.monotonic()-t,1))
    if not files:return row
    def change(name):
        """Where the bytes of an asset differ now, by the lists of each level."""
        out={}
        for k,was in old[name].items():
            now=files.get(name[:-6]+k[1:])
            if now is None:continue
            at=np.nonzero(np.frombuffer(was,"u1")!=np.frombuffer(now,"u1"))[0];lists=[(s.start,s.map+s.step*s.count) for e,s in uemesh.levels(old[name]) if e==k];loose=[int(i) for i in at if not any(a<=i<b for a,b in lists)];out[k]={"size":len(was),"lists":lists,"differ":len(at),"outside":loose[:60],"was":was[min(loose):min(loose)+64].hex() if loose else "","now":now[min(loose):min(loose)+64].hex() if loose else ""}
        return out
    t=time.monotonic();paks=box.parent;out=paks/"own_change_P.utoc"
    for p in uesmall.beside(out):p.unlink(missing_ok=True)
    row["written"]=uesmall.make(box,out,{n.removeprefix(root):b for n,b in files.items()});row["seconds_write"]=round(time.monotonic()-t,1);more=[*(["--mappings",names] if names else []),*(["--global",shared] if shared else [])]
    for how,extra in (("the_container_alone",["--container",out]),("as_the_game_would_pick",[])):
        got=read(tool,paks,work/how,game,*more,*extra,oodle=oodle);far=[];bad=[];boxes=both=0
        for name,b in want.items():
            x=got.get(name);f=[work/how/n for n in (x or {}).get("files",[]) if n.endswith(".glb")]
            if not f:bad.append({"path":name,"why":(x or {}).get("error","not there"),"notes":(x or {}).get("notes"),"changed":change(name)});continue
            d=agree(f[0].read_bytes(),b)
            if d is None or d["places"]>1e-4 or d["uv"]>2e-3 or d["normals"]>.02:bad.append({"path":name,"off":d});continue
            if x["about"].get("bones"):row["weights"].setdefault("read_again_"+how,[]).append(holds(f[0].read_bytes(),b))
            far.append(d);q=places(b)[0]
            inside_=[]
            for y in ("bounds","extended"):
                if x["about"].get(y):o,e=(np.array([x["about"][y][k][i]/100 for i in (0,2,1)]) for k in ("origin","extent"));inside_.append(bool((q.min(0)>=o-e-1e-3*max(e)).all() and (q.max(0)<=o+e+1e-3*max(e)).all()))
            boxes+=bool(inside_) and all(inside_);both+=len(inside_)==2
        row[how]={"read":len(got),"as_asked":len(far),"inside_the_new_size":boxes,"with_a_second_size":both,"not_as_asked":bad[:10],"largest_difference":{k:max((d[k] for d in far),default=None) for k in ("places","uv","normals")}}
    if retoc:
        a=subprocess.run([retoc,"verify",str(out)],capture_output=True,text=True);c=subprocess.run([retoc,"list",str(out),"--path"],capture_output=True,text=True,encoding="utf-8");row["retoc"]={"verify":(a.stdout+a.stderr).strip()[-200:],"ended":a.returncode,"lists":sum(n in c.stdout for n in files),"of":len(files),"said":c.stderr[-300:]}
        # what the engine has to know before it opens a package, as retoc reads it out of both containers
        known=[{x[:x.index("ExportBundleData")].split()[-1]:x[x.index("StoreEntry"):] for x in subprocess.run([retoc,"list",str(q),"--store"],capture_output=True,text=True,encoding="utf-8").stdout.splitlines() if "ExportBundleData" in x and "StoreEntry" in x} for q in (out,box)];row["retoc"]["packages"]=len(known[0]);row["retoc"]["packages_it_reads_in_the_game"]=len(known[1]);row["retoc"]["same_needs_as_in_the_game"]=sum(known[1].get(k)==v for k,v in known[0].items());row["retoc"]["other_needs"]=[{"package":k,"here":v[:600],"in_the_game":(known[1].get(k) or "")[:600]} for k,v in known[0].items() if known[1].get(k)!=v][:3]
    if blender:
        pick=[n for n in want if len(want[n])<4_000_000][:40];(work/"b").mkdir(exist_ok=True);jobs=[];src=[]
        for i,n in enumerate(pick):a=work/f"b/{i}.glb";x=glbs[n][0]["about"].get("bones");a.write_bytes(uemesh.number(ueskin.named(glbs[n][1].read_bytes(),x) if x else glbs[n][1].read_bytes(),old[n]));jobs+=[{"in":str(a),"out":str(work/f"b/{i}-{do}.glb"),"do":do} for do in ("nothing","move")]
        job=work/"job.json";job.write_text(json.dumps(jobs));subprocess.run([blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(job)],capture_output=True,timeout=900);c=Counter();why=Counter();odd=[]
        for i,n in enumerate(pick):
            for do in ("nothing","move"):
                p=work/f"b/{i}-{do}.glb"
                if not p.is_file():c["not written by Blender"]+=1;continue
                try:now,r=uemesh.put(old[n],p.read_bytes());c[f"{do}: {r['state']}"]+=1
                except ValueError as e:c[do+": refused"]+=1;why[str(e)[:160]]+=1
                else:
                    if do=="nothing" and r["state"]!="the same" and len(odd)<8:odd.append({"path":n,**r,"off":off(old[n],now),"bones":[len(x["where"]) for x in gltf.read(p.read_bytes())],**({"stood":stands((work/f"b/{i}.glb").read_bytes()),"stands":stands(p.read_bytes())} if off(old[n],now)["farthest"]>1e-3 else {})})
        row["blender"]={"models":len(pick),**c,"why":dict(why),"odd":odd}
    for p in uesmall.beside(out):p.unlink()
    row["_can"]=[*want];return row
def epic(fix):
    """The patch that the tool of Epic made, made again: the same package from the same game."""
    out=[]
    for e in ("UE5_8","UE6_0"):
        d=fix/e/"Patch/IoStore";theirs=uestore.Pack(d/"CUE4ParseFixtures-PatchBase_0_P.utoc");k=next(r for r in theirs.rows if r["path"].startswith("(no name)"));want=b"".join(theirs.pieces(k));base=uestore.Pack(d/"CUE4ParseFixtures-PatchBase.utoc");h=uesmall._Header(b"".join(base.pieces(next(r for r in base.rows if r["path"].startswith("(no name)")))))
        mine=h.small(struct.unpack_from("<Q",want,8)[0],[struct.unpack_from("<Q",theirs.ids,12*next(r["piece"] for r in theirs.rows if r is not k))[0]]);out.append({"engine":e,"bytes":len(want),"same":mine==want})
    return out
def siege(o):
    """A game of Unreal 5.0, whose enemies have bones. Its program is not public: the list of properties is the one of the excavator (5.1) without what came after 5.0."""
    box=next((o.folder/"Chuchocoronel__Origami-Siege").rglob("OrigamiSiege-Windows.utoc"));names=o.folder/"fitted-5.0.usmap";names.write_bytes(uenames.fitted((o.folder/"found.usmap").read_bytes(),"5.1","5.0"));to=o.folder/"back/siege";to.mkdir(parents=True)
    x=read(o.tool,box.parent,to/"first","GAME_UE5_0","--mappings",names,oodle=o.oodle);glbs={k:(r,to/"first"/next(f for f in r["files"] if f.endswith(".glb"))) for k,r in x.items() if any(f.endswith(".glb") for f in r["files"])}
    end={"models_of_the_game":len(x)}
    for part,some in (("with_bones",True),("without_bones",False)):
        g={k:v for k,v in glbs.items() if bool(v[0]["about"].get("bones"))==some};end[part]={"bones":[len(r["about"]["bones"]) for r,_ in g.values()] if some else None,**(every(o.tool,box,g,"GAME_UE5_0",to/part,names,None,o.oodle,o.retoc,o.blender) if g else {"models":0})};end[part].pop("_can",None)
    print(json.dumps({"siege":end}),flush=True);return end
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("folder",type=Path);a.add_argument("--oodle",type=Path);a.add_argument("--retoc");a.add_argument("--blender");a.add_argument("--siege",action="store_true",help="only the game whose models have bones");a.add_argument("--out",type=Path,default=Path("pilot-unreal-back.json"));o=a.parse_args();o.folder=o.folder.resolve()
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    if o.siege:o.out.write_text(json.dumps(siege(o),indent=1)+"\n",encoding="utf-8",newline="\n");return
    os.environ.update(REVERSEFORGE_HOME=str(o.folder/"home"),REVERSEFORGE_UNREAL_MODELS=str(o.tool.resolve()));fix=o.folder/"FabianFG__CUE4Parse/CUE4Parse.Tests/Fixtures";end={"as_the_tool_of_epic":epic(fix)}
    for e in ("UE5_8","UE6_0"):
        paks=o.folder/"back"/e;paks.mkdir(parents=True,exist_ok=True);here=fix/e/"IoStore/Tagged/Uncompressed"
        for f in here.iterdir():shutil.copy(f,paks/f.name)
        shared=fix/e/"IoStore/Tagged/global.utoc";box=next(paks.glob("*-Windows.utoc"));x=read(o.tool,paks,o.folder/"back"/(e+"-first"),"GAME_"+e,"--global",shared);glbs={n:(r,o.folder/"back"/(e+"-first")/next(f for f in r["files"] if f.endswith(".glb"))) for n,r in x.items() if any(f.endswith(".glb") for f in r["files"])}
        end[e]=every(o.tool,box,glbs,"GAME_"+e,o.folder/"back"/(e+"-out"),None,shared,None,o.retoc,o.blender);print(json.dumps({e:{k:v for k,v in end[e].items() if k!="_can"}}),flush=True)
    box=o.folder/"game/AutonomousExcavator/Content/Paks/AutonomousExcavator-Windows.utoc";names=o.folder/"found.usmap"
    x=read(o.tool,box.parent,o.folder/"back/dig-first","GAME_UE5_1","--mappings",names,oodle=o.oodle);glbs={n:(r,o.folder/"back/dig-first"/next(f for f in r["files"] if f.endswith(".glb"))) for n,r in x.items() if any(f.endswith(".glb") for f in r["files"])}
    end["excavator"]=every(o.tool,box,glbs,"GAME_UE5_1",o.folder/"back/dig-out",names,None,o.oodle,o.retoc,o.blender);print(json.dumps({"excavator":{k:v for k,v in end["excavator"].items() if k!="_can"}}),flush=True)
    end["siege"]=siege(o)
    box=o.folder/"game/AutonomousExcavator/Content/Paks/AutonomousExcavator-Windows.utoc"
    # the way of a person: take a model and a texture, change them, one small container, its receipt
    to=o.folder/"back/person";to.mkdir();t=time.monotonic();m=next(n for n in end["excavator"]["_can"] if "Bucket" in n);tex=None
    a=rework.picture(box,m,to,"glb",authorized=True);p=Path(a["path"]);q=places(p.read_bytes())[0].max(0);p.write_bytes(moved(p.read_bytes(),lambda v:(v[0],v[1]*1.2,v[2])));put={m:p}
    for r in inside.PACKS["UTOC"](box).rows:
        if "/T_" in r["path"] and r["path"].endswith(".uasset"):
            try:tex=rework.picture(box,r["path"],to,"png",authorized=True)
            except ValueError:continue
            from PIL import Image,ImageOps
            f=Path(tex["path"]);i=Image.open(f).convert("RGB");i.load();ImageOps.invert(i).save(f);put[r["path"]]=f;break
    out=box.parent/"Meu_mod_P.utoc";r=rework.patch(box,out,put,authorized=True);back=rework.again(r["receipt"],box);again=read(o.tool,box.parent,to/"read","GAME_UE5_1","--mappings",names,"--exact",m,oodle=o.oodle)[m];h=places((to/"read"/again["files"][0]).read_bytes())[0].max(0)
    end["a_person"]={"model":m,"goes_back":a["goes_back"],"texture":tex and {k:tex[k] for k in ("from","format","width","height")},"changed":[{k:x[k] for k in ("path","what")} for x in r["changed"]],"said":r["changed"][0].get("model"),"receipt":{k:v for k,v in back.items() if k!="files"},"files":all(back["files"].values()),"height_before":float(q[1]),"height_read_by_cue4parse":float(h[1]),"seconds":round(time.monotonic()-t,1)}
    for x in end.values():
        if isinstance(x,dict):x.pop("_can",None)
    o.out.write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps({k:end[k] for k in ("as_the_tool_of_epic","a_person")},indent=1))
if __name__=="__main__":main()
