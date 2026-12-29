"""Structures of a program without symbols, inferred from how the code uses pointers.

The input is the data flow of every function (detail.py). A pointer that is read or written at a fixed distance shows a field; pointers that
meet in one variable, or that a call hands from one function to another, are the same structure as long as their fields fit together.
Everything here is inferred: a field is at an observed place with an observed size, but that two pointers mean the same structure is a conclusion.
What does not fit is not joined, and fields that are used with different sizes are reported as ambiguous instead of choosing one."""
from collections import Counter,defaultdict
import functools
import json
import re
from pathlib import Path
from .evidence import canonical,digest_bytes,is_link,read_bounded

VERSION=1;MAX_OFFSET=1<<20;MAX_SITES=6
_V=re.compile(r"(?:#([0-9a-f]+)|(-?\d+)):(\d+)(?:@([^$]*?)|\$(-?[0-9a-f]+))?(i?)$")
_SAME={"COPY","CAST","INDIRECT"};_ALLOCATE={"malloc":0,"operator.new":0,"operator.new[]":0,"xmalloc":0,"_malloc_base":0,"_Znwm":0,"_Znam":0};_ALLOCATE_TWO={"calloc":(0,1)}

def _signed(v,size):top=1<<(8*size-1);return v-(top<<1) if v&top else v

