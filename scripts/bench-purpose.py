"""How well the purpose of a texture is told, and whether one project helps another that shares no file with it.

    python scripts/bench-purpose.py get FOLDER                                  the material descriptions of open projects, and a sample of their pictures
    python scripts/bench-purpose.py measure FOLDER --made FOLDER_OF_textures.py [--out RESULT.json]
    python scripts/bench-purpose.py family FOLDER --mods FOLDER_OF_samples.py      the same question for names without an ending, and for mods of Skyrim
    python scripts/bench-purpose.py authors FOLDER [--out RESULT.json]          mods of several authors: each author is asked with what all the others teach
    python scripts/bench-purpose.py seed FOLDER                                 writes reverseforge/texture_habits.json again

The answer is what a material of the project says, or what the maker of the texture says. Each project is asked with the habits of all the others, never with its own.
The files stay in FOLDER, which must not be in the repository. Only words of names and their counts come with the engine."""
import argparse,json,os,subprocess,sys,time,urllib.parse,urllib.request
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor,ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import purpose
from reverseforge.texture_names import by_name
MATERIALS=["*.mat",*("*"+e+".meta" for e in (".png",".jpg",".tga",".tif",".tiff",".psd",".PNG",".TGA"))];SCENES=["*.tres","*.tscn","*.gltf"]
PROJECTS={"FPSSample":("Unity-Technologies/FPSSample","c8375e7cf29cd0bcc3764b0650028a99aecb7475","unity",MATERIALS),"BoatAttack":("Unity-Technologies/BoatAttack","6acf5f773a440030489cb5e2b3c009fb5fe1e8ce","unity",MATERIALS),"open-project-1":("UnityTechnologies/open-project-1","608eac98df29cd97821a6115cd52dfb9027345b1","unity",MATERIALS),"MixedRealityToolkit-Unity":("microsoft/MixedRealityToolkit-Unity","7b3b118410acc57ce65d374361cf8d811d955e6a","unity",MATERIALS),"glTF-Sample-Assets":("KhronosGroup/glTF-Sample-Assets","6927e3f720516e33929f0361d564a2c075f4b3d2","gltf",["*.gltf"]),"tps-demo":("godotengine/tps-demo","a82f15448e9b015440d3bbdf5e10801b260c4e9f","godot",SCENES),"godot-demo-projects":("godotengine/godot-demo-projects","64e8cd6dd1495acf1dfa1461d632b9b18abeab0e","godot",SCENES)}
# Loose models of mods for Skyrim and Fallout 4 whose authors gave them a licence (MIT, GPL): {author: [(repository, commit)]}. Only the models are fetched.
MODS={"APK-Skyrim":[("APK-Skyrim/Midas-Magic-Spells-for-Skyrim-FIXED","3fcc678b827f635f8e31a90be4ccde70785fc938")],"chesko256":[("chesko256/Campfire","50af95932ae57f2f1cf43a13e98cf22da572324c")],"DCCStudios":[("DCCStudios/F4Previewer","99b20084766a3189c23f87e14c6826fb5eba2f06")],"evodube":[("evodube/SkyrimYacht","230d6c9b63d9748d7565bb3156fe64da29807f07"),("evodube/SkyrimPainter","3223796ae7610d2538c96b21784340417b32c433")],"fadingsignal":[("fadingsignal/CampsiteFO4","37f2285c378e44f47224a3291f0646ae2e417061")],"servaltullius":[("servaltullius/SkyrimPoE","d6e991ec27f889a657270d71d9a1936f2466194e")],"zinattka":[("zinattka/FPVDrone","1bbb38495b335711b86389e6d683e58ff3c54fb2")]}
SHOWN=("glTF-Sample-Assets","tps-demo","godot-demo-projects")
def git(d,*a):subprocess.run(["git","-C",str(d),*a],check=True,capture_output=True,env={**os.environ,"GIT_LFS_SKIP_SMUDGE":"1","GIT_TERMINAL_PROMPT":"0"})
def clone(d,repo,ref,what):
    if not (d/".git").is_dir():d.mkdir(parents=True,exist_ok=True);git(d,"init","-q");git(d,"remote","add","origin",f"https://github.com/{repo}");git(d,"config","core.hooksPath","/dev/null");git(d,"sparse-checkout","set","--no-cone",*what);git(d,"fetch","-q","--depth","1","--filter=blob:none","origin",ref);git(d,"checkout","-q","FETCH_HEAD")
