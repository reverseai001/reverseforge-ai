"""Pilot: bundles of Unity from public mods through UnityPy (MIT), a program of others: what lies in them, a texture changed, and what else changed with it.

    python scripts/pilot-unity.py FOLDER [--out RESULT.json] [--tool] [--witness AssetStudioModCLI]     needs: pip install UnityPy==1.25.0 numpy Pillow

Without --tool the bundles go through the engine (reverseforge/unity.py), and UnityPy with its own decoder looks at what came out. The witness, AssetStudio (MIT), opens the
written bundles as a program that has no part in the writing: every picture that it takes out is held against the one that the engine sees. With --tool it is UnityPy alone:

The bundles are fetched into FOLDER by the hash of their bytes (benchmarks/unity.json). For each one: every object is counted by its kind, textures become pictures, meshes
become .obj. Then one texture gets a known mark, the bundle is written again and opened again. The bytes of every other object have to be the same, and the mark has to be there.
No engine opens the result here: that needs Unity itself."""
import argparse,hashlib,json,os,sys,time,urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def get(folder,part="0/1",of="unity"):
    """part: 1/3 is every third bundle from the second on, by size, so that several machines share the work."""
    out=[];i,n=map(int,part.split("/"))
    for s in sorted(json.loads((ROOT/f"benchmarks/{of}.json").read_text(encoding="utf-8"))["samples"],key=lambda s:-s["size"])[i::n]:
        p=fetch(folder,s["repo"],s);out.append((s,p))
        if "poses" in s:fetch(folder,s["repo"],s["poses"])
    return out
def fetch(folder,repo,s):
        p=folder/s["git_blob"]
        if not p.is_file():
            q=urllib.request.Request(f"https://api.github.com/repos/{repo}/git/blobs/{s['git_blob']}",headers={"Accept":"application/vnd.github.raw+json",**({"Authorization":"Bearer "+os.environ["GITHUB_TOKEN"]} if os.environ.get("GITHUB_TOKEN") else {})})
            with urllib.request.urlopen(q,timeout=120) as r:b=r.read(s["size"]+1)
            if len(b)!=s["size"] or hashlib.sha1(b"blob %d\0"%len(b)+b).hexdigest()!=s["git_blob"]:raise SystemExit(repo+": not the bytes that the list names")
            p.write_bytes(b)
        return p
