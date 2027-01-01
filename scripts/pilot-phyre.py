"""Pilot: textures of PhyreEngine (Final Fantasy X/X-2 HD and XII keep theirs so) against a reader of others.

    python scripts/pilot-phyre.py FOLDER --witness PROGRAM [--out RESULT.json]

No file of a game is used: the files are written by tests/phyre_files.py. So this shows that two programs with no part in each other agree about the form, and not that a file of
Final Fantasy goes through. The program is scripts/phyre-witness.rs around smbedit-core (MIT), whose own tests hold it against every file of the game that it is made for."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import phyre
from tests.phyre_files import texture
def some(form,w,h,n,seed):return bytes((i*i//7+i*13+seed)%256 for i in range(phyre._chain(form,w,h,n)))
def rows(b,w):return b"".join(reversed([b[i:i+w] for i in range(0,len(b),w)]))
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--witness",required=True);a.add_argument("--out",type=Path);a=a.parse_args();a.folder.mkdir(parents=True);made={};bad=[];count={};out=[]
    def seen(ok,what,*more):
        count[what]=count.get(what,0)+1
        if not ok:bad.append([what,*map(str,more)])
    for form in ("DXT1","DXT3","DXT5","RGBA8","ARGB8"):
        for w,h,n in ((32,16,6),(64,64,1),(128,32,8),(16,256,9)):
            N=n+1 if n>1 else 1;k=f"{form.lower()}-{w}x{h}-{n}";small=texture(form,w,h,n,some(form,w,h,n,1),whole=False,path=k+".dds");big=texture(form,2*w,2*h,N,some(form,2*w,2*h,N,2),whole=False,path=k+".dds");made[k]=(form,w,h,n,small,big);(a.folder/f"{k}.small.phyre").write_bytes(small);(a.folder/f"{k}.big.phyre").write_bytes(big)
    r=subprocess.run([a.witness,str(a.folder)],capture_output=True,text=True,timeout=300);said={x[0]:x[1:] for x in (l.split("\t") for l in r.stdout.splitlines())}
    for k,(form,w,h,n,small,big) in made.items():
        s=said.get(k+".small.phyre",["no",r.stderr[-300:]]);out.append({"file":k,"said":s});seen(s[0]=="ok","read by the other program",k,s)
        if s[0]!="ok":continue
        seen(s[1]=="true","written again byte for byte by it",k);seen(s[2:6]==[form,str(w),str(h),str(n)],"format, size and levels",k,s);seen(s[6:10]==["3","1","PAssetReference,PTexture2D",k+".dds"],"pointers, strings, classes and name",k,s)
        # It turns the picture over, because in its game the first row is the lower one. Plain pixels can be turned back row by row; blocks are held against each other through the next check.
        d=(a.folder/f"{k}.small.dds").read_bytes();mine=phyre.dds(phyre.File(small))
        if form in ("RGBA8","ARGB8"):
            px=d[128:][:w*h*4];seen((phyre._swap(rows(px,w*4)) if form=="ARGB8" else rows(px,w*4))==mine[148:][:w*h*4],"every pixel of the first level",k)
        seen((a.folder/f"{k}.small.theirs").read_bytes()==bytes(phyre.put(phyre.File(small),phyre.dds(phyre.File(big)))),"another size put in: the same file, byte for byte",k)
    result={"schema_version":1,"kind":"phyre","witness":"smbedit-core 4f201cf0 (MIT)","files":len(made)*2,"checked":sum(count.values()),"wrong":len(bad),"by_kind":count,"first_wrong":bad[:10],"rows":out,"scope":"Files of the tests. No file of Final Fantasy was opened."}
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=1))
    if a.out:a.out.write_text(json.dumps(result,indent=1)+"\n",encoding="utf-8",newline="\n")
    return bool(bad)
if __name__=="__main__":sys.exit(main())
