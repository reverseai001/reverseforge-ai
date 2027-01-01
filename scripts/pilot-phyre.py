"""Pilot: textures and models of PhyreEngine (Final Fantasy X/X-2 HD and XII keep theirs so) against a reader of others.

    python scripts/pilot-phyre.py FOLDER --witness PROGRAM [--out RESULT.json]

No file of a game is used: the files are written by tests/phyre_files.py. So this shows that two programs with no part in each other agree about the form, and not that a file of
Final Fantasy goes through. The program is scripts/phyre-witness.rs around smbedit-core (MIT), whose own tests hold it against every file of the game that it is made for."""
import argparse,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,phyre,phyre_mesh
from tests.phyre_files import model,texture
from tests.test_phyre_mesh import cornered,edit,remade,taller
# Every way to write the tables that bind objects, with the streams of a vertex apart and side by side, with and without bones.
MODELS={f"{'-'.join(map(str,ways))}.{name}":model(ways=ways,paint=3,wide=True,**more) for ways in ((0,),(1,),(2,),(3,),(4,),(5,),(6,),(1,4,2,6,3)) for name,more in (("apart",{}),("beside",{"together":True,"form":(3,15)}),("strip",{"strip":True,"bones":False}))}
def bent(name,what,rows):
    """A small change as an editor makes it: a point, a place on the picture and the weights of a bone."""
    if name=="Board#0" and what=="POSITION":rows[2]=[1.5,1.25,-.5]
    elif name=="Board#0" and what=="TEXCOORD_0":rows[1]=[.5,.125]
    elif name=="Pole#1" and what=="POSITION":rows[11][0]-=.5
    else:return None
    return rows
def parts(b):
    """What we read, in the form in which the other program says it."""
    s=phyre_mesh.Model(b);wear=phyre_mesh.materials(s.f);out=[]
    def world(i):return s.local[i] if s.above[i] is None else gltf.times(world(s.above[i]),s.local[i])
    for p in s.parts:
        m=world(p.node);flat=lambda rows:[x for r in rows for x in r];turned=[gltf._unit([sum(m[4*c+r]*v[c] for c in range(3)) for r in range(3)]) for v in p.normals]
        out.append([p.name.rsplit("#",1)[0],s.called.get(p.wears.key,""),",".join(f"{k}={v}" for k,v in wear[p.wears.key].items()),str(bool(p.skin)).lower(),flat(p.faces),flat(gltf.at(m,x) for x in p.at),flat(turned),flat(p.uv),flat(x[:3] for x in p._rows("color"))])
    return out