class _Function:
    """What one function says about pointers, before anything is joined. An object is a tuple that names where a pointer comes from."""
    def __init__(self,row,pointer,names):
        self.a=row["address"];self.w=pointer;self.row=row;self.names=names;self.made={};self.memo={};self.uses=defaultdict(set);self.accesses=[];self.same=[];self.args=[];self.sizes=[];self.returns=[];self.kinds=defaultdict(Counter)
        self.kind={int(k):row["vars"][v][2] for k,v in row["of"].items()}
        for i,o in enumerate(row["flow"]):
            if o[3]:self.made[int(o[3].split(":")[0])]=i
        for i,o in enumerate(row["flow"]):self._op(i,o)
    def _read(self,x):
        m=_V.match(x);return (int(m[1],16),None,int(m[3]),None) if m[1] is not None else (None,int(m[2]),int(m[3]),m[4])
    def base(self,x,depth=24):
        """(object, distance, repeats every) of a value, or None if it is no pointer that can be followed."""
        const,n,size,at=self._read(x)
        if const is not None:return (("data",f"{const:x}"),0,0) if const>0xffff and size==self.w else None
        if n in self.memo:return self.memo[n]
        self.memo[n]=(("value",self.a,n),0,0) if size==self.w else None  # for a ring of values
        found=self._base(n,size,at,depth) if depth and size==self.w else None;self.memo[n]=found;return found
    def _base(self,n,size,at,depth):
        i=self.made.get(n);kind=self.kind.get(n,"")
        if i is None:
            if kind[:1]=="p" and kind[1:].isdigit():return ("param",self.a,int(kind[1:])),0,0
            return (("global",at),0,0) if at else (("value",self.a,n),0,0)
        op,ins=self.row["flow"][i][2],self.row["flow"][i][4]
        if op in _SAME:return self.base(ins[0],depth-1)
        if op in ("PTRSUB","INT_ADD","INT_SUB"):
            c0,n0,_,_=self._read(ins[0]);c1,_,s1,_=self._read(ins[1])
            if c1 is not None:
                if op=="PTRSUB" and c0==0:return ("data",f"{c1:x}"),0,0
                v=_signed(c1,s1)*(-1 if op=="INT_SUB" else 1)
                if n0 is not None and n0 not in self.made and self.kind.get(n0,"")[:1]!="p" and op=="PTRSUB":return ("stack",self.a,v),0,0
                b=self.base(ins[0],depth-1);return (b[0],b[1]+v,b[2]) if b and abs(b[1]+v)<MAX_OFFSET else None
            if op=="INT_ADD":
                for p,q in ((ins[0],ins[1]),(ins[1],ins[0])):
                    step=self._step(q)
                    if step and (b:=self.base(p,depth-1)) and b[0][0]!="value":return b[0],b[1],step
            return None
        if op=="PTRADD":
            c,_,s,_=self._read(ins[1]);k=self._read(ins[2])[0];b=self.base(ins[0],depth-1)
            if b is None or k is None:return None
            if c is not None:v=b[1]+_signed(c,s)*_signed(k,8);return (b[0],v,b[2]) if abs(v)<MAX_OFFSET else None
            return b[0],b[1],k
        if op=="LOAD":
            b=self.base(ins[1],depth-1);return (("field",b[0],b[1],b[2]),0,0) if b else (("value",self.a,n),0,0)
        if op=="MULTIEQUAL":
            # A pointer that moves by a fixed step walks over elements of that size. Otherwise all that meet here are one kind of thing.
            mine=("value",self.a,n);self.memo[n]=(mine,0,0);step=0;meets=[]
            for x in ins:
                b=self.base(x,depth-1)
                if b is None:continue
                if b[0]==mine:step=step or abs(b[1])
                elif b[0][0]!="data" and b[1]>=0:meets.append(b)
            for b in meets:self.same.append((mine,b,step))
            if len({(b[0],b[1],b[2]) for b in meets})==1 and not step:return meets[0]
            return mine,0,step
        if op in ("CALL","CALLIND"):return ("result",self.a,i),0,0
        return ("value",self.a,n),0,0
    def _step(self,x):
        """The size of one element when a value is a number times a constant, else 0."""
        _,n,_,_=self._read(x);i=self.made.get(n)
        if i is None:return 0
        op,ins=self.row["flow"][i][2],self.row["flow"][i][4]
        if op in ("INT_MULT","INT_LEFT"):c=self._read(ins[1])[0];return 0 if c is None or c>1<<16 else c if op=="INT_MULT" else 1<<c if c<16 else 0
        return self._step(ins[0]) if op in ("INT_ZEXT","INT_SEXT","CAST","COPY") else 0
    def _what(self,x,op):
        """The kind of a value from its use in one operation."""
        return "float" if op.startswith("FLOAT") and op!="FLOAT_INT2FLOAT" else "signed" if op in ("INT_SEXT","INT_SLESS","INT_SLESSEQUAL","INT_SDIV","INT_SREM","INT_SRIGHT","FLOAT_INT2FLOAT") else "unsigned" if op in ("INT_ZEXT","INT_DIV","INT_REM","INT_RIGHT","INT_LESS","INT_LESSEQUAL") else None
    def _op(self,i,o):
        _,site,op,out,ins=o
        if op in ("LOAD","STORE"):
            b=self.base(ins[1])
            if b:
                value=out if op=="LOAD" else ins[2];self.accesses.append((b,int(_V.match(value)[3]),op=="STORE",site,value))
                if op=="STORE" and (v:=self.base(value)):self.same.append((("field",b[0],b[1],b[2]),v,0))
        elif op=="CALL":
            m=_V.match(ins[0]);to=m[4] if m else None
            if to:self.args.append((i,to,[self.base(x) for x in ins[1:]],site))
            name=self.names.get(to,"").split("::")[-1]
            if name in _ALLOCATE and len(ins)>1 and (c:=self._read(ins[1])[0]):self.sizes.append((("result",self.a,i),c,site))
            elif name in _ALLOCATE_TWO and len(ins)>2 and None not in (c:=[self._read(ins[1+k])[0] for k in _ALLOCATE_TWO[name]]):self.sizes.append((("result",self.a,i),max(c),site))
        elif op=="RETURN" and len(ins)>1 and (b:=self.base(ins[1])):self.returns.append(b)
        elif op in ("COPY","CAST") and out and (at:=_V.match(out)[4]) and (b:=self.base(ins[0])):self.same.append((("global",at),b,0))
        for x in ins:
            if (k:=self._what(x,op)) and x[0]!="#":self.kinds[int(x.split(":")[0])][k]+=1
        if out and (k:=self._what(out,op)) and op.startswith("FLOAT"):self.kinds[int(out.split(":")[0])][k]+=1

