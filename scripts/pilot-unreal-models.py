"""Pilot: models, skeletons and animations of Unreal through CUE4Parse (Apache-2.0), a program of others (tools/unreal-models). What does it read, and is that right?

    python scripts/pilot-unreal-models.py UNREAL_MODELS.dll FOLDER [--oodle LIBRARY] [--marauder marauder] [--blender blender] [--out RESULT.json]     needs: numpy; for animations usd-core

Three public projects: a game of Unreal 5.0 (enemies with bones; no list of its properties is public), the test project of CUE4Parse (Unreal 5.8 and 6.0, a few triangles, one skeleton, stored in several ways) and a simulator of an excavator (Unreal 5.1,
packed with Oodle; opened by ooz when --oodle names it). That one
is stored as most published games are, without the names of its properties. --marauder (MIT) reads them out of the program file of the game, which is never started. What does not come from the program under test: the box around every model, which Unreal itself wrote into the asset; the
excavator as its makers published it for another program (STL); the test project stored plain, zipped and packed, which has to give the same models; Blender and the USD library
of Pixar, which open what was written. Nobody has Unreal here: that a changed model runs in a game is no part of this."""
import argparse,hashlib,json,os,re,subprocess,sys,time,urllib.request
from collections import Counter
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,uenames
EXE=("https://media.githubusercontent.com/media/mathworks-robotics/autonomous-excavator/aa35f433319895b3dbea0352a5c9495a23ef4c8e/Unreal/Build/Windows/AutonomousExcavator/Binaries/Win64/AutonomousExcavator-Win64-Shipping.exe","b08a5292f49dcf35d2d1a1c4e42afa8201d0ee1d780d92b43fb030d03bef8acf")
CUE="https://raw.githubusercontent.com/FabianFG/CUE4Parse/ac8482f23c91523823581990b7c150f9830c8301/CUE4Parse.Tests/Fixtures/";CAD="https://raw.githubusercontent.com/mathworks-robotics/autonomous-excavator/aa35f433319895b3dbea0352a5c9495a23ef4c8e/ExcavatorCADFiles/URDF_MathScavator9000_flat/MathScavator9000_flat/meshes/"
MORE={"UE5_8.usmap":(CUE+"UE5_8/Mappings/CUE4ParseFixtures-Uncompressed.usmap","c021cbf3fb5539453deaea795ad9fa1ca15e84e21302cee46424add4792ddf0d"),"UE6_0.usmap":(CUE+"UE6_0/Mappings/CUE4ParseFixtures-Uncompressed.usmap","70323515a6289faa063493ddd6d4f538c6bea4b8dce3b548b7abe73166aa9ebd"),
    "base_link.STL":(CAD+"base_link.STL","3169e53d621bb63bb081ec3cdbbb434397ff40b18b1c49120034b207dbded172"),"boom_stick_link.STL":(CAD+"boom_stick_link.STL","d752b11c4253b1fb4d9822a921aad28e4cbce95bb5a174e59096aba59aa8431e"),"chassis_boom_link.STL":(CAD+"chassis_boom_link.STL","8ecff2e20cef86be9dd0158a25fd9d12dd84bb11e80514ca6edc10b0ae67b73c"),
    "stick_bucket_link.STL":(CAD+"stick_bucket_link.STL","3fd1af8b281ef1d3cf79ba10f912dfee2a0bf7f51e8c7b93b361b11500ca7928"),"base_chassis_link.STL":(CAD+"base_chassis_link.STL","0da0941697690a91e7adefd2e92a42c9873bc976dab59beea223472efd08c822")}
PARTS={"ExcavatorBase-1_Mesh":"base_link","Boom-2_Mesh":"chassis_boom_link","Stick-1_Mesh":"boom_stick_link","Bucket-2_Mesh":"stick_bucket_link","Chassis_Primary_v2_PART-1_Mesh":"base_chassis_link"}
def solid(t):
    """(sorted size, area, volume) of triangles. Area and volume do not depend on how the part lies."""
    q=t.reshape(-1,3);mid=(q.max(0)+q.min(0))/2;t=t-mid;c=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);return sorted(np.ptp(q,axis=0).round(4).tolist()),float(np.linalg.norm(c,axis=1).sum()/2),abs(float((t[:,0]*np.cross(t[:,1],t[:,2])).sum()/6))
