"""Evidence on request: machine code, blocks, data flow, calls and data of one function, read from a finished Ghidra run.

RFExport.java writes them in the same pass as the pseudo-C. Here each function is packed by itself in detail.bin, and detail.json
says where it is, so one question reads one function and not the whole program. Nothing of it enters a prompt or a context pack
unless somebody asks for it. Assembly, blocks and references are what the file holds; data flow, names and types are inferred.
"""
import json
import re
import zlib
from collections import defaultdict
from pathlib import Path
from .evidence import canonical,digest_bytes,is_link,read_bounded

INDEX="detail.json";PACKED="detail.bin";HEAD=b"RFDETAIL1\n"
PARTS=("asm","cfg","flow","calls","callers","data")
MAX_LINE=96*1024*1024;MAX_PACKED=512*1024*1024;MAX_INDEX=64*1024*1024;GROUP=256
_HEX=re.compile(r"[0-9a-f]{1,16}");_PLACE=re.compile(r"[^\x00-\x1f\"\\]{1,128}");_VALUE=re.compile(r"#([0-9a-f]{1,16}):(\d+)|(-?\d+):(\d+)(?:@([^\"]{1,64}?)|\$(-?[0-9a-f]+))?(i?)")
_INFIX={"INT_ADD":"+","INT_SUB":"-","INT_MULT":"*","INT_DIV":"/","INT_SDIV":"/s","INT_REM":"%","INT_SREM":"%s","INT_AND":"&","INT_OR":"|","INT_XOR":"^","INT_LEFT":"<<","INT_RIGHT":">>","INT_SRIGHT":">>s","INT_EQUAL":"==","INT_NOTEQUAL":"!=","INT_LESS":"<","INT_SLESS":"<s","INT_LESSEQUAL":"<=","INT_SLESSEQUAL":"<=s",
        "BOOL_AND":"&&","BOOL_OR":"||","BOOL_XOR":"^^","FLOAT_ADD":"+f","FLOAT_SUB":"-f","FLOAT_MULT":"*f","FLOAT_DIV":"/f","FLOAT_EQUAL":"==f","FLOAT_NOTEQUAL":"!=f","FLOAT_LESS":"<f","FLOAT_LESSEQUAL":"<=f"}

# ---- writing

def _good(row):
    """One function as RFExport.java writes it. A wrong shape is refused here, so that readers need no guard at every step."""
    text=lambda x,cap:isinstance(x,str) and len(x)<=cap;whole=lambda *v:all(type(x) is int and x>=0 for x in v);place=lambda x:isinstance(x,str) and _PLACE.fullmatch(x)
    value=lambda x:isinstance(x,str) and _VALUE.fullmatch(x)
    if not place(row.get("address")) or any(type(row.get(k)) is not bool for k in ("asm_cut","blocks_cut","data_cut")):return False
    if not all(len(x)==2 and place(x[0]) and text(x[1],200) for x in row["asm"]) or not all(len(b)==3 and place(b[0]) and place(b[1]) and all(len(t)==2 and place(t[0]) and t[1] in ("next","jump","if","switch") for t in b[2]) for b in row["blocks"]):return False
    if not all(len(d)==4 and place(d[0]) and whole(*d[1:]) for d in row["data"]):return False
    if "takes" in row and not (isinstance(row["takes"],list) and all(isinstance(x,str) and re.fullmatch(r"\w{1,16}:\d{1,3}",x) for x in row["takes"]) and isinstance(row.get("gives"),str) and re.fullmatch(r"(?:\w{1,16}:\d{1,3})?",row["gives"])):return False
    if "flow" not in row:return True
    if not all(len(o)==5 and whole(o[0]) and place(o[1]) and text(o[2],40) and (o[3] is None or value(o[3])) and all(value(i) for i in o[4]) for o in row["flow"]):return False
    return type(row["flow_cut"]) is bool and all(len(b)==3 and whole(b[0],*b[2]) and place(b[1]) for b in row["flow_blocks"]) and all(len(v)==3 and all(text(x,200) for x in v) for v in row["vars"]) and all(re.fullmatch(r"-?\d+",k) and whole(v) and v<len(row["vars"]) for k,v in row["of"].items())

