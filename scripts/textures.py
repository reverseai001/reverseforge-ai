"""Public textures whose makers say what each one is for: Poly Haven and ambientCG, both CC0. They are two projects of different people without a file in common.

    python scripts/textures.py choose LIST.json [--many 100]     picks materials evenly from both, by their names in order. Only for a new list
    python scripts/textures.py get FOLDER                        the files of benchmarks/textures.json, each held against its SHA-256

The pictures stay in FOLDER, which must not be in the repository. FOLDER/<maker>/<material>/<purpose>.jpg: the name of the folder and the file are the answer, so a
test must not read them."""
import argparse,hashlib,io,json,re,sys,urllib.error,urllib.request,zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];LIST=ROOT/"benchmarks"/"textures.json"
POLY={"Diffuse":"color","nor_gl":"normal","Rough":"roughness","AO":"ao","Displacement":"height","arm":"packed","Metal":"metallic","Mask":"mask","Translucent":"subsurface","Specular":"specular"}
AMBIENT={"Color":"color","NormalGL":"normal","Roughness":"roughness","AmbientOcclusion":"ao","Displacement":"height","Metalness":"metallic","Opacity":"mask","Emission":"emissive"}
def ask(url,most=64<<20):
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"texture-benchmark"}),timeout=90) as r:
        b=r.read(most+1)
        if len(b)>most:raise ValueError("too large")
        return b
def even(ids,n):ids=sorted(ids);return [ids[i*len(ids)//n] for i in range(min(n,len(ids)))]
def poly(i):
    d=json.loads(ask(f"https://api.polyhaven.com/files/{i}"));return {"id":i,"files":[[POLY[k],v["1k"]["jpg"]["url"]] for k,v in d.items() if k in POLY and "jpg" in v.get("1k",{})]}
def parts(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for i in z.infolist():
            m=re.search(r"_([A-Za-z]+)\.jpg$",i.filename)
            if m and m[1] in AMBIENT and i.file_size<64<<20:yield AMBIENT[m[1]],z.read(i)
def choose(out,many):
    ids=even(json.loads(ask("https://api.polyhaven.com/assets?t=textures")),many);found=[];at=0
    while True:
        d=json.loads(ask(f"https://ambientcg.com/api/v2/full_json?type=Material&limit=250&offset={at}&sort=Alphabet"))["foundAssets"]
        if not d:break
        found+=[x["assetId"] for x in d];at+=len(d)
    with ThreadPoolExecutor(4) as p:
        a=list(p.map(poly,ids));r={"schema_version":1,"licence":"CC0-1.0","makers":{"polyhaven":{"site":"https://polyhaven.com/license","materials":a},"ambientcg":{"site":"https://docs.ambientcg.com/license/","materials":[{"id":i,"zip":f"https://ambientcg.com/get?file={i}_1K-JPG.zip"} for i in even(set(found),many)]}}}
    Path(out).write_text(json.dumps(r,indent=0)+"\n",encoding="utf-8",newline="\n")
def get(folder,learn):
    d=json.loads(LIST.read_text(encoding="utf-8"));bad=[];shut=set();sha=lambda b:hashlib.sha256(b).hexdigest()
    def one(x):
        maker,m=x;to=folder/maker/re.sub(r"[^\w-]","_",m["id"]);have={p.stem:sha(p.read_bytes()) for p in to.glob("*.jpg")};want=m.get("sha256")
        if want and have==want:return
        if maker in shut:bad.append(f"{maker} {m['id']}: not asked for, because the site wants a pause");return
        try:files=dict(parts(ask(m["zip"]))) if "zip" in m else {r:ask(u) for r,u in m["files"]}
        except (OSError,ValueError,zipfile.BadZipFile) as e:
            if isinstance(e,urllib.error.HTTPError) and e.code in (429,503,508):shut.add(maker)
            bad.append(f"{maker} {m['id']}: {e}");return
        now={r:sha(b) for r,b in files.items()}
        if learn:m["sha256"]=now
        elif want!=now:bad.append(f"{maker} {m['id']}: other bytes than the list names");return
        to.mkdir(parents=True,exist_ok=True)
        for r,b in files.items():(to/f"{r}.jpg").write_bytes(b)
    with ThreadPoolExecutor(4) as p:list(p.map(one,[(k,m) for k,v in d["makers"].items() for m in v["materials"]]))
    if learn:
        for v in d["makers"].values():v["materials"]=[m for m in v["materials"] if m.get("sha256")]
        LIST.write_text(json.dumps(d,separators=(",",":")).replace('{"id"','\n{"id"')+"\n",encoding="utf-8",newline="\n")
    print("\n".join(bad) or "all files are there and agree with their SHA-256");return bool(bad)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("do",choices=("choose","get"));a.add_argument("where",type=Path);a.add_argument("--many",type=int,default=100);a.add_argument("--learn",action="store_true",help="Write the hashes of a new list");a=a.parse_args();sys.exit(choose(a.where,a.many) if a.do=="choose" else get(a.where,a.learn))