def stl(p):b=p.read_bytes();return np.frombuffer(b,np.dtype([("n","<f4",3),("v","<f4",(3,3)),("a","<u2")]),int.from_bytes(b[80:84],"little"),84)["v"].astype(float)
def look(p,about,level):
    """What our own reader of .glb finds in one file, held against the numbers that Unreal wrote."""
    m=gltf.read(p.read_bytes());at=np.array([x for o in m for x in o["at"]]);faces=[];n=0;turn=[]
    for o in m:
        f=np.array(o["faces"]).reshape(-1,3);faces.append(f+n);n+=len(o["at"])
        if o["normals"] and len(f):
            a=np.array(o["at"]);v=np.array(o["normals"]);c=np.cross(a[f[:,1]]-a[f[:,0]],a[f[:,2]]-a[f[:,0]]);d=(c*v[f].sum(1)).sum(1);turn+=[(d>0).sum(),(d<0).sum()]
    f=np.concatenate(faces);r={"vertices":len(at),"triangles":len(f),"uv":all(o["uv"] for o in m),"normals":all(o["normals"] for o in m),"bones":len({k for o in m for k in o["where"] if k})}
    if level:r["triangles_agree"]=level["triangles"]==len(f);r["unreal_vertices"]=level["vertices"]
    if turn:r["faces_to_the_normal"]=round(sum(turn[::2])/max(1,sum(turn)),4)
    b=about.get("bounds")
    if b and len(at):
        # the box of Unreal in centimetres and with z up; the .glb in metres with y up
        o,e=(np.array([b[k][0],b[k][2],b[k][1]])/100 for k in ("origin","extent"));r["box_off"]=float(np.abs(np.stack([at.min(0)-(o-e),at.max(0)-(o+e)])).max()/max(float(e.max()),1e-6))
    return r,at[f] if len(f) else None