def pack(raw,output,functions_sha256,before=None):
    """Pack the export of one run. before: the detail of a run that this one goes on from, whose functions and data come along. Returns what ghidra-run.json says about it."""
    place_=lambda x:isinstance(x,str) and bool(_PLACE.fullmatch(x));raw,output=Path(raw),Path(output);functions={};counts=defaultdict(int);program=None;data=[];tables=[];users=defaultdict(list);ended=False
    with (output/PACKED).open("xb") as out:
        out.write(HEAD);at=len(HEAD)
        def put(value):
            nonlocal at
            body=canonical(value);small=zlib.compress(body,6);place=[at,len(small),digest_bytes(small)[:32]]
            if at+len(small)>MAX_PACKED:raise ValueError("The detail of this program is larger than the limit")
            out.write(small);at+=len(small);return place
        with raw.open("rb") as f:
            def records():
                while line:=f.readline(MAX_LINE+1):
                    if len(line)>MAX_LINE:raise ValueError("A function is larger than the limit")
                    yield json.loads(line)
                if before:
                    for a in before.index["functions"]:
                        if a not in functions:yield {"record":"function",**before.function(a)}
                    fresh={r["address"] for r in data}
                    for r in before.all_data():
                        if r["address"] not in fresh:yield {"record":"data",**{k:v for k,v in r.items() if k!="users"}}
            for row in records():
                kind=row.pop("record",None)
                if kind=="program" and program is None:
                    program={k:row[k] for k in ("pointer_size","big_endian","processor","image_base")}
                    if program["pointer_size"] not in (2,3,4,8) or type(program["big_endian"]) is not bool:raise ValueError("Invalid detail export")
                elif kind=="function":
                    try:ok=_good(row)
                    except (KeyError,TypeError,AttributeError,ValueError):ok=False
                    if not ok or row["address"] in functions:raise ValueError("Invalid detail export")
                    functions[row["address"]]=put(row);counts["instructions"]+=len(row["asm"]);counts["blocks"]+=len(row["blocks"]);counts["operations"]+=len(row.get("flow",()));counts["cut"]+=any(row.get(k) for k in ("asm_cut","blocks_cut","data_cut","flow_cut"));counts["without_flow"]+="flow" not in row
                    for d in row["data"]:users[d[0]].append([row["address"],*d[1:]])
                elif kind=="data":
                    if not all(isinstance(row.get(k),str) for k in ("address","name","section","type","bytes")) or type(row.get("size")) is not int or not (isinstance(row.get("rest",""),str) and re.fullmatch(r"(?:\d{1,6}:[0-9a-f]{16})?",row.get("rest",""))):raise ValueError("Invalid detail export")
                    data.append(row)
                elif kind=="table":
                    of=row.get("of")
                    if not place_(row.get("address")) or not isinstance(row.get("section"),str) or not isinstance(row.get("functions"),list) or not all(x is None or place_(x) for x in row["functions"]) or of is not None and not (isinstance(of,dict) and set(of)=={"class","offset"} and place_(of["class"]) and type(of["offset"]) is int):raise ValueError("Invalid detail export")
                    tables.append(row)
                elif kind=="class":
                    if row.get("abi") not in ("itanium","microsoft") or not place_(row.get("address")) or not all(isinstance(row.get(k),str) and len(row[k])<=1100 for k in ("mangled","name","kind")) or not isinstance(row.get("bases"),list) or not all(isinstance(b,list) and len(b)==4 and place_(b[0]) and type(b[1]) is int and type(b[2]) is bool and type(b[3]) is bool for b in row["bases"]):raise ValueError("Invalid detail export")
                    tables.append({**row,"class":True});counts["classes"]+=1
                elif kind=="end":ended=True
                else:raise ValueError("Invalid detail export")
        if program is None:raise ValueError("Invalid detail export")
        data.sort(key=lambda r:(len(r["address"]),r["address"]));groups=[]
        for i in range(0,len(data),GROUP):groups.append([data[i]["address"],*put([{**r,"users":users.get(r["address"],[])} for r in data[i:i+GROUP]])])
        index={"schema_version":1,"functions_sha256":functions_sha256,"program":program,"complete":ended,"counts":{"functions":len(functions),"data":len(data),"tables":len(tables)-counts["classes"],**counts},"functions":functions,"data":groups,"tables":put(tables)}
    body=canonical(index)+b"\n";(output/INDEX).write_bytes(body)
    return {"detail_sha256":digest_bytes(body),"detail_functions":len(functions),"detail_bytes":at+len(body),"detail_complete":ended and not counts["cut"]}

