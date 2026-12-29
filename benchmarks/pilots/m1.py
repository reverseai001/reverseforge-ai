import sys,time;sys.path[:0]=["/home/user/reverseforge-ai","/tmp/claude-0/s/833650508693/scratchpad/engine"]
import importlib.util
from collections import Counter
from pathlib import Path
s=importlib.util.spec_from_file_location("bm","/home/user/reverseforge-ai/scripts/bench-match.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);b=m.bench
from reverseforge import match
W=Path("/tmp/claude-0/s/833650508693/scratchpad/engine/bench")
def side(x):
    n,*o,bd=x.split();t,f=b.build(W,n,bd,b.PLAN["older"][n] if o else None);q=b.truth(f,False);return match.load(t.parent.parent/("run-"+b.engine()))[1],{a+q["base"]:b.root(k) for a,(k,_) in q["functions"].items() if k not in b.RUNTIME and ".cold" not in k}
def go(x,y,show=8):
    (A,na),(B,nb)=side(x),side(y);at=time.time();r=match.pairs(A,B);at=time.time()-at;good=Counter();bad=Counter();w=[]
    for i,(j,me,sc,l) in r.items():
        p,q=na.get(A[i]["offset"]),nb.get(B[j]["offset"])
        if p is None or q is None:continue
        (good if p==q else bad)[me]+=1
        if p!=q:w.append((p[-40:],q[-40:],me,sc,l))
    both=set(na.values())&set(nb.values());print(x,"->",y,sum(good.values()),"of",len(both),"wrong",sum(bad.values()),dict(good),dict(bad),round(at,1),"s");print("  ",w[:show])
if __name__=="__main__":go(*sys.argv[1:3])
