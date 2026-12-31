"""A quick map of a native program: where its functions start, who calls whom, and which texts and outside functions each one uses.

It takes seconds where a decompiler takes minutes, and writes no code. Where functions start comes from the program's own tables
(unwind information, symbols, exports, relocations), then from calls. Capstone (BSD-3-Clause) turns bytes into instructions; everything
else is read here. Nothing of the program is run. Addresses are the ones that Ghidra gives, so both results can be compared.

Measured for PE x86 and x86_64, and ELF x86_64 and AArch64: docs/BENCHMARK.md, section 13. Other programs are refused.
"""
import bisect
import importlib.metadata
import json
import re
import struct
import time
from collections import Counter
from pathlib import Path
from .callgraph import MAX_REFERENCES
from .evidence import digest_bytes,is_link
from .identify import identify
from .largefiles import MIB,stream_hash

RUN="map-run.json"
MOST=20000          # functions of one map, the limit of the index
BIGGEST=512*MIB
KNOWN={("PE","x86"),("PE","x86_64"),("ELF","x86_64"),("ELF","AArch64")}
TEXTS,TEXT=32,200   # of one function
HOW={"symbol":"a symbol","unwind":"the unwind table","entry":"the start or an export of the program","call":"a call","tail":"a jump of another function that ends there","pointer":"its address in the program","gap":"a guess from the code around it"}

class Image:
    """Sections, starts and names of one program. Addresses are those of the file; shift makes them the ones of Ghidra."""
    def __init__(self,raw):self.raw=raw;self.parts=[];self.code=[];self.starts={};self.ends={};self.slots={};self.shift=0;self.stubs=[];self.low=0;self.base=0;self.more=[];self.filled={};self.tables=set()  # filled: places that the system fills with an address of the program, and that address
    def up(self,form,at):
        try:return struct.unpack_from("<"+form,self.raw,at)
        except struct.error:raise ValueError("The tables of this program are damaged or protected") from None
    def place(self,address):
        """Where an address lies in the file, and how many bytes follow; None if it is not in it."""
        i=bisect.bisect_right(self._keys,address)-1
        if i<0:return None
        start,size,where=self.parts[i];return (where+address-start,size-(address-start)) if address<start+size else None
    def done(self):
        parts=sorted(p for p in self.parts if p[1]>0);after=[p[0] for p in parts[1:]]+[1<<65]  # a damaged header can lay one part over another
        self.parts=[(a,min(size,n-a),where) for (a,size,where),n in zip(parts,after) if n>a];self._keys=[p[0] for p in self.parts]
        # Only code that is really in the file: a damaged header can name more. Two pieces never overlap.
        have=sorted((a,min(z,a+p[1])) for a,z in self.code if (p:=self.place(a)));self.code=[]
        for a,z in have:
            a=max(a,self.code[-1][1]) if self.code else a
            if a<z:self.code.append((a,z))
        self._code=[c[0] for c in self.code];self.high=max((p[0]+p[1] for p in self.parts),default=0)
        if not self.code:raise ValueError("This program shows no code. It may be packed or protected")
    def runs(self,address):i=bisect.bisect_right(self._code,address)-1;return i>=0 and address<self.code[i][1]
    def start(self,address,how,name=None,end=None):
        """The first word on how it was found stays, except that a name is always welcome."""
        if not self.runs(address):return
        old=self.starts.get(address);self.starts[address]=(old[0] if old else how,(old and old[1]) or name)
        if end and end>address:self.ends[address]=end
    def word(self,at,most=512):e=self.raw.find(b"\0",at,at+most);return self.raw[at:e if e>=0 else at+most].decode("utf-8","replace")