# ---- reading

class Detail:
    """The detail of one run. The index is checked once, each part when it is read."""
    def __init__(self,run,meta=None):
        self.run=Path(run);self.meta=meta=meta if meta is not None else json.loads(read_bounded(self.run/"ghidra-run.json"))
        if not meta.get("detail_sha256"):raise ValueError("This analysis has no assembly, blocks or data flow. Analyses made since engine 5.2 have them; decompile the program again")
        for n in (INDEX,PACKED):
            if is_link(self.run/n):raise ValueError("Symlinks are not allowed in a run")
        raw=read_bounded(self.run/INDEX,MAX_INDEX)
        if digest_bytes(raw)!=meta["detail_sha256"]:raise ValueError("Detail export hash mismatch")
        self.index=json.loads(raw);self.program=self.index["program"];self._groups={};self._names={}
    def _part(self,place):
        at,size,sha=place
        with (self.run/PACKED).open("rb") as f:f.seek(at);body=f.read(size)
        if digest_bytes(body)[:32]!=sha:raise ValueError("Detail export hash mismatch")
        d=zlib.decompressobj();out=d.decompress(body,MAX_LINE)
        if d.unconsumed_tail:raise ValueError("Detail export is larger than its limit")
        return json.loads(out)
    def function(self,address):
        place=self.index["functions"].get(address)
        if place is None:raise ValueError("This function has no detail in the analysis")
        return self._part(place)
    def each(self):
        for a in self.index["functions"]:yield self.function(a)
    def tables(self):return [t for t in self._part(self.index["tables"])]
    def _group(self,i):
        if i not in self._groups:self._groups[i]={r["address"]:r for r in self._part(self.index["data"][i][1:])}
        return self._groups[i]
    def data(self,address):
        """The piece of data at this address, with every function that uses it, or None."""
        import bisect
        keys=[(len(g[0]),g[0]) for g in self.index["data"]];i=bisect.bisect_right(keys,(len(address),address))-1
        return self._group(i).get(address) if i>=0 else None
    def all_data(self):
        for i in range(len(self.index["data"])):yield from self._group(i).values()
    def spell(self,number):
        """A number as an address of the program, spelled as Ghidra does."""
        return format(number,f"0{max(8,len(self.program['image_base']))}x")

def number(v):
    """(kind, value, size) of a written value: ("#", constant, size) or ("v", its number, size)."""
    m=_VALUE.fullmatch(v)
    return ("#",int(m[1],16),int(m[2])) if m[1] else ("v",int(m[3]),int(m[4]))

def signed(n,size):return n-(1<<8*size) if size and n>>(8*size-1)&1 else n