class _Sets:
    """Objects that are one kind of structure. A set keeps its fields and what its pointer fields point to."""
    def __init__(self):self.up={};self.fields=defaultdict(lambda:defaultdict(lambda:defaultdict(set)));self.points=defaultdict(dict);self.arrays=defaultdict(set);self.steps=defaultdict(Counter);self.sizes=defaultdict(Counter);self.kinds=defaultdict(lambda:defaultdict(Counter))
    def find(self,x):
        x=self.key(x) if x[0]=="field" else x;r=x
        while self.up.get(r,r)!=r:r=self.up[r]
        while self.up.get(x,x)!=r:self.up[x],x=r,self.up[x]
        return r
    def key(self,x):
        """What a pointer field points to belongs to the field, not to the variable that it was read from."""
        owner=self.find(x[1]);at=(x[2],x[3]);got=self.points[owner].get(at)
        if got is None:got=("to",owner,at);self.points[owner][at]=got
        return got if self.up.get(got,got)==got else self.find(got)
    def kind(self,r,o):
        """pointer, float or None for one field, as far as the code shows it."""
        to=self.points.get(r,{}).get((o,0))
        if to is not None and (self.fields.get(t:=self.find(to)) or self.arrays.get(t) or self.points.get(t)):return "pointer"
        k=self.kinds.get(r,{}).get(o);return "float" if k and k["float"] else "number" if k and (k["signed"] or k["unsigned"]) else None
    def clash(self,a,b):
        """(fields that agree, fields that cannot both be true). A wide move over several fields, and one byte of a number, say nothing against a field."""
        A,B=self.fields.get(a) or {},self.fields.get(b) or {};good=bad=0
        if len(A)>len(B):a,b,A,B=b,a,B,A
        read=lambda f:{n for n,sites in f.items() if n<16 and (n==1 or any(not s[2] for s in sites))};cover=[(o,max(r)) for o,f in B.items() if (r:=read(f))]
        for o,f in A.items():
            if o in B:
                x,y=self.kind(a,o),self.kind(b,o);r,q=read(f),read(B[o])
                if x and y and x!=y and "pointer" in (x,y):bad+=2
                elif f.keys()&B[o].keys():good+=1
                elif r and q and min(max(r),max(q))>1:bad+=1
            elif r:=read(f):n=max(r);bad+=any(p<o+n and o<p+t and min(n,t)>1 for p,t in cover)
        for x,y in ((self.sizes,self.sizes),(self.steps,self.steps),(self.sizes,self.steps),(self.steps,self.sizes)):
            if x.get(a) and y.get(b) and not x[a].keys()&y[b].keys():bad+=1
        for x,y in ((a,B),(b,A)):
            known=self.sizes.get(x) or self.steps.get(x)
            if known and y and max(y)>=max(known):bad+=1  # beyond the end of the other
        return good,bad
    def fits(self,a,b):return not self.clash(a,b)[1]
    def apart(self,p,a,b):
        """Whether two callers of p show nothing in common beyond what p itself shows. Then p may be a common beginning of two kinds."""
        base=self.fields.get(p) or {};x,y=((self.fields.get(k) or {}).keys()-base.keys() for k in (a,b));return bool(x and y and not x&y)
    def join(self,a,b):
        todo=[(a,b)];done=None
        while todo:
            a,b=todo.pop();a,b=self.find(a),self.find(b)
            if a==b:done=done is not False;continue
            if a[0]=="data" and b[0]=="data" or not self.fits(a,b):done=done or False;continue
            done=True
            if len(self.fields.get(a) or ())<len(self.fields.get(b) or ()):a,b=b,a
            self.up[b]=a
            for o,f in self.fields.pop(b,{}).items():
                for size,sites in f.items():self.fields[a][o][size]|=sites
            for o,c in self.kinds.pop(b,{}).items():self.kinds[a][o].update(c)
            for k in ("steps","sizes"):getattr(self,k)[a].update(getattr(self,k).pop(b,{}))
            self.arrays[a]|=self.arrays.pop(b,set())
            for at,to in self.points.pop(b,{}).items():
                old=self.points[a].get(at)
                if old is None:self.points[a][at]=to
                elif self.find(old)!=self.find(to):todo.append((old,to))
        return done

