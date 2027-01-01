"""Pilot: textures of Unreal Engine 4 made larger in a small package. Does a program of others read the levels that were asked for?

    python scripts/pilot-unreal-grow.py UNREAL_MODELS.dll FOLDER [--out RESULT.json]     FOLDER gets the two public games of Unreal 4 out of benchmarks/samples.json

Every texture that can grow gets twice its size: a new largest level of bytes that no other texture has, and below it the levels that it had. CUE4Parse (Apache-2.0) then reads the game as it
is, and the new package alone; each level has to have the size and the SHA-256 that were asked for. Last, each asset is made small again and has to be the one of the game, byte for byte.
No game was started: that one shows a larger texture is no part of this."""
import argparse,hashlib,json,random,struct,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import assets,inside,repack,rework,uetex
GAMES=(("SwiftMJ","GAME_UE4_7"),("menchelab","GAME_UE4_24"));MOST=700*1024*1024
NUMBER={**{k:v[2] for k,v in uetex.FORMATS.items()},"B8G8R8A8":87}  # as it is stored, so nothing is turned
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(tool,paks,out,game,*more):
    r=subprocess.run(["dotnet",str(tool),str(paks),"--game",game,"--textures","--list","--out",str(out),*map(str,more)],capture_output=True,text=True,timeout=900)
    if not (out/"models.json").is_file():raise SystemExit("the reader failed: "+(r.stderr or r.stdout)[-900:])
    d=json.loads((out/"models.json").read_text(encoding="utf-8"));return {x["path"]:x for x in d["models"] if x["kind"]=="Texture2D"},d["not_read"]
def dds(form,wide,high,levels):b=uetex.FORMATS[form][0];return uetex.header(NUMBER[form],wide,high,len(levels),len(levels[0]) if b else wide*4,b)+b"".join(levels)
def one(tool,source,game,work):
    began=time.monotonic();path=next(source.rglob("*.pak"));pack=inside.PACKS["PAK"](path);parts=rework.parts_of(pack);files={};want={};old={};small={};no=Counter();r=random.Random(7);total=0
    for row in pack.rows:
        n=row["path"]
        if not n.endswith(".uasset") or (assets.old(b"".join(pack.pieces(row))) or {}).get("class")!="Texture2D":continue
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
    form=rework.small(str(pack.version));out=work/"Own_P.pak";repack.make(out,files,form,mount=pack.about["mount"]);root=pack.about["mount"].removeprefix("../../../")
    def check(got,asked):
        """A level of a block format may be told with the block of 4 that it fills."""
        bad=[];fine=0
        for n,(form,levels) in asked.items():
            x=(got.get(root+n) or {}).get("about") or {};have=[(z["width"],z["height"],z["sha256"]) for z in x.get("levels",[])]
            if len(have)==len(levels) and all(a[2]==z[2] and a[:2] in (z[:2],tuple(max(4,q) for q in z[:2])) for a,z in zip(have,levels)) and x["format"].removeprefix("PF_")==form and (x["width"],x["height"])==levels[0][:2]:fine+=1
            else:bad.append({"path":n,"asked":[z[:2] for z in levels],"read":[z[:2] for z in have],"format":x.get("format"),"same_pixels":[a[2]==z[2] for a,z in zip(have,levels)]})
        return {"textures":len(asked),"as_asked":fine,"not_as_asked":bad[:8]}
    was,_=read(tool,path.parent,work/"was",game);now,lost=read(tool,work,work/"now",game)
    return {"game":source.name.replace("__","/"),"textures_read_here":len(old),"levels":sum(len(v[1]) for v in old.values()),"the_game_as_it_is":check(was,old),"grown":check(now,want),"not_read":lost[:5],"small_again":dict(Counter(small.values())),"not_possible":dict(no),"package":{"form":form,"bytes":out.stat().st_size},"seconds":round(time.monotonic()-began,1)}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("tool",type=Path);a.add_argument("folder",type=Path);a.add_argument("--out",type=Path,default=Path("pilot-unreal-grow.json"));o=a.parse_args();end=[]
    for part,game in GAMES:
        subprocess.run([sys.executable,str(ROOT/"scripts/samples.py"),"get",str(o.folder),"--only",part],check=True);work=(o.folder/"grow"/part).absolute();work.mkdir(parents=True);end.append(one(o.tool.resolve(),next(o.folder.glob(part+"__*")).absolute(),game,work))
    o.out.write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(end,indent=1))
    raise SystemExit(0 if all(x[k]["as_asked"]==x[k]["textures"]>90 for x in end for k in ("the_game_as_it_is","grown")) and all("DIFFERENT" not in x["small_again"] for x in end) else 1)
if __name__=="__main__":main()