class Flow:
    """The data flow of one function: who defines and who uses a value."""
    def __init__(self,row,names=None,detail=None):
        self.row=row;self.ops=row.get("flow",[]);self.names=names or {};self.detail=detail;self.made={};self.used=defaultdict(list);self.times=defaultdict(int)  # values that a variable gets: with more than one, a formula would tell only one of them
        for i,o in enumerate(self.ops):
            if o[3]:n=number(o[3])[1];self.made[n]=i;self.times[row["of"].get(str(n))]+=o[2]!="INDIRECT"
            for x in o[4]:
                if x[0]!="#":self.used[number(x)[1]].append(i)
    def var(self,n):
        """[name, type, kind] of the variable that holds a value, or None."""
        i=self.row["of"].get(str(n));return self.row["vars"][i] if i is not None else None
    def short(self,n):
        """Whether a value without a name can stand where it is used: one use, and no memory or call whose moment matters."""
        i=self.made.get(n);v=self.var(n)
        return i is not None and not (v and v[0] and v[0]!="UNNAMED") and len(self.used[n])==1 and self.ops[i][2] not in ("LOAD","CALL","CALLIND","CALLOTHER","MULTIEQUAL","INDIRECT")
    def label(self,x):
        kind,n,size=number(x)
        if kind=="#":return self._number(n,size)
        if self.short(n):return self.formula(self.ops[self.made[n]],plain=True)
        v=self.var(n);name=v[0] if v and v[0] and v[0]!="UNNAMED" else "t";return f"{name}#{n}"
    def _data(self,address):
        """Text or name behind an address, when the program has one there."""
        if address in self.names:return self.names[address]
        d=self.detail.data(address) if self.detail else None
        return None if d is None else json.dumps(d["text"][:60],ensure_ascii=False) if d["text"] else d["name"] or None
    def _number(self,n,size):return (self._data(self.detail.spell(n)) if self.detail and n>4096 and size==self.detail.program["pointer_size"] else None) or _constant(n,size)
    def expression(self,x,depth=4):
        """A value as a formula of variables, constants and loads. Below the depth, or for a named variable, only its name."""
        kind,n,size=number(x)
        if kind=="#":return self._number(n,size)
        v=self.var(n);i=self.made.get(n)
        if v and v[0] and v[0]!="UNNAMED" and (i is None or v[2]!="local" or self.times[self.row["of"][str(n)]]>1) or i is None or depth<=0:
            return v[0] if v and v[0] and v[0]!="UNNAMED" else f"t#{n}"
        return self.formula(self.ops[i],depth-1) or (v[0] if v and v[0]!="UNNAMED" else f"t#{n}")
    def formula(self,o,depth=0,plain=None):
        """The right side of one operation."""
        op,a=o[2],o[4];e=(lambda x:self.expression(x,depth)) if plain is None else self.label;size=number(o[3])[2] if o[3] else 0
        if op in ("COPY","CAST"):return e(a[0])
        if op in _INFIX:
            k,n,s=number(a[1])
            if op=="INT_ADD" and k=="#" and signed(n,s)<0:return f"({e(a[0])} - {_constant(-signed(n,s),s)})"
            return f"({e(a[0])} {_INFIX[op]} {e(a[1])})"
        if op=="LOAD":return f"*{_wrapped(e(a[1]))}:{size}"
        if op=="PTRADD":
            k,n,s=number(a[1]);step=number(a[2])[1];return f"({e(a[0])} + {_constant(signed(n,s)*step,0) if k=='#' else e(a[1])+('' if step==1 else f'*{step}')})"
        if op=="PTRSUB":
            k,n,_=number(a[0]);off=number(a[1])[1]
            if k=="#" and n==0:return self._data(self.detail.spell(off)) if self.detail and self._data(self.detail.spell(off)) else "&"+format(off,"x")
            if k=="v" and n not in self.made and not (self.var(n) or [""])[0].replace("UNNAMED","") and signed(off,8)<0:return f"&stack[{signed(off,8)}]"
            return f"({e(a[0])} + {_constant(off,8)})" if off else e(a[0])
        if op in ("CALL","CALLIND","CALLOTHER"):
            to=self.names.get((_VALUE.fullmatch(a[0])[5] or "").removeprefix("ram:")) or _VALUE.fullmatch(a[0])[5] if op=="CALL" else "*"+e(a[0]);return f"{to}({', '.join(e(x) for x in a[1:])})"
        if op=="MULTIEQUAL":return "either("+", ".join(self.label(x) for x in a)+")" if plain else None
        if op=="INDIRECT":return None if plain is None else f"after_call({self.label(a[0])})"
        if op in ("INT_ZEXT","INT_SEXT","SUBPIECE") and plain is None:return e(a[0]) if op!="SUBPIECE" or number(a[1])[1]==0 else f"part({e(a[0])}, {number(a[1])[1]}):{size}"
        return f"{op.lower()}({', '.join(e(x) for x in a)})"+(f":{size}" if size else "")

def _wrapped(text):return text if text.startswith("(") and text.endswith(")") else f"({text})"
def _constant(n,size):
    s=signed(n,size);return str(s) if -1024<s<1024 else hex(n)

