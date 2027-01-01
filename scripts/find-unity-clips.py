"""Which public bundles hold movements of Unity in the old form (legacy) or of human figures (Humanoid), and with what. Nothing is taken out.

    python scripts/find-unity-clips.py FOLDER RESULT.json     needs: pip install UnityPy==1.25.0

Reads benchmarks/unity.json and benchmarks/unity-candidates.json."""
import importlib.util,json,sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
LISTS=("m_RotationCurves","m_CompressedRotationCurves","m_EulerCurves","m_PositionCurves","m_ScaleCurves","m_FloatCurves","m_PPtrCurves")
KINDS=("AnimationClip","GameObject","Transform","Animator","Animation","Avatar")
def plain(x):
    if isinstance(x,dict):return {k:plain(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [plain(v) for v in x]
    return bytes(x).hex() if isinstance(x,(bytes,bytearray,memoryview)) else x
def look(job):
    about,p=job;import UnityPy
    row={k:about[k] for k in ("repo","path","license","git_blob","size")};clips=[]
    try:
        objects=list(UnityPy.load(p.read_bytes()).objects);row["unity"]=str(objects[0].assets_file.unity_version);row["kinds"]={k:n for k,n in Counter(o.type.name for o in objects).items() if k in ("AnimationClip","Animation","Animator","Avatar","SkinnedMeshRenderer")}
        for o in objects:
            if o.type.name=="Avatar":
                try:a=o.read_typetree();h=a["m_Avatar"]["m_Human"];h=h.get("data",h);row.setdefault("human_bones",[]).append(sum(i>=0 for i in h["m_HumanBoneIndex"]))
                except Exception as e:row["avatar_problem"]=repr(e)[:200]
            if o.type.name!="AnimationClip":continue
            try:
                t=o.read_typetree();c={"name":t["m_Name"],"size":o.byte_size,"seconds":round(t.get("m_MuscleClip",{}).get("m_StopTime",0),3)}
                if t.get("m_Legacy"):c["legacy"]={k:len(t.get(k) or ()) for k in LISTS};c["weighted"]=sum(x.get("weightedMode",0)!=0 for k in LISTS[:1]+LISTS[2:5] for y in t.get(k) or () for x in y["curve"]["m_Curve"])
                m=sum(b.get("typeID",b.get("classID"))==95 and b["customType"]==8 for b in t["m_ClipBindingConstant"]["genericBindings"]) if "m_ClipBindingConstant" in t else 0
                if m:c["muscles"]=m
                clips.append(c)
            except Exception as e:clips.append({"problem":repr(e)[:200]})
    except Exception as e:row["problem"]=repr(e)[:200]
    row["clips"]=len(clips);row["told"]=[c for c in clips if c.keys()&{"legacy","muscles","problem"}][:40]
    if any(c.keys()&{"legacy","muscles"} for c in clips):
        try:row["trees"]=[{"kind":o.type.name,"id":o.path_id,"file":o.assets_file.name,"tree":plain(o.read_typetree())} for o in objects if o.type.name in KINDS]
        except Exception as e:row["trees_problem"]=repr(e)[:200]
    return row
def main():
    folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True);s=importlib.util.spec_from_file_location("pilot",Path(__file__).with_name("pilot-unity.py"));pilot=importlib.util.module_from_spec(s);s.loader.exec_module(pilot)
    with ProcessPoolExecutor(4) as pool:rows=list(pool.map(look,pilot.get(folder,of="unity")+pilot.get(folder,of="unity-candidates")))
    trees=[{"repo":r["repo"],"path":r["path"],"unity":r["unity"],"objects":r.pop("trees")} for r in rows if "trees" in r]
    Path(sys.argv[2]+".trees").write_text(json.dumps(trees,separators=(",",":")),encoding="utf-8",newline="\n")
    Path(sys.argv[2]).write_text(json.dumps(rows,indent=1)+"\n",encoding="utf-8",newline="\n")
    for r in rows:
        if r["told"] or r.get("human_bones") or "problem" in r:print(r["repo"],r["path"],r.get("unity"),r.get("kinds"),r.get("human_bones"),r.get("problem",""),json.dumps(r["told"][:3]))
if __name__=="__main__":sys.exit(main())
