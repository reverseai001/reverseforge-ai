"""Pilot: the movements of a whole public game of Unreal, most of them packed with ACL. ACL itself (MIT) reads the same blocks, before and after the engine changed them.

    python scripts/pilot-unreal-acl.py GAME.utoc WITNESS RESULT.json [--oodle LIBRARY] [--minutes 4]     WITNESS: scripts/acl-witness.cpp, compiled

No list of names is needed. Nothing of the game is started or kept: the result holds numbers and the names of files. What CUE4Parse makes of the same movements is the matter of pilot-unreal-moves.py."""
import argparse,json,os,random,re,struct,subprocess,sys,tempfile,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/"scripts"))
from reverseforge import acl,inside,ueanim,uetex
from tests.test_acl import smooth
def front(path,b):
    """What stands in front of an asset that cannot grow: numbers only."""
    return {"path":path,"size":len(b),"first":b[:96].hex(),**({k:z[k] for k in ("front","off","levels")} if (z:=uetex._zen(b)) else {}),"objects":[struct.unpack_from("<qq",b,at) for at in range(z["off"][2],z["off"][3]-71,72)][:12] if z else None}
def main():
    a=argparse.ArgumentParser();a.add_argument("box",type=Path);a.add_argument("witness");a.add_argument("out",type=Path);a.add_argument("--oodle",type=Path);a.add_argument("--minutes",type=float,default=4);o=a.parse_args();start=time.monotonic()
    if o.oodle:os.environ["REVERSEFORGE_OODLE"]=str(o.oodle.resolve())
    import importlib;seen=importlib.import_module("pilot-acl")
    pack=inside.PACKS["UTOC"](o.box);n=Counter();why=Counter();forms=Counter();worst={"read":0.0,"asked":0.0};wrong=[];about=[];r=random.Random(3);kept={};fronts=[];rows=sorted((x for x in pack.rows if x["path"].endswith(".uasset")),key=lambda x:(not any(w in x["path"] for w in("nim","/A_","/AS_","/MM_","/MF_")),x["path"]))
    with tempfile.TemporaryDirectory() as t:
        before=Path(t,"before");after=Path(t,"after");before.mkdir();after.mkdir()
        for i,x in enumerate(rows):
            if time.monotonic()-start>60*o.minutes:n["assets not looked at, for want of time"]=len(rows)-i;break
            n["assets"]+=1
            try:b=b"".join(pack.pieces(x))
            except Exception as e:why[f"asset: {type(e).__name__}: {e}"[:160]]+=1;continue
            if acl.TAG not in b and b"AnimSequence" not in b and b"AnimCompress" not in b:continue
            try:f=ueanim.find(b);m=ueanim.read(b) if f else None
            except ValueError as e:why[str(e)[:160]]+=1;n["refused"]+=1;wrong.append([x["path"],str(e)[:160]]);continue
            if f is None:
                if acl.find(b):
                    n["with a block of ACL, but no movement of bones"]+=1;q=b.index(acl.TAG);z=acl.find(b);about.append({"path":x["path"],"size":len(b),"at":q,"version, way, kind, tracks, pictures":struct.unpack_from("<HBBII",b,q+4) if len(b)>q+28 else None,"flags":struct.unpack_from("<I",b,q+24)[0] if len(b)>q+28 else None,"length said before it":struct.unpack_from("<2i",b,q-16) if q>15 else None,"length of the block":struct.unpack_from("<I",b,q-8)[0] if q>7 else None,"its sum is right":bool(z),"before it":b[max(0,q-400):q].hex()[-240:],"blocks":b.count(acl.TAG)})
                continue
            forms[m["form"]]+=1;n["movements"]+=1;n["bones"]+=len(m["tracks"]);n["pictures"]+=m["frames"]
            if "acl" not in f:continue
            c=f["acl"];n["with ACL"]+=1;n["that end where they began"]+=c.loops;n["with pictures left out"]+=c.flags>>10&1;n["in several stretches"]+=len(c.starts)>1;n["whose rest is that of the skeleton"]+=not c.known;n["untouched, the same bytes"]+=ueanim.put(b,{})==b and c._write()==c._plain()
            name=f"{i}.acl";(before/name).write_bytes(b[f["start"]:f["start"]+len(c.b)]);new={}
            for bone in r.sample(f["bones"],min(3,len(f["bones"]))):
                for k in ("rotation","translation"):line=smooth(r,m["frames"],k);new[bone,k]=[(float(j),v) for j,v in enumerate(line[:-1]+line[:1] if c.loops else line)]
            try:now=ueanim.put(b,new,grow=ueanim.longer)
            except ValueError as e:why["changed: "+re.sub(r"\d+ bytes","some bytes",str(e))[:160]]+=1;now=None;fronts.append(front(x["path"],b))
            if now:g=ueanim.find(now);(after/name).write_bytes(now[g["start"]:g["start"]+len(g["acl"].b)]);n["changed"]+=1
            kept[name]=(x["path"],b,f,new if now else None)
        n["seconds to read, change and write"]=round(time.monotonic()-start,1);says=[subprocess.run([o.witness,"read",d],capture_output=True,text=True,timeout=600).stderr[:1500] for d in (before,after)]
        for name,(path,b,f,new) in kept.items():
            c=f["acl"];p=(before/name).with_suffix(".bin")
            if not p.exists():wrong.append([path,"ACL does not open its own block"]);continue
            bones,pictures,line=seen.seen(p);n["read by ACL too"]+=1
            for k in seen.PART:
                for i in range(bones):
                    got=c.line(k,i)
                    if got is None:continue
                    span=max(max(q)-min(q) for q in zip(*got));d=max(seen.far(k,v,w,span)[0] for v,w in zip(got if len(got)==pictures else got*pictures,line(k,i)));worst["read"]=max(worst["read"],d);n["values read"]+=pictures*len(got[0])
                    if d>(3e-5 if c.flags>>10&1 else 1e-6):wrong.append([path,k,i,d])
            if new is None:continue
            p=(after/name).with_suffix(".bin")
            if not p.exists():wrong.append([path,"ACL does not open what the engine wrote"]);continue
            _,_,now=seen.seen(p);n["changed ones that ACL opens"]+=1;at={bone:i for i,bone in enumerate(f["bones"])};asked={(k,at[bone]) for bone,k in new}
            for (bone,k),want in new.items():
                d=max(seen.far(k,v,w)[0] for (_,v),w in zip(want,now(k,at[bone])));worst["asked"]=max(worst["asked"],d)
                if d>1.05*acl.CLOSE[k]:wrong.append([path,k,bone,"not as asked",d])
            for k in seen.PART:
                for i in range(bones):
                    if (k,i) not in asked:same=now(k,i)==line(k,i);n["other lines bit for bit as before" if same else "other lines of movements whose pictures were put back" if c.flags>>10&1 else "other lines that changed"]+=1
    bad=n["other lines that changed"] or wrong;e={"ok":not bad,**n,"kept_as":dict(forms),"farthest":{k:float(f"{v:.3g}") for k,v in worst.items()},"why_not":dict(why.most_common(20)),"wrong":wrong[:30],"how_many_wrong":len(wrong),"witness_says":says,"blocks_not_known":about[:12],"examples":[v[0] for v in list(kept.values())[::max(1,len(kept)//60)]],"fronts_that_cannot_grow":fronts[:6],"seconds":round(time.monotonic()-start,1)}
    o.out.write_text(json.dumps(e,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(e,indent=1)[:5000]);return 0 if e["ok"] else 1
if __name__=="__main__":raise SystemExit(main())
