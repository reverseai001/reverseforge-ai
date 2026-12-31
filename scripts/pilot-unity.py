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
def get(folder):
    out=[]
    for s in json.loads((ROOT/"benchmarks/unity.json").read_text(encoding="utf-8"))["samples"]:
        p=folder/s["git_blob"]
        if not p.is_file():
            q=urllib.request.Request(f"https://api.github.com/repos/{s['repo']}/git/blobs/{s['git_blob']}",headers={"Accept":"application/vnd.github.raw+json",**({"Authorization":"Bearer "+os.environ["GITHUB_TOKEN"]} if os.environ.get("GITHUB_TOKEN") else {})})
            with urllib.request.urlopen(q,timeout=120) as r:b=r.read(s["size"]+1)
            if len(b)!=s["size"] or hashlib.sha1(b"blob %d\0"%len(b)+b).hexdigest()!=s["git_blob"]:raise SystemExit(s["repo"]+": not the bytes that the list names")
            p.write_bytes(b)
        out.append((s,p))
    return out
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
def safely(s,p,tool,work,program):
    try:return one(s,p) if tool else ours(s,p,Path(work),program)
    except Exception as e:return {"repo":s["repo"],"file":s["path"].rsplit("/",1)[-1],"error":f"{type(e).__name__}: {str(e)[:300]}"}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--out",type=Path);a.add_argument("--tool",action="store_true");a.add_argument("--witness");a=a.parse_args();a.folder.mkdir(parents=True,exist_ok=True);import UnityPy,tempfile;sys.path.insert(0,str(ROOT));rows=[];made=tempfile.TemporaryDirectory();os.environ["REVERSEFORGE_HOME"]=made.name
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for r in pool.map(safely,*zip(*[(s,p,a.tool,made.name,a.witness) for s,p in get(a.folder)])):rows.append(r);print(json.dumps(r),flush=True)
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"kind":"unity" if a.tool else "unity-engine","tool":"UnityPy "+UnityPy.__version__,"rows":rows},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":sys.exit(main())
