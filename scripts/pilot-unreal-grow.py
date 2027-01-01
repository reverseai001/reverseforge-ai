"""Pilot: textures of Unreal made larger in a small package, as a PAK (Unreal 4) and as a container (Unreal 5.0, 5.1, 5.3, 5.8 and 6.0). Does a program of others read the levels that were asked for?

    python scripts/pilot-unreal-grow.py UNREAL_MODELS.dll FOLDER [--retoc retoc] [--oodle LIBRARY] [--five] [--out RESULT.json]     --five: only the games of 5.0 and 5.1     FOLDER: the one of pilot-unreal-models.py, after it ran; it gets the two public games of Unreal 4 and one mod too

Every texture that can grow gets twice its size: a new largest level of bytes that no other texture has, and below it the levels that it had. CUE4Parse (Apache-2.0) then reads the game as it
is, and the new package alone; each level has to have the size and the SHA-256 that were asked for. Last, each asset is made small again and has to be the one of the game, byte for byte.
retoc (MIT) checks the hashes of each new container; 0.1.5 does not know the version of 6.0. The mod of 5.3 comes without the lists of its game, so CUE4Parse gets those of a 5.8 project: what it says counts there only as far as it reads the old textures rightly.
No game was started: that one shows a larger texture is no part of this."""
import argparse,hashlib,json,os,random,struct,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import assets,inside,repack,rework,uesmall,uetex
GAMES=(("SwiftMJ","GAME_UE4_7"),("menchelab","GAME_UE4_24"));BOXES=("UE5_8","UE6_0");MOST=700*1024*1024
NUMBER={**{k:v[2] for k,v in uetex.FORMATS.items()},"B8G8R8A8":87}  # as it is stored, so nothing is turned
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(tool,paks,out,game,*more):
    r=subprocess.run(["dotnet",str(tool),str(paks),"--game",game,"--textures","--list","--out",str(out),*map(str,more)],capture_output=True,text=True,timeout=900)
    if not (out/"models.json").is_file():raise SystemExit("the reader failed: "+(r.stderr or r.stdout)[-900:])
    d=json.loads((out/"models.json").read_text(encoding="utf-8"));return {x["path"]:x for x in d["models"] if x["kind"]=="Texture2D"},d["not_read"]