def some(form,w,h,n,seed):return bytes((i*i//7+i*13+seed)%256 for i in range(phyre._chain(form,w,h,n)))
def rows(b,w):return b"".join(reversed([b[i:i+w] for i in range(0,len(b),w)]))
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--witness",required=True);a.add_argument("--out",type=Path);a=a.parse_args();a.folder.mkdir(parents=True);made={};bad=[];count={};unseen={};out=[]
    def seen(ok,what,*more):
        count[what]=count.get(what,0)+1
        if not ok:bad.append([what,*map(str,more)])
    for form in ("DXT1","DXT3","DXT5","RGBA8","ARGB8"):
        for w,h,n in ((32,16,6),(64,64,1),(128,32,8),(16,256,9)):
            N=n+1 if n>1 else 1;k=f"{form.lower()}-{w}x{h}-{n}";small=texture(form,w,h,n,some(form,w,h,n,1),whole=False,path=k+".dds");big=texture(form,2*w,2*h,N,some(form,2*w,2*h,N,2),whole=False,path=k+".dds");made[k]=(form,w,h,n,small,big);(a.folder/f"{k}.small.phyre").write_bytes(small);(a.folder/f"{k}.big.phyre").write_bytes(big)
    for k,b in MODELS.items():
        new,_=phyre_mesh.from_glb(b,edit(phyre_mesh.to_glb(b)[0],bent));(a.folder/f"{k}.model.phyre").write_bytes(b);(a.folder/f"{k}.changed.model.phyre").write_bytes(new)
        turned=[(0,(0,0,0,1)),(.3,(0,0,.6,.8)),(1.1,(0,0,-.6,.8)),(2,(0,0,0,1))];new,_=phyre_mesh.from_glb(b,remade(phyre_mesh.to_glb(b)[0],{"Board#0":cornered,"Pole#1":taller},{("Upper","rotation"):(False,turned)}));(a.folder/f"{k}.anew.model.phyre").write_bytes(new)
    r=subprocess.run([a.witness,str(a.folder)],capture_output=True,text=True,timeout=300);lines=[l.split("\t") for l in r.stdout.splitlines()];said={x[0]:x[1:] for x in lines if x[1]!="part"}
    for k,(form,w,h,n,small,big) in made.items():
        s=said.get(k+".small.phyre",["no",r.stderr[-300:]]);out.append({"file":k,"said":s});seen(s[0]=="ok","read by the other program",k,s)
        if s[0]!="ok":continue
        seen(s[1]=="true","written again byte for byte by it",k);seen(s[2:6]==[form,str(w),str(h),str(n)],"format, size and levels",k,s);seen(s[6:10]==["3","1","PAssetReference,PTexture2D",k+".dds"],"pointers, strings, classes and name",k,s)
        # It turns the picture over, because in its game the first row is the lower one. Plain pixels can be turned back row by row; blocks are held against each other through the next check.
        d=(a.folder/f"{k}.small.dds").read_bytes();mine=phyre.dds(phyre.File(small))
        if form in ("RGBA8","ARGB8"):
            px=d[128:][:w*h*4];seen((phyre._swap(rows(px,w*4)) if form=="ARGB8" else rows(px,w*4))==mine[148:][:w*h*4],"every pixel of the first level",k)
        seen((a.folder/f"{k}.small.theirs").read_bytes()==bytes(phyre.put(phyre.File(small),phyre.dds(phyre.File(big)))),"another size put in: the same file, byte for byte",k)
    for k in MODELS:
        for name in (f"{k}.model.phyre",f"{k}.changed.model.phyre",f"{k}.anew.model.phyre"):
            s=said.get(name,["no",r.stderr[-300:]]);b=(a.folder/name).read_bytes();out.append({"file":name,"said":s});seen(s[0]=="ok" and s[1]=="true","model read by the other program and written again byte for byte",name,s)
            theirs=[x[2:] for x in lines if x[0]==name and x[1]=="part"];mine=parts(b);seen(len(theirs)==len(mine)==2,"as many parts",name,len(theirs),len(mine))
            for x,y in zip(mine,theirs):
                for j,what in enumerate(("name of the node","name of the material","textures of the material","whether it has bones")):seen(x[j]==y[j],what,name,x[j],y[j])
                for j,what in enumerate(("faces","places in the scene","normals in the scene","uv","colors"),4):
                    # It looks at the first stream alone when several lie side by side.
                    if j>5 and ".beside." in name and not y[j]:unseen[what]=unseen.get(what,0)+1;continue
                    t=[float(v) for v in y[j].split()];seen(len(t)==len(x[j]) and all(abs(p-q)<1e-5 for p,q in zip(t,x[j])),what,name,x[j][:6],t[:6])
    result={"schema_version":1,"kind":"phyre","witness":"smbedit-core 4f201cf0 (MIT)","files":len(made)*2+3*len(MODELS),"checked":sum(count.values()),"wrong":len(bad),"by_kind":count,"not_read_by_the_other_program":unseen,"first_wrong":bad[:10],"rows":out,"scope":"Files of the tests. No file of Final Fantasy was opened."}
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=1))
    if a.out:a.out.write_text(json.dumps(result,indent=1)+"\n",encoding="utf-8",newline="\n")
    return bool(bad)
if __name__=="__main__":sys.exit(main())
