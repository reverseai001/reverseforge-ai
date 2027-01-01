"""Study: can a game of Unreal whose program is not public be read with the list of properties of a version close to its own? Which properties have to leave the list?

    python scripts/study-unreal-names.py UNREAL_MODELS.dll CONTAINER.utoc LIST.usmap --game GAME_UE5_0 --only TEXT [--oodle LIBRARY] [--out OUT.json] [--fitted LIST.usmap]

One property after the other, then two at a time, is taken out of Skeleton, SkeletalMesh and AnimSequence. A list counts only when CUE4Parse then reads every such asset, and what comes out
is what Unreal wrote beside it: the triangles of each level, bones whose parents stand before them, and a movement with the length that its keys have."""
import argparse,itertools,json,os,struct,subprocess,sys,tempfile,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,inside,uenames
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("box",type=Path);a.add_argument("list",type=Path);a.add_argument("--game",required=True);a.add_argument("--only",required=True);a.add_argument("--oodle",type=Path);a.add_argument("--out",type=Path,default=Path("study-unreal-names.json"));a.add_argument("--fitted",type=Path);a.add_argument("--minutes",type=float,default=6);o=a.parse_args()
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    names=uenames.List(o.list.read_bytes());known=json.loads(json.dumps({c:[list(x[1:]) for x in names.places(c)] for c in ("Skeleton","SkeletalMesh","AnimSequence")}));end={"places":known,"objects":[],"tries":{}};hold=tempfile.TemporaryDirectory();work=Path(hold.name);count=itertools.count()
    def read(drop,see=False):
        to=work/str(next(count));to.mkdir();(to/"n.usmap").write_bytes(names.without(drop));subprocess.run(["dotnet",str(o.tool),str(o.box.parent),"--game",o.game,"--only",o.only,"--first","--mappings",str(to/"n.usmap"),"--out",str(to)],capture_output=True,text=True,timeout=120)
        try:rows=json.loads((to/"models.json").read_text(encoding="utf-8"))["models"]
        except (OSError,ValueError):return []
        for x in rows:x["files"]=[to/f for f in x["files"]]
        return rows
    def both(t):
        d={k:list(v) for k,v in drop.items()}
        for c,n in t:d.setdefault(c,[]).append(n)
        return d
    def bones(x):b=(x["about"] or {}).get("bones") or [];return len(b) if b and b[0]["parent"]==-1 and all(0<=y["parent"]<i for i,y in enumerate(b) if i) else 0
    def fine(x):
        d=x["about"] or {}
        if x["kind"]=="Skeleton":return bones(x)>0
        if x["kind"]=="AnimSequence":return not x["error"] and bool(x["files"]) and d.get("frames",0)>0 and 0<d.get("seconds",0)<3600
        if x["kind"]!="SkeletalMesh" or x["error"] or not x["files"] or not bones(x):return False
        try:m=gltf.read(x["files"][0].read_bytes())
        except (OSError,ValueError):return False
        return sum(len(p["faces"]) for p in m)==d["levels"][0]["triangles"]>0
    first=read({});paths={x["path"]:x["kind"] for x in first if x["kind"] in known};box=inside.PACKS["UTOC"](o.box);rows={r["path"]:r for r in box.rows};base=box.about["mount"].removeprefix("../../../")
    for p,kind in sorted(paths.items()):
        b=b"".join(box.pieces(rows[p.removeprefix(base)]));front,=struct.unpack_from("<I",b,4);off=struct.unpack_from("<7i",b,24);cooked,=struct.unpack_from("<I",b,20);row={"kind":kind,"asset":len(b),"front":front,"cooked":cooked,"parts":off,"list":[struct.unpack_from("<qq",b,e) for e in range(off[2],off[3]-71,72)],"before":(first and next(x for x in first if x["path"]==p and x["kind"]==kind))["error"],"notes":next(x for x in first if x["path"]==p and x["kind"]==kind).get("notes")};end["objects"].append(row);row["fills"]=[]
        for at,n in row["list"]:
            for begin in {front+at,front+at-cooked}:
                if not front<=begin<len(b)-4:continue
                try:f,z,v=uenames.filled(b,begin)
                except (ValueError,struct.error):continue
                row["fills"].append({"at":begin,"places":f[:80],"zero":z[:80],"values":b[v:v+400].hex()})
    drop={};stop=time.monotonic()+60*o.minutes
    for kind in ("Skeleton","SkeletalMesh","AnimSequence"):
        want=sum(k==kind for k in paths.values());own=list(dict.fromkeys((c,n) for c,n,_ in names.places(kind) if n))  # of the classes above it too;good=[];most=(0,[]);done=0
        for many in (0,1,2):
            tries=[list(t) for t in itertools.combinations(own,many)]
            def go(t):return (t,sum(x["kind"]==kind and fine(x) for x in read(both(t)))) if time.monotonic()<stop else (t,None)
            with ThreadPoolExecutor(4) as pool:got=list(pool.map(go,tries))
            done+=sum(n is not None for _,n in got);good=[t for t,n in got if n==want>0];most=max([most,*((n or 0,t) for t,n in got)],key=lambda x:x[0])
            if good:break
        end["tries"][kind]={"assets":want,"tried":done,"all_read":good[:40],"most_read":most};print(kind,json.dumps(end["tries"][kind]),flush=True)
        told=[tuple(x) for x in good if all(n in uenames.LATER.get(("5.1","5.0"),{}).get(c,()) for c,n in x)]
        if good:drop=both((told or good)[0])
    end["taken_out"]=drop;last=read(drop);end["read_in_the_end"]=[{"kind":x["kind"],"fine":fine(x),"bones":bones(x),"error":x["error"],"notes":x.get("notes"),**{k:v for k,v in (x["about"] or {}).items() if k in ("levels","frames","seconds","bounds")}} for x in last if x["kind"] in known]
    if o.fitted:o.fitted.write_bytes(names.without(drop))
    o.out.write_text(json.dumps(end,indent=1,default=str)+"\n",encoding="utf-8",newline="\n");print(json.dumps({"taken_out":drop,"read":end["read_in_the_end"]},indent=1,default=str))
if __name__=="__main__":main()
