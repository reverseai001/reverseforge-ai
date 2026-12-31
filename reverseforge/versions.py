"""Which functions of a new version of a program are still the ones of the old version, from the two files alone and in seconds.

changes.py compares two finished analyses. This comes before the second one: it says what does not have to be analyzed again. The quick map gives the
starts, and every function is read as instructions without their addresses. An address is never carried over by its number. It counts as the same place
only when what it leads to is the same: a function by its partner, a text by its words, a jump table by where it leads inside the function, other data by
its bytes up to the next place that the program uses, and by one partner for the whole program. In doubt a function is `changed`: reading it again costs little, a wrong word costs trust.

Not seen here: data behind the first 4096 bytes of a place, and what a pointer that the system fills in will hold."""
import bisect
import json
import re
import time
from collections import Counter,defaultdict
from pathlib import Path
from . import quickmap
from .artifacts import _inside
from .evidence import load_object
from .identify import identify
from .largefiles import MIB

FILE="versions.json";PLACE="private/versions";BYTES=4096;_HEX=re.compile(r"-?0x[0-9a-f]+")
class Side:
    def __init__(self,path,seconds):
        path=Path(path);until=time.monotonic()+seconds;r=quickmap.read(path,seconds=seconds);raw=path.read_bytes();e=identify(path)
        if not r["full"]:raise ValueError("The quick map of this program did not end in time")
        self.input=r["input"];self.arm=e["architecture"]=="AArch64";self.wide=e["bits"]==64;self.m=m=(quickmap._pe if e["format"]=="PE" else quickmap._elf)(raw)[0]
        self.rows={int(x["address"],16)-m.shift:x for x in r["rows"]};self.order=sorted(self.rows);self.at={a:n for n,a in enumerate(self.order)};self.left_out=r["left_out"];self.shape={};self.refs={};self.outer={}
        for a in self.order:
            if time.monotonic()>until:raise ValueError("The comparison did not end in time")
            self.shape[a],self.refs[a]=self._function(a,self.rows[a]["size"])
        self.used=sorted({t for v in self.refs.values() for h,t in v if h=="at"})
    def show(self,a):return f"{a+self.m.shift:08x}"
    def _function(self,start,size):
        """(instructions without addresses, [(how, what)]) in order. how: here (an instruction of the function), at (a place of the program)."""
        import capstone as c
        md=c.Cs(c.CS_ARCH_ARM64,c.CS_MODE_ARM) if self.arm else c.Cs(c.CS_ARCH_X86,c.CS_MODE_64 if self.wide else c.CS_MODE_32);md.skipdata=True
        m=self.m;p,left=m.place(start);code=list(md.disasm_lite(m.raw[p:p+min(size,left)],start))
        while code and code[-1][2] in ("nop","int3"):code.pop()  # the space before the next function belongs to nobody
        place={x[0]:n for n,x in enumerate(code)};out=[];refs=[];pages={};low,high=max(m.low,0x1000),m.high
        def to(t):refs.append(("here",place[t]) if t in place else ("at",t));return "@"
        for at,n,op,arg in code:
            if self.arm:
                if op in ("bl","b") or op[:2] in ("b.","cb","tb"):h,_,v=arg.rpartition("#");arg=h+to(int(v,16))
                elif op=="adr":r,_,v=arg.partition(", #");pages.pop(r,None);arg=r+to(int(v,0))
                elif op=="adrp":r,_,v=arg.partition(", #");pages[r]=int(v,0);arg=r+" page"
                else:
                    x=arg.replace("[","").replace("]","").split(", ");base=x[1] if len(x)>1 else ""
                    if base in pages and (op=="add" and len(x)==3 and x[2].startswith("#") or op[:3] in ("ldr","str") and arg.endswith("]") and (len(x)==2 or len(x)==3 and x[2].startswith("#"))):arg=f"{x[0]} {base} "+to(pages[base]+(int(x[2][1:],0) if len(x)==3 else 0))
                    elif any(re.search(rf"\b{r}\b",arg.partition(", ")[2]) for r in pages):refs.append(("page",tuple(sorted(pages.items()))))  # used in a way that is not followed: it has to be the very same page
                    if x[0] in pages and op[:2]!="st" and op not in ("cmp","cmn","tst"):pages.pop(x[0])
            elif arg.startswith("0x") and (op=="call" or op[0]=="j" or op.endswith(" jmp") or op.startswith("loop")):arg=to(int(arg,16))
            else:
                if "[rip" in arg:
                    i=arg.index("[rip");v=_HEX.search(arg,i);end=arg.index("]",i);t=at+n+((-1 if "rip - " in arg else 1)*int(v[0],16) if v and v.start()<end else 0);arg=arg[:i]+to(t)+arg[end+1:]
                elif not self.wide or m.low>=0x10000:arg=_HEX.sub(lambda v:to(int(v[0],16)) if low<=int(v[0],16)<high else v[0],arg)
            out.append(op+" "+arg)
        return tuple(out),refs
    def outside(self,t):
        if t not in self.outer:self.outer[t]=self.m.slots.get(t) or quickmap._stub(self.m,t,self.arm,self.wide)
        return self.outer[t]
    def content(self,owner,t):
        """What lies at a place, without the place: a name, a text, a jump table of the function, or its first bytes. None: nothing in the file."""
        if x:=self.outside(t):return "outside",x
        if self.m.runs(t):
            i=bisect.bisect_right(self.order,t)-1
            return ("inside",t-self.order[i],self.order[i]) if i>=0 else ("code",)
        p=self.m.place(t)
        if p is None:return None
        if x:=quickmap._text(self.m,t):
            if len(x)>=6:return "text",x
        end=owner+self.rows[owner]["size"];table=[]
        for n in range(0,min(p[1],16384)-3,4):
            v=t+int.from_bytes(self.m.raw[p[0]+n:p[0]+n+4],"little",signed=True)
            if not owner<=v<end:break
            table.append(v-owner)
        if table:return "table",tuple(table)
        i=bisect.bisect_right(self.used,t);return "bytes",bytes(self.m.raw[p[0]:p[0]+min(p[1],BYTES,self.used[i]-t if i<len(self.used) else BYTES)])

