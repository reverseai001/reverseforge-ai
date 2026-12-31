"""Pilot: bundles of Unity from public mods through UnityPy (MIT), a program of others: what lies in them, a texture changed, and what else changed with it.

    python scripts/pilot-unity.py FOLDER [--out RESULT.json]      needs: pip install UnityPy==1.26.2

The bundles are fetched into FOLDER by the hash of their bytes (benchmarks/unity.json). For each one: every object is counted by its kind, textures become pictures, meshes
become .obj. Then one texture gets a known mark, the bundle is written again and opened again. The bytes of every other object have to be the same, and the mark has to be there.
No engine opens the result here: that needs Unity itself."""
import argparse,hashlib,json,os,sys,time,urllib.request
from collections import Counter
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
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--out",type=Path);a=a.parse_args();a.folder.mkdir(parents=True,exist_ok=True);import UnityPy;rows=[]
    for s,p in get(a.folder):
        try:rows.append(one(s,p))
        except Exception as e:rows.append({"repo":s["repo"],"file":s["path"].rsplit("/",1)[-1],"error":f"{type(e).__name__}: {str(e)[:300]}"})
        print(json.dumps(rows[-1]),flush=True)
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"kind":"unity","tool":"UnityPy "+UnityPy.__version__,"rows":rows},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":sys.exit(main())