def _pe(raw):
    m=Image(raw);pe,=m.up("I",60);count,optional=m.up("H",pe+6)[0],m.up("H",pe+20)[0];wide=m.up("H",pe+24)[0]==0x20b;entry,=m.up("I",pe+40);base,=m.up("Q" if wide else "I",pe+48 if wide else pe+52);tables=pe+24+(112 if wide else 96);number,=m.up("I",tables-4);m.low=base
    if count>96:raise ValueError("Unsupported PE header")
    for i in range(count):
        at=pe+24+optional+40*i;size,start,length,where=m.up("IIII",at+8);flags,=m.up("I",at+36);have=min(length,size or length,max(0,len(raw)-where));m.parts.append((base+start,have,where))
        if flags&0x20000000 and have:m.code.append((base+start,base+start+have))
    m.base=base;m.done();table=lambda i:m.up("II",tables+8*i) if number>i else (0,0)
    def at(rva):
        p=m.place(base+rva)
        if p is None:raise ValueError("PE address outside file")
        return p[0]
    if entry:m.start(base+entry,"entry","entry")
    rva,size=table(0)
    if rva:
        d=m.up("10I",at(rva));names={}
        if d[6] and d[6]<=100000:
            words,places=at(d[8]),at(d[9])
            for i in range(d[6]):names.setdefault(m.up("H",places+2*i)[0],m.word(at(m.up("I",words+4*i)[0])))
        if d[5]<=100000 and d[7]:
            for i in range(d[5]):
                to,=m.up("I",at(d[7])+4*i)
                if to and not rva<=to<rva+size:m.start(base+to,"entry",names.get(i))
    def thunks(look,first,library):
        step=8 if wide else 4
        for i in range(20000):
            v,=m.up("Q" if wide else "I",at(look)+step*i)
            if not v:break
            m.slots[base+first+step*i]=f"{library}#{v&0xffff}" if v>>(63 if wide else 31) else m.word(at((v&0x7fffffff)+2),256)
    rva,_=table(1)
    for i in range(1024 if rva else 0):
        look,_,_,name,first=m.up("5I",at(rva)+20*i)
        if not name:break
        thunks(look or first,first,m.word(at(name),256))
    rva,_=table(13)
    for i in range(256 if rva else 0):
        how,name,_,first,look,_,_,_=m.up("8I",at(rva)+32*i)
        if not name:break
        if how&1 and look:thunks(look,first,m.word(at(name),256))
    rva,size=table(3)
    if wide and rva:  # x86_64: begin, end, unwind information; a chained row is a later part of another function
        for i in range(min(size//12,1<<20)):
            a,z,u=m.up("III",at(rva)+12*i)
            if not a:break
            p=m.place(base+u)
            if u&1 or p and raw[p[0]]>>3&4:m.more.append((base+a,base+z));continue
            m.start(base+a,"unwind",end=base+z)
    rva,size=table(5);p=at(rva) if rva else 0;end=p+size;pointers=[]
    while rva and p+8<=end:
        page,length=m.up("II",p)
        if length<8:break
        for i in range((length-8)//2):
            v,=m.up("H",p+8+2*i);where=m.place(base+page+(v&0xfff)) if v>>12 in (3,10) else None
            if where and where[1]>=(8 if v>>12==10 else 4):to,=m.up("Q" if v>>12==10 else "I",where[0]);pointers.append(to);m.filled[base+page+(v&0xfff)]=to
        p+=length
    return m,pointers

def _elf(raw):
    m=Image(raw);u=m.up;off,=u("Q",40);each,count=u("HH",58);ph,=u("Q",32);pe,pn=u("HH",54);kind,_=u("HH",16);entry,=u("Q",24);loads=[];frame=None;pointers=[]
    for i in range(pn):
        t,flags,where,at,_,size,_,_=u("IIQQQQQQ",ph+pe*i)
        if t==1:loads.append((at,min(size,max(0,len(raw)-where)),where,flags))
        elif t==0x6474e550:frame=at
    if not loads:raise ValueError("This ELF file has no program in it; an object file is not read here")
    m.low=min(x[0] for x in loads)
    if m.low==0:m.shift=0x100000  # as Ghidra places it
    m.parts=[x[:3] for x in loads];rows=[u("IIQQQQII",off+each*i) for i in range(count)] if off and each>=64 and off+each*count<=len(raw) else [];label=rows[u("H",62)[0]][4] if rows and u("H",62)[0]<len(rows) else 0
    for n,t,flags,at,where,size,_,_ in rows:
        if t==1 and flags&4 and size:
            name=m.word(label+n,64);(m.stubs if name.startswith(".plt") or name==".iplt" else m.code).append((at,at+size))
    if not m.code:m.stubs=[];m.code=[(a,a+s) for a,s,_,f in loads if f&1 and s]
    m.done();arm=u("H",18)[0]==183
    for _,t,_,_,where,size,link,_ in rows:
        if t not in (2,11) or link>=len(rows):continue
        words=rows[link][4]
        for p in range(where,where+min(size,24*2_000_000),24):
            n,info,_,sec,value,length=u("IBBHQQ",p)
            if info&15 in (2,10) and sec and value:m.start(value,"symbol",m.word(words+n),value+length)
    if entry:m.start(entry,"entry","_start")  # after the symbols, which can name it better
    for _,t,_,_,where,size,link,_ in rows:
        if t!=4:continue
        for p in range(where,where+size,24):
            at,info,add=u("QQq",p);kind,sym=info&0xffffffff,info>>32
            if kind==(1027 if arm else 8):pointers.append(add);m.filled[at]=add
            elif sym and link<len(rows) and rows[link][1]==11 and kind in ((1025,1026,257) if arm else (6,7,1)):
                n,_,_,sec,value,_=u("IBBHQQ",rows[link][4]+24*sym);pointers.append(value) if sec and value else m.slots.__setitem__(at,m.word(rows[rows[link][6]][4]+n))
    if frame is not None and (p:=m.place(frame)):
        p=p[0]
        if raw[p:p+4]==b"\x01\x1b\x03\x3b":  # the usual form: a sorted table of 32-bit distances
            n,=u("I",p+8)
            for i in range(min(n,1<<21)):
                a,f=u("ii",p+12+8*i);a+=frame;row=m.place(frame+f);end=None
                if row and row[1]>=16:
                    begin,length=u("iI",row[0]+8)
                    if frame+f+8+begin==a:end=a+length
                m.start(a,"unwind",end=end)
    return m,pointers

_HEX=re.compile(r"0x[0-9a-f]+");_ENDS={"ret","jmp","ud2","hlt","int3","b","br","retf","udf","brk","repz ret","bnd jmp","notrack jmp"};_FIRST={"push","endbr64","endbr32","sub","stp","paciasp","bti"};_PAD=(0xcc,0x90,0xc3,0x00)
def _sweep(m,arm,wide,until):
    """All instructions in order: calls and jumps with a known target, addresses that are used, and places that look like the start of a function."""
    import capstone as c
    md=c.Cs(c.CS_ARCH_ARM64,c.CS_MODE_ARM) if arm else c.Cs(c.CS_ARCH_X86,c.CS_MODE_64 if wide else c.CS_MODE_32);md.skipdata=True
    calls=[];jumps=[];uses=[];guesses=[];low,high=max(m.low,0x1000),m.high;pages={};known=sorted(m.starts);full=True
    for lo,hi in m.code:
        cuts=[lo,*known[bisect.bisect_right(known,lo):bisect.bisect_left(known,hi)],hi]
        for a,z in zip(cuts,cuts[1:]):
            if time.monotonic()>until:full=False;break
            pages.clear();ended=False;p,_=m.place(a)
            for at,size,op,arg in md.disasm_lite(m.raw[p:p+z-a],a):
                if op=="nop" or op=="int3" or op==".byte" or arg and op=="xchg" and arg=="ax, ax" or op=="lea" and arg=="esi, [esi]":continue
                if ended and not at&(3 if arm else 15) and op in _FIRST and at!=a and (not arm or op!="sub" or arg.startswith("sp, sp")):guesses.append(at)
                ended=op in _ENDS
                if "0x" not in arg and not (arm and op=="adrp"):continue
                if arm:
                    if op=="bl":calls.append((at,int(arg[1:],16)))
                    elif op=="b" or op[:2] in ("b.","cb","tb"):jumps.append((at,int(arg.rsplit("#",1)[1],16),op=="b"))
                    elif op in ("adrp","adr"):
                        r,_,v=arg.partition(", #");v=int(v,0);pages[r]=v
                        if op=="adr":uses.append((at,v,False))
                    elif op=="add" or op in ("ldr","ldrsw","str") and arg.endswith("]"):  # not the forms that also move the register
                        x=arg.replace("[","").replace("]","").split(", ");r=x[1] if len(x)>1 else ""
                        if len(x)==3 and r in pages and x[2].startswith("#"):uses.append((at,pages[r]+int(x[2][1:],0),op!="add"))
                    continue
                if arg.startswith("0x"):
                    if op=="call":
                        if (t:=int(arg,16))!=at+size:calls.append((at,t))
                        continue
                    if op[0]=="j" or op.endswith(" jmp"):jumps.append((at,int(arg,16),op.endswith("jmp")));continue
                if "[rip" in arg:
                    v=_HEX.search(arg,arg.index("[rip"));t=at+size+(-1 if "rip - " in arg else 1)*int(v[0],16) if v else at+size
                    uses.append((at,t,op!="lea",op=="call" or op.endswith("jmp")))
                if not wide or m.low>=0x10000:
                    for v in _HEX.finditer(arg):
                        if low<=(t:=int(v[0],16))<high and "[rip" not in arg:uses.append((at,t,"["+v[0]+"]" in arg,op=="call" or op.endswith("jmp")))
        if not full:break
    return calls,jumps,uses,guesses,full

_LOAD=re.compile(r"(\w+), dword ptr \[(\w+) \+ (\w+)\*4\]");_TAKE=re.compile(r"(?:(\w+), )?qword ptr \[(\w+) \+ (\w+)\*8\]");_LEA=re.compile(r"(\w+), \[rip ([+-]) (0x[0-9a-f]+|\d+)\]");_WRITES=re.compile(r"[a-z]\w+")
_BASED=re.compile(r"(\w+), dword ptr \[(\w+) \+ (\w+)\*4 \+ (0x[0-9a-f]+)\]");_INDEX=re.compile(r"\w+, byte ptr \[(\w+) \+ (\w+) \+ (0x[0-9a-f]+)\]");_CASE=re.compile(rb"\xff\x24[\x85\x8d\x95\x9d\xad\xb5\xbd](....)",re.S);_NUMBERS=re.compile(rb"\x0f\xb6[\x80-\x83\x85-\x8b\x8d-\x93\x95-\x9b\x9d-\xa3\xa5-\xab\xad-\xb3\xb5-\xbb\xbd-\xbf](....)",re.S)
def _cases(m):
    """Places of a 32-bit program that are no functions: the tables that lie in the code itself, jmp [reg*4+table] and movzx reg,[reg+table], and where they lead."""
    out=set()
    for a,z in m.code:
        p,_=m.place(a)
        out.update(t for x in _NUMBERS.finditer(m.raw,p,p+z-a) if m.runs(t:=struct.unpack("<I",x[1])[0]))
        for x in _CASE.finditer(m.raw,p,p+z-a):
            t,=struct.unpack("<I",x[1]);out.add(t)
            while m.runs(t) and t in m.filled:out.add(m.filled[t]);t+=4
    return out
def switches(m,starts,sizes,until):
    """[(place of the jump, [where it can lead])] for x86_64, from the tables that compilers write beside the code.

    A jump counts only when the way to it is seen whole: the address of the table, the load of one entry, the jump. A table ends where the next used
    place begins, or at the first entry that does not lead to an instruction of the program. A register that was set far away counts when the function
    puts only one address of the program into it. An interpreter keeps the address on the stack and loads it again in many places: a jump through a table of
    addresses, whose place is not seen, counts when the function names exactly one table with addresses of its own code. The compiler of Microsoft writes
    distances from the start of the program (width -4 below). The rest is left to Ghidra."""
    import capstone as c
    md=c.Cs(c.CS_ARCH_X86,c.CS_MODE_64);found=[];used=set();numbers=set();begins=set();spans=sorted([*zip(starts,sizes),*((a,z-a) for a,z in m.more if m.place(a))])
    for start,size in spans:
        if time.monotonic()>until:return []
        p=m.place(start);tables={};entry={};ever={};first=len(found)
        for at,n,op,arg in md.disasm_lite(m.raw[p[0]:p[0]+min(size,p[1])],start):
            begins.add(at);op=op.removeprefix("notrack ").removeprefix("bnd ")
            if op=="jmp" and arg[:1]!="0":
                if arg in entry and entry[arg][0]!="load":found.append((start,at,*entry[arg]))
                elif x:=_TAKE.fullmatch(arg):found.append((start,at,tables.get(x[2],x[2]),8))
                continue
            if op=="lea" and (x:=_LEA.fullmatch(arg)):t=at+n+(1 if x[2]=="+" else -1)*int(x[3],0);used.add(t);entry.pop(x[1],None);tables[x[1]]=t;ever.setdefault(x[1],set()).add(t);continue
            if "[rip" in arg and (x:=_HEX.search(arg,arg.index("[rip"))):used.add(at+n+(-1 if "rip - " in arg else 1)*int(x[0],16))
            if op=="movsxd" and (x:=_LOAD.fullmatch(arg)):
                new=("load",tables.get(x[2],x[2]),x[2]);_forget(x[1],tables,entry);entry[x[1]]=new
                continue
            if m.base and op=="mov" and (x:=_BASED.fullmatch(arg)):
                new=("load",(tables.get(x[2],x[2]),m.base+int(x[4],16)),x[2]);_forget(x[1],tables,entry);entry[_NARROW.get(x[1],x[1])]=new
                continue
            if m.base and op=="movzx" and (x:=_INDEX.fullmatch(arg)):t=m.base+int(x[3],16);used.add(t);numbers.add(t)
            if op=="add" and len(x:=arg.split(", "))==2 and x[0] in entry and entry[x[0]][0]=="load" and entry[x[0]][2]==x[1]:entry[x[0]]=(entry[x[0]][1],4);continue
            if op=="add" and len(x)==2 and x[1] in entry and entry[x[1]][0]=="load" and entry[x[1]][2]==x[0]:t=entry[x[1]][1];_forget(x[0],tables,entry);entry[x[0]]=(t,4);continue
            if op=="mov" and (x:=_TAKE.fullmatch(arg)) and x[1]:
                new=(tables.get(x[2],x[2]),8);_forget(x[1],tables,entry);entry[x[1]]=new
                continue
            if op=="call":
                for r in _LOST:_forget(r,tables,entry)
            elif op not in ("cmp","test","push") and op[0]!="j" and (x:=_WRITES.match(arg)):_forget(x[0],tables,entry)
        found[first:]=[(a,b,next(iter(ever[t])) if isinstance(t,str) and w>0 and len(ever.get(t,()))==1 else t,w) for a,b,t,w in found[first:]]
        # The way went through the start of the program: seen directly, or that register holds it somewhere in this function.
        found[first:]=[(a,b,*((t[1],-4) if t[0]==m.base or isinstance(t[0],str) and m.base in ever.get(t[0],()) else ("",4))) if type(t) is tuple else (a,b,t,w) for a,b,t,w in found[first:]]
        own=[t for t in set().union(*ever.values()) if _own(m,t,start,start+size)] if any(isinstance(t,str) and w==8 for _,_,t,w in found[first:]) else ()
        if len(own)==1:found[first:]=[(a,b,own[0] if isinstance(t,str) and w==8 else t,w) for a,b,t,w in found[first:]]
    used.update(t for _,_,t,w in found if w<0);marks=sorted(used);out=[]
    for start,at,*e in found:
        t,wide=e
        if isinstance(t,str):continue
        i=bisect.bisect_right(marks,t);end=min(marks[i] if i<len(marks) else t+16384,t+16384);to=[];p=m.place(t)
        for a in range(t,end-abs(wide)+1,abs(wide)) if p else ():
            if wide<0:
                v=m.base+int.from_bytes(m.raw[p[0]+a-t:p[0]+a-t+4],"little")
                if v not in begins:break
                to.append(v);continue
            v=m.filled.get(a) if wide==8 else t+int.from_bytes(m.raw[p[0]+a-t:p[0]+a-t+4],"little",signed=True)
            if wide==8 and v is None and a+8<=t+p[1]:v=int.from_bytes(m.raw[p[0]+a-t:p[0]+a-t+8],"little")
            if v not in begins:break
            to.append(v)
        if len(to)>1:
            out.append((at,sorted(set(to))))
            if m.runs(t):m.tables.add((t,len(to)*abs(wide),abs(wide)))
    # A switch with many equal ways has a second table behind the first: one byte for each case, which entry of the first it means.
    first_ones=set(starts)
    for t,n,w in list(m.tables):
        if (a:=t+n) in numbers and w==4:
            p,left=m.place(a);i=bisect.bisect_right(marks,a);most=min(left,1024,marks[i]-a if i<len(marks) else 1024);k=next((k for k in range(most) if m.raw[p+k]>=n//4 or a+k in first_ones),most)
            if k:m.tables.add((a,k,1))
    return out
def _address(m,a):
    """The address that stands at a place of the data, or None."""
    if (v:=m.filled.get(a)) is None and (p:=m.place(a)) and p[1]>=8:v=int.from_bytes(m.raw[p[0]:p[0]+8],"little")
    return v
def _own(m,t,low,high):
    """Whether a table of addresses stands here that leads into this function: three of its first four do, and not all to one place. One may lead to the
    part of the function that the compiler put elsewhere."""
    v=[_address(m,t+8*i) for i in range(4)];return all(v) and sum(low<x<high for x in v)>2 and len(set(v))>1
_NARROW={**{f"e{r}":f"r{r}" for r in ("ax","bx","cx","dx","si","di","bp","sp")},**{f"r{n}{s}":f"r{n}" for n in range(8,16) for s in "dwb"},**{a+b:f"r{a}x" for a in "abcd" for b in "lhx"},**{f"{r}{s}":f"r{r}" for r in ("si","di","bp") for s in ("","l")}}
_LOST=("rax","rcx","rdx","rsi","rdi","r8","r9","r10","r11")
def _forget(r,*held):
    r=_NARROW.get(r,r)
    for h in held:h.pop(r,None)

def _stub(m,address,arm,wide):
    """The outside function that a small jump of the linker leads to."""
    import capstone as c
    p=m.place(address)
    if p is None:return None
    md=c.Cs(c.CS_ARCH_ARM64,c.CS_MODE_ARM) if arm else c.Cs(c.CS_ARCH_X86,c.CS_MODE_64 if wide else c.CS_MODE_32);page=None
    for n,(at,size,op,arg) in enumerate(md.disasm_lite(m.raw[p[0]:p[0]+16],address)):
        if arm:
            if op=="adrp":page=int(arg.partition("#")[2],0)
            elif op=="ldr" and page is not None:return m.slots.get(page+(int(arg.rsplit("#",1)[1].rstrip("]"),0) if "#" in arg else 0))
        elif op.endswith("jmp"):
            v=_HEX.search(arg)
            return m.slots.get(at+size+int(v[0],16) if "rip" in arg else int(v[0],16)) if v and "[" in arg else None
        elif not op.startswith("endbr"):return None
        if n>2:return None

_WORDS=re.compile(rb"[\x09\x0a\x0d\x20-\x7e\x80-\xff]{4,400}\0");_WIDE=re.compile(rb"(?:[\x09\x0a\x0d\x20-\x7e]\0){4,300}\0\0")
def _text(m,address):
    p=m.place(address)
    if p is None:return None
    for rule,code in ((_WORDS,"utf-8"),(_WIDE,"utf-16-le")):
        if x:=rule.match(m.raw,p[0],p[0]+min(p[1],700)):
            try:t=" ".join(x[0].decode(code).rstrip("\0").split())
            except UnicodeDecodeError:continue
            if len(t)>3 and sum(c.isalnum() or c==" " for c in t)*2>=len(t):return t[:TEXT]
    return None

def _big(path):
    with path.open("rb") as f:return f.read(6)[5:]!=b"\1"
def read(path,*,seconds=600,jumps_too=False):
    """{input, rows, found, left_out, full}. Rows have the shape of an export of functions, without code. jumps_too: also the jumps through tables."""
    path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a regular local file")
    if path.stat().st_size>BIGGEST:raise ValueError("Programs over 512 MB are not read here")
    e=identify(path);kind=(e["format"],e["architecture"])
    if e.get("managed"):raise ValueError("This is a .NET program. Its outline and source show more")
    if kind not in KNOWN or e["format"]=="ELF" and (e["bits"]!=64 or _big(path)):raise ValueError(f"The quick map was not measured for {e['format']} {e['architecture']}. Use decompile")
    try:import capstone
    except ImportError:raise ValueError("The quick map needs Capstone: install the map extra") from None
    until=time.monotonic()+seconds;raw=path.read_bytes();arm=e["architecture"]=="AArch64";wide=e["bits"]==64
    try:m,pointers=(_pe if e["format"]=="PE" else _elf)(raw)
    except (IndexError,OverflowError):raise ValueError("The tables of this program are damaged or protected") from None
    calls,jumps,uses,guesses,full=_sweep(m,arm,wide,until)
    # A table says how far its functions go. An address in the middle of one is a label, not a start.
    spans=sorted((a,z) for a,z in m.ends.items());begins=[a for a,_ in spans]
    def inside(t):i=bisect.bisect_left(begins,t)-1;return i>=0 and t<spans[i][1]
    def free(t):return m.runs(t) and t not in m.starts and not inside(t) and not (arm and t&3)
    def looks(t):p=m.place(t)[0];return t%16==0 and (arm or p==0 or raw[p-1] in _PAD) if not arm else t&3==0
    stubs=lambda t:any(a<=t<z for a,z in m.stubs);often={}
    for _,t in calls:often[t]=often.get(t,0)+1
    for t,n in often.items():
        if free(t) and (wide or n>1 or looks(t) or raw[m.place(t)[0]] in (0x55,0x53,0x56,0x57,0x83,0x8b,0xff)):m.start(t,"call")
    # A conditional jump that passes over an address shows that it is a label inside a function. A plain jump can be the last call of one, so it shows nothing.
    joined=[];firm=sorted(m.starts)
    for a,z in sorted((min(s,t),max(s,t)) for s,t,plain in jumps if not plain and bisect.bisect_right(firm,min(s,t))==bisect.bisect_right(firm,max(s,t))):
        if joined and a<joined[-1][1]:joined[-1][1]=max(joined[-1][1],z)
        else:joined.append([a,z])
    firsts=[a for a,_ in joined]
    def passed(t):i=bisect.bisect_left(firsts,t)-1;return i>=0 and t<=joined[i][1]
    # A plain jump over the start of another function leaves its own one: it is a last call, when the place also looks like a start.
    for s,t,plain in jumps:
        if plain and free(t) and looks(t) and bisect.bisect_right(firm,s)!=bisect.bisect_right(firm,t) and not passed(t):m.start(t,"tail")
    # The compiler of Microsoft for 32 bits writes the cases of a switch as addresses beside the code. In its 64-bit programs an address in the data, at a multiple of 16, is a function.
    cases=_cases(m) if e["format"]=="PE" and not wide else ();sure=set(pointers) if e["format"]=="PE" and wide else ()
    for t in sorted({*pointers,*(x[1] for x in uses if not x[2])}):
        if free(t) and t not in cases and (t in sure and t%16==0 or looks(t)) and not passed(t):m.start(t,"pointer")
    for t in guesses:
        if free(t) and not passed(t):m.start(t,"gap")
    order=sorted(m.starts);show=lambda t:f"{t+m.shift:08x}"
    def owner(site):i=bisect.bisect_right(order,site)-1;return order[i] if i>=0 else None
    names={};outer={}
    def outside(t):
        if t not in outer:outer[t]=_stub(m,t,arm,wide)
        return outer[t]
    for t in order:
        n=m.starts[t][1] or ((x:=outside(t)) and x);names[t]=n or "sub_"+show(t)
    refs={t:{} for t in order};texts={t:{} for t in order};words={}
    def call(site,t,name=None,kind="call"):
        a=owner(site)
        if a is None or t==a:return
        refs[a].setdefault((kind,t),(site,name if name is not None else names.get(t) or outside(t) or ""))
    for site,t in calls:
        if t in refs or stubs(t) or outside(t):call(site,t)
        elif (o:=owner(t)) is not None and o!=owner(site):call(site,o)
    for site,t,_ in jumps:
        if (t in refs or stubs(t)) and owner(site)!=t:call(site,t)
    for x in uses:
        site,t=x[0],x[1];a=owner(site)
        if a is None:continue
        if t in m.slots:refs[a].setdefault(("computed_call",t),(site,m.slots[t]));continue
        if t in refs:
            if t!=a:refs[a].setdefault(("data",t),(site,names[t]))
            continue
        if x[2] or m.runs(t) or len(texts[a])>=TEXTS:continue
        if t not in words:words[t]=_text(m,t)
        if words[t]:texts[a].setdefault(words[t])
    rows=[];ends=order[1:]+[None]
    for t,after in zip(order,ends):
        how=m.starts[t][0];limit=next((z for a,z in m.code if a<=t<z),t);size=min(m.ends.get(t,limit),after or limit,limit)-t;r=sorted(refs[t].items(),key=lambda x:x[1][0]);far=sorted({n for (k,o),(_,n) in r if n and o not in refs})
        card=f"// Only a map: no code was written for this function. {size} bytes; its start is known from {HOW[how]}."+("\n// uses: "+", ".join(far)[:4000] if far else "")+"".join("\n// text: "+x for x in texts[t])
        rows.append({"name":names[t][:512],"address":show(t),"status":"ok","pseudo_c":card,"truncated":False,"size":size,"found_by":how,"xrefs":[{"kind":k,"site":show(s),"target":show(o),"target_name":n[:256]} for (k,o),(s,n) in r[:MAX_REFERENCES]],"xref_partial":len(r)>MAX_REFERENCES or not full,"strings":[{"text":x,"how":"direct"} for x in texts[t]],"code_refs":[]})
    left=max(0,len(rows)-MOST);every=rows
    if left:  # what is used or says something stays
        used={o for v in refs.values() for _,o in v};keep=sorted(range(len(rows)),key=lambda i:(order[i] not in used and not rows[i]["strings"],-rows[i]["size"]))[:MOST];rows=[rows[i] for i in sorted(keep)]
    if stream_hash(path)["sha256"]!=e["sha256"]:raise ValueError("The file changed while it was read")
    found={}
    for r in rows:found[r["found_by"]]=found.get(r["found_by"],0)+1
    return {"input":{k:e[k] for k in ("size","sha256","format","architecture")},"rows":rows,"found":found,"left_out":left,"full":full,"switches":switches(m,order,[r["size"] for r in every],until) if jumps_too and not arm and wide else [],"shift":m.shift,"stubs":m.stubs,"tables":sorted(m.tables),"decoder":"Capstone "+importlib.metadata.version("capstone")}

SURE=("symbol","unwind","entry","call","tail")
def known(path,*,seconds=120):
    """What Ghidra need not search for, as lines for RFOptions.java: starts that are no guess (F), the stubs through which code of other files is called (S),
    jumps through tables with every place they lead to (J), and the tables that lie in the code itself, with their bytes and the bytes of one entry (T)."""
    r=read(path,seconds=seconds,jumps_too=True)
    if not r["full"]:raise ValueError("The quick map did not end in time")
    show=lambda a:f"{a+r['shift']:08x}";ways={x["target"] for q in r["rows"] for x in q["xrefs"] if x["kind"]=="call"};inside=lambda t:any(a<=t<z for a,z in r["stubs"])
    return [*("S "+t for t in sorted(ways) if inside(int(t,16)-r["shift"])),*("F "+x["address"] for x in r["rows"] if x["found_by"] in SURE),*(f"T {show(t)} {n} {w}" for t,n,w in r["tables"]),*("J "+" ".join(map(show,(at,*to))) for at,to in _bounded(r["switches"]))]
WAYS=2048
def _bounded(jumps):
    """An interpreter has the same jump behind each of its instructions: 191 jumps with 194 ways each in Python. All of them together fill the memory of
    Ghidra (docs/BENCHMARK.md 16). The first jump then keeps every way, which makes the function whole, and each other one keeps a single way, a true one."""
    many=Counter(tuple(to) for _,to in jumps);seen=set();out=[]
    for at,to in sorted(jumps):
        k=tuple(to);out.append((at,to if k not in seen or many[k]*len(k)<=WAYS else to[:1]));seen.add(k)
    return out

def write(path,out,*,seconds=600):
    from . import __version__
    r=read(path,seconds=seconds);raw=b"".join(json.dumps(x,ensure_ascii=False).encode("utf-8","replace")+b"\n" for x in r["rows"])
    if not r["rows"]:raise ValueError("No function was found. The program may be packed or protected")
    meta={"schema_version":1,"kind":"map-run","status":"ok" if r["full"] else "partial","input":r["input"],"functions_sha256":digest_bytes(raw),"tool":"ReverseForge","tool_version":__version__,"decoder":r["decoder"],"functions":len(r["rows"]),"found_by":r["found"],"left_out":r["left_out"],"limit_reached":bool(r["left_out"]) or not r["full"],
        "scope":"Read from the program's own tables and instructions. Nothing was run and no code was written. A call through a pointer is not followed; a function that nothing names can be missing."}
    out=Path(out);out.mkdir(parents=True,exist_ok=True);(out/"functions.jsonl").write_bytes(raw);(out/RUN).write_text(json.dumps(meta,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    return {k:meta[k] for k in ("status","functions","found_by","left_out")}