def loops(row):
    """[(head, [blocks])] of the natural loops, from jumps back to a block that every way to them passes."""
    blocks=[b[0] for b in row["blocks"]];known=set(blocks);to={b[0]:[t for t,_ in b[2] if t in known] for b in row["blocks"]}
    if not blocks:return []
    entry=row["address"] if row["address"] in known else blocks[0];seen=set();order=[];stack=[(entry,iter(to[entry]))];seen.add(entry)
    while stack:
        n=next((t for t in stack[-1][1] if t not in seen),None)
        if n is None:order.append(stack.pop()[0])
        else:seen.add(n);stack.append((n,iter(to[n])))
    place={b:i for i,b in enumerate(reversed(order))};back=defaultdict(list);up={entry:entry};walk=[*reversed(order)]
    for b in walk:
        for t in to[b]:back[t].append(b)
    changed=True
    while changed:
        changed=False
        for b in walk[1:]:
            new=None
            for p in back[b]:
                if p not in up:continue
                if new is None:new=p;continue
                x,y=p,new
                while x!=y:
                    while place[x]>place[y]:x=up[x]
                    while place[y]>place[x]:y=up[y]
                new=x
            if new is not None and up.get(b)!=new:up[b]=new;changed=True
    def over(a,b):
        while True:
            if a==b:return True
            if up[b]==b:return False
            b=up[b]
    found=defaultdict(set)
    for b in walk:
        for h in to[b]:
            if over(h,b):
                body={h};todo=[b]
                while todo:
                    x=todo.pop()
                    if x not in body:body.add(x);todo+=back[x]
                found[h]|=body
    return [(h,[b for b in blocks if b in found[h]]) for h in blocks if h in found]

# ---- parts as short lines

def lines(detail,row,part,names,callers=()):
    """(address or None, line) of one part. names: {address of a function: its name}. callers: the addresses of who calls it."""
    label={b[0]:f"B{i}" for i,b in enumerate(row["blocks"])};named=lambda a:names.get(a)
    if part=="asm":
        for a,text in row["asm"]:
            if a in label:yield a,label[a]+":"
            to=[n for w in re.findall(r"0x([0-9a-f]+)",text) if (n:=named(detail.spell(int(w,16))) or label.get(detail.spell(int(w,16))))];yield a,f"{a} {text}"+(f"  ; {to[0]}" if to else "")
        if row["asm_cut"]:yield None,"(more instructions than the limit of the export)"
    elif part=="cfg":
        ways=sum(len(b[2]) for b in row["blocks"]);yield None,f"{len(row['blocks'])} blocks, {ways} ways, {len(row['asm'])} instructions"
        inside=defaultdict(int);count=defaultdict(int);last=None
        for h,body in loops(row):
            yield h,f"loop at {label[h]}: "+" ".join(label[b] for b in body)
            for b in body:inside[b]+=1
        for a,_ in row["asm"]:last=label.get(a,last);count[last]+=1
        for b,end,to in row["blocks"]:yield b,f"{label[b]} {b}-{end} {count[label[b]]} instructions"+(f", loop depth {inside[b]}" if inside[b] else "")+" -> "+(", ".join(f"{label.get(t) or named(t) or t} {how}" for t,how in to) or "end")
        if row["blocks_cut"]:yield None,"(more blocks than the limit of the export)"
    elif part=="flow":
        if "flow" not in row:raise ValueError("The decompiler gave no data flow for this function")
        f=Flow(row,names,detail);last=before=None;ways={b[0]:b[2] for b in row["flow_blocks"]}
        for v in row["vars"]:
            if v[2][0]=="p":yield None,f"{v[2][1:]}. parameter {v[0]}: {v[1]}"
        for n,a,op,out,given in f.ops:
            if n!=last:yield a,f"P{n} -> "+(" ".join(f"P{x}" for x in ways.get(n,())) or "end");last=n
            if op=="INDIRECT" or op=="MULTIEQUAL" and "@" in out or out and f.short(number(out)[1]):continue  # what a call may have changed is a guess of every program
            if op=="STORE":text=f"*{_wrapped(f.label(given[1]))}:{number(given[2])[2]} = {f.label(given[2])}"
            elif op=="CBRANCH":text=f"if {f.label(given[1])}"
            elif op=="BRANCH":continue
            elif op=="BRANCHIND":text=f"switch {f.label(given[0])}"
            elif op=="RETURN":text="return "+", ".join(f.label(x) for x in given[1:])
            else:text=(f"{f.label(out)} = " if out else "")+f.formula([n,a,op,out,given],plain=True)
            yield a,(f"{a} " if a!=before else "  ")+text;before=a
        if row["flow_cut"]:yield None,"(more operations than the limit of the export)"
    elif part=="calls":yield from calls(detail,row,names)
    elif part=="callers":
        for c in callers:
            for a,text in calls(detail,detail.function(c),names,to=row["address"]):yield a,f"{named(c) or c}: {text}"
    elif part=="data":
        for a,r,w,x in row["data"]:
            d=detail.data(a) or {"name":"","section":"?","text":None,"users":[],"type":"","size":0};others=[u for u in d["users"] if u[0]!=row["address"]]
            yield a,f"{a} {d['name']} {d['section']}: "+", ".join(t for t,n in ((f"read {r}x",r),(f"written {w}x",w),(f"address taken {x}x",x)) if n)+(f", {d['type']}" if d["type"] else "")+(f", text {json.dumps(d['text'][:100],ensure_ascii=False)}" if d["text"] else "")+(f"; also used by "+", ".join(f"{named(u[0]) or u[0]}{' (writes)' if u[2] else ''}" for u in others[:8])+(f" and {len(others)-8} more" if len(others)>8 else "") if others else "")
        if row["data_cut"]:yield None,"(more data than the limit of the export)"
    else:raise ValueError("Use one of these parts: "+", ".join(PARTS))