def get(folder):
    def one(x):
        name,(repo,ref,_,what)=x;d=folder/"projects"/name
        clone(d,repo,ref,what)
        if name not in SHOWN:return
        tree=defaultdict(list)
        for line in subprocess.run(["git","-C",str(d),"ls-tree","-r","-z","--name-only","HEAD"],check=True,capture_output=True).stdout.decode().split("\0"):tree[line.rsplit("/",1)[-1]].append(line)
        left=Counter();jobs=[]
        for (_,n),(k,_) in sorted(purpose.slots(d)[0].items(),key=lambda x:x[0][1]):
            h=tree.get(urllib.parse.unquote(n),[])
            if len(h)==1 and left[k]<45 and n.lower().endswith((".png",".jpg",".jpeg",".tga")):left[k]+=1;jobs.append((h[0],k))
        def fetch(j):
            i,(path,k)=j;to=folder/"pictures"/name/f"{i:03}-{k}"/path.rsplit("/",1)[-1]
            if to.is_file():return
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{ref}/{urllib.parse.quote(path)}",timeout=90) as r:b=r.read(6<<20)
            if len(b)<6<<20 and not b.startswith(b"version https://git-lfs"):to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(b)
        with ThreadPoolExecutor(8) as p:list(p.map(fetch,enumerate(jobs)))
    with ThreadPoolExecutor(4) as p:list(p.map(one,PROJECTS.items()));list(p.map(lambda x:clone(folder/"mods"/x[0].replace("/","__"),*x,["*.nif","*.NIF"]),[x for v in MODS.values() for x in v]))
def truth(folder):
    """{project: (engine, [(name, purpose)])}, with the two makers of textures under the names that they publish."""
    out={n:(e,[(x,k) for (_,x),(k,_) in purpose.slots(folder/"projects"/n)[0].items()]) for n,(_,_,e,_) in PROJECTS.items()};d=json.loads((ROOT/"benchmarks/textures.json").read_text(encoding="utf-8"))["makers"];own={"color":"Color","normal":"NormalGL","roughness":"Roughness","ao":"AmbientOcclusion","height":"Displacement","metallic":"Metalness","mask":"Opacity","emissive":"Emission"}
    out["polyhaven"]=("",[(u.rsplit("/",1)[-1],k) for m in d["polyhaven"]["materials"] for k,u in m["files"]]);out["ambientcg"]=("",[(f"{m['id']}_1K-JPG_{own[k]}.jpg",k) for m in d["ambientcg"]["materials"] for k in m["sha256"]]);return out
def mods(folder):
    """{author: (engine, [(name, purpose)])} from the materials in their models."""
    return {a:("creation",sorted({(n.lower(),k) for repo,_ in v for (_,n),(k,_) in purpose.slots(folder/"mods"/repo.replace("/","__"))[0].items()})) for a,v in MODS.items()}
def shows(p):
    from PIL import Image
    with Image.open(p) as i:return purpose.look(i)
def rate(rows):
    """rows: [(answer of tell, right purpose)]"""
    n=len(rows);t=lambda k:purpose.TREAT.get(k,"data");said=[(a,k) for a,k in rows if a["purpose"]];kind=[(a,k) for a,k in rows if a["treat"]];sure=[(a,k) for a,k in rows if a["trust"]=="likely"];r=lambda x,y:round(x/y,3) if y else None
    return {"textures":n,"purpose_told":r(len(said),n),"purpose_right_of_told":r(sum(a["purpose"]==k for a,k in said),len(said)),"treatment_told":r(len(kind),n),"treatment_right_of_told":r(sum(a["treat"]==t(k) for a,k in kind),len(kind)),"likely":r(len(sure),n),"likely_right":r(sum(a["purpose"]==k for a,k in sure),len(sure)),"wrong_treatments":dict(Counter(f"{t(k)} taken for {a['treat']}" for a,k in kind if a["treat"]!=t(k)).most_common(4))}
