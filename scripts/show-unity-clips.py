"""The animations of the public bundles of benchmarks/unity.json as Unity keeps them: every AnimationClip with its tree of fields, and the objects that it may move.

    python scripts/show-unity-clips.py FOLDER RESULT.json     needs: pip install UnityPy==1.25.0

For whoever writes or doubts the reader: what is in RESULT.json comes from UnityPy (MIT) alone. The bundles are published under open licences and are not kept here."""
import importlib.util,json,sys
from pathlib import Path
KINDS=("AnimationClip","GameObject","Transform","RectTransform","Animator","Animation","AnimatorController","AnimatorOverrideController","Avatar","SkinnedMeshRenderer")
def plain(x):
    if isinstance(x,dict):return {k:plain(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [plain(v) for v in x]
    return bytes(x).hex() if isinstance(x,(bytes,bytearray,memoryview)) else x
def main():
    folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True);import UnityPy
    s=importlib.util.spec_from_file_location("pilot",Path(__file__).with_name("pilot-unity.py"));pilot=importlib.util.module_from_spec(s);s.loader.exec_module(pilot);out=[]
    for about,p in pilot.get(folder):
        objects=[o for o in UnityPy.load(p.read_bytes()).objects];clips=[o for o in objects if o.type.name=="AnimationClip"]
        if not clips:continue
        rows=[]
        for o in objects:
            if o.type.name not in KINDS:continue
            row={"kind":o.type.name,"id":o.path_id,"file":o.assets_file.name,"size":o.byte_size}
            try:row["tree"]=plain(o.read_typetree())
            except Exception as e:row["problem"]=f"{type(e).__name__}: {str(e)[:200]}"
            rows.append(row)
        out.append({"repo":about["repo"],"path":about["path"],"license":about["license"],"unity":str(clips[0].assets_file.unity_version),"objects":rows});print(about["repo"],len(clips),"clips",flush=True)
    Path(sys.argv[2]).write_text(json.dumps(out,separators=(",",":")),encoding="utf-8",newline="\n")
if __name__=="__main__":sys.exit(main())