def recover(rows,names=None,pointer=8,across=True):
    """Structures from the data flow of all functions. rows: Detail.each(). across=False looks at each function alone, for a comparison."""
    names=names or {};sets=_Sets();calls=[];returns={};known=set();later=[]
    for row in rows:
        known.add(row["address"])
        if not row.get("flow"):continue
        f=_Function(row,pointer,names)
        for (o,at,step),size,write,site,value in f.accesses:
            root=sets.find(o)
            if at<0 or step and at>=step:sets.arrays[root].add((at,size,step));continue
            if step and at==0 and size==step:sets.arrays[root].add((0,size,step));continue
            if step>pointer and at==0:sets.steps[root][step]+=1
            sets.fields[root][at][size].add((f.a,site,write))
            n=int(value.split(":")[0]) if value[0]!="#" else None
            if n in f.kinds:sets.kinds[root][at].update(f.kinds[n])
        for o,(p,at,step),walk in f.same:later.append((o,p,at,walk or step))
        for o,size,site in f.sizes:sets.sizes[sets.find(o)][size]+=1
        for i,to,args,site in f.args:calls.append((f.a,i,to,args))
        returns[f.a]=f.returns
    # What a function gets for one parameter, what its callers get back, and what is put into one field or variable.
    given=defaultdict(set)
    for o,p,at,step in later:
        if at==0:
            if o[0]=="value":sets.join(o,p)
            else:given[o].add(p)
        if step>pointer:sets.steps[sets.find(o)][step]+=1
    for r in [r for r,c in sets.steps.items() if len(c)==1]:
        # Elements of one known size: a field of the third element is the same field of the first.
        r=sets.find(r);c=sets.steps[r];size=next(iter(c)) if len(c)==1 else 0
        if size and not sets.sizes.get(r):
            for o in [o for o in sets.fields.get(r,()) if o>=size]:
                f=sets.fields[r].pop(o)
                for n,sites in f.items():sets.fields[r][o%size][n]|=sites
                if o in sets.kinds.get(r,{}):sets.kinds[r][o%size].update(sets.kinds[r].pop(o))
    begins=defaultdict(set)
    for me,i,to,args in calls if across else ():
        if to not in known:continue
        for k,b in enumerate(args):
            if b and b[1]==0 and b[0][0]!="data":given["param",to,k].add(b[0])
        for b in returns.get(to,())[:4]:
            if b[1]==0:given[b[0]].add(("result",me,i))
    if given:
        for turn in range(4):
            moved=False
            def weight(p):r=sets.find(p);return len(sets.fields.get(r) or ()),str(p)
            for p in sorted(given,key=weight,reverse=True):
                r=sets.find(p)
                # Something that only passes a pointer on, such as free, or that reads only its first word, tells nothing about the kind.
                if not any(sets.fields.get(r) or ()):continue
                others=sorted({x for g in given[p] if (x:=sets.find(g))!=r},key=str);some=sorted((x for x in others if sets.fields.get(x)),key=lambda x:(-len(sets.fields[x]),str(x)));most=some[:40]
                # With callers that contradict each other this is a common beginning, for example a base class, and stays apart.
                if any(not sets.fits(r,x) for x in some) or any(not sets.fits(x,y) or sets.apart(r,x,y) for i,x in enumerate(most) for y in most[i+1:]):continue
                for x in others:moved|=bool(sets.join(r,x))
            if not moved:break
        for p,all_ in given.items():
            r=sets.find(p)
            if p[0]!="field" and sets.fields.get(r):
                for g in all_:
                    if (x:=sets.find(g))!=r and sets.fits(x,r):begins[x].add(r)
    return _tell(sets,begins)