def usd(p):
    from pxr import Usd,UsdSkel
    s=Usd.Stage.Open(str(p));a=[UsdSkel.Animation(x) for x in s.Traverse() if x.IsA(UsdSkel.Animation)];return {"animations":len(a),"joints":[len(x.GetJointsAttr().Get() or ()) for x in a],"times":[len(x.GetRotationsAttr().GetTimeSamples()) for x in a]}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("folder",type=Path);a.add_argument("--oodle",type=Path);a.add_argument("--marauder");a.add_argument("--blender");a.add_argument("--out",type=Path,default=Path("pilot-unreal-models.json"));o=a.parse_args();o.folder.mkdir(parents=True,exist_ok=True)
    jobs=[subprocess.Popen([sys.executable,str(ROOT/"scripts/samples.py"),"get",str(o.folder),"--only",x]) for x in ("CUE4Parse","excavator","Origami-Siege")]
    program="game/AutonomousExcavator/Binaries/Win64/AutonomousExcavator-Win64-Shipping.exe"
    for n,(url,want) in {**MORE,**({program:EXE} if o.marauder else {})}.items():
        with urllib.request.urlopen(url,timeout=90) as r:b=r.read()
        if hashlib.sha256(b).hexdigest()!=want:raise SystemExit(n+": not the bytes that the list names")
        (o.folder/n).parent.mkdir(parents=True,exist_ok=True);(o.folder/n).write_bytes(b)
    if any(j.wait() for j in jobs):raise SystemExit("samples are missing")
    fix=o.folder/"FabianFG__CUE4Parse/CUE4Parse.Tests/Fixtures";dig=next(o.folder.rglob("AutonomousExcavator-Windows.utoc")).parent;runs=[]
    for e in ("UE5_8","UE6_0"):
        for form in ("Tagged","Unversioned"):
            for pack in ("Uncompressed","Zlib","Oodle"):runs.append((f"{e} {form} {pack}",[fix/e/"IoStore"/form/pack,"--game","GAME_"+e,"--global",fix/e/"IoStore"/form/"global.utoc",*(["--mappings",o.folder/(e+".usmap")] if form=="Unversioned" else [])]))
    runs+=[("UE5_8 Unversioned without the list of properties",[fix/"UE5_8/IoStore/Unversioned/Uncompressed","--game","GAME_UE5_8","--global",fix/"UE5_8/IoStore/Unversioned/global.utoc"]),("UE5_8 encrypted, no key",[fix/"UE5_8/IoStore/Tagged/OodleEncrypted","--game","GAME_UE5_8","--global",fix/"UE5_8/IoStore/Tagged/global.utoc"]),
        ("excavator without ooz",[dig,"--game","GAME_UE5_1","--only","ExcavatorDatasmithImport"]),("excavator",[dig,"--game","GAME_UE5_1"])]
    found=None
    if o.marauder:
        t=time.monotonic();r=subprocess.run([o.marauder,"generate",str(o.folder/program),"--paks",str(dig),"-o",str(o.folder/"found.usmap"),"--report",str(o.folder/"found.json")],capture_output=True,text=True,timeout=900);found={"ended":r.returncode,"seconds":round(time.monotonic()-t,1),"said":(r.stdout+r.stderr)[-2500:]};print(found["said"],flush=True)
        if (o.folder/"found.usmap").is_file():runs.append(("excavator with the list out of its program",[dig,"--game","GAME_UE5_1","--mappings",o.folder/"found.usmap"]))
    # A game of Unreal 5.0 with enemies that have bones and move. Its program is not public: read with the list of the excavator as it is, and without what came after 5.0.
    if (o.folder/"found.usmap").is_file():
        siege=next(o.folder.rglob("OrigamiSiege-Windows.utoc")).parent;(o.folder/"fitted-5.0.usmap").write_bytes(uenames.fitted((o.folder/"found.usmap").read_bytes(),"5.1","5.0"))
        for n in ("found","fitted-5.0"):runs.append((f"siege with {n}",[siege,"--game","GAME_UE5_0","--mappings",o.folder/(n+".usmap")]))
    result=[];seen={};shapes={}
    for name,args in runs:
        t=time.monotonic();to=o.folder/"out"/name.replace(" ","_");env={**os.environ};env.pop("REVERSEFORGE_OODLE",None)
        if o.oodle and "without ooz" not in name:env["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
        r=subprocess.run(["dotnet",str(o.tool),*map(str,args),"--out",str(to)],capture_output=True,text=True,env=env,timeout=900);row={"name":name,"ended":r.returncode,"seconds":round(time.monotonic()-t,1)};result.append(row)
        if r.returncode or not (to/"models.json").is_file():row["said"]=(r.stderr or r.stdout)[-1200:];print(json.dumps(row));continue
        d=json.loads((to/"models.json").read_text(encoding="utf-8"));row.update({k:d[k] for k in ("mounted","files","closed","opened")});row["kinds"]=dict(Counter(x["kind"] for x in d["models"]));row["written"]=dict(Counter(f.rsplit(".",1)[-1] for x in d["models"] for f in x["files"]));row["errors"]=dict(Counter((x["kind"]+": "+x["error"])[:200] for x in d["models"] if x["error"]).most_common(8));row["packages_not_read"]=len({x["path"] for x in d["not_read"]});row["why"]=dict(Counter(re.sub(r"\d+|'[^']*'","#",x["error"])[:160] for x in d["not_read"]).most_common(6))
        checks=[];moves=[];marks={}
        for x in d["models"]:
            for f in x["files"]:
                b=(to/f).read_bytes();marks[f]=hashlib.sha256(b).hexdigest()
                if f.endswith(".glb"):
                    n=int(m[1]) if (m:=re.search(r"_LOD(\d+)\.glb$",f)) else 0;levels=x["about"].get("levels") or [];level=levels[n] if n<len(levels) else None
                    try:
                        c,t3=look(to/f,x["about"],level);checks.append((f,n,c))
                        if x["about"].get("bones") and n==0:c["bones_of_unreal"]=len(x["about"]["bones"])
                        if name.startswith("excavator") and n==0 and x["name"] in PARTS and t3 is not None:shapes[x["name"]]=t3
                    except ValueError as e:checks.append((f,n,{"error":str(e)}))
                elif f.endswith(".usda"):
                    try:moves.append({"name":x["name"],**x["about"],**usd(to/f)})
                    except Exception as e:moves.append({"name":x["name"],"error":f"{type(e).__name__}: {e}"[:200]})
        good=[c for _,_,c in checks if "error" not in c];row["glb"]={"files":len(checks),"read":len(good),"errors":dict(Counter(c["error"] for _,_,c in checks if "error" in c)),"triangles":sum(c["triangles"] for c in good),"triangles_as_unreal_says":sum(bool(c.get("triangles_agree")) for c in good),"box_as_unreal_says":sum(c.get("box_off",9)<.01 for _,n,c in checks if n==0 and "error" not in c),"first_levels":sum(n==0 for _,n,_ in checks),"with_uv":sum(c["uv"] for c in good),"with_normals":sum(c["normals"] for c in good),"faces_to_the_normal":round(float(np.median([c["faces_to_the_normal"] for c in good if "faces_to_the_normal" in c] or [0])),4),"with_bones":sum(c["bones"]>0 for c in good)}
        row["odd"]=[{"file":f,**c} for f,n,c in checks if "error" in c or c.get("triangles_agree") is False or n==0 and c.get("box_off",9)>=.01][:12];row["animations"]=moves[:10];seen[name]=marks
        if name.startswith("siege"):row["with_bones"]=[{"file":f,**c} for f,n,c in checks if n==0 and c.get("bones_of_unreal")]
        if name.startswith("UE"):row["checks"]=[{"file":f,**c} for f,_,c in checks];row["models"]=[{k:x[k] for k in ("name","kind","about","error")} for x in d["models"]]
        print(json.dumps({k:v for k,v in row.items() if k not in ("checks","models")}),flush=True)
    same={}
    for e in ("UE5_8","UE6_0"):
        base=seen.get(f"{e} Tagged Uncompressed",{})
        for n,m in seen.items():
            if n.startswith(e) and m and n!=f"{e} Tagged Uncompressed":same[n]=f"{sum(base.get(f)==h for f,h in m.items())} of {len(base)} files the same as when stored plain"
    parts=[]
    for n,t in shapes.items():
        s=solid(t);q=solid(stl(o.folder/(PARTS[n]+".STL")));parts.append({"part":n,"size":s[0],"size_stl":q[0],"area":round(s[1],4),"area_stl":round(q[1],4),"volume":round(s[2],5),"volume_stl":round(q[2],5)})
    end={"list_of_properties":found,"runs":result,"stored_in_other_ways":same,"parts_against_stl":parts}
    if o.marauder:
        # the same through the engine, from a folder that lies as the game was installed: it finds the program file and the list by itself
        from reverseforge import inside,rework
        there=o.folder/"game/AutonomousExcavator/Content/Paks";there.mkdir(parents=True,exist_ok=True)
        for f in dig.iterdir():
            if not (there/f.name).exists():os.link(f,there/f.name)
        os.environ.update(REVERSEFORGE_HOME=str((o.folder/"home").resolve()),REVERSEFORGE_UNREAL_MODELS=str(o.tool.resolve()),**({"REVERSEFORGE_OODLE":str(o.oodle.resolve())} if o.oodle else {}));box=there.absolute()/"AutonomousExcavator-Windows.utoc";names=sorted(r["path"] for r in inside.PACKS["UTOC"](box).rows if r["path"].endswith(".uasset"));picked=[n for n in names if n.rsplit("/",1)[-1][:-7] in PARTS]+[n for n in names if "/SM_" in n][::15];mine=[];to=(o.folder/"taken").resolve();to.mkdir(exist_ok=True);want={Path(f).name:h for f,h in seen.get("excavator with the list out of its program",{}).items()}
        for n in [*picked,next(n for n in names if "/T_" in n)]:
            t=time.monotonic()
            try:r=rework.picture(box,n,to,"glb",authorized=True);mine.append({"path":n,"seconds":round(time.monotonic()-t,1),"triangles":r["triangles"],"engine":r["engine"],"names":r["names_of_properties"],"same_as_alone":want.get(n.rsplit("/",1)[-1][:-7]+".glb")==r["sha256"]})
            except ValueError as e:mine.append({"path":n,"seconds":round(time.monotonic()-t,1),"refused":str(e)})
        end["through_the_engine"]=mine
    end["blender"]="not there"
    if o.blender:
        files=[p for n in ("UE5_8 Tagged Uncompressed","excavator with the list out of its program") for p in sorted((o.folder/"out"/n.replace(" ","_")).rglob("*.glb"))][:60];job=o.folder/"blender.json";job.write_text(json.dumps([{"in":str(p),"do":"nothing"} for p in files]));subprocess.run([o.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(job)],capture_output=True,timeout=600);said=Path(str(job)+".out.json")
        if said.is_file():
            d=json.loads(said.read_text());s=d["rows"];ok=0;odd=[]
            for r in s:
                mine=gltf.read(Path(r["in"]).read_bytes());a=sum(m["faces"] for m in r.get("meshes",[]));b=sum(len(x["faces"]) for x in mine)
                # Blender drops a triangle with two equal corners, and the second of two that share all corners
                real=0
                for x in mine:real+=len({frozenset(f) for f in x["faces"] if len(set(f))==3})
                ok+=a in (b,real)
                if a!=b:odd.append({"file":Path(r["in"]).name,"blender":a,"glb":b,"without_empty_and_double":real,"error":r.get("error")})
            end["blender"]={"version":d["blender"],"files":len(files),"opened":sum(bool(r.get("meshes")) for r in s),"triangles_agree":ok,"with_bones":sum(r.get("bones",0)>0 for r in s),"other_count":odd[:12]}
    o.out.write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps({k:v for k,v in end.items() if k!="runs"},indent=1))
if __name__=="__main__":main()
