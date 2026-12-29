import sys;sys.argv=[sys.argv[0]]+sys.argv[1:]
exec(open("/tmp/claude-0/s/833650508693/scratchpad/engine/pilot/pairs.py").read().split('if __name__')[0])
import sqlite3,math,re
P=E/"pilot"
W0=(E/"tools/ghidra_12.2_PUBLIC/Ghidra/Features/BSim/data/lshweights_nosize.xml").read_text()
num=lambda k:float(re.search(rf"<{k}>([^<]+)<",W0)[1]);at=lambda k:float(re.search(rf'{k}="([^"]+)"',W0)[1])
scale,add=at("scale"),at("addend");f0,f1,d0,d1=(num(k)*scale for k in("probflip0","probflip1","probdiff0","probdiff1"))
def load(n):
    out={}
    for l in open(P/n/"sig.jsonl"):
        x=json.loads(l);out[x["address"]]=({h:(t,c) for h,t,c in x["v"]},x["length"],x["self"],sum(t for _,t,_ in x["v"]))
    return out
def pair(a,b):
    va,la,_,na=a;vb,lb,_,nb=b;dot=0;inter=0
    if len(va)>len(vb):va,vb=vb,va
    for h,(t,c) in va.items():
        y=vb.get(h)
        if y:
            t2,c2=y
            if t<t2:dot+=c*c;inter+=t
            else:dot+=c2*c2;inter+=t2
    lo,hi=min(na,nb),max(na,nb);flip=lo-inter;diff=hi-lo
    return dot/(la*lb) if la and lb else 0,dot-flip*(f0+f1/hi)-diff*(d0+d1/hi)+add
def bsim(a,b,sim=.7,sig=10,gap=0.0):
    A,B=load(a),load(b);best={};back={}
    for x,u in A.items():
        for y,v in B.items():
            s,c=pair(u,v)
            if s<sim or c<sig:continue
            best.setdefault(y,[]).append((c,s,x));back.setdefault(x,[]).append((c,s,y))
    out=set()
    for y,l in best.items():
        l.sort(reverse=True)
        if len(l)>1 and l[0][0]-l[1][0]<=gap:continue
        x=l[0][2];m=sorted(back[x],reverse=True)
        if m[0][2]!=y or len(m)>1 and m[0][0]-m[1][0]<=gap:continue
        out.add((x,y))
    return out
def bindiff(a,b,sim=0,conf=0):
    o=P/"bd"/f"{a}__{b}";o.mkdir(parents=True,exist_ok=True);f=list(o.glob("*.BinDiff"))
    if not f:
        p,q=o/f"{a}.BinExport",o/f"{b}.BinExport"
        for n,z in((a,p),(b,q)):z.write_bytes((P/n/"b.BinExport").read_bytes())
        subprocess.run([E/"bd/opt/bindiff/bin/bindiff","--primary",p,"--secondary",q,"--output_dir",o],check=True,capture_output=True);f=list(o.glob("*.BinDiff"))
    return {(x,y) for x,y,s,c in sqlite3.connect(f[0]).execute("select address1,address2,similarity,confidence from function") if s>=sim and c>=conf}
import functools
@functools.lru_cache(None)
def names(n,bd,old):
    t,f=files(n,bd,OLD if old else None);x=b.truth(f,False);return {a+0x100000:b.root(m) for a,(m,_) in x["functions"].items() if m not in b.RUNTIME and ".cold" not in m}
def judge(found,na,nb):
    common=set(na.values())&set(nb.values());own={(x,y) for x,y in found if y in nb and x in na};good={(x,y) for x,y in own if na[x]==nb[y]};return f"right {len(good):4} of {len(common):4} ({100*len(good)/max(1,len(common)):5.1f}%)  wrong {len(own)-len(good):4}  precision {100*len(good)/max(1,len(own)):5.1f}%"
PAIRS=[(("zlib","O2",1),("zlib","O2-stripped",0)),(("zlib","O2",0),("zlib","O3-stripped",0)),(("cjson","O0",0),("cjson","O2-stripped",0)),(("cjson","O2",0),("cjson","O3-stripped",0)),(("lua","O2",0),("lua","O3-stripped",0)),(("lua","O2",0),("lua","O2-bare",0)),(("tinyxml2","O2",0),("tinyxml2","O3-stripped",0)),(("zlib","O2",0),("lua","O2-stripped",0)),(("zlib","O2",0),("cjson","O2-stripped",0)),(("lua","O2",0),("zlib","O2-stripped",0))]
lab=lambda x:f"{x[0]}{'-old' if x[2] else ''}-{x[1]}"
if __name__=="__main__":
    for x,y in PAIRS:
        na,nb=names(*x),names(*y);a,b_=lab(x),lab(y);sb=load(b_);print(f"\n{a} -> {b_}   reachable at most {len([1 for q in sb if q in nb and nb[q] in set(na.values())])}")
        t=time.time();r=bsim(a,b_);print("  bsim .7/10      ",judge(r,na,nb),round(time.time()-t,1),"s")
        for s,c,g in((.7,10,1),(.7,20,1),(.8,15,2),(.9,10,1)):print(f"  bsim {s}/{c}/gap{g} ",judge(bsim(a,b_,s,c,g),na,nb))
        t=time.time();r=bindiff(a,b_);print("  bindiff all     ",judge(r,na,nb),round(time.time()-t,1),"s")
        for s,c in((.5,.5),(.7,.7),(.8,.9)):print(f"  bindiff {s}/{c} ",judge(bindiff(a,b_,s,c),na,nb))
        sys.stdout.flush()