def _clean(f):
    """The fields at one structure: {offset: (size, why it is doubtful)}. A wide move over smaller fields is no field, and neither is one byte of a number."""
    out={};starts=sorted(f)
    # A number that is read whole, and by its bytes too, for example flags, is one field.
    whole={o:max(n) for o in starts if (n:=[n for n,s in f[o].items() if 1<n<16 and any(not x[2] for x in s)])};starts=[o for o in starts if max(f[o])>1 or not any(p<o<p+n for p,n in whole.items())]
    for o in starts:
        sizes=sorted(f[o]);doubt=None
        while len(sizes)>1 and any(o<p<o+sizes[-1] for p in starts):sizes.pop()
        size=sizes[-1]
        if any(p<o<p+out[p][0] for p in out):continue
        inner=[p for p in starts if o<p<o+size]
        # Only a wider move was seen here, and other code uses a place inside it: this field ends there.
        if inner:size=min(inner)-o;doubt="seen only in a wider move"
        elif size>=16:doubt="a wide move, perhaps over several fields"
        elif len(sizes)>1 and sizes[-2]>1 and any(not s[2] for s in f[o][sizes[-2]]):doubt="used with several sizes"
        out[o]=(size,doubt)
    return out
def _tell(sets,begins):
    groups=defaultdict(list)
    for x in {*sets.up,*sets.fields}:groups[sets.find(x)].append(x)
    out=[]
    for root,members in groups.items():
        f=sets.fields.get(root) or {}
        if root[0]=="data" or not (len(f)>=2 or any(f)) or _uniform(f,sets.arrays.get(root,()),sets.sizes.get(root)):continue
        out.append((root,members,f))
    out.sort(key=lambda x:(-len({s[0] for f in x[2].values() for v in f.values() for s in v}),-len(x[2]),str(x[0])));ids={r:f"S{i:04d}" for i,(r,_,_) in enumerate(out,1)};result=[]
    for root,members,f in out:
        # What a function reads through this pointer when it gets it belongs here too, also where that function serves several kinds.
        whole={o:{n:set(s) for n,s in v.items()} for o,v in f.items()};other={}
        for b in begins.get(root,()):
            for o,v in (sets.fields.get(b) or {}).items():
                if o not in whole:other.setdefault(o,{}).update({n:set(s) for n,s in v.items()})
        whole.update(other);rows=[]
        for o,(size,doubt) in _clean(whole).items():
            sites=sorted({s for v in whole[o].values() for s in v});src=[root,*sorted(begins.get(root,()),key=str)];kind=next((k for r in src if (k:=sets.kind(r,o))),None);k=sets.kinds.get(root,{}).get(o) or {};to=next((ids[t] for r in src if (p:=sets.points.get(r,{}).get((o,0))) and (t:=sets.find(p)) in ids),None)
            rows.append({"offset":o,"size":size,"kind":kind if kind!="number" else "signed" if k.get("signed",0)>k.get("unsigned",0) else "unsigned","reads":sum(not s[2] for s in sites),"writes":sum(s[2] for s in sites),"functions":len({s[0] for s in sites}),"sites":[[s[0],s[1]] for s in sites[:MAX_SITES]],**({"to":to} if to and kind=="pointer" else {}),**({"from_callee":True} if o in other else {}),**({"ambiguous":doubt} if doubt else {})})
        if not rows:continue
        least=max(r["offset"]+r["size"] for r in rows);size=[n for n,_ in (Counter(sets.sizes.get(root) or {})+Counter(sets.steps.get(root) or {})).most_common()]
        result.append({"id":ids[root],"size_at_least":least,"size":size[0] if len(size)==1 and least<=size[0]<=2*least else None,**({"sizes_seen":size[:8]} if len(size)>1 or size and not least<=size[0]<=2*least else {}),"fields":rows,"parameters":sorted([m[1],m[2]] for m in members if m[0]=="param"),"globals":sorted(m[1] for m in members if m[0]=="global"),"begins_with":sorted(ids[b] for b in begins.get(root,()) if b in ids),"ambiguous":sum("ambiguous" in r for r in rows)})
    _alike(result);return result
