"""Pilot: reverseforge/acl.py against ACL itself (MIT), which packs the movements of Unreal from 5.3 on.

    python scripts/pilot-acl.py WITNESS RESULT.json [HOW MANY]     WITNESS: scripts/acl-witness.cpp, compiled with the ACL to compare with

ACL packs random movements of its own accord, and every value that the engine reads has to be the one that ACL reads. Then the engine changes some lines and writes the block again, and ACL
opens it: what was asked has to be there, and everything else bit for bit as before. No game file is used."""
import json,random,struct,subprocess,sys,tempfile,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import acl
from tests.test_acl import smooth,turn
PART={"rotation":(0,4),"translation":(4,7),"scale":(7,10)}
def seen(p):
    b=p.read_bytes();n,k=struct.unpack_from("<2I",b);v=struct.unpack_from(f"<{10*n*k}f",b,8);return n,k,lambda kind,i:[v[10*(n*s+i)+PART[kind][0]:10*(n*s+i)+PART[kind][1]] for s in range(k)]
def far(k,a,b,span=1.0):
    """The farthest that two values of a line are apart, as a share of how far the line goes: both sides count with numbers of 32 bits. Of a turning the three numbers that are kept, and the fourth apart, because it is worked out from them."""
    if k=="rotation" and sum(x*y for x,y in zip(a,b))<0:b=[-x for x in b]
    return max(abs(x-y)/max(1,span,abs(x)) for x,y in zip(a[:3],b[:3])),abs(a[3]-b[3]) if k=="rotation" else 0
def main():
    witness,out=sys.argv[1:3];many=int(sys.argv[3]) if len(sys.argv)>3 else 150;r=random.Random(7);n=Counter();worst={k:0.0 for k in ("read","fourth","asked","asked fourth")};wrong=[];start=time.monotonic()
    with tempfile.TemporaryDirectory() as t:
        made=Path(t,"made");new=Path(t,"new");made.mkdir();new.mkdir();subprocess.run([witness,"make",made,str(many),"5"],check=True,timeout=600);want={}
        for p in sorted(made.glob("*.acl")):
            b=p.read_bytes();c=acl.Clip(b);bones,pictures,line=seen(p.with_suffix(".bin"));n["movements"]+=1;n["stretches"]+=len(c.starts);n["bones"]+=bones;n["with names"]+=c.named;n["with pictures left out"]+=c.flags>>10&1;n["that loop"]+=c.loops;n["version %d"%c.version]+=1;n["turnings as form %d"%c.form]+=1
            if (c.tracks,c.samples)!=(bones,pictures):wrong.append([p.name,"size"]);continue
            n["the same bytes when written again"]+=c.bytes()==b or c.named and c.bytes()[32:]==b[32:c.end]+bytes(15)
            for k in PART:
                for i in range(bones):
                    got=c.line(k,i);n[("at rest","still","moving")[c.kind[k][i]]]+=1
                    if got is None:wrong.append([p.name,k,i,"rest"]);continue
                    n["values read"]+=pictures*len(got[0])
                    span=max(max(c)-min(c) for c in zip(*got))
                    for s,(a,w) in enumerate(zip(got if len(got)==pictures else got*pictures,line(k,i))):
                        f,g=far(k,a,w,span);worst["read"]=max(worst["read"],f);worst["fourth"]=max(worst["fourth"],g)
                        if f>(3e-5 if c.flags>>10&1 else 1e-6) or g>2e-3:wrong.append([p.name,k,i,f,g,{"picture":s,"here":a,"there":w,"around":got[max(0,s-3):s+4],"kept":c.keep if c.flags>>10&1 else None}]);break
            ask={}
            for k in PART:
                for i in r.sample(range(bones),min(bones,3)):
                    how=r.random();ask[k,i]=smooth(r,c.samples,k) if how<.6 else [turn(r) if k=="rotation" else tuple(r.uniform(-300,300) for _ in range(3)) for _ in range(c.samples)] if how<.8 else [turn(r) if k=="rotation" else (1.5,2.0,-3.0)];c.set(k,i,ask[k,i])
            filled=c.flags>>10&1 if not (was:=acl.Clip(p.read_bytes())).flags>>10&1 else not c.flags>>10&1;n["with their pictures put back"]+=filled;b=c.bytes();(new/p.name).write_bytes(b);want[p.name]=(ask,line,filled,len(p.read_bytes()),len(b))
        q=subprocess.run([witness,"read",new],capture_output=True,text=True,timeout=600)
        for name,(ask,before,filled,_,_) in want.items():
            p=new/name
            if not p.with_suffix(".bin").exists():wrong.append([name,"ACL does not open what the engine wrote"]);continue
            bones,pictures,line=seen(p.with_suffix(".bin"));n["changed movements that ACL opens"]+=1
            for k in PART:
                for i in range(bones):
                    now=line(k,i)
                    if (k,i) not in ask:
                        if filled:
                            f=max(far(k,a,w,max(max(c)-min(c) for c in zip(*before(k,i))))[0] for a,w in zip(before(k,i),now));worst["other lines of a movement that was filled"]=max(worst.get("other lines of a movement that was filled",0),f)
                            if f>1e-3:wrong.append([name,k,i,"another line changed",f])
                            n["other lines of filled movements"]+=1;continue
                        if now!=before(k,i):wrong.append([name,k,i,"another line changed"])
                        n["other lines bit for bit as before"]+=now==before(k,i);continue
                    n["changed lines"]+=1;rows=ask[k,i]
                    for a,w in zip(rows if len(rows)==pictures else rows*pictures,now):
                        f,g=far(k,a,w);worst["asked"]=max(worst["asked"],f);worst["asked fourth"]=max(worst["asked fourth"],g)
                        if f>1.01*acl.CLOSE[k]+1e-6 or g>1e-2:wrong.append([name,k,i,"not as asked",f,g]);break
        e={"ok":not wrong,"acl":sys.argv[4] if len(sys.argv)>4 else None,**n,"farthest":{k:float(f"{v:.3g}") for k,v in worst.items()},"bytes_before":sum(x[3] for x in want.values()),"bytes_after":sum(x[4] for x in want.values()),"wrong":wrong[:40],"how_many_wrong":len(wrong),"witness_says":q.stderr[:2000],"seconds":round(time.monotonic()-start,1)}
    with open(out,"w",encoding="utf-8",newline="\n") as f:json.dump(e,f,indent=1)
    print(json.dumps(e,indent=1));return 0 if e["ok"] else 1
if __name__=="__main__":raise SystemExit(main())