def measure(folder,made,out):
    began=time.time();T=truth(folder);H={n:(e,purpose.habits(v)) for n,(e,v) in T.items()};words=LISTS;pictures=defaultdict(list)
    for p in sorted((folder/"pictures").rglob("*")):
        if p.is_file():pictures[p.parts[-3]].append((p,p.parts[-2].split("-",1)[1]))
    if made:
        for p in sorted(made.rglob("*.jpg")):pictures[p.parts[-3]].append((p,p.stem))
    with ProcessPoolExecutor(3) as e:seen={n:list(e.map(shows,[p for p,_ in v],chunksize=8)) for n,v in pictures.items()}
    rows=[];old=lambda n:{"gloss":"packed","ui":"color"}.get(by_name(n)["role"],by_name(n)["role"])
    for n,(engine,v) in T.items():
        others=[h for m,h in H.items() if m!=n];r={"project":n,"engine":engine or None,"textures":len(v),"names_before":{"purpose_told":round(sum(old(x) is not None for x,_ in v)/len(v),3),"purpose_right_of_told":round(sum(old(x)==k for x,k in v)/max(1,sum(old(x) is not None for x,_ in v)),3)}}
        r["word_lists_only"]=rate([(purpose.tell(x,known=words,engine=engine),k) for x,k in v]);r["with_other_projects"]=rate([(purpose.tell(x,known=words+others,engine=engine),k) for x,k in v])
        if n in pictures:
            real=n in SHOWN;named=lambda p,k:p.name if real else next(x for x,q in v if q==k)
            r["pixels_only"]=rate([(purpose.tell("",shows=s,known=words+others,engine=engine),k) for (p,k),s in zip(pictures[n],seen[n])]);r["names_and_pixels"]=rate([(purpose.tell(named(p,k),shows=s,known=words+others,engine=engine),k) for (p,k),s in zip(pictures[n],seen[n])])
        rows.append(r)
    def all_(key):
        x=[(r[key],r[key]["textures"]) for r in rows if key in r];told=lambda a:sum(q[a+"_told"]*n for q,n in x);right=lambda a:sum((q[a+"_right_of_told"] or 0)*q[a+"_told"]*n for q,n in x);N=sum(n for _,n in x);return {"textures":N,**{f"{a}_{w}":round(f/g,3) for a in ("purpose","treatment") for w,f,g in (("right_of_all",right(a),N),("right_of_told",right(a),told(a)))}}
    d={"schema_version":1,"kind":"purpose","all":{k:all_(k) for k in ("word_lists_only","with_other_projects","pixels_only","names_and_pixels")},"names_before_right_of_all":round(sum(r["names_before"]["purpose_told"]*r["names_before"]["purpose_right_of_told"]*r["textures"] for r in rows)/sum(r["textures"] for r in rows),3),"rows":rows,"seconds":round(time.time()-began,1)}
    if out:out.write_text(json.dumps(d,indent=1)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(d["all"],indent=1),d["names_before_right_of_all"],d["seconds"])
    for r in rows:print(r["project"],r["names_before"],*(f"\n     {k}: {r[k]}" for k in ("word_lists_only","with_other_projects","pixels_only","names_and_pixels") if k in r))