def compare(old,new,*,seconds=600):
    """{same, changed, new, removed, unsure} as addresses. same and changed are pairs (old, new)."""
    start=time.monotonic();a=Side(old,seconds);b=Side(new,max(30,seconds-(time.monotonic()-start)))
    if (a.input["format"],a.input["architecture"])!=(b.input["format"],b.input["architecture"]):raise ValueError("These are programs for different systems or processors")
    look={};like=lambda c,d:c==d or bool(c and d and c[0]==d[0]=="bytes" and c[1][:len(d[1])]==d[1][:len(c[1])])  # how far a place goes is only known from the next one
    def key(s,f):
        """What a function is without knowing any other one: its instructions, ways, texts and outside names."""
        said=[]
        for how,t in s.refs[f]:
            if how!="at":said.append((how,t));continue
            if t in s.at:said.append("function");continue
            c=look.setdefault((id(s),f,t),s.content(f,t));said.append(c if c and c[0] in ("text","outside","table") else "data")
        return hash((s.shape[f],tuple(said)))
    ka={f:key(a,f) for f in a.order};kb={f:key(b,f) for f in b.order};ga=defaultdict(list);gb=defaultdict(list)
    for f,k in ka.items():ga[k].append(f)
    for f,k in kb.items():gb[k].append(f)
    pair={};back={};todo=[]
    def join(x,y):
        if x in pair or y in back:return False
        pair[x]=y;back[y]=x;todo.append((x,y));return True
    big=lambda f,s:len(s.shape[f])>=6  # a tiny function can be equal by chance
    for k,v in ga.items():
        if len(v)==1 and len(gb.get(k,()))==1 and big(v[0],a):join(v[0],gb[k][0])
    named=lambda s:{n:v[0] for n,v in _group((r["name"],f) for f,r in s.rows.items() if not r["name"].startswith("sub_")).items() if len(v)==1}
    na,nb=named(a),named(b)
    for n in na.keys()&nb.keys():join(na[n],nb[n])
    def follow():
        while todo:
            x,y=todo.pop();p=[t for h,t in a.refs[x] if h=="at" and t in a.at];q=[t for h,t in b.refs[y] if h=="at" and t in b.at]
            if a.shape[x]==b.shape[y] and len(p)==len(q):
                for s,t in zip(p,q):join(s,t)
    follow()
    # What stands between two known neighbours, and is equal in number there, is the same row of functions if each one is equal by itself.
    for _ in range(4):
        before=len(pair)
        for x in list(pair):
            i,j=a.at[x],b.at[pair[x]]
            for d in (1,-1):
                u,v=i+d,j+d
                while 0<=u<len(a.order) and 0<=v<len(b.order) and ka[a.order[u]]==kb[b.order[v]] and join(a.order[u],b.order[v]):u+=d;v+=d
        # The one function that is left between two pairs changed in place.
        for i in range(1,len(a.order)-1):
            x,l,r=a.order[i],pair.get(a.order[i-1]),pair.get(a.order[i+1])
            if x not in pair and l is not None and r is not None and b.at[r]-b.at[l]==2:join(x,b.order[b.at[l]+1])
        follow()
        if len(pair)==before:break
    votes=defaultdict(Counter);alike=[(x,y) for x,y in pair.items() if ka[x]==kb[y]]
    for x,y in alike:
        for (h,s),(_,t) in zip(a.refs[x],b.refs[y]):
            if h=="at" and s not in a.at:votes[s][t]+=1
    data={s:v.most_common(1)[0][0] for s,v in votes.items()};other=defaultdict(set)
    for s,t in data.items():other[t].add(s)
    def same(x,y):
        if len(a.refs[x])!=len(b.refs[y]):return False
        for (h,s),(k,t) in zip(a.refs[x],b.refs[y]):
            if h!=k:return False
            if h!="at":
                if s!=t:return False
            elif s in a.at or t in b.at:
                if pair.get(s)!=t:return False
            else:
                c,d=look.setdefault((id(a),x,s),a.content(x,s)),look.setdefault((id(b),y,t),b.content(y,t))
                if c and d and c[0]==d[0]=="inside":
                    if c[1]!=d[1] or pair.get(c[2])!=d[2]:return False
                elif not like(c,d):return False
                elif (c is None or c[0]=="bytes") and (data.get(s)!=t or len(other[t])!=1):return False
        return True
    kept=[(x,y) for x,y in alike if same(x,y)];held={x for x,_ in kept};row=lambda ps:[(a.show(x),b.show(y)) for x,y in sorted(ps)]
    return {"old":a.input,"new":b.input,"functions":{"old":len(a.order),"new":len(b.order)},"same":row(kept),"changed":row((x,y) for x,y in pair.items() if x not in held),"new_ones":[b.show(y) for y in b.order if y not in back],"removed":[a.show(x) for x in a.order if x not in pair],"limits":bool(a.left_out or b.left_out),"seconds":round(time.monotonic()-start,1)}