def calls(detail,row,names,to=None):
    """Every call with its arguments as formulas, from the data flow; without one, only the target."""
    if "flow" not in row:return
    f=Flow(row,names,detail)
    for o in f.ops:
        if o[2] not in ("CALL","CALLIND"):continue
        target=(_VALUE.fullmatch(o[4][0])[5] or "") if o[2]=="CALL" else None
        if to is not None and target!=to:continue
        used=o[3] and f.used.get(number(o[3])[1]);yield o[1],f"{o[1]} {f.formula(o,3)}"+("" if used or not o[3] else "  (result not used)")

def show(detail,address,part,names,*,callers=(),at=None,find=None,max_chars=4000,offset=0):
    """One part of a function as text in pages. at: from this address on. find: only lines with this text."""
    row=detail.function(address);every=[x for x in lines(detail,row,part,names,callers)]
    if at is not None:
        want=at.lower().removeprefix("0x").rjust(len(address),"0");every=[x for i,x in enumerate(every) if x[0] is not None and x[0]>=want]
        if not every:raise ValueError("No line of this part is at or after that address")
    if find is not None:every=[x for x in every if find.casefold() in x[1].casefold()]
    text="\n".join(x[1] for x in every);piece=text[offset:offset+max_chars];end=offset+len(piece)
    return {"part":part,"certainty":"observed" if part in ("asm","cfg","data") else "inferred","lines":len(every),"text":piece,**({"next_offset":end} if end<len(text) else {})}

def thing(detail,asked,names):
    """A piece of data or a table of functions by its address or name, with who uses it. None if there is none."""
    word=asked.strip().lower().removeprefix("0x");tail=re.search(r"_([0-9a-f]{6,16})$",word);at=(word if _HEX.fullmatch(word) else tail[1] if tail else "").rjust(len(detail.program["image_base"]),"0");name=lambda a:names.get(a) or a
    d=detail.data(at) or next((x for x in detail.all_data() if x["name"].split("::")[-1]==asked),None);t=next((x for x in detail.tables() if not x.get("class") and x["address"]==(d["address"] if d else at)),None)
    if d is None and t is None or t and t.get("of"):
        from . import classes
        found=classes.show(detail,asked,names)
        if found or t is None:return found
    out={"address":(d or t)["address"],"section":(d or t)["section"],"certainty":"observed"}
    if d:out.update(name=d["name"],type=d["type"],size=d["size"],writable=d["writable"],bytes=d["bytes"],text=d["text"],users=[{"function":name(u[0]),"reads":u[1],"writes":u[2],"address_taken":u[3]} for u in d["users"][:40]],**({"more_users":len(d["users"])-40} if len(d["users"])>40 else {}))
    if t:out.update(functions=[a and name(a) for a in t["functions"][:200]],functions_total=len(t["functions"]))
    return out