LISTS=[purpose.words()]
def family(folder,mods,out):
    """Textures whose name says nothing by itself: what are the ones that stand beside door_n.dds, and what are the others? No texture is counted with the habits of its own project."""
    T=truth(folder)
    for m in mods.iterdir() if mods else ():
        try:v=purpose.slots(m)[0] if m.is_dir() else {}
        except ValueError:continue
        if v:T.setdefault("Skyrim: "+m.name.split("__")[0],("creation",[]))[1].extend((n.lower(),k) for (_,n),(k,_) in v.items())
    T={n:(e,sorted(set(v))) for n,(e,v) in T.items()};H={n:(e,purpose.habits(v)) for n,(e,v) in T.items()};rows=[]
    for n,(engine,v) in T.items():
        known=LISTS+[h for m,h in H.items() if m!=n];kin=purpose.families((x for x,_ in v),known);c={k:Counter() for k in ("family","others")};told=Counter()
        for x,k in v:
            a=[purpose.tell(x,engine=engine,known=known,family=f) for f in (False,purpose.plain(x) in kin)]
            for w,t in zip(("without","with"),a):told[w+("_right" if t["treat"]==purpose.TREAT.get(k,"data") else "_wrong" if t["treat"] else "_silent")]+=1
            if not any(b.startswith("name") for b in a[0]["by"]):c["family" if purpose.plain(x) in kin else "others"][k]+=1
        rows.append({"project":n,"engine":engine or None,"textures":len(v),"name_says_nothing":{k:dict(x) for k,x in c.items()},**dict(sorted(told.items()))})
    d={"schema_version":1,"kind":"purpose-family","rows":rows}
    if out:out.write_text(json.dumps(d,indent=1)+"\n",encoding="utf-8",newline="\n")
    for r in rows:print(r)
def authors(folder,out):
    """What the habits of others are worth for a mod. Many mods name textures of the game, so the same name can stand in two of them: those are counted apart. The nine projects are asked too, because what helps one engine must not harm another."""
    M=mods(folder);T={n:(e,sorted(set(v))) for n,(e,v) in truth(folder).items()}|M;H={n:(e,purpose.habits(v)) for n,(e,v) in T.items()};rows=[]
    for n,(e,v) in T.items():
        c=defaultdict(Counter);same={x for m,(_,w) in M.items() if m!=n for x,_ in w} if n in M else set()
        for way in ("word_lists","other_engines","all_others_without_plain_names","all_others"):
            known=LISTS+[(f,{s:k for s,k in h.items() if s[0]!="plain" or way=="all_others"}) for m,(f,h) in H.items() if m!=n and way!="word_lists" and (way!="other_engines" or f!="creation")];kin=purpose.families((x for x,_ in v),known)
            for x,k in v:t=purpose.tell(x,engine=e,known=known,family=purpose.plain(x) in kin);c[way+("_same_name" if x in same else "")]["right" if t["treat"]==purpose.TREAT.get(k,"data") else "wrong" if t["treat"] else "silent"]+=1
        rows.append({"author" if n in M else "project":n,"engine":e or None,"textures":len(v),**{k:dict(sorted(x.items())) for k,x in c.items()}})
    total={}
    for r in rows:
        t=total.setdefault("mods" if "author" in r else "projects",{})
        for k,x in r.items():
            if isinstance(x,dict):t[k]=dict(sorted((Counter(t.get(k,{}))+Counter(x)).items()))
    d={"schema_version":1,"kind":"purpose-authors","all":total,"rows":rows}
    if out:out.write_text(json.dumps(d,indent=1)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(total,indent=1))
def seed(folder):
    out=[]
    for n,(e,v) in (truth(folder)|mods(folder)).items():
        h={"|".join(s):dict(c.most_common()) for s,c in sorted(purpose.habits(v).items())};out.append({"from":n,"engine":e,"textures":len(v),"signs":h})
    d={"schema_version":1,"about":"Words in the names of textures of public projects, and how often a material uses such a texture for what. Made by scripts/bench-purpose.py seed.","sources":out}
    (ROOT/"reverseforge/texture_habits.json").write_text(json.dumps(d,separators=(",",":")).replace('{"from"','\n{"from"')+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("do",choices=("get","measure","seed","family","authors"));a.add_argument("folder",type=Path);a.add_argument("--made",type=Path);a.add_argument("--mods",type=Path);a.add_argument("--out",type=Path);a=a.parse_args()
    get(a.folder) if a.do=="get" else seed(a.folder) if a.do=="seed" else family(a.folder,a.mods,a.out) if a.do=="family" else authors(a.folder,a.out) if a.do=="authors" else measure(a.folder,a.made,a.out)