def _group(rows):
    out=defaultdict(list)
    for k,v in rows:out[k].append(v)
    return out

# ---- in a project

def keep(root,job):
    """What a finished job said about two versions, where show finds it: one file for each new program and each old one."""
    from . import stores
    p=_inside(root,f"runs/jobs/{job}/out/{FILE}")[1]
    if not p.is_file():return None
    d=load_object(p,64*MIB);to=_inside(root,f"{PLACE}/{d['new']['sha256'][:16]}-{d['old']['sha256'][:16]}.json")[1];stores._make(root,to.parent);stores._write(root,to,{"old":d["old"]["sha256"],"new":d["new"]["sha256"],"same":{y:x for x,y in d["same"]},"changed":{y:x for x,y in d["changed"]},"removed":len(d["removed"]),"new_ones":len(d["new_ones"])});return to
_READ={}
def before(root,sha,address=None):
    """What this program has from its older versions: for one function [{state, binary, address}], else the numbers of each comparison. Newest comparison first."""
    folder=_inside(root,PLACE)[1];out=[]
    for p in sorted(folder.glob(f"{sha[:16]}-*.json"),key=lambda p:-p.stat().st_mtime_ns) if folder.is_dir() else ():
        mark=(str(p),p.stat().st_mtime_ns)
        if mark not in _READ:
            if len(_READ)>8:_READ.clear()
            _READ[mark]=load_object(p,64*MIB)
        d=_READ[mark]
        if d["new"]!=sha:continue
        if address is None:out.append({"binary":d["old"][:16],**{k:len(d[k]) for k in ("same","changed")},"new":d["new_ones"],"removed":d["removed"]})
        else:out+=[{"state":s,"binary":d["old"],"address":d[s][address]} for s in ("same","changed") if address in d[s]]
    return out