def raw(env):return {(o.assets_file.name,o.path_id):(o.type.name,hashlib.sha256(o.get_raw_data()).hexdigest()) for o in env.objects}
def one(s,p):
    import UnityPy
    from PIL import ImageDraw
    t=time.monotonic();b=p.read_bytes();row={"repo":s["repo"],"file":s["path"].rsplit("/",1)[-1],"license":s["license"],"size":len(b),"starts_with":b[:7].decode("latin-1")};env=UnityPy.load(b);objects=list(env.objects);row["unity"]=sorted({str(o.assets_file.unity_version) for o in objects});row["objects"]=dict(Counter(o.type.name for o in objects).most_common());row["named"]=len(env.container)
    done=Counter();why=Counter();textures=[]
    for o in objects:
        k=o.type.name
        if k not in ("Texture2D","Mesh"):continue
        try:
            d=o.read()
            if k=="Mesh":x=d.export();done[k]+=bool(x) and x.count("\nv ")>0;why["a mesh without points"]+=not x
            else:
                i=d.image;done[k]+=i.size==(d.m_Width,d.m_Height) and i.size[0]>0
                if i.size[0]>15 and i.size[1]>15:textures.append((i.size[0]*i.size[1],o.path_id,o.assets_file.name,str(d.m_TextureFormat).split(".")[-1],d.m_MipCount))
        except Exception as e:why[f"{k}: {type(e).__name__}: {str(e)[:120]}"]+=1
    row["read"]=dict(done);row["not_read"]={k:v for k,v in why.items() if v};row["formats"]=dict(Counter(x[3] for x in textures))
    before=raw(env);row["untouched_round_trip"]=raw(UnityPy.load(env.file.save(packer="original")))==before
    if textures:
        _,ident,name,form,mips=max(textures);env=UnityPy.load(b);o=next(o for o in env.objects if (o.assets_file.name,o.path_id)==(name,ident));d=o.read();im=d.image.convert("RGBA");w,h=im.size;box=(w//4//4*4,h//4//4*4,w//2//4*4,h//2//4*4);ImageDraw.Draw(im).rectangle((box[0],box[1],box[2]-1,box[3]-1),fill=(255,0,0,255));c={"format":form,"levels":mips,"size":[w,h]};row["changed"]=c
        try:d.set_image(im,target_format=d.m_TextureFormat,mipmap_count=mips);d.save();new=env.file.save(packer="original")
        except Exception as e:c["error"]=f"{type(e).__name__}: {str(e)[:200]}";row["seconds"]=round(time.monotonic()-t,2);return row
        env=UnityPy.load(new);after=raw(env);d=next(o for o in env.objects if (o.assets_file.name,o.path_id)==(name,ident)).read();got=d.image.convert("RGB");x=got.getpixel(((box[0]+box[2])//2,(box[1]+box[3])//2));c.update({"new_bytes":len(new),"format_after":str(d.m_TextureFormat).split(".")[-1],"levels_after":d.m_MipCount,"size_after":list(got.size),"mark_there":x[0]>200 and max(x[1:])<60,"other_objects_changed":sum(after.get(k)!=v for k,v in before.items() if k!=(name,ident)),"objects_lost":len(before.keys()-after.keys()),"objects_new":len(after.keys()-before.keys())})
        old=im.convert("RGB");c["mean_difference_outside_the_mark"]=round(sum(abs(p-q) for y in range(0,h,7) for z in range(0,w,7) if not (box[0]-4<=z<box[2]+4 and box[1]-4<=y<box[3]+4) for p,q in zip(old.getpixel((z,y)),got.getpixel((z,y))))/max(1,sum(3 for y in range(0,h,7) for z in range(0,w,7) if not (box[0]-4<=z<box[2]+4 and box[1]-4<=y<box[3]+4))),2)
    row["seconds"]=round(time.monotonic()-t,2);return row
def witness(program,out,work,texture):
    """(pictures that the other program took out of a written bundle, how far the farthest one is from the engine's, the same for the changed one)"""
    import re,subprocess
    import numpy as np
    from PIL import Image
    from reverseforge import dds,unity
    to=work/(out.name+"-seen");r=subprocess.run([program,str(out),"-t","tex2d","-g","none","-f","assetName_pathID","-o",str(to),"--log-level","warning"],capture_output=True,text=True,timeout=300);k=unity.Pack(out);far=[];own=None;turned=0;ids={o.path_id:n for n,o in k.objects.items()};rows={x["path"]:x for x in k.rows}
    for f in to.rglob("*.png"):
        n=ids[int(re.search(r"@(-?\d+)\.png$",f.name)[1])];x=rows[n];a=dds.decode(dds.parse(b"".join(k.pieces(x))))[::-1].astype(int);b=np.asarray(Image.open(f).convert("RGBA")).astype(int);c={26:slice(1),63:slice(1),27:slice(2),3:slice(3),1:slice(3,4)}.get(x["form"],slice(4))
        if swapped:=x.get("normals")=="green and alpha":a=a[...,[3,1]];b=b[...,:2];c=slice(2)  # AssetStudio shows x where it belongs, in red
        d=int(abs(a[...,c]-b[...,c]).max()) if a.shape==b.shape else 999;turned+=swapped;far.append(d);own=d if n==texture else own
    return {"pictures":len(far),"of":sum(not x["problem"] for x in k.rows if x["path"].startswith("Texture2D/")),"farthest":max(far,default=None),"the_changed_one":own,"normal_maps_with_x_in_alpha":turned,**({"said":(r.stdout+r.stderr)[-300:]} if not far else {})}
def ours(s,p,work,program=None):
    """Every texture as the engine gives it against what UnityPy shows; then one with a mark and one twice as large put in by the engine, looked at by UnityPy."""
    import UnityPy
    import numpy as np
    from PIL import Image,ImageDraw
    from reverseforge import dds,rework,unity
    t=time.monotonic();row={"repo":s["repo"],"file":s["path"].rsplit("/",1)[-1],"license":s["license"],"size":p.stat().st_size};k=unity.Pack(p);row["unity"]=k.version;row["objects"]=len(k.rows);tex=[r for r in k.rows if r["path"].startswith("Texture2D/")]
    row["textures"]=len(tex);row["not_read"]=dict(Counter(r["problem"] for r in tex if r["problem"]));row["only_read"]=sum(bool(r.get("fixed")) for r in tex);row["used_by_sprites"]=sum("same_size" in r for r in tex);row["normal_maps"]=dict(Counter(r["normals"] for r in tex if r.get("normals")));row["purposes"]=dict(Counter("+".join(sorted(map(str,u))) for u,_ in k.uses().values()))
    flat=lambda b:dds.decode(dds.parse(b))[::-1];worst=[]
    for r in tex:
        if r["problem"]:continue
        a=flat(b"".join(k.pieces(r)));b=np.asarray(k.objects[r["path"]].read().image.convert("RGBA"));n={26:slice(1),63:slice(1),27:slice(2),3:slice(3),1:slice(3,4)}.get(r["form"],slice(4));worst.append(int(abs(a[...,n].astype(int)-b[...,n]).max()) if a.shape==b.shape else 999)
    row["farthest_from_the_picture_of_unitypy"]=max(worst,default=None);row["textures_equal"]=sum(x==0 for x in worst);row["textures_compared"]=len(worst);can=[r for r in tex if not r["problem"] and not r.get("fixed") and r["form"] not in (1,63) and r["size"]>1000];row["changes"]=[]
    def look(out,r,what):
        env=UnityPy.load(out.read_bytes());o=k.objects[r["path"]];d=next(x for x in env.objects if (x.assets_file.name,x.path_id)==(o.assets_file.name,o.path_id)).read();return d,{"what":what,"format":str(getattr(d.m_TextureFormat,"name",d.m_TextureFormat)),"size":[d.m_Width,d.m_Height],"levels":d.m_MipCount}
    for what in ("marked","larger"):
        some=[r for r in can if what=="marked" or not r.get("same_size") and r["size"]<800_000]
        if not some:continue
        r=max(some,key=lambda r:r["size"]);o=k.objects[r["path"]].read();im=o.image.convert("RGBA");w,h=im.size;out=work/(s["git_blob"][:10]+"-"+what);png=out.with_suffix(".png")
        if w%4 or h%4:row["changes"].append({"what":what,"left_out":"its size is no multiple of 4"});continue
        try:
            if what=="marked":ImageDraw.Draw(im).rectangle((0,0,w-1,h//4//4*4-1),fill=(255,0,0,255));im.save(png);use="data"
            else:im=im.resize((2*w,2*h));im.save(png);use="data"
            d=rework.edit(p,out,{r["path"]:png},use=use,authorized=True);x,c=look(out,r,what);got=np.asarray(x.image.convert("RGBA")).astype(int);want=np.asarray(im).astype(int);c.update({"levels_before":o.m_MipCount,"checked_by_the_engine":d["checks"]["files"],"mean_difference":round(float(abs(got[...,:3]-want[...,:3]).mean()),2)})
            if program:c["assetstudio"]=witness(program,out,work,r["path"])
            if what=="marked":c["mark_on_top"]=bool(got[h//8,w//2,0]>240 and got[h//8,w//2,1:3].max()<16)
        except ValueError as e:c={"what":what,"refused":str(e)[:300]}
        row["changes"].append(c)
    row["seconds"]=round(time.monotonic()-t,2);return row
def unpacked(m,h):
    """A mesh that Unity kept in the packed form: the largest difference from what UnityPy unpacks by itself, list by list. None where only one of both has the list."""
    far=lambda a,b:None if len(a or ())!=len(b or ()) else max((abs(x-y) for p,q in zip(a or (),b or ()) for x,y in zip(p,q)),default=0);side=lambda v:[(-x,*r) for x,*r in v or ()]
    return {"vertices":m.count,"bones":len(m.d.m_BindPose or ()),"places":far(m.at,side(h.m_Vertices)),"normals":far(m.normals,side(h.m_Normals)),"tangents":far(m._column("tangent"),h.m_Tangents),"uv":far(m.uv,[(u,1-v) for u,v,*_ in h.m_UV0 or ()]),"colors_of_255":far(m.colors,[tuple(255*x for x in c) for c in h.m_Colors or ()]),"faces":[tuple(reversed(f)) for t in h.get_triangles() for f in t]==m.faces,"lists":sorted(m.places)+sorted(f"channel {i}" for i in m.more)}
def meshes(s,p,work,program,blender):
    """Every mesh to .glb and back untouched; what UnityPy reads of it against what the engine reads; and a few through Blender, put in by the engine and read by AssetStudio."""
    import math,re,subprocess
    from UnityPy.helpers.MeshHelper import MeshHandler
    from reverseforge import gltf,nif,repack,unity,unity_mesh
    k=unity.Pack(p);rows=[r for r in k.rows if r["path"].startswith("Mesh/")];out={"meshes":len(rows),"read":0,"untouched_same_bytes":0,"as_unitypy":0,"vertices":0,"streamed":0,"skins":0,"several_parts":0,"further_channels":0};no=Counter();good=[];few=[];front=sides=turned=0
    for r in rows:
        try:g,d=unity_mesh.to_glb(k,r);m=unity_mesh._open(k,r)
        except ValueError as e:no[str(e)]+=1;continue
        out["read"]+=1;out["vertices"]+=m.count;out["streamed"]+=bool(m.d.m_StreamData and m.d.m_StreamData.path);out["skins"]+=bool(m.d.m_BindPose);out["several_parts"]+=len(m.parts)>1;out["further_channels"]+=bool(m.more)
        try:b,said=unity_mesh.from_glb(k,r,g);out["untouched_same_bytes"]+=said["state"]=="the same" and b==b"".join(k.pieces(r))
        except ValueError as e:no["back: "+str(e)]+=1
        h=MeshHandler(k.objects[r["path"]].read()) if not (m.d.m_StreamData and m.d.m_StreamData.path) else None
        if h:h.process();z=unpacked(m,h) if m.packed else None;same=z["places"] is not None and z["places"]<1e-5 and z["faces"] if z else [(-x,y,z) for x,y,z,*_ in h.m_Vertices]==m.at and [tuple(reversed(f)) for t in h.get_triangles() for f in t]==m.faces;out["as_unitypy"]+=same;out.setdefault("packed",[]).append({"name":r["path"],**z}) if z else None
        for f in m.faces[:400]:
            a,b,c=(m.at[i] for i in f);u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)];n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            if m.normals and math.hypot(*n)>1e-9:front+=sum(x*y for x,y in zip(n,[sum(m.normals[i][j] for i in f) for j in range(3)]))>0;turned+=1
        if m.tangents and m.uv and m.normals:
            t=nif.tangents(m.at,m.uv,[gltf._unit(x) for x in m.normals],m.faces);old=m._column("tangent")
            for i in range(0,m.count,7):
                n=gltf._unit(m.normals[i]);a=t[1][i];c=(n[1]*a[2]-n[2]*a[1],n[2]*a[0]-n[0]*a[2],n[0]*a[1]-n[1]*a[0]);w=-1 if sum(x*y for x,y in zip(c,t[0][i]))<0 else 1;sides+=1;out["tangents_as_kept"]=out.get("tangents_as_kept",0)+(w==(1 if old[i][3]>0 else -1) and sum(x*y for x,y in zip((-old[i][0],old[i][1],old[i][2]),a))>.7)
        if m.count<20000:good.append((m.count,r,g));few.append(good[-1]) if m.packed else None
    if turned:out["faces_that_look_where_their_normals_look"]=round(front/turned,4)
    if sides:out["tangents_as_kept"]=round(out["tangents_as_kept"]/sides,4);out["tangents_looked_at"]=sides
    out["not_read"]=dict(no);good.sort(key=lambda x:-x[0]);good=good[::max(1,len(good)//6)][:6];good+=[x for x in few[:4] if x not in good]
    if not good or not blender:return out
    jobs=[];w=work/(s["git_blob"][:10]+"-m");w.mkdir()
    for i,(_,r,g) in enumerate(good):
        (w/f"{i}.glb").write_bytes(g);jobs+=[{"in":str(w/f"{i}.glb"),"out":str(w/f"{i}-{do}.glb"),"do":do} for do in ("nothing","move","more")]
    (w/"job.json").write_text(json.dumps(jobs));subprocess.run([blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(w/"job.json")],capture_output=True,timeout=600);seen=json.loads((w/"job.json.out.json").read_text());out["blender"]=seen["blender"];out["through_blender"]=[];new={}
    for j,x in zip(jobs,seen["rows"]):
        i=int(Path(j["in"]).stem);r=good[i][1];e={"vertices":good[i][0],"do":j["do"]};out["through_blender"].append(e)
        if x.get("error"):e["blender_error"]=x["error"];continue
        try:b,said=unity_mesh.from_glb(k,r,Path(j["out"]).read_bytes())
        except ValueError as err:e["refused"]=str(err)[:200];continue
        e.update({q:said[q] for q in ("state","moved","normals","uv","colors") if q in said});m=unity_mesh._open(k,r)
        if j["do"]=="move":
            z=[q[1] for q in m.at];lo,hi=min(z),max(z);up=(hi-lo)/10 or 1;new[r["path"]]=b;q=unity.Pack.of(k_with(k,p,{r["path"]:b}));n=unity_mesh._open(q,next(x for x in q.rows if x["path"]==r["path"]));e["farthest_from_the_right_place"]=max(math.dist(a,(c[0],c[1]+(up if c[1]>(lo+hi)/2 else 0),c[2])) for a,c in zip(n.at,m.at));e["size"]=hi-lo
    if new:
        dest=w/"moved.bundle";out["put_in"]=repack.change(p,dest,new)["changed"]
        if program:
            to=w/"seen";subprocess.run([program,str(dest),"-t","mesh","-g","none","-f","assetName_pathID","-o",str(to),"--log-level","warning"],capture_output=True,timeout=300);q=unity.Pack(dest);ids={o.path_id:n for n,o in q.objects.items()};far=[]
            for f in to.rglob("*.obj"):
                n=ids[int(re.search(r"@(-?\d+)\.obj$",f.name)[1])]
                if n not in new:continue
                at=[tuple(map(float,l.split()[1:4])) for l in f.read_text().splitlines() if l.startswith("v ")];mine=unity_mesh._open(q,next(x for x in q.rows if x["path"]==n)).at;far.append(max(math.dist(a,b) for a,b in zip(at,mine)) if len(at)==len(mine) else 1e9)
            out["assetstudio_saw"]=len(far);out["assetstudio_farthest"]=max(far,default=None)
    return out
def _holds(m,i,name=None):
    """{bone: weight} of one vertex, as the engine reads it."""
    out={}
    for j,w in zip(m.joints[i],m.weights[i]):
        if w>0:q=m.names[j] if name is None else name[j];out[q]=out.get(q,0)+w
    t=sum(out.values());return {q:w/t for q,w in out.items()} if t>0 else {}
def _apart(a,b):return max((abs(a.get(q,0)-b.get(q,0)) for q in a.keys()|b.keys()),default=0)
def skins(s,p,work,program,blender):
    """Every mesh with bones: its weights against UnityPy, its skeleton in the .glb, the boxes of its bones against the ones that Unity counted; then through Blender untouched, painted, moved and with other
    vertices. AssetStudio writes the bundle of the author and the one with the painted weights as .fbx, and Blender says which bone holds which vertex there."""
    import subprocess
    from UnityPy.helpers.MeshHelper import MeshHandler
    from reverseforge import gltf,nif,repack,unity,unity_mesh as u
    k=unity.Pack(p);out=[];good=[];jobs=[];w=work/(s["git_blob"][:10]+"-s");w.mkdir()
    for r in [r for r in k.rows if r["path"].startswith("Mesh/")]:
        try:m=u._open(k,r)
        except ValueError as e:
            out.append({"name":r["path"],"refused":str(e)});continue
        if not m.d.m_BindPose:continue
        e={"name":r["path"],"vertices":m.count,"bones":len(m.d.m_BindPose),"room":m.most,"more_than_four":m.many,"shape_keys":len(getattr(m.d.m_Shapes,"channels",None) or ()),"held":bool(m.bones)};out.append(e)
        if not m.bones:continue
        g,_=u.to_glb(k,r);(back,)=gltf.read(g);e["named"]=m.names!={j:f"bone {j}" for j in m.bones};e["hang_together"]=len(m.above);e["skin_at_rest_moves_a_point_by"]=max(max(abs(a-b) for a,b in zip(x,gltf.SAME)) for x in back["where"].values());b,said=u.from_glb(k,r,g);e["untouched_same_bytes"]=said["state"]=="the same" and b==b"".join(k.pieces(r))
        try:
            if m.d.m_StreamData and m.d.m_StreamData.path:raise LookupError
            h=MeshHandler(k.objects[r["path"]].read());h.process();full=lambda x:(*x,0,0,0,0)[:4];e["weights_as_unitypy"]=all(tuple(map(int,full(a)))==b and max(abs(x-y) for x,y in zip(full(c),d))<1e-6 for a,b,c,d in zip(h.m_BoneIndices,m.joints,h.m_BoneWeights or [(1,)]*m.count,m.weights))
        except LookupError:e["weights_as_unitypy"]="streamed, not held against it"
        except Exception as x:e["weights_as_unitypy"]=f"UnityPy: {type(x).__name__}"
        if m.d.m_BonesAABB:
            old=[[getattr(q,a) for q in (x.m_Min,x.m_Max) for a in "xyz"] for x in m.d.m_BonesAABB];m._reach();new=[[getattr(q,a) for q in (x.m_Min,x.m_Max) for a in "xyz"] for x in m.d.m_BonesAABB];size=max(abs(v) for x in old for v in x if abs(v)<1e30) or 1;e["boxes"]=len(old);e["boxes_as_unity"]=sum(all(a==b or abs(a-b)<1e-3*size for a,b in zip(x,y)) for x,y in zip(old,new))  # a bone that holds nothing has an endless box
        if m.count<30000 and len(good)<5:good.append((r,g,e))
    if not good or not blender:return out
    for i,(r,g,_) in enumerate(good):
        m=u._open(k,r);(w/f"{i}.glb").write_bytes(g);jobs+=[{"in":str(w/f"{i}.glb"),"out":str(w/f"{i}-{do}.glb"),"do":do,"bone":m.names[0]} for do in ("nothing","paint","move","more")]
    (w/"job.json").write_text(json.dumps(jobs));subprocess.run([blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(w/"job.json")],capture_output=True,timeout=600);painted={}
    for j,x in zip(jobs,json.loads((w/"job.json.out.json").read_text())["rows"]):
        r,_,e=good[int(Path(j["in"]).stem)];z=e.setdefault("blender",{}).setdefault(j["do"],{})
        if x.get("error"):z["error"]=x["error"];continue
        try:b,said=u.from_glb(k,r,Path(j["out"]).read_bytes())
        except ValueError as err:z["refused"]=str(err)[:300];continue
        z.update({q:v for q,v in said.items() if q!="left_out"});m=u._open(k,r);q=unity.Pack.of(k_with(k,p,{r["path"]:b}));n=u._open(q,next(y for y in q.rows if y["path"]==r["path"]))
        if j["do"] in ("paint","move"):
            want=[_holds(m,i) for i in range(m.count)]
            if j["do"]=="paint":
                want=[{b_:sum(y.get(b_,0) for y in (v,{j["bone"]:1.0}))/2 for b_ in {*v,j["bone"]}} if i%5==0 and v else v for i,v in enumerate(want)];painted[r["path"]]=b
                if m.most<4 or any(len(v)>m.most for v in want):z["more_bones_than_there_is_room"]=sum(len(v)>m.most for v in want);want=[v if len(v)<=m.most else None for v in want]
            z["weights_farthest"]=max((_apart(_holds(n,i),v) for i,v in enumerate(want) if v),default=0);z["asked"]=sum(v is not None and _apart(_holds(m,i),v)>.02 for i,v in enumerate(want))
        if j["do"]=="move":y=[v[1] for v in m.at];lo,hi=min(y),max(y);up=(hi-lo)/10 or 1;import math;z["places_farthest"]=max(math.dist(a,(c[0],c[1]+(up if c[1]>(lo+hi)/2 else 0),c[2])) for a,c in zip(n.at,m.at));z["size"]=hi-lo
        if j["do"]=="more":
            # Blender halves each edge, so an old place keeps its bones, and a new one in the middle has the mean of two.
            old={};spot=lambda v:tuple(round(c/(max(map(abs,(*map(max,zip(*m.at)),*map(min,zip(*m.at)))))*1e-5)) for c in v)
            for i,v in enumerate(m.at):old.setdefault(spot(v),[]).append(_holds(m,i))
            seen=[min(_apart(_holds(n,i),v) for v in old[spot(a)]) for i,a in enumerate(n.at) if spot(a) in old];z["old_places_found"]=len(seen);z["weights_farthest_there"]=max(seen,default=None)
    if program:
        dest=w/"painted.bundle"
        if painted:repack.change(p,dest,painted)
        for what,bundle in (("original",p),*((("painted",dest),) if painted else ())):
            to=w/what;subprocess.run([program,str(bundle),"-m","splitObjects","-o",str(to),"--log-level","warning"],capture_output=True,text=True,timeout=600);q=unity.Pack(bundle);files=sorted(to.rglob("*.fbx"),key=lambda x:-x.stat().st_size)[:6]
            for f in files:
                (w/"fbx-job.json").write_text(json.dumps({"in":str(f),"out":str(w/"fbx.json"),"skins":True}));subprocess.run([blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-fbx.py"),"--",str(w/"fbx-job.json")],capture_output=True,timeout=600);seen=json.loads((w/"fbx.json").read_text())
                for r,_,e in good:
                    if r["path"] not in painted and what=="painted":continue
                    m=u._open(q,next(y for y in q.rows if y["path"]==r["path"]));plain={j:(n_.rpartition("#")[0] or n_).split(".0")[0] for j,n_ in m.names.items()};mine=[_holds(m,i,plain) for i in range(m.count)]
                    for x in seen.get("skins",()):
                        bones=[b_.split(".0")[0] for b_ in x["bones"]];theirs=[{} for _ in x["held"]]
                        for t,h in zip(theirs,x["held"]):
                            for g_,v in h:t[bones[g_]]=t.get(bones[g_],0)+v
                        if len(theirs)!=m.count or not {*plain.values()}&{*bones}:continue
                        far=sorted(_apart(a,b_) for a,b_ in zip(mine,theirs));e.setdefault("assetstudio",{})[what]={"vertices":len(far),"apart":sum(v>.01 for v in far),"farthest":round(far[-1],5)}
            e_=seen.get("error") if files else "no .fbx"
            if e_:out.append({"assetstudio_said":str(e_)[:300],"of":what})
    return out
def k_with(k,p,files):
    """The bytes of the bundle with other objects, as repack.change writes them."""
    import tempfile
    from reverseforge import unity
    with tempfile.TemporaryDirectory() as t:q=Path(t)/"x";unity.change(p,q,files);return q.read_bytes()
def safely(s,p,tool,work,program,blender):
    try:return one(s,p) if tool else {**ours(s,p,Path(work),program),"models":meshes(s,p,Path(work),program,blender),"skins":skins(s,p,Path(work),program,blender),"movements":moves(s,p,Path(work),program,blender),**({"figure_as_its_author_posed_it":posed(s,p,Path(work),blender)} if "poses" in s and blender else {})}
    except Exception as e:return {"repo":s["repo"],"file":s["path"].rsplit("/",1)[-1],"error":f"{type(e).__name__}: {str(e)[:300]}"}
def _few(v):return [v[round(i*(len(v)-1)/7)] for i in range(8)] if len(v)>8 else v
def moves(s,p,work,program,blender):
    """Every movement to .glb and back: untouched; with every place 1 up, every turning 20 degrees on and every scale doubled; and through Blender. AssetStudio then opens the bundle with the changed clips."""
    import subprocess
    from reverseforge import gltf,nifmove,repack,unity,unity_move as u
    k=unity.Pack(p);rows=[r for r in k.rows if r["path"].startswith(u.NAME)];out=[];new={};jobs=[];w=work/(s["git_blob"][:10]+"-a");w.mkdir();turn=nifmove._about(2,.3490658504);
    # Of a human figure only what its muscles can follow in any direction: where the hips are and how they turn, and the bones of the back and the head.
    f=lambda m,v,free=():v if m[2] is None and m[1]=="turn" and m[0] not in free else (v[0],v[1]+1,v[2]) if m[1]=="at" else nifmove._mul(v,turn) if m[1]=="turn" else tuple(2*x for x in v)
    def follows(c):return {m for m,b in c.bone.items() if b in ("Spine","Chest","UpperChest","Neck","Head")}|{c.figure.ids[c.figure.hips]} if hasattr(c,"figure") else ()
    def far(c,old,change):
        """The farthest that the curves of c are from the old lines with a change: units (for each 1 of size), degrees, scale."""
        worst={"at":0,"turn":0,"scale":0}
        for m,(_,keys) in old.items():
            line=c.line(m)
            for t,v in keys:v=change(m,v);a=nifmove.value(line,t,m[1]=="turn");worst[m[1]]=max(worst[m[1]],nifmove._angle(a,v) if m[1]=="turn" else max(abs(x-y)/max(1,abs(x)) for x,y in zip(a,v)))
        return {q:round(x,6) for q,x in worst.items()}
    for i,r in enumerate(rows):
        e={"name":r["path"],"size":r["size"]};out.append(e);t=time.monotonic()
        try:g,d=u.to_glb(k,r)
        except ValueError as x:e["refused"]=str(x);continue
        o,c=u._of(k,r);e.update({q:d[q] for q in ("seconds","objects","curves","keys","form","figure","muscles","also_changes","not_found_in_the_bundle") if q in d});b,said=u.from_glb(k,r,g);e["untouched_same_bytes"]=said["state"]=="the same" and b==bytes(o.get_raw_data());parts=u.stage(k,o,c);free=follows(c);names=u._names(c,parts);old={m:c.line(m) for m in c.moves}
        G=gltf.Glb({});at={}
        for m in c.moves:
            if m[0] not in at:at[m[0]]=len(G.d["nodes"]);G.d["nodes"].append({"name":names[m[0]]})
        G.motion("x",[(at[m[0]],u.WAY[m[1]],False,[q for q,_ in keys],[f(m,v,free) for _,v in keys]) for m,(_,keys) in old.items()]);new[r["path"]],said=u.from_glb(k,r,bytes(G));e["changed_lists"]=said.get("changed_lists",0);e.update({q:said[q] for q in ("no_muscle_does_this",) if q in said});e["lists"]=len(c.moves);e["seconds_here"]=round(time.monotonic()-t,1)
        if blender and len(g)<1_500_000:
            (w/f"{i}.glb").write_bytes(g)
            for do in ("nothing","shift"):jobs.append((i,old,{"in":str(w/f"{i}.glb"),"out":str(w/f"{i}-{do}.glb"),"do":do,"rate":round(c.rate)}))
    if new:
        dest=w/"moved.bundle";repack.change(p,dest,new);q=unity.Pack(dest);seen={r["path"]:r for r in q.rows}
        for e,r in zip(out,rows):
            if r["path"] in new:old=u._of(k,r)[1];e["far_from_what_was_asked"]=far(u._of(q,seen[r["path"]])[1],{m:old.line(m) for m in old.moves},lambda m,v,free=follows(old):f(m,v,free))
        if program and any(not hasattr(u._of(k,r)[1],"figure") for r in rows if r["path"] in new):  # it has nothing to say about muscles, and takes minutes for it
            # AssetStudio reads the curves of the bundle of the author by itself, and Blender says where each object stands in its .fbx. It keeps the values at
            # the keys and not the way between them, and leaves out the value before the first key. So both are held against each other at up to eight keys of each line.
            subprocess.run([program,str(p),"-m","animator","--fbx-animation","all","-g","none","-o",str(w/"fbx"),"--log-level","warning"],capture_output=True,text=True,timeout=600)
            for x in sorted((w/"fbx").rglob("*.fbx"))[:4] if blender else ():
                clips={r["path"][len(u.NAME):].rsplit(".",1)[0]:u._of(k,r)[1] for r in rows if r["path"] in new};spots={n:{m:_few(sorted({q for j in range(m[2],m[2]+m[3]) if j<c.streamed for q,_ in c.curves[j] if q>=c.start})) for m in c.moves} for n,c in clips.items() if not hasattr(c,"figure")};when={n:sorted({q for v in x_.values() for q in v}) for n,x_ in spots.items()};(w/"fbx-job.json").write_text(json.dumps({"in":str(x),"out":str(w/"fbx.json"),"clips":when}))
                subprocess.run([blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-fbx.py"),"--",str(w/"fbx-job.json")],capture_output=True,timeout=900);z=json.loads((w/"fbx.json").read_text());e={"fbx":x.name,"error":z.get("error"),"lines":0,"the_same":0,"never_keyed":0,"degrees":0,"degrees_the_same":0,"not_in_the_fbx":0,"apart":[]};out.append(e)
                for n,c in clips.items():
                    if n not in spots:continue
                    parts=u.stage(k,k.objects[u.NAME+n+".object"],c);many=Counter(v[0] for v in parts.values())
                    for m in c.moves:
                        name=parts[m[0]][0] if m[0] in parts else None;seen_=dict(zip(when[n],z["clips"].get(n,{}).get(name,())));mine=spots[n][m]
                        if not mine:e["never_keyed"]+=1;continue
                        if not seen_ or many[name]>1:e["not_in_the_fbx"]+=1;continue
                        line=c.line(m);which=("at","turn","scale").index(m[1]);size=max(1,*(abs(v) for _,y in line[1] for v in y));d=max(((nifmove._angle(a,b)/50 if m[1]=="turn" else max(abs(y-v) for y,v in zip(a,b))),q,a,b) for q in mine for a,b in ((nifmove.value(line,q,m[1]=="turn"),seen_[q][which]),));ok=d[0]<2e-3*size;e["degrees" if m[4] else "lines"]+=1;e["degrees_the_same" if m[4] else "the_same"]+=ok
                        if not ok:e["apart"].append([n,name,m[1],round(d[0],4),*d[1:],mine])
    if jobs:
        (w/"job.json").write_text(json.dumps([j for *_,j in jobs]));subprocess.run([blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-moves.py"),"--",str(w/"job.json")],capture_output=True,timeout=900);said=json.loads((w/"job.json.out.json").read_text())["rows"]
        for (i,old,j),x in zip(jobs,said):
            e=out[i].setdefault("blender",{}).setdefault(j["do"],{})
            if x.get("error"):e["error"]=x["error"];continue
            try:b,d=u.from_glb(k,rows[i],Path(j["out"]).read_bytes())
            except ValueError as y:e["refused"]=str(y)[:300];continue
            e["state"]=d["state"];e["changed"]=[z for z in d.get("changed",())][:6]
            if j["do"]=="nothing" and d["state"]!="the same":
                come=next(iter(gltf.motions(Path(j["out"]).read_bytes()).values()));names={v:q for q,v in u._names(u._of(k,rows[i])[1],u.stage(k,k.objects[rows[i]["path"]],u._of(k,rows[i])[1])).items()};e["why"]=[]
                for z in d["changed"][:6]:
                    what=next(q for q,v in u.SAYS.items() if v==z["what"]);m=next(m for m in old if m[0]==names[z["object"]] and m[1]==what);apart=lambda a,b:nifmove._angle(a,b) if what=="turn" else max(abs(x-y) for x,y in zip(a,b));e["why"].append([z["object"],sorted(([round(apart(nifmove.value(old[m],t_,what=="turn"),v),4),t_,v,nifmove.value(old[m],t_,what=="turn")] for t_,v in come[z["object"]]["lines"][what][1]),key=lambda x:-x[0])[:4]])
            if j["do"]=="shift":
                one_=w/f"{i}-{j['do']}.bundle";repack.change(p,one_,{rows[i]["path"]:b});q=unity.Pack(one_);c=u._of(q,next(z for z in q.rows if z["path"]==rows[i]["path"]))[1];e["far"]=far(c,old,lambda m,v:(v[0]+10,*v[1:]) if m[1]=="at" else v);one_.unlink()
    return out
def posed(s,p,work,blender):
    """The bones of a human figure in each clip against the poses that its author made in Blender, before Unity turned them into muscles."""
    import subprocess
    to=work/"poses.json";subprocess.run([blender,"-b","--factory-startup","--disable-autoexec",str(p.with_name(s["poses"]["git_blob"])),"-P",str(ROOT/"scripts/blender-poses.py"),"--",str(to)],capture_output=True,timeout=300)
    from reverseforge import unity
    k=unity.Pack(p);return against({r["path"]:c for r in k.rows if r["path"].startswith("AnimationClip/") and hasattr(c:=__import__("reverseforge.unity_move",fromlist=["x"])._of(k,r)[1],"figure")},json.loads(to.read_text()))
def against(clips,poses):
    """{bone: degrees}: how a bone turns from one clip to the next, in both. What Blender has no key for is left out. Blender counts x to the other side."""
    import math
    from reverseforge import nifmove,unity_human as h
    a=max(poses,key=lambda x:len(x["actions"]));seen={};worst={};ways={};hips=[];n=0
    for path,c in sorted(clips.items()):
        act=path.split("|")[-1].split(".object")[0].split("#")[0]
        if act not in a["actions"] or not c.rooted or len(c.bone)<50:continue
        f=c.figure;loc,_,mus=c._pose(x:=c._numbers(c.start,False));P,W,*_=f.stand(loc,[x[i] for i in h.ROOT]);own=a["actions"][act][0]["bones"];names={m:v[0] for m,v in f.parts.items()};keyed=set(a["keyed"][act]) if "keyed" in a else {*own};n+=1
        st=a["stands"];hips.append([act,round(math.dist(P[f.hips],(-st[0][3],st[2][3],-st[1][3])),5),round(nifmove._angle(W[f.hips],f.still[1][f.hips]),3)])
        for b,c_ in f.child.items():
            # Where a limb points. How it twists within that Unity decides by itself: it gives a part of the twist to the next bone.
            if not {b,c_}<=f.where.keys() or not {names[f.ids[f.where[q]]] for q in (b,c_)}<=keyed:continue
            m,n_=(own[names[f.ids[f.where[q]]]] for q in (b,c_));d=[n_[q][3]-m[q][3] for q in range(3)];e=h.sub(P[f.where[c_]],P[f.where[b]]);d[0]=-d[0];one=lambda v:h.by(v,1/math.hypot(*v));ways.setdefault(b,[]).append(round(math.degrees(2*math.asin(min(1,math.dist(one(d),one(e))/2))),3))
        for b,i in f.where.items():
            if names[f.ids[i]] in keyed:
                m=own[names[f.ids[i]]];x,y,z,w=h._frame(*[[m[r][q]/math.sqrt(sum(m[t][q]**2 for t in range(3))) for r in range(3)] for q in range(3)]);seen.setdefault(b,[]).append((act,(x,-y,-z,w),W[i]))
    for b,rows in seen.items():
        for (one,a1,b1),(two,a2,b2) in zip(rows,rows[1:]):worst.setdefault(b,[]).append(round(nifmove._angle(nifmove._mul(a2,h.inv(a1)),nifmove._mul(b2,h.inv(b1))),3))
    return {"clips":n,"hips_from_their_place_and_turning":hips,"degrees_between_clips":worst,"degrees_between_the_ways_that_limbs_point":ways}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--out",type=Path);a.add_argument("--tool",action="store_true");a.add_argument("--witness");a.add_argument("--blender");a.add_argument("--part",default="0/1");a=a.parse_args();a.folder.mkdir(parents=True,exist_ok=True);import UnityPy,tempfile;sys.path.insert(0,str(ROOT));rows=[];made=tempfile.TemporaryDirectory();os.environ["REVERSEFORGE_HOME"]=made.name
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for r in pool.map(safely,*zip(*[(s,p,a.tool,made.name,a.witness,a.blender) for s,p in get(a.folder,a.part)])):rows.append(r);print(json.dumps(r),flush=True)
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"kind":"unity" if a.tool else "unity-engine","tool":"UnityPy "+UnityPy.__version__,"rows":rows},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":sys.exit(main())