def dds(form,wide,high,levels):b=uetex.FORMATS[form][0];return uetex.header(NUMBER[form],wide,high,len(levels),len(levels[0]) if b else wide*uetex.PIXEL[form],b)+b"".join(levels)
def one(tool,source,game,work,path=None,more=(),retoc=None):
    began=time.monotonic();path=path or next(source.rglob("*.pak"));box=path.suffix==".utoc";pack=inside.PACKS["UTOC" if box else "PAK"](path);parts=rework.parts_of(pack);files={};want={};old={};small={};no=Counter();r=random.Random(7);total=0
    for row in pack.rows:
        n=row["path"]
        if not n.endswith(".uasset"):continue
        whole=b"".join(pack.pieces(row));kind=((assets.old(whole) if not box else assets.zen(whole,{})) or {}).get("class")
        if kind!="Texture2D" and (kind or not box or b"PF_" not in whole):continue  # a container before 5.3 may not tell the class here
        p=rework._unreal(path,n,pack,parts);end,b,bulk=rework._pixels(p);head=p[".uasset"][1] if end==".uexp" else None
        try:t=uetex.find(b,len(bulk))
        except ValueError as e:no[str(e)]+=1;continue
        have=[(b if w=="asset" else bulk)[at:at+k] for w,at,k,_,_ in t["levels"]];old[n]=(t["format"],[(x[3],x[4],sha(d)) for x,d in zip(t["levels"],have)]);wide,high=t["width"],t["height"];k=uetex.size(t["format"],2*wide,2*high)
        if total+k*4//3>MOST:no["left out, so that the package stays small"]+=1;continue
        large=b"".join(r.randbytes(min(1<<24,k-i)) for i in range(0,k,1<<24));levels=[large,*have] if len(have)>1 else [large]  # Python 3.12 gives no more than 256 MB at once
        try:now=uetex.resize(head,b,bulk,dds(t["format"],2*wide,2*high,levels))
        except ValueError as e:no[str(e)]+=1;continue
        try:same=uetex.resize(*now,dds(t["format"],wide,high,have))==(head,b,bulk);small[n]="the same bytes" if same else "DIFFERENT"
        except ValueError as e:small[n]=str(e)
        new={end:now[1],".ubulk":now[2],**({".uasset":now[0]} if head is not None else {})};total+=sum(map(len,new.values()));files.update({p[e][0]:new[e] for e in p});want[n]=(t["format"],[(max(1,2*wide>>i),max(1,2*high>>i),sha(d)) for i,d in enumerate(levels)])
    if box:form="utoc";out=work/"Own_P.utoc";uesmall.make(path,out,files)
    else:form=rework.small(str(pack.version));out=work/"Own_P.pak";repack.make(out,files,form,mount=pack.about["mount"])
    root=pack.about["mount"].removeprefix("../../../")
    def check(got,asked):
        """A level of a block format may be told with the block of 4 that it fills."""
        bad=[];fine=0
        for n,(form,levels) in asked.items():
            x=(got.get(root+n) or got.get(n) or {}).get("about") or {};have=[(z["width"],z["height"],z["sha256"]) for z in x.get("levels",[])]
            if len(have)==len(levels) and all(a[2]==z[2] and a[:2] in (z[:2],tuple(max(4,q) for q in z[:2])) for a,z in zip(have,levels)) and x["format"].removeprefix("PF_")==form and (x["width"],x["height"])==levels[0][:2]:fine+=1
            else:bad.append({"path":n,"asked":[z[:2] for z in levels],"read":[z[:2] for z in have],"format":x.get("format"),"same_pixels":[a[2]==z[2] for a,z in zip(have,levels)]})
        return {"textures":len(asked),"as_asked":fine,"not_as_asked":bad[:8]}
    was,_=read(tool,path.parent,work/"was",game,*more);now,lost=read(tool,work,work/"now",game,*more);said={}
    if retoc and box:q=subprocess.run([retoc,"verify",str(out)],capture_output=True,text=True);said={"retoc":{"ended":q.returncode,"said":(q.stdout+q.stderr).strip()[-200:]}}
    return {"game":source.name.replace("__","/"),"textures_read_here":len(old),"levels":sum(len(v[1]) for v in old.values()),"the_game_as_it_is":check(was,old),"grown":check(now,want),"not_read":lost[:5],"small_again":dict(Counter(small.values())),"not_possible":dict(no),"package":{"form":form,"bytes":sum(p.stat().st_size for p in (uesmall.beside(out) if box else [out]))},**said,"seconds":round(time.monotonic()-began,1)}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("folder",type=Path);a.add_argument("--retoc");a.add_argument("--oodle",type=Path);a.add_argument("--five",action="store_true");a.add_argument("--out",type=Path,default=Path("pilot-unreal-grow.json"));o=a.parse_args();end=[]
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    five=[]
    if o.oodle:  # packed with Oodle, and read with the list of properties out of the program of the second one
        for part,game,name in (("Chuchocoronel","GAME_UE5_0","OrigamiSiege-Windows.utoc"),("mathworks-robotics","GAME_UE5_1","AutonomousExcavator-Windows.utoc")):
            source=next(o.folder.glob(part+"__*")).absolute();path=next(source.rglob(name));work=(o.folder/"grow"/game).absolute();work.mkdir(parents=True);five.append(one(o.tool.resolve(),source,game,work,path,("--global",path.parent/"global.utoc","--mappings",(o.folder/"found.usmap").absolute()),o.retoc))
    right=all(x[k]["as_asked"]==x[k]["textures"]>90 for x in five for k in ("the_game_as_it_is","grown")) and all("DIFFERENT" not in x["small_again"] and x.get("retoc",{"ended":0})["ended"]==0 for x in five)
    if o.five:o.out.write_text(json.dumps(five,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(five,indent=1));raise SystemExit(0 if five and right else 1)
    for part,game in GAMES:
        subprocess.run([sys.executable,str(ROOT/"scripts/samples.py"),"get",str(o.folder),"--only",part],check=True);work=(o.folder/"grow"/part).absolute();work.mkdir(parents=True);end.append(one(o.tool.resolve(),next(o.folder.glob(part+"__*")).absolute(),game,work))
    fix=next(o.folder.glob("FabianFG__CUE4Parse")).absolute()/"CUE4Parse.Tests/Fixtures"
    for e in BOXES:
        work=(o.folder/"grow"/e).absolute();work.mkdir(parents=True);own=fix/e/"IoStore/Tagged";end.append({**one(o.tool.resolve(),fix,"GAME_"+e,work,next((own/"Uncompressed").glob("*.utoc")),("--global",own/"global.utoc"),o.retoc),"game":e})
    subprocess.run([sys.executable,str(ROOT/"scripts/samples.py"),"get",str(o.folder),"--only","cfa911"],check=True);work=(o.folder/"grow/mod").absolute();work.mkdir();usmap=(o.folder/"UE5_8.usmap").absolute();end.append(one(o.tool.resolve(),next(o.folder.glob("cfa911__*")).absolute(),"GAME_UE5_3",work,next(o.folder.glob("cfa911__*/**/MRDark_P.utoc")).absolute(),("--global",fix/"UE5_8/IoStore/Unversioned/global.utoc",*(("--mappings",usmap) if usmap.is_file() else ())),o.retoc))
    o.out.write_text(json.dumps(end+five,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(end+five,indent=1))
    raise SystemExit(0 if right and all(x[k]["as_asked"]==x[k]["textures"]>(90 if i<2 else 7) for i,x in enumerate(end[:-1]) for k in ("the_game_as_it_is","grown")) and all("DIFFERENT" not in x["small_again"] and x.get("retoc",{"ended":0})["ended"]==0 for x in end if x["game"]!="UE6_0") else 1)
if __name__=="__main__":main()