def _alike(result):
    """Name the structure that a smaller one could be: the only one that has all its fields, with the same sizes and kinds. A hint, not a join."""
    table=[({f["offset"]:(f["size"],f["kind"]) for f in s["fields"]},s) for s in result];by=defaultdict(list)
    for i,(f,_) in enumerate(table):
        for o,(n,_) in f.items():by[o,n].append(i)
    for i,(f,s) in enumerate(table):
        if len(f)<3:continue
        fit=set.intersection(*(set(by[o,n]) for o,(n,_) in f.items()))-{i};fit=[j for j in fit if len(table[j][0])>len(f) or len(table[j][0])==len(f) and j<i]
        fit=[j for j in fit if all(k is None or table[j][0][o][1] in (None,k) or "pointer" not in (k,table[j][0][o][1]) and "float" not in (k,table[j][0][o][1]) for o,(_,k) in f.items())]
        if fit:s["could_be"]=sorted(table[j][1]["id"] for j in fit)[:4];s["could_be_total"]=len(fit)

# ---- with a run

FILE="structures.json";MOST=5000;MAX_BYTES=64*1024*1024
def save(run,meta,names):
    """Infer the structures of a finished run and keep them next to it. Returns what ghidra-run.json says about them."""
    from .detail import Detail
    d=Detail(run,meta);rows=recover(d.each(),names,d.program["pointer_size"]);body=canonical({"schema_version":1,"method":VERSION,"certainty":"inferred","detail_sha256":meta["detail_sha256"],"total":len(rows),"structures":rows[:MOST]})+b"\n"
    if len(body)>MAX_BYTES:raise ValueError("The structures of this program are larger than the limit")
    (Path(run)/FILE).write_bytes(body);return {"structures_sha256":digest_bytes(body),"structures":len(rows)}
@functools.lru_cache(maxsize=4)
def _read(path,sha):
    raw=read_bounded(Path(path),MAX_BYTES)
    if digest_bytes(raw)!=sha:raise ValueError("Structures hash mismatch")
    return json.loads(raw)
def load(run,meta):
    if not meta.get("structures_sha256"):raise ValueError("This analysis has no structures. Analyses made since engine 5.2 have them; decompile the program again")
    if is_link(Path(run)/FILE):raise ValueError("Symlinks are not allowed in a run")
    return _read(str(Path(run)/FILE),meta["structures_sha256"])
def of_function(found,address):
    """{number of the parameter: ID} for one function."""
    return {str(i):s["id"] for s in found["structures"] for a,i in s["parameters"] if a==address}
def listing(found,offset=0,limit=60):
    rows=found["structures"];return {"kind":"structures","certainty":"inferred","total":found["total"],"structures":[{"id":s["id"],"size":s["size"],"size_at_least":s["size_at_least"],"fields":len(s["fields"]),"ambiguous":s["ambiguous"],"parameters":len(s["parameters"])} for s in rows[offset:offset+limit]],**({"next_offset":offset+limit} if offset+limit<len(rows) else {})}
def show(found,ident,names,most=120):
    """One structure for a reader, short: a line for each field, and which parameters point to it."""
    s=next((s for s in found["structures"] if s["id"]==ident),None)
    if s is None:return None
    name=lambda a:names.get(a) or a
    line=lambda f:f"+{f['offset']} {f['size']} "+(f["kind"] or "unknown")+(" to "+f["to"] if "to" in f else "")+f", read {f['reads']}x, written {f['writes']}x, in {f['functions']} functions, first {name(f['sites'][0][0])} {f['sites'][0][1]}"+(", seen only in functions that get this pointer" if f.get("from_callee") else "")+("; ambiguous: "+f["ambiguous"] if "ambiguous" in f else "")
    return {"kind":"structure","certainty":"inferred","id":ident,**{k:s[k] for k in ("size","size_at_least","sizes_seen","begins_with","could_be","could_be_total") if s.get(k) not in (None,[])},"fields":[line(f) for f in s["fields"][:most]],"fields_total":len(s["fields"]),"parameters":[f"{name(a)} parameter {i+1}" for a,i in s["parameters"][:40]],"parameters_total":len(s["parameters"]),"variables":s["globals"][:20]}
def _uniform(fields,arrays,sized):
    """A plain list of equal things is no structure."""
    sizes={s for f in fields.values() for s in f};s=min(sizes);return not sized and len(sizes)==1 and all(o%s==0 for o in fields) and any(a[1]==s==a[2] for a in arrays)
