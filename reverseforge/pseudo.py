"""One function of the pseudo-C as a C file that stands alone, with everything it needs declared.

Ghidra's text is written for reading: it uses types, data and functions that are declared nowhere, parts of variables such as x._0_4_, and
arrays as values. Here the text is taken apart into tokens, those forms are written as C, and the types, data and functions that it names are
declared from the same analysis. Nothing is guessed silently: what stays open is told in doubts. That a file compiles says nothing about
whether it does the same as the program; scripts/bench-engine.py measures both, and by themselves."""
from collections import Counter,defaultdict
import contextlib
from pathlib import Path
import json
import os
import re
import shutil
import struct
import subprocess
from .evidence import MAX_RUN,digest_bytes,is_link,read_bounded

KEYWORDS=frozenset("auto break case char const continue default do double else enum extern float for goto if inline int long register return short signed sizeof static struct switch typedef union unsigned void volatile while _Bool __int128".split())
_TOKEN=re.compile(r'''(?P<space>\s+|//[^\n]*|/\*.*?\*/)|(?P<text>L?"(?:\\.|[^"\\\n])*"|L?'(?:\\.|[^'\\\n])*')|(?P<part>\._\d+_\d+_(?!\w))|(?P<number>\.?\d(?:[eEpP][+-]|[\w.])*)|(?P<name>[A-Za-z_$][\w$]*)|(?P<op>->|<<=|>>=|\.\.\.|::|[-+*/%&|^=<>!]=|&&|\|\||\+\+|--|<<|>>|[-+*/%&|^=<>!~?:;,.(){}\[\]])|(?P<bad>.)''',re.S)
_BASE={"undefined":1,"undefined1":1,"byte":1,"uchar":1,"undefined2":2,"ushort":2,"word":2,"undefined4":4,"uint":4,"dword":4,"undefined8":8,"ulong":8,"qword":8,"longlong":8,"ulonglong":8,"sbyte":1,"bool":1,"char":1,"short":2,"int":4,"long":8,"float":4,"double":8}
_FIXED={"size_t":"unsigned long","ssize_t":"long","__ssize_t":"long","ptrdiff_t":"long","intptr_t":"long","uintptr_t":"unsigned long","wchar_t":"int","wint_t":"unsigned int","__sighandler_t":"void *","sighandler_t":"void *","wchar16":"unsigned short","wchar32":"unsigned int","char16_t":"unsigned short","char32_t":"unsigned int",
        **{f"{u}int{n}{t}":f"{'unsigned ' if 'u' in u else ''}{c}" for n,c in ((8,"char"),(16,"short"),(32,"int"),(64,"long")) for u,t in (("","_t"),("u","_t"),("__","_t"),("__u","_t"))},**{f"{u}int{n}":f"{'unsigned ' if u else ''}{c}" for n,c in ((1,"char"),(2,"short"),(4,"int"),(8,"long")) for u in ("","u")},
        "int3":"int","uint3":"unsigned int","undefined3":"unsigned int","int5":"long","uint5":"unsigned long","undefined5":"unsigned long","int6":"long","uint6":"unsigned long","undefined6":"unsigned long","int7":"long","uint7":"unsigned long","undefined7":"unsigned long","float4":"float","float8":"double","float10":"long double","longdouble":"long double","unkbyte10":"long double","unkint10":"__int128","unkuint10":"unsigned __int128",
        "int16":"__int128","uint16":"unsigned __int128","undefined16":"unsigned __int128","pointer":"void *","time_t":"long","__time_t":"long","__off_t":"long","off_t":"long","__off64_t":"long","off64_t":"long","clock_t":"long","__clock_t":"long","__mode_t":"unsigned int","__pid_t":"int","__uid_t":"unsigned int","__gid_t":"unsigned int","__dev_t":"unsigned long","__ino_t":"unsigned long","__nlink_t":"unsigned long","__blksize_t":"long","__blkcnt_t":"long","__syscall_slong_t":"long","pthread_t":"unsigned long","string":"char","TerminatedCString":"char","unicode":"int",
        "BOOL":"int","BYTE":"unsigned char","WORD":"unsigned short","DWORD":"unsigned int","QWORD":"unsigned long","UINT":"unsigned int","INT":"int","LONG":"int","ULONG":"unsigned int","SIZE_T":"unsigned long","ULONG_PTR":"unsigned long","UINT_PTR":"unsigned long","DWORD_PTR":"unsigned long","LONGLONG":"long","ULONGLONG":"unsigned long","WCHAR":"unsigned short","CHAR":"char","HANDLE":"void *","HMODULE":"void *","HINSTANCE":"void *","HWND":"void *","LPVOID":"void *","LPCVOID":"const void *","LPSTR":"char *","LPCSTR":"const char *","LPWSTR":"unsigned short *","LPCWSTR":"const unsigned short *","FARPROC":"void *"}
_VALUE_ONLY={"int3","uint3","undefined3","int5","uint5","undefined5","int6","uint6","undefined6","int7","uint7","undefined7"}
BASE='''typedef unsigned char undefined,undefined1,byte,uchar;typedef unsigned short undefined2,ushort,word;typedef unsigned int undefined4,uint,dword;
typedef unsigned long undefined8,ulong,qword;typedef long longlong;typedef unsigned long ulonglong;typedef signed char sbyte;typedef long code();
#ifndef __cplusplus
#define bool _Bool
#define true 1
#define false 0
#endif
#pragma GCC diagnostic ignored "-Wpragmas"
#pragma GCC diagnostic ignored "-Wunknown-warning-option"
#pragma GCC diagnostic ignored "-Wint-conversion"
#pragma GCC diagnostic ignored "-Wincompatible-pointer-types"
#pragma GCC diagnostic ignored "-Wincompatible-function-pointer-types"
'''
BITS='''typedef unsigned __int128 rf_wide;
static inline rf_wide rf_number(rf_wide v){return v;}
static inline rf_wide rf_float(float v){unsigned int n;__builtin_memcpy(&n,&v,4);return n;}
static inline rf_wide rf_double(double v){unsigned long n;__builtin_memcpy(&n,&v,8);return n;}
#define RF_BITS(x) _Generic((x),float:rf_float,double:rf_double,default:rf_number)(x)
'''
POINT='''static inline double rf_same8(double v){return v;}
static inline double rf_as8(unsigned long n){double v;__builtin_memcpy(&v,&n,8);return v;}
static inline float rf_same4(float v){return v;}
static inline float rf_as4(unsigned long n){float v;__builtin_memcpy(&v,&n,4);return v;}
#define RF_DOUBLE(x) _Generic((x),float:rf_same8,double:rf_same8,default:rf_as8)(x)
#define RF_FLOAT(x) _Generic((x),float:rf_same4,double:rf_same4,default:rf_as4)(x)
'''
PART='''#define RF_PART(T,x,at) (*(T __attribute__((may_alias,aligned(1))) *)((char *)&(x)+(at)))
#define RF_LOOSE(T) T __attribute__((may_alias,aligned(1)))
'''
SMALL='''static inline unsigned long rf_get(const void *p,int n){unsigned long v=0;__builtin_memcpy(&v,p,n);return v;}
static inline void rf_put(void *p,int n,unsigned long v){__builtin_memcpy(p,&v,n);}
'''
# A small structure in one register: the pseudo-C casts between it and a number, and compares it with one. C does not.
WHOLE='''#define RF_RAW(x) ({__typeof__(x) rf_v=(x);rf_wide rf_n=0;__builtin_memcpy(&rf_n,&rf_v,sizeof rf_v);rf_n;})
#define RF_MAKE(T,x) ({rf_wide rf_n=RF_BITS(x);T rf_v;__builtin_memcpy(&rf_v,&rf_n,sizeof rf_v);rf_v;})
'''
# Where FS points in a program for Linux on x86-64. The compilers for Windows have no word for it.
THREAD='''static inline long rf_thread(void){long v;__asm__("mov %%fs:0,%0":"=r"(v));return v;}
'''
LARGE='''static inline rf_wide rf_getw(const void *p,int n){rf_wide v=0;__builtin_memcpy(&v,p,n);return v;}
static inline void rf_putw(void *p,int n,rf_wide v){__builtin_memcpy(p,&v,n);}
'''
_PLAIN={"NAN":"#define NAN(x) ((x)!=(x))","LOCK":"#define LOCK()","UNLOCK":"#define UNLOCK()","SQRT":"#define SQRT(x) __builtin_sqrt(x)","ABS":"#define ABS(x) __builtin_fabs(x)","FLOOR":"#define FLOOR(x) __builtin_floor(x)","CEIL":"#define CEIL(x) __builtin_ceil(x)","ROUND":"#define ROUND(x) __builtin_nearbyint(x)","TRUNC":"#define TRUNC(x) __builtin_trunc(x)",
        "POPCOUNT":"#define POPCOUNT(x) __builtin_popcountl((unsigned long)(x))","halt_baddata":"#define halt_baddata() __builtin_trap()","invalidInstructionException":"static void rf_trap(void){__builtin_trap();}\n#define invalidInstructionException() (code *)rf_trap","swi":"static void rf_swi(void){__builtin_trap();}\n#define swi(n) (code *)rf_swi",**{"builtin_"+n:f"#define builtin_{n} __builtin_{n}" for n in ("strncpy","strcpy","memcpy","memset","strlen","wcsncpy")}}
_SIZED=re.compile(r"(CONCAT|SUB|ZEXT|SEXT|CARRY|SCARRY|SBORROW|POPCOUNT|LZCOUNT)(\d+)")
_CALLS={"__thiscall","__cdecl","__stdcall","__fastcall","__vectorcall","processEntry","__noreturn","noreturn","__pascal","syscall","__regparm3","__regparm2","__regparm1"}
_AT=re.compile(r"_([0-9a-f]{8,16})(?:$|_)|_([0-9a-f]{8,16})$")
_SIZES=(1,2,3,4,5,6,7,8,9,10,12,14,15,16)

def _unsigned(n):return "undefined"+str(n) if n in (1,2,4,8) else "rf_wide"
def _sized(name):
    """The macro behind a name such as CONCAT44, or None when the sizes cannot be told apart or are wider than 16 bytes."""
    m=_SIZED.fullmatch(name)
    if not m:return None
    k,d=m[1],m[2]
    if k in ("CARRY","SCARRY","SBORROW"):
        n=int(d)
        if n not in (1,2,4,8,16):return None
        u=_unsigned(n);s={1:"signed char",2:"short",4:"int",8:"long",16:"__int128"}[n]
        return {"CARRY":f"#define {name}(a,b) (({u})(({u})(a)+({u})(b))<({u})(a))","SCARRY":f"#define {name}(a,b) ({{{s} rf_r;__builtin_add_overflow(({s})(a),({s})(b),&rf_r);}})","SBORROW":f"#define {name}(a,b) ({{{s} rf_r;__builtin_sub_overflow(({s})(a),({s})(b),&rf_r);}})"}[k]
    if k=="POPCOUNT":return f"#define {name}(x) __builtin_popcountl((unsigned long)(x))"
    if k=="LZCOUNT":return f"#define {name}(x) ((x)?__builtin_clzl((unsigned long)(x)):64)"
    cuts=[(int(d[:i]),int(d[i:])) for i in range(1,len(d)) if d[i]!="0"];cuts=[(a,b) for a,b in cuts if a in _SIZES and b in _SIZES and (k=="CONCAT" and a+b<=16 or k=="SUB" and a>b or k in ("ZEXT","SEXT") and a<b)]
    if len(cuts)!=1:return None
    a,b=cuts[0];low=lambda n:f"(((rf_wide)1<<{8*n-1}<<1)-1)";out={"CONCAT":a+b,"SUB":b}.get(k,b);cast=lambda e:f"({_unsigned(out)})({e})"
    if k=="CONCAT":e=f"(RF_BITS(a)&{low(a)})<<{8*b}|(RF_BITS(b)&{low(b)})";args="a,b"
    elif k=="SUB":e=f"RF_BITS(a)>>(8*(b))&{low(b)}";args="a,b"
    elif k=="ZEXT":e=f"RF_BITS(a)&{low(a)}";args="a"
    else:e=f"(rf_wide)((__int128)(RF_BITS(a)<<{128-8*a})>>{128-8*a})";args="a"
    return f"#define {name}({args}) {cast(e)}"

def tokens(text):
    """[(kind, text)]. A C++ name with its templates is one name. Characters that C does not have are dropped."""
    out=[];i=0
    while i<len(text):
        m=_TOKEN.match(text,i);kind=m.lastgroup;i=m.end()
        if kind=="bad":continue
        if kind!="name":out.append((kind,m[0]));continue
        word=m[0]
        while True:
            if text.startswith("<",i) and re.match(r"<[\w(&*:~]",text[i:i+2]) and (end:=_angle(text,i)):word+=text[i:end];i=end
            elif (m:=re.compile(r"::~?[A-Za-z_$][\w$]*|::\(anonymous_namespace\)|::<[\w,&* ]+>").match(text,i)):word+=m[0];i=m.end()
            elif (m:=re.compile(r"\([\w:<>,&* ]*\)(?:const)?(?=::[A-Za-z_])").match(text,i)):word+=m[0];i=m.end()  # a static variable of a function is written with the arguments of that function
            else:break
        if re.search(r"(?:^|::)operator$",word) and (m:=re.compile(r"(?:\[\]|\(\)|->\*?|[-+*/%=<>!&|^~,]+)(?=\()").match(text,i)):word+=m[0];i=m.end()
        out.append(("name",word))
    return out
def _angle(text,i):
    """The end of a template that opens at i, or None. Ghidra writes a comparison with spaces, and a template without."""
    deep=0
    for j in range(i,min(len(text),i+4000)):
        c=text[j]
        if c=="<":deep+=1
        elif c==">" and text[j-1]!="-":
            deep-=1
            if not deep:return j+1
        elif c in " ;{}\n\"":return None
    return None

def _written(name):return name.replace(".","_").replace("[]","__")
_ARGS=("RDI","RSI","RDX","RCX","R8","R9")
_FAMILY={**{f"E{x}":f"R{x}" for x in ("DI","SI","DX","CX")},"DI":"RDI","DIL":"RDI","SI":"RSI","SIL":"RSI","DX":"RDX","DL":"RDX","DH":"RDX","CX":"RCX","CL":"RCX","CH":"RCX",**{f"R{n}{k}":f"R{n}" for n in (8,9) for k in "DWB"}}
def plain(name):
    """A name of C++ or of the linker as a name of C."""
    if name=="__builtin_va_list":return "rf_va_list"  # each compiler has its own, and Clang takes no second one
    if re.fullmatch(r"[A-Za-z_]\w*",name):return name
    if m:=re.search(r"(?<!\w)operator([^\w\s.]+)$",name):name=name[:m.start(1)]+"_"+"".join(f"{ord(x):02x}" for x in m[1])  # operator[] and operator= are two names
    n=re.sub(r"\W","_",name.replace("::~","__d_").replace("~","d_").replace("::","__").replace("$","_"))
    return n if n[:1].isalpha() or n[:1]=="_" else "_"+n

_CODE=re.compile(r'''"(?:\\.|[^"\\\n])*"|(\(\*+\()?(?<!\.)(?<!->)\bcode\b(?=[ \t]*(\**)[ \t]*(\w*))''')
def _own_code(text):
    """Ghidra calls every piece of machine code `code`. A program can have a structure of that name; then a use that is no call means the structure."""
    called=set(re.findall(r"\(\*+(\w+)\)\s*\(",text))
    return _CODE.sub(lambda m:m[0] if m[0][0]=='"' or m[1] or m[3] in called else "struct_code",text)
class Program:
    """What the declarations come from: the functions, types and data of one run. Read once for many functions."""
    def __init__(self,run,rows=None,detail=None):
        from .detail import Detail
        self.run=Path(run);self.meta=json.loads(read_bounded(self.run/"ghidra-run.json"));self.detail=detail
        if rows is None:
            raw=read_bounded(self.run/"functions.jsonl",MAX_RUN)
            if digest_bytes(raw)!=self.meta.get("functions_sha256"):raise ValueError("Ghidra export integrity mismatch")
            rows=[json.loads(l) for l in raw.splitlines() if l.strip()]
        if detail is None and self.meta.get("detail_sha256"):self.detail=Detail(self.run,self.meta)
        self.types={};self.aliases={};own=False
        if self.meta.get("types_sha256"):
            raw=read_bounded(self.run/"types.jsonl",32*1024*1024)
            if digest_bytes(raw)!=self.meta["types_sha256"]:raise ValueError("Type export hash mismatch")
            kept=[json.loads(l) for l in raw.replace(b".conflict",b"_conflict").splitlines()]  # two types of one name: the pseudo-C writes the point as a line
            if own:=any(r.get("record") in ("struct","union") and r["name"]=="code" for r in kept):kept=json.loads(re.sub(r'(?<!\{"name": ")(?<=")code(?=(?: \*+)?(?:\[\d+\])*")',"struct_code",json.dumps(kept)))
            for r in kept:
                if r.get("record") in ("struct","union"):
                    old=self.types.get(r["name"])
                    if old is None or len(r["fields"])>len(old["fields"]):self.types[r["name"]]=r
                elif r.get("record") in ("typedef","enum","function_type") and isinstance(r.get("name"),str):
                    old=self.aliases.setdefault(r["name"],r)
                    # Windows: the type of a function and the pointer to it have one name. The pseudo-C means the pointer.
                    if {old["record"],r["record"]}=={"typedef","function_type"}:
                        way=old if old["record"]=="typedef" else r;self.aliases[r["name"]]={**way,"record":"callback"} if way["of"]==r["name"]+" *" else way
        if own:rows=[{**r,"pseudo_c":_own_code(r["pseudo_c"])} for r in rows]
        self.rows={r["address"]:r for r in rows};self.named=defaultdict(list)
        for r in rows:
            self.named[r["name"]].append(r)
            if (c:=_written(r["name"]))!=r["name"]:self.named[c].append(r)  # operator.new is written operator_new
            # C++ writes a function with its class and namespace, or with a part of them. The head of its own text has them all.
            if "::" in (top:=r["pseudo_c"].partition("{")[0]) and (m:=re.search(r"((?:[\w~<>,*&]+::)+)(?:"+re.escape(c)+"|"+re.escape(r["name"])+r")\(",top)):
                q=re.sub(r"<[^<>]*(?:<[^<>]*(?:<[^<>]*>[^<>]*)*>[^<>]*)*>",lambda x:x[0].replace("::","\0"),m[1]).split("::")[:-1];q=[x.replace("\0","::") for x in q]
                for i in range(len(q)):self.named["::".join([*q[i:],r["name"]])].append(r)
        self.pointer=self.detail.program["pointer_size"] if self.detail else 8;self._places=None;self._registers={};self._first=None;self._hidden={};self.fields=None
    def called(self,name):
        """The name of a function in C. A constructor has the name of its type, which C cannot have two times."""
        c=plain(name);return c+"__"+c if name in self.types or self.aliases.get(name,{}).get("record") in ("typedef","enum","callback") else c
    def registers(self,address):
        """(registers of the parameters, register of the result) as the machine code uses them, or (None,None) when the analysis has not kept them."""
        if address not in self._registers:
            d=self.detail;r=d.function(address) if d and address in d.index["functions"] else {}
            wide=lambda x:re.sub(r"^[YZ]MM","XMM",x);self._registers[address]=([wide(x).split(":") for x in r["takes"]],wide(r["gives"])) if "takes" in r else (None,None)
        return self._registers[address]
    def first_register(self):
        """The register of the first argument, which depends on the system: Windows takes another one than the rest."""
        if self._first is None:
            seen=[self.registers(a)[0] for a in list(self.rows)[:400]];w=sum(bool(x) and x[0][0]=="RCX" for x in seen);self._first="RCX|ECX" if w>sum(bool(x) and x[0][0]=="RDI" for x in seen) else "RDI|EDI"
        return self._first
    def goes_to(self,address):
        """The addresses that the machine code of a function calls or jumps to by number."""
        if not self.detail or address not in self.detail.index["functions"]:return set()
        return {m[1].rjust(8,"0") for x in self.detail.function(address)["asm"] if (m:=re.match(r"(?:CALL|JMP) (?:0x)?([0-9a-f]+)$",x[1]))}
    def hidden(self,address):
        """Whether the machine code begins by reading a register for an argument that the analysis does not count as one. Compilers do that when all callers are known."""
        if address not in self._hidden:
            self._hidden[address]=False;takes=self.registers(address)[0]
            if takes is not None and self.detail.program["processor"]=="x86" and self.pointer==8:
                left=set(_ARGS)-{_FAMILY.get(x[0],x[0]) for x in takes}
                if self.first_register().startswith("RCX"):left-={"RDI","RSI"}
                for _,line in self.detail.function(address)["asm"][:60]:
                    op,_,rest=line.partition(" ")
                    if op in ("CALL","JMP","RET","SYSCALL") or not left:break
                    if op=="PUSH":continue
                    to,_,of=rest.partition(",");read=set(re.findall(r"\b[A-Z][A-Z0-9]+\b",of if op in ("LEA","POP") or op.startswith(("MOV","CMOV","SET")) and "[" not in to else rest));to=to if "[" not in to else ""
                    if op in ("XOR","SUB","PXOR","SBB") and to==of:read=set()
                    if op.startswith("REP") or "STOS" in op or "NOP" in op:break
                    if {_FAMILY.get(x,x) for x in read}&left:self._hidden[address]=True;break
                    left.discard(_FAMILY.get(to,to))
        return self._hidden[address]
    def points_to_code(self,name):
        """Whether a type is a pointer to a function, also behind other names."""
        for _ in range(16):
            name=name.strip();r=self.aliases.get(name)
            if name=="code *" or r and r["record"]=="callback" or name.endswith("*") and (q:=self.aliases.get(name[:-1].strip())) and q["record"]=="function_type":return True
            if not r or r["record"]!="typedef" or r["of"]==name:return False
            name=r["of"]
        return False
    def number(self,name):
        """The plain type behind another name of it, such as double behind lua_Number."""
        for _ in range(16):
            r=self.aliases.get(name)
            if name in _BASE or not r or r["record"]!="typedef" or r["of"]==name or not re.fullmatch(r"\w+",r["of"]):break
            name=r["of"]
        return name
    def callee(self,name,near=()):
        """The row of the function that a name stands for, or None. near: addresses that the caller goes to, which tell functions of one name apart."""
        rows=self.named.get(name)
        if rows:return next((r for r in rows if r["address"] in near),rows[0])
        if "::" in name and len(found:=[r for r in self.named.get(name.rpartition("::")[2],()) if r["address"] in near])==1:return found[0]  # the arguments of a template are written in more than one way
        m=re.fullmatch(r"(?:thunk_)?FUN_([0-9a-f]+)|func_0x([0-9a-f]+)",name);return self.rows.get(m[1] or m[2]) if m else None
    def place(self,name):
        """The address of a named piece of data, or None."""
        if self._places is None:
            self._places={_written(d["name"]):d["address"] for d in self.detail.all_data()} if self.detail else {};short=Counter(n.rpartition("::")[2] for n in self._places if "::" in n)
            for n,a in list(self._places.items()):  # the pseudo-C can leave the namespace out
                if "::" in n and short[last:=n.rpartition("::")[2]]==1:self._places.setdefault(last,a)
        if name in self._places:return self._places[name]
        m=re.search(r"_([0-9a-f]{8,16})$",name);return m[1] if m else None

def _split(items):
    """Arguments or parameters, cut at the commas of the first level."""
    out=[[]];deep=0
    for k,v in items:
        if v in "([{" and k=="op":deep+=1
        if v in ")]}" and k=="op":deep-=1
        if v=="," and not deep:out.append([])
        else:out[-1].append((k,v))
    return [x for x in out if any(k!="space" for k,_ in x)]
def _match(t,i):
    """The place of the bracket that closes the one at i."""
    deep=0
    for j in range(i,len(t)):
        if t[j][0]=="op":
            if t[j][1] in "([{":deep+=1
            elif t[j][1] in ")]}":
                deep-=1
                if not deep:return j
    raise ValueError("Unbalanced brackets")
def _declared(items):
    """(base type, stars, name, dimensions, how many times a pointer to an array) of a declaration such as undefined1 (*p) [16]."""
    w=[v for k,v in items if k!="space"];base=[];i=0
    while i<len(w) and re.match(r"[A-Za-z_$]",w[i]) and (not base or w[i] in KEYWORDS or i+1<len(w) and (w[i+1]=="*" or re.match(r"[A-Za-z_$]",w[i+1]))):base.append(w[i]);i+=1
    stars=0
    while i<len(w) and w[i]=="*":stars+=1;i+=1
    dims=[];to=False;name=None
    if w[i:i+2]==["(","*"]:
        to=1;i+=2
        while i<len(w) and w[i]=="*":i+=1;to+=1
        if i<len(w) and w[i]!=")":name=w[i];i+=1
        if w[i:i+1]!=[")"]:raise ValueError("Unknown declaration")
        i+=1
    elif i<len(w) and re.match(r"[A-Za-z_$]",w[i]):name=w[i];i+=1
    while i+2<len(w) and w[i]=="[" and w[i+2]=="]":dims.append(int(w[i+1],0));i+=3
    if i!=len(w) or not base:raise ValueError("Unknown declaration")
    return " ".join(b for b in base if b not in ("struct","union","enum")),stars,name,dims,to

_STACK=re.compile(r"(?:local|[a-z]*Stack)_([0-9a-f]{1,6})(?:_\d+)?")
class _Unit:
    def __init__(self,program,row):
        self.p=program;self.row=row;self.doubts=[];self.macros={};self.need=set();self.types=set();self.members=set();self.framed=[];self.wide_results=set();self.over=set();self.results={};self.direct_too=set()
        d=program.detail;self.vars={};self.converts=None;self.casts={"f":0,"i":0};self.goes=program.goes_to(row["address"])
        if d and row["address"] in d.index["functions"]:full=d.function(row["address"]);self.vars={_written(v[0]):v[1] for v in full.get("vars",()) if v[2]=="global"};self.converts=Counter(o[2] for o in full["flow"] if o[2] in ("INT2FLOAT","TRUNC","FLOAT_TRUNC")) if "flow" in full and not full.get("flow_cut") else None
    def doubt(self,text):
        if text not in self.doubts:self.doubts.append(text)
    def spell(self,base,stars=0,name="",dims=(),to=False):
        """A declaration in C, whose type will be declared."""
        self.types.add((base,stars>0 or to));wide=not to and not stars and len(dims)==1 and self.wide(base,dims[0]) and not name
        if wide:self.need.add("bits");return "rf_wide"
        b=plain(base) if re.fullmatch(r"[\w$:<>,~*&().\-]+",base) else base
        inner=f"({'*'*to}{name})" if to else name
        return f"{b} {'*'*stars}{inner}{''.join(f'[{n}]' for n in dims)}".strip()
    def result(self,back):
        """The type that a function gives back. C can write a pointer to an array there only with a name for it."""
        base,stars,_,dims,to=back
        if not to:return self.spell(base,stars,"",dims,to)
        name=f"rf_to{to if to>1 else ''}_{re.sub(r'[^A-Za-z0-9_]','_',base)}_{'_'.join(map(str,dims))}";self.results[name]=f"typedef {self.spell(base,stars,name,dims,to)};";self.direct_too.add(base);return name
    def wide(self,base,n):return _BASE.get(base,0)*n in range(9,17)
    def head(self,text,name):
        """(return type, [parameters], variadic) of a function, from its first line."""
        t=[x for x in tokens(re.sub(r"\A(?:\s*/\*.*?\*/)+","",text,flags=re.S).partition("{")[0]) if x[0]!="space" and x[1] not in _CALLS];ends=[i for i,x in enumerate(t) if x==("op",")")]
        if not ends:raise ValueError("Unknown function head")
        deep=0;at=ends[-1]
        while True:
            deep+=(t[at][1]==")")-(t[at][1]=="(")
            if not deep:break
            at-=1
            if at<0:raise ValueError("Unknown function head")
        front=t[:at];back=1
        while len(front)-back>0 and front[-back][0]=="op" and front[-back][1] not in ("*","]"):back+=1
        if front and front[-back][0]=="name":front=front[:len(front)-back]
        if front and front[-1]==("op","~"):front.pop()
        if not front:front=[("name","undefined")]
        params=_split(t[at+1:ends[-1]]);many=bool(params) and params[-1]==[("op","...")]
        if many:params.pop()
        params=[] if len(params)==1 and params[0]==[("name","void")] else [_declared(x) for x in params]
        return _declared(front),params,many
    def settled_types(self,address,back,params):
        """The types as the registers say. A number with a point can be only bits for a function, and the other way round; the pseudo-C shows a type, not a register."""
        takes,gives=self.p.registers(address);params=list(params);turned=set()
        if takes is None:return back,params,turned,None
        point=lambda b,s,d:not s and not d and self.p.number(b) in ("float","double");other=lambda reg,size:("double" if size>4 else "float") if reg.startswith("XMM") else "undefined8" if size>4 else "undefined4"
        if len(takes)==len(params):
            for i,(reg,size) in enumerate(takes):
                b,s,n,d,to=params[i]
                if not d and not to and int(size)<=8 and point(b,s,d)!=reg.startswith("XMM") and (s==0 or reg.startswith("XMM")) and re.match(r"XMM|R|E",reg):params[i]=(other(reg,int(size)),0,n,[],False);turned.add(i)
        wrong=None
        if gives and back[:2]!=("void",0) and not back[3]:
            reg,size=gives.split(":")
            if int(size)<=8 and re.match(r"XMM|R|E",reg) and point(back[0],back[1],back[3])!=reg.startswith("XMM") and (not back[1] or reg.startswith("XMM")):wrong=other(reg,int(size));back=(wrong,0,None,[],False)
        return back,params,turned,wrong
    def signature(self,row,args):
        """The declaration of a function that this one calls. With another number of arguments than it takes, the parameters stay open."""
        name=plain(row["name"])
        try:back,params,many=self.head(row["pseudo_c"],row["name"])
        except (ValueError,IndexError):return None,"undefined8","()"
        back,params,_,_=self.settled_types(row["address"],back,params)
        kind=self.result(back)
        if row["name"] in self.wide_results and self.p.number(kind) not in ("float","double","rf_wide"):kind="rf_wide";self.need.add("bits");self.doubt(f"{name} gives 8 bytes, and the second register for results is used here too")
        if kind=="void" and row["name"] in self.wanted:kind="undefined8";self.doubt(f"{name} gives a result that is used here, and its own pseudo-C says that it gives none")
        if name=="__stack_chk_fail":return None,"void","()"
        if args and any(n<len(params) or n>len(params) and not many for n in args):self.doubt(f"{name} is called with another number of arguments than its own code takes");return None,kind,"()"
        return params,kind,"("+",".join([self.spell(b,s,"",d,t) if not d or t else self.spell(b,s+1) for b,s,_,d,t in params]+["..."]*many or ["void"])+")"
    def tables(self,t):
        """A table whose first bytes can be read as text is no text when it is read by number: the text ends at the first zero, and the table goes on."""
        t=[("name","~"+t[i+1][1]) if x==("op","~") and "~"+t[i+1][1] in self.p.named else x for i,x in enumerate(t) if not (i and t[i-1]==("op","~") and "~"+x[1] in self.p.named)]  # a destructor has one name
        if not self.p.detail:return t
        cells=None
        for i,(k,v) in enumerate(t):
            if not v.startswith('"'):continue
            rest=[x for x in t[i+1:i+8] if x[0]!="space"][:3]
            if not rest or not (rest[0][1]=="[" or rest[0][1]=="+" and len(rest)>1 and rest[1][0]!="number") or rest[0][1]=="[" and len(rest)>2 and rest[1][0]=="number" and rest[2][1]=="]":continue
            if cells is None:cells=[c for c in self.p.detail.all_data() if c["text"] and any(u[0]==self.row["address"] for u in c.get("users",()))]
            try:text=v[1:-1].encode("latin-1","backslashreplace").decode("unicode_escape")
            except ValueError:text=None
            found=[c for c in cells if c["text"]==text and c["name"]]
            if len(found)==1:t[i]=("name",_written(found[0]["name"]))
            else:self.doubt("a table is shown as text, which ends at its first zero")
        return t
    def body(self):
        """The text of the function as C, and the names that it uses."""
        t=tokens(self.row["pseudo_c"]);start=next((i for i,x in enumerate(t) if x==("op","{")),None)
        if start is None:raise ValueError("This function has no code")
        back,params,many=self.head(self.row["pseudo_c"],self.row["name"]);t=[(k,v if not v.startswith("/") or k!="space" else " ") for k,v in t[start:]];t=self.tables(t);local={};values=set();arrays={}
        # Declarations stand at the top, one a line, before the first statement.
        i=1;declared=[]
        while i<len(t):
            j=i
            while j<len(t) and t[j][0]=="space":j+=1
            end=next((k for k in range(j,len(t)) if t[k][1] in (";","{","}","=","(") and t[k][0]=="op" and not (t[k][1]=="(" and k+1<len(t) and t[k+1]==("op","*"))),None)
            if end is None or t[end][1]!=";" or t[j][1] in KEYWORDS-{"char","double","float","int","long","short","signed","unsigned","void","struct","union","enum","_Bool"}:break
            try:d=_declared(t[j:end])
            except ValueError:break
            if d[2] is None or not d[1] and not d[4] and sum(k=="name" for k,_ in t[j:end])<2:break
            if d[0]=="code" and not d[1] and not d[4]:d=("undefined1",*d[1:])  # one byte of the code
            declared.append(d);local[d[2]]=d;i=end+1
        self.locals_=[d for d in declared if d[2] and d[2] not in {x[2] for x in params}]
        for d in params:
            if d[2]:local[d[2]]=d
        rest=t[i:];solid=[n for n,x in enumerate(rest) if x[0]!="space"];place={n:q for q,n in enumerate(solid)};after=lambda n:rest[solid[place[n]+1]][1] if place[n]+1<len(solid) else "";before=lambda n:rest[solid[place[n]-1]][1] if place[n] else ""
        for n in solid:
            k,v=rest[n]
            if k=="name" and v in local:
                b,stars,_,dims,to=local[v]
                if not stars and not to and len(dims)==1 and before(n) not in (".","->"):
                    follow=after(n)
                    if not _STACK.fullmatch(v) and self.wide(b,dims[0]) and (v.startswith("auVar") or follow=="=" or follow.startswith("._")):values.add(v)
        for v,(b,stars,_,dims,to) in local.items():
            if to==1 and len(dims)==1 and self.wide(b,dims[0]):arrays[v]=dims[0]
        self.back,params_,turned,wrong=self.settled_types(self.row["address"],back,params);self.turned=[]
        for q in turned:
            b,stars,n,dims,to=params[q]
            if n:self.need.add("point");self.need.add("bits");self.turned.append(f"  {self.spell(b,stars,plain(n))} = {self.turn('f' if not stars and self.p.number(b) in ('double','float') else 'i',self.p.number(b) if not stars and self.p.number(b) in ('double','float') else b,stars,'rf_'+plain(n))};");params_[q]=(params_[q][0],0,"rf_"+n,[],False)
        params=params_;back=self.back;out=self.rewrite(rest,local,values,arrays);lines=[];frame=self.frame_=self.frame(declared,values,out)
        for b,stars,name,dims,to in declared:
            if name in frame:continue
            if name in values:self.need.add("bits");lines.append(f"  rf_wide {plain(name)};");continue
            text=self.spell(b,stars,plain(name),dims,to)
            if name=="in_FS_OFFSET":text+=" = rf_thread()";self.need.add("thread")
            elif re.match(r"(?:in|unaff|extraout)_",name) and name!="in_stack_00000000":self.doubt(f"{name} is a register or a place on the stack that the analysis could not explain; its value is unknown here")
            lines.append("  "+text+";")
        return back,params,many,"\n".join([*self.turned,*self.framed,*lines]),out
    def turn(self,to,base,stars,text):
        """The same bits as another kind of number."""
        self.need|={"bits","point"}
        if to=="f":return f"RF_{'FLOAT' if base=='float' else 'DOUBLE'}({text})"
        return f"({self.spell(base,stars)})(undefined8)RF_BITS({text})" if base else f"(undefined8)RF_BITS({text})"
    def kind_of(self,t,local):
        try:return self.kind_seen(t,local)
        except ValueError:return None  # only a piece of an expression
    def kind_seen(self,t,local):
        """("f" or "i", type) of a value whose type is plain to see, or None: a variable, what a pointer shows, a cast, a call."""
        w=[x for x in t if x[0]!="space"]
        if not w:return None
        def of(b,s):
            n=self.p.number(b);return ("f",n) if not s and n in ("float","double") else ("i",b) if s or _BASE.get(n,0)>=4 else None
        def typed(n):
            if n in local:b,s,_,d,to=local[n];return None if to or len(d)>1 else (b,s+len(d))
            v=self.vars.get(n[1:] if n[:1]=="_" and n[1:] in self.vars else n)
            m=re.fullmatch(r"(\w+)((?: ?\*)*)",v) if v else None;return (m[1],m[2].count("*")) if m else None
        if len(w)>2 and w[-1][0]=="name" and w[-2][1] in (".","->") and (w[0][0]=="name" or w[0][1]=="(" and w[_match(w,0)+1][1] in (".","->","[")) and all(k=="name" or v in (".","->") for k,v in w[_match(w,0)+1 if w[0][1]=="(" else 1:]):
            v={of(q.rstrip("* "),q.count("*")) for q in self.field_types(w)};return v.pop() if len(v)==1 else None
        if len(w)==1 and w[0][0]=="name":
            x=typed(w[0][1]);return of(*x) if x and not (w[0][1] in local and local[w[0][1]][3]) else None
        if len(w)==2 and w[0]==("op","*") and w[1][0]=="name":x=typed(w[1][1]);return of(x[0],x[1]-1) if x and x[1] else None
        if w[0][0]=="name" and len(w)>2 and w[1]==("op","[") and _match(w,1)==len(w)-1:x=typed(w[0][1]);return of(x[0],x[1]-1) if x and x[1] else None
        if w[0][0]=="name" and len(w)>2 and w[1]==("op","(") and _match(w,1)==len(w)-1:
            r=self.p.callee(w[0][1],self.goes);g=self.p.registers(r["address"])[1] if r else None
            return None if not g else ("f","float" if g.endswith(":4") else "double") if g.startswith("XMM") else ("i","undefined8")
        if w[:2]==[("op","*"),("op","(")]:
            e=_match(w,1)
            try:b,s,_,d,to=_declared(w[2:e])
            except (ValueError,IndexError):return None
            # The rest must belong to the pointer, and not be one side of a sum.
            rest=w[e+1:];single=len(rest)==1 or rest[:1]==[("op","(")] and _match(rest,0)==len(rest)-1
            return of(b,s-1) if s and not d and not to and single else None
        if w[0]==("op","("):
            e=_match(w,0)
            if e==len(w)-1:return self.sum_seen(w[1:e],local)
            if e<len(w)-1:
                try:b,s,n,d,to=_declared(w[1:e])
                except (ValueError,IndexError):return None
                rest=w[e+1:]
                if n is None and not d and not to and (s or self.is_type(b) or b in KEYWORDS) and (len(rest)==1 or rest[:1]==[("op","(")] and _match(rest,0)==len(rest)-1):return of(b,s)
        return None
    def sum_seen(self,w,local):
        """The same of a sum or product: with one side that has a point the whole has it, and bits are only joined of whole numbers. None when a side is unknown."""
        parts=[[]];i=0
        while i<len(w):
            k,v=w[i];last=parts[-1]
            if k=="op" and v in ("(","["):e=_match(w,i);last+=w[i:e+1];i=e+1;continue
            if k=="op" and last and v in ("+","-","*","/","%","&","|","^","<<",">>") and not (last[-1]==("op",")") and self.a_cast(last)) and last[-1][1] not in ("-","~","*","&","!"):
                if v in ("&","|","^","<<",">>","%"):return ("i","undefined8")
                parts.append([])
            elif k=="op" and v in ("<",">","<=",">=","==","!=","&&","||","?",":",",","=","!"):return None
            else:last.append(w[i])
            i+=1
        if len(parts)==1:return self.kind_seen(parts[0][1:],local) if parts[0][:1]==[("op","-")] else ("i","undefined8") if parts[0][:1]==[("op","~")] else self.kind_seen(parts[0],local)
        out=[]
        for x in parts:
            if x[:1]==[("op","-")]:x=x[1:]
            if len(x)==1 and re.fullmatch(r"(?:0x[0-9a-fA-F]+|\d+)[uUlL]*",x[0][1]):continue
            out.append(self.kind_of(x,local))
        if any(x and x[0]=="f" for x in out):return ("f","double")
        return ("i","undefined8") if out and all(out) else None
    def a_cast(self,t):
        """Whether what stands at the end of the pieces is a type in brackets."""
        n=0
        for q in range(len(t)-1,-1,-1):
            n+=(t[q]==("op",")"))-(t[q]==("op","("))
            if not n:break
        if q and (t[q-1][0]=="name" or t[q-1][1] in (")","]")) and not self.a_cast(t[:q]):return False
        try:b,s,name,d,to=_declared(t[q+1:-1])
        except (ValueError,IndexError):return False
        return name is None and bool(s or self.is_type(b) or b in KEYWORDS)
    def handed_on(self):
        """The functions whose result this one gives back without saying so: the machine code ends with a call or a jump to them, and nothing touches the result after it."""
        d=self.p.detail
        if not d or self.row["address"] not in d.index["functions"] or d.program["processor"]!="x86":return []
        asm=[x[1] for x in d.function(self.row["address"])["asm"]];ends=set()
        for i,line in enumerate(asm):
            to=None
            if line.startswith("RET"):
                j=i-1
                while j>=0 and re.match(r"(?:POP R?E?(?!AX|DX|A|D)\w+|ADD [RE]SP,|LEAVE|NOP)",asm[j]):j-=1
                if j>1 and re.match(r"JNZ|JNE",asm[j]) and (c:=_CANARY.match(asm[j-1])) and re.match(rf"MOV {c[1]},",asm[j-2]):j-=3  # the check of the stack stands between
                m=re.fullmatch(r"CALL (?:0x)?([0-9a-f]+)",asm[j]) if j>=0 else None;to=m[1] if m else "?"
            elif m:=re.fullmatch(r"JMP (?:0x)?([0-9a-f]+)",line):
                to=m[1].zfill(8)
                if to not in self.p.rows or to==self.row["address"]:continue
            if to:ends.add(to.zfill(8) if to!="?" else to)
        return [self.p.rows[e] for e in sorted(ends) if e in self.p.rows]
    def leaves(self):
        """The register in which a function without a result leaves something that looks like one, or None. The check of the stack takes RAX when it is free, and a number that nobody reads before the end is there for the caller."""
        d=self.p.detail
        if not d or self.row["address"] not in d.index["functions"] or d.program["processor"]!="x86":return None
        asm=d.function(self.row["address"])["asm"];at={a:i for i,(a,*_) in enumerate(asm)}
        if any((m:=_CANARY.match(x[1])) and m[1] not in ("RAX","EAX") and re.match(rf"MOV {m[1]},",asm[i-1][1]) for i,x in enumerate(asm) if i):return "RAX"
        for i,(_,line,*_) in enumerate(asm):
            if not re.match(r"(?:MOVS[DS]|CVT\w+2S[DS]|(?:ADD|SUB|MUL|DIV|SQRT)S[DS]) XMM0,",line):continue
            seen=set();todo=[i+1]
            while todo:
                j=todo.pop()
                if j in seen or j>=len(asm):continue
                seen.add(j);x=asm[j][1]
                if x.startswith("RET"):return "XMM0"
                if "XMM0" in x or x.startswith(("CALL","UD2","HLT")):continue
                m=re.match(r"J\w+ (?:0x)?([0-9a-f]+)$",x)
                if m and m[1].zfill(8) in at:todo.append(at[m[1].zfill(8)])
                if not x.startswith("JMP"):todo.append(j+1)
        return None
    def unsure_casts(self):
        """Whether the text has more casts between the two kinds of numbers than the machine code has conversions: then some only read the bits, and the pseudo-C looks the same for both."""
        return self.converts is not None and (self.casts["f"]>self.converts["INT2FLOAT"] or self.casts["i"]>self.converts["TRUNC"]+self.converts["FLOAT_TRUNC"])
    def never_set(self,body):
        """Local variables that are read and never written: the analysis lost where their value comes from."""
        text=_TEXTS.sub("0",body);out=[]
        for b,stars,name,dims,to in self.locals_:
            if dims or to or not stars and (b in self.p.types or self.p.number(b) in self.p.types) or name=="in_FS_OFFSET" or re.match(r"(?:in|unaff|extraout)_",name):continue
            n=re.escape(plain(name));uses=re.findall(rf"(?<![\w.>]){n}\b",text)
            if uses and not re.search(rf"&\s*{n}\b|(?:\+\+|--)\s*{n}\b|(?<![\w.>]){n}\s*(?:\+\+|--|(?:[-+*/%&|^]|<<|>>)?=(?!=))|RF_PART\([^,]*,\s*{n}\b|\bvarStack|rf_putw?\([^;]*{n}\b",text):out.append(name)
        return out
    def outgrown(self,body):
        """Local variables that are handed on as something larger than they are: the rest of it stands in other variables, whose distance the text does not keep."""
        kinds={plain(n):(b,s) for b,s,n,dims,to in self.locals_ if not dims and not to};out=set()
        for kind,name in re.findall(r"\((\w+) \*\)&(\w+)\b(?!\s*(?:\.|->|\[))",body):
            t=self.p.types.get(kind) or self.p.types.get(self.p.number(kind));b,s=kinds.get(name,(None,0))
            if t and b and name not in self.frame_ and t["size"]>(self.p.pointer if s else _BASE.get(self.p.number(b)) or (self.p.types.get(b) or self.p.types.get(self.p.number(b)) or {}).get("size",1<<30)):out.add(name)
        return sorted(out)
    def marks(self,body):
        """Local arrays whose first place is compared with a pointer: a loop over the variable before it can end there. C does not promise that the two stand side by side, and the text does not say it."""
        out=[]
        for b,stars,name,dims,to in self.locals_:
            if not dims or to or name in self.frame_:continue
            n=re.escape(plain(name));to_="(?:==|!=|<=?|>=?)"
            if re.search(rf"(?<![\w.>)&*+-]){n}\s*{to_}(?!=)\s*\(?\w|(?<![-<>]){to_}\s*{n}\s*(?:[);,]|&&|\|\|)",body):out.append(name)
        return out
    def lost_arguments(self):
        """Whether the machine code fills a register for an argument right before a call through a pointer, and the pseudo-C shows no argument at all there."""
        d=self.p.detail
        if not d or self.row["address"] not in d.index["functions"] or d.program["processor"]!="x86" or self.p.pointer!=8:return False
        shown=len(re.findall(r"\(\*(?:\([^()]*\))?[^;{}]*?\)\(\)",self.row["pseudo_c"]))
        if not shown:return False
        first=self.p.first_register();filled=0;asm=[x[1] for x in d.function(self.row["address"])["asm"]]
        for i,line in enumerate(asm):
            if re.match(r"CALL (?!0x|[0-9a-f]+$)",line):
                for x in reversed(asm[max(0,i-8):i]):
                    if re.match(r"CALL|RET|JMP",x):break
                    if re.match(rf"(?:MOV\w*|LEA|XOR|ADD|SUB) (?:{first}),",x):filled+=1;break
        return filled>0
    def frame(self,declared,values,out):
        """Variables on the stack keep their distance from each other when the program can see it: when it takes the address of one, for example of a
        structure of which the analysis shows each field by itself. Then they are places in one block, and not variables of their own."""
        at={};over={}
        for b,stars,name,dims,to in declared:
            m=_STACK.fullmatch(name)
            if m:at[name]=int(m[1],16)
        for n in self.used:
            if n[:1]=="_" and n[1:] in at:over[n]=at[n[1:]]
        loose=any(re.search(r"(?:&|"+("(?<![\\w.])" if d[3] else "&")+")"+re.escape(d[2])+r"\b"+(r"(?!\s*\[)" if d[3] and d[2] not in values else ""),out) for d in declared if d[2] in at)
        if not at or not (loose or over):return {}
        self.need.add("part");deepest=max(at.values());size=(deepest+15)//16*16+8;lines=self.framed=[f"  undefined1 rf_frame[{size+8}] __attribute__((aligned(16)));"]
        for b,stars,name,dims,to in declared:
            if name in at:
                kind="RF_LOOSE(rf_wide)" if name in values else self.spell(b,stars,"",[],to) if not to else None
                if name in values:self.need.add("bits")
                if to:self.macros[name]=f"#define {plain(name)} (*({self.spell(b,stars,'',dims,to+1)})(rf_frame+{size-at[name]}))";continue
                self.macros[name]=f"#define {plain(name)} (*({kind} {'(*)'+''.join(f'[{n}]' for n in dims) if dims and name not in values else '*'})(rf_frame+{size-at[name]}))"
        for n,o in over.items():
            # Written with a leading line, a name stands for more bytes than the variable has. How many, only the use tells.
            self.macros[n]=f"#define {n} (*(RF_LOOSE(undefined8) *)(rf_frame+{size-o}))";self.doubt(f"{n} covers more than one variable on the stack; it is taken as 8 bytes")
        self.over=set(over);return at
    def rewrite(self,t,local,values,arrays):
        """The statements in C. Works on whole tokens, from left to right."""
        out=[];i=0;self.calls=defaultdict(set);self.used=[];self.labels=set();self.wanted=getattr(self,"wanted",set());n=len(t)
        def skip(j):
            while j<n and t[j][0]=="space":j+=1
            return j
        def last():
            """Where the expression that ends here begins in out: a name, brackets, members."""
            j=len(out)-1
            while j>=0:
                while j>=0 and out[j][0]=="space":j-=1
                if j<0:return 0
                v=out[j][1]
                if v in (")","]"):
                    deep=0
                    while j>=0:
                        if out[j][0]=="op":deep+=(out[j][1] in (")","]"))-(out[j][1] in ("(","["))
                        if not deep:break
                        j-=1
                    if j>0 and (out[j-1][0]=="name" and out[j-1][1] not in KEYWORDS or out[j-1][1] in (")","]")):j-=1;continue
                elif out[j][0] not in ("name","done"):return j+1
                if j>0 and out[j-1][1] in (".","->"):j-=2;continue
                return max(j,0)
            return 0
        while i<n:
            # Without a cast the bits go over as they are. C would turn the number into another one.
            if t[i]==("op","=") and out and (e:=next((q for q in range(i,n) if t[q][0]=="op" and t[q][1] in (";",",") and self.level(t,i,q)),None)):
                b=next((q for q in range(i-1,-1,-1) if t[q][0]=="op" and t[q][1] in (";","{","}",":") or t[q]==("op",")") and self.after_condition(t[:q+1])),-1);left,right=self.kind_of(t[b+1:i],local),self.kind_of(t[i+1:e],local)
                if left and right and left[0]!=right[0] and not (right[1] in ("float","double") and left[0]=="i" and _BASE.get(self.p.number(left[1]),8)<4):
                    w=[x for x in t[b+1:i] if x[0]!="space"];pointer=len(w)==1 and w[0][1] in local and local[w[0][1]][1]
                    out+=[t[i],("done"," "+self.turn(left[0],left[1] if left[0]=="f" else None,0,self.rewrite_piece(t[i+1:e],local,values,arrays).strip()))];i=e;continue
            if t[i]==("name","return") and getattr(self,"back",None) and (e:=next((q for q in range(i,n) if t[q]==("op",";")),None)) and self.back[1]==0 and (r:=self.kind_of(t[i+1:e],local)) and (r[0]=="f")!=((gives:=self.p.number(self.back[0])) in ("float","double")) and gives not in ("void","bool") and not self.back[3]:
                out+=[t[i],("done"," "+self.turn("i" if r[0]=="f" else "f",gives if r[0]!="f" else None,0,self.rewrite_piece(t[i+1:e],local,values,arrays).strip()))];i=e;continue
            k,v=t[i];j=skip(i+1);follow=t[j][1] if j<n else "";back=next((x for x in reversed(out) if x[0]!="space"),("",""))
            if k=="part":
                at,size=map(int,v[2:-1].split("_"));b=last();whole="".join(x[1] for x in out[b:]);call=out and out[-1][1]==")" and b<len(out) and re.match(r"[A-Za-z_]\w*\(",whole) and not whole.startswith("RF_PART(");del out[b:];self.need.add("part")
                if call:whole=f"*({{__typeof__({whole}) rf_v={whole};&rf_v;}})"
                if size in (1,2,4,8):out.append(("done",f"RF_PART(undefined{size},{whole},{at})"))
                elif size==16:self.need.add("bits");out.append(("done",f"RF_PART(rf_wide,{whole},{at})"))
                elif size<16:
                    self.need|={"small"} if size<8 else {"bits","large"};w,wide=("","unsigned long") if size<8 else ("w","rf_wide")
                    if follow=="=" :
                        end=next((q for q in range(j,n) if t[q]==("op",";")),n);value=self.rewrite_piece(t[j+1:end],local,values,arrays);out.append(("done",f"rf_put{w}((char *)&({whole})+{at},{size},({wide})({value.strip()}))"));i=end;continue
                    out.append(("done",f"rf_get{w}((char *)&({whole})+{at},{size})"))
                else:self.doubt(f"a part of {size} bytes cannot be written in C");out.append(("done",f"{whole}{v}"))
            elif k=="name":
                if back[1] in (".","->"):
                    if back[1]=="." and (c:=self.cast_union(out,v)):del out[c[0]:];out.append(("done",c[1]));i+=1;continue
                    m=re.fullmatch(r"field_0x([0-9a-f]+)",v)
                    if m:
                        arrow=back[1]=="->"
                        while out.pop()[1]!=back[1]:pass
                        b=last();whole="".join(x[1] for x in out[b:]);del out[b:];out.append(("done",f"((undefined1 *){'' if arrow else '&'}({whole}))[0x{m[1]}]"))
                    else:
                        self.members.add(v)
                        if follow=="[":
                            q=max(z for z in range(len(out)) if out[z][1]==back[1]);tail=out[q:];del out[q:];b=last()
                            while b<len(out) and out[b][1]=="(" and (z:=_match(out,b)+1)<len(out) and out[z][1]=="(":b=z  # a cast before it is no part of it
                            whole=out[b:]
                            # The machine code reads bytes at such a place. C gives a function no size.
                            if self.calls_only([*whole,back,("name",v)]):del out[b:];out.append(("done",f"((undefined1 *){''.join(x[1] for x in whole)}{back[1]}{self.member(v)})"));i=j;continue
                            out+=tail
                        out.append(("name",self.member(v)))
                elif v in ("try",):self.doubt("the program handles exceptions here; C cannot, and the handler is left out")
                elif v=="catch" and follow=="(":end=_match(t,j);out.append(("done","if (0)"));i=end+1;continue
                elif follow==":" and back[1] in (";","}","{",":",""):self.labels.add(v);out.append(("name",plain(v)))
                elif back[1]=="goto":self.labels.add(v);out.append(("name",plain(v)))
                elif v in local and follow=="[" and self.p.points_to_code(local[v][0]+" *"*local[v][1]) and not local[v][3]:out.append(("done",f"((undefined1 *){plain(v)})"))
                # C counts with a small unsigned number as with an int, and then a difference can be negative. The machine code goes round to a large number, and the pseudo-C means that.
                elif v in local and follow=="-" and back[1] in ("(","&&","||",",","=","return") and not local[v][1] and not local[v][3] and self.p.number(local[v][0]) in ("byte","uchar","undefined1","ushort","undefined2","word"):out.append(("done",f"(uint){plain(v)}"))
                elif v in local:
                    if v in values:
                        self.need.add("bits")
                        if follow=="[":out.append(("done",f"((undefined1 *)&{plain(v)})"))
                        elif back[1]==")" and self.is_pointer_cast(out):out.append(("done",f"&{plain(v)}"))
                        else:out.append(("name",plain(v)))
                    elif len(local[v][3])==1 and not local[v][1] and not local[v][4] and self.wide(local[v][0],local[v][3][0]) and (follow=="=" or back[1]=="=" and follow==";" and next((x[1] for x in reversed(out[:-1]) if x[0]!="space" and x!=("op","=")),"") in values):self.need|={"bits","part"};out.append(("done",f"RF_PART(rf_wide,{plain(v)},0)"))
                    # A small array takes a number as a whole, and one of 16 bytes is counted with. C has no such thing for arrays.
                    elif len(local[v][3])==1 and not local[v][1] and not local[v][4] and (follow=="=" and (size:=_BASE.get(self.p.number(local[v][0]),0)*local[v][3][0]) in (2,4,8) or follow in ("<<",">>","&","|","^") and self.wide(local[v][0],local[v][3][0])):
                        size=_BASE[self.p.number(local[v][0])]*local[v][3][0];self.need|={"part"} if size<9 else {"bits","part"};out.append(("done",f"RF_PART({_unsigned(size)},{plain(v)},0)"))
                    elif len(local[v][3])==2 and not local[v][1] and not local[v][4] and follow=="[" and self.wide(local[v][0],local[v][3][1]) and (end:=_match(t,j)) and t[skip(end+1):][:1]==[("op","=")]:
                        self.need|={"bits","part"};out.append(("done",f"RF_PART(rf_wide,{plain(v)}{self.rewrite_piece(t[j:end+1],local,values,arrays)},0)"));i=end+1;continue
                    elif v in arrays and back[1]=="*" and follow!="[" and self.unary(out) and not self.address_of_whole(out,follow):self.need|={"bits","part"};out.append(("done",f"(RF_LOOSE(rf_wide) *){plain(v)}"))
                    elif v in arrays and follow=="[":
                        end=_match(t,j);q=skip(end+1);inner=self.rewrite_piece(t[j:end+1],local,values,arrays)
                        # After a cast to a pointer the element is a place, not its 16 bytes.
                        if back[1]==")" and re.search(r"\*\s*\)(?:\s*\[\w+\]\s*\))?$","".join(x[1] for x in out).rstrip()):out.append(("done",plain(v)+inner))
                        elif q<n and t[q][1]=="=" or back[1]=="=" and q<n and t[q][1]==";":self.need|={"bits","part"};out.append(("done",f"*(RF_LOOSE(rf_wide) *){plain(v)}{inner}"))
                        else:out.append(("done",plain(v)+inner))
                        i=end+1;continue
                    else:out.append(("name",plain(v)))
                elif v in KEYWORDS and (v not in ("char","short","int","long","float","double","signed","unsigned") or back[1]!="(" or self.cast(t,i) is None):out.append((k,v))
                elif back[1]=="(" and (end:=self.cast(t,i)) is not None:
                    piece=t[i:end];base,stars,_,dims,to=_declared(piece)
                    if not stars and not dims and (base=="code" or self.p.aliases.get(base,{}).get("record")=="function_type"):piece=[("name","undefined1")];base="undefined1"  # one byte of the code
                    e=self.operand(t,end) if not to and not dims else None;small=e and not stars and self.small(base)
                    if small and (t[e-1]!=("op",")") or self.counted(t[end+1:e])):  # a number that becomes a structure
                        self.need|={"bits","whole"};self.types.add((base,False));whole=self.rewrite_piece(t[end+1:e],local,values,arrays).strip();prior=next((x for x in reversed(out[:-1]) if x[0]!="space"),("",""))
                        if prior[1] in ("==","!="):
                            q=max(z for z in range(len(out)) if out[z]==prior);tail=out[q:];del out[q:]
                            while out and out[-1][0]=="space":out.pop()
                            b=last();left="".join(x[1] for x in out[b:]);del out[b:];out.append(("done",f"RF_RAW({left}) "));out+=tail;out.append(("done",f"RF_BITS({whole})"))
                        else:out.append(("done",f"RF_MAKE({self.spell(base)},{whole})"))
                        out.append(("op",")"));i=e;continue
                    if e and not small and base!="void" and self.whole(t[end+1:e],local):
                        self.need|={"bits","whole"};out.append(("done",f"{self.spell(base,stars)})(RF_RAW({self.rewrite_piece(t[end+1:e],local,values,arrays).strip()})"));out.append(("op",")"));i=e;continue
                    bits=self.only_bits(t,end,base,stars,dims,to,local)
                    if bits:e,text=bits;whole=self.rewrite_piece(t[end+1:e],local,values,arrays).strip();out.append(("done",f"{self.spell(base,stars)})({text}({whole})" if (point:=self.p.number(base) if not stars else "") not in ("float","double") else f"{self.spell(base)})(RF_{'FLOAT' if point=='float' else 'DOUBLE'}({whole})"));out.append(("op",")"));i=e;continue
                    prior=next((x for x in reversed(out[:-1]) if x[0]!="space"),("",""))
                    if to==1 and len(dims)==1 and self.wide(base,dims[0]) and prior[1]=="*" and self.unary(out[:-1]):self.need|={"bits","part"};out.append(("done","RF_LOOSE(rf_wide) *"))
                    else:out.append(("done",self.spell(base,stars,"",dims,to)))
                    i=end;continue
                elif v in _BASE or v in ("code","true","false"):out.append((k,v))
                elif follow=="(" and (v in _PLAIN or _SIZED.fullmatch(v)) and v not in self.p.named:
                    m=_PLAIN.get(v) or _sized(v)
                    if m:self.macros[v]=m;self.need|={"bits"} if "RF_BITS" in m or "rf_wide" in m else set()
                    else:self.doubt(f"{v} works on more bytes than C has a type for")
                    out.append((k,v))
                else:
                    if follow=="(":
                        try:self.calls[v].add(len(_split(t[j+1:_match(t,j)])))
                        except ValueError:pass
                        if not (back[1] in (";","{","}","",":","else","do") or back[1]==")" and self.after_condition(out)):self.wanted.add(v)
                        w=[x for x in out if x[0]!="space"]
                        if len(w)>1 and w[-1]==("op","=") and w[-2][1] in values and (len(w)<3 or w[-3][1] in (";","{","}",")")):self.wide_results.add(v)
                        made=self.arguments(v,t,j,local,values,arrays)
                        if made:self.used.append(v);out.append(("name",self.p.called(v)));out+=[("op","("),("done",made),("op",")")];i=_match(t,j)+1;continue
                        if t[_match(t,j)+1:][:1] in ([("op","->")],[("op",".")]) and (r:=self.p.callee(v,self.goes)):  # the result is looked into, so its type has to be whole
                            with contextlib.suppress(ValueError,IndexError):self.direct_too.add(self.head(r["pseudo_c"],r["name"])[0][0])
                    self.used.append(v);out.append((k,self.p.called(v) if follow=="(" and v in self.p.named else plain(v)))
            elif k=="number" and v[-1:]=="U" and self.eight(t,i,local):out.append((k,v+"L"))
            else:out.append((k,v))
            i+=1
        return "".join(x[1] for x in out)
    def cast_union(self,out,member):
        """A member of a value that a cast has just turned into the type of one member: Ghidra means the union there, and leaves its name out. (where it begins, how C says it) or None."""
        q=max(z for z in range(len(out)) if out[z][1]==".");w=[z for z in range(q) if out[z][0]!="space"]
        if not w or out[w[-1]][1]!=")":return None
        deep=0;b=None
        for z in reversed(w):
            deep+=(out[z]==("op",")"))-(out[z]==("op","("))
            if not deep:b=z;break
        if b is None:return None
        inner="".join(x[1] for x in out[b+1:w[-1]]).strip();m=re.match(r"\(([\w ]+?)( ?\**)\)",inner)
        if not m:return None
        kind=self.p.types.get(m[1]) or self.p.types.get(self.p.number(m[1]))
        if kind and not m[2].strip():return None
        types={f["type"] for t in self.p.types.values() if t["record"]=="union" and any(f["type"].replace(" ","")==(m[1]+m[2]).replace(" ","") for f in t["fields"]) for f in t["fields"] if f["name"]==member}
        if len(types)!=1:return None
        try:base,stars,_,dims,to=_declared(tokens(next(iter(types))))
        except (ValueError,IndexError):return None
        return None if dims or to else (b,f"(*({self.spell(base,stars+1)})&(__typeof__({inner})[1]){{{inner}}})")
    def small(self,name):
        """Whether a type is a structure that fits into a register."""
        r=self.p.types.get(name) or self.p.types.get(self.p.number(name));return bool(r) and r["size"] in (1,2,4,8,16)
    def operand(self,t,end):
        """Where the value behind a cast ends that closes at end: a name or brackets, with members, elements and calls. None when it is something else."""
        e=end+1
        while e<len(t) and (t[e][0]=="space" or t[e]==("op","*")):e+=1
        if e>=len(t):return None
        try:
            if t[e]==("op","("):e=_match(t,e)
            elif t[e][0] not in ("name","number"):return None
            while e+1<len(t):
                q=e+1
                while q+1<len(t) and t[q][0]=="space":q+=1  # a long line is broken in the middle of a value
                if t[q]==("op","[") or t[e+1]==("op","("):e=_match(t,q)
                elif t[q][1] in (".","->") and q+1<len(t) and t[q+1][0]=="name":e=q+1
                else:break
        except ValueError:return None
        return None if e+1<len(t) and t[e+1][0]=="part" else e+1
    @staticmethod
    def counted(t):
        """Whether a value that ends with a bracket is a calculation, and not the result of a function, which can be a structure itself."""
        w=[x for x in t if x[0]!="space"];n=w[0][0]=="name" and w[0][1] not in _PLAIN and not _SIZED.fullmatch(w[0][1])
        return not n and _match(w,int(w[0][0]=="name"))==len(w)-1
    def whole(self,t,local):
        """Whether a value is a small structure: a variable, an element or a member of such a type."""
        w=[x for x in t if x[0]!="space"];deep=0
        while w and w[0]==("op","*"):w=w[1:];deep+=1
        while len(w)>1 and w[-1]==("op","]"):
            at=next((q for q in range(len(w)-1) if w[q]==("op","[") and _match(w,q)==len(w)-1),0)
            if not at:return False
            w=w[:at];deep+=1
        if len(w)==1 and w[0][0]=="name" and w[0][1] in local:base,stars,_,dims,to=local[w[0][1]];return not to and stars+len(dims)==deep and self.small(base)
        if len(w)>2 and w[-1][0]=="name" and w[-2][1] in (".","->"):
            v=self.field_types(w);return bool(v) and all((m:=re.fullmatch(r"([\w:]+)((?: ?\*|\[\d+\])*)",x)) and len(re.findall(r"\*|\[",m[2]))==deep and self.small(m[1]) for x in v)
        return False
    def eight(self,t,i,local):
        """Whether an unsigned constant is combined with a value of 8 bytes. C would keep such a value signed, and the program does not."""
        w=[x for x in t[max(0,i-60):i] if x[0]!="space"]
        if len(w)<2 or w[-1][1] not in ("+","-","*","<","<=",">",">=","/","%"):return False
        if w[-2][0]=="name":return (self.kind_of(w[-2:-1],local) or ("",""))[1] in ("long","ulong","undefined8","longlong","ulonglong")
        return False
    def field_types(self,t):
        """The types that the last member in this expression can have. The one before it, when all fields of its name have one type, says which structure is meant."""
        names=[t[i][1] for i in range(1,len(t)) if t[i][0]=="name" and next((x[1] for x in reversed(t[:i]) if x[0]!="space"),"") in (".","->")]
        if not names:return set()
        if self.p.fields is None:
            self.p.fields={}
            for x in self.p.types.values():
                for f in x.get("fields") or ():self.p.fields.setdefault(f["name"],set()).add(f["type"])
        if len(names)>1 and len(owner:=self.p.fields.get(names[-2],()))==1:
            r=self.p.types.get(next(iter(owner)).rstrip("* "))
            if r:return {f["type"] for f in r["fields"] if f["name"]==names[-1]}
        return self.p.fields.get(names[-1],set())
    def calls_only(self,t):
        """Whether the member at the end is a pointer to a function."""
        v=self.field_types(t);return bool(v) and all(self.p.points_to_code(x) for x in v)
    def only_bits(self,t,end,base,stars,dims,to,local):
        """A cast between a number with a point and another one, in a function whose machine code never converts: then only the reading changes. (end of the value, how) or None."""
        if dims or to or self.converts is None:return None
        plain_=self.p.number(base)
        to_f=not stars and plain_ in ("float","double");real=self.converts["INT2FLOAT"] if to_f else self.converts["TRUNC"]+self.converts["FLOAT_TRUNC"]
        if to_f:pass
        elif stars or _BASE.get(plain_,0)>=4:
            if stars:real=0  # no program makes a pointer out of a number with a point
        else:return None
        j=end+1
        while j<len(t) and t[j][0]=="space":j+=1
        e=j
        while e<len(t) and t[e]==("op","*"):e+=1
        if e>=len(t):return None
        try:
            if t[e]==("op","("):e=_match(t,e)
            elif t[e][0]!="name":return None
            while e+1<len(t) and t[e+1][0]=="op" and t[e+1][1] in ("[","("):e=_match(t,e+1)
        except ValueError:return None
        e+=1
        while e+1<len(t) and t[e][1] in (".","->") and t[e+1][0]=="name":e+=2
        if e<len(t) and (t[e][0]=="part" or t[e][1] in (".","->","[","(")):return None
        kind=self.kind_of(t[j:e],local)
        if not kind or (kind[0]=="f")==to_f:return None
        if real:self.casts["f" if to_f else "i"]+=1;return None
        self.need|={"bits","point"};return e,"(undefined8)RF_BITS"
    @staticmethod
    def level(t,i,q):
        """Whether nothing is open between two places."""
        deep=0
        for x in t[i:q]:
            if x[0]=="op":deep+=(x[1] in ("(","[","{"))-(x[1] in (")","]","}"))
            if deep<0:return False
        return not deep
    def arguments(self,name,t,j,local,values,arrays):
        """The arguments of a call, where one of them is only bits for the other side. None when nothing has to change."""
        r=self.p.callee(name,self.goes)
        if r is None:return None
        try:takes=self.p.registers(r["address"])[0];parts=_split(t[j+1:_match(t,j)])
        except ValueError:return None
        if not takes or len(takes)>len(parts):return None
        out=[];any_=False
        for i,x in enumerate(parts):
            text=self.rewrite_piece(x,local,values,arrays).strip();kind=self.kind_of(x,local)
            if i<len(takes) and int(takes[i][1])<=8 and kind and (kind[0]=="f")!=takes[i][0].startswith("XMM"):any_=True;text=self.turn("i" if kind[0]=="f" else "f",None if kind[0]=="f" else "float" if takes[i][1]=="4" else "double",0,text)
            out.append(text)
        return ",".join(out) if any_ else None
    def rewrite_piece(self,t,local,values,arrays):
        keep=(self.calls,self.used,self.labels);text=self.rewrite(t,local,values,arrays);calls,used,labels=self.calls,self.used,self.labels;self.calls,self.used,self.labels=keep
        for k,v in calls.items():self.calls[k]|=v
        self.used+=used;self.labels|=labels;return text
    def member(self,v):return "m_"+plain(v) if v in self.p.named or plain(v) in KEYWORDS else plain(v)
    @staticmethod
    def unary(out):
        """Whether the star at the end of out reads through a pointer, and does not multiply."""
        s=[x for x in out if x[0]!="space"]
        if not s or s[-1][1]!="*":return False
        p=s[-2] if len(s)>1 else ("op","=");return p[1] in ("return","case") or p[0]=="op" and p[1] not in (")","]")
    @staticmethod
    def address_of_whole(out,follow):
        """Whether an array behind a pointer is meant as a place, and not as its bytes: something is added to it, or a cast makes a pointer of it."""
        if follow in ("+","-"):return True
        s="".join(x[1] for x in out).rstrip();return bool(re.search(r"\*\s*\)(?:\s*\[\w+\]\s*\))?\s*\*$",s))
    @staticmethod
    def after_condition(out):
        """Whether the bracket at the end of out closes an if, a while or a for, so that a statement begins here."""
        deep=0
        for j in range(len(out)-1,-1,-1):
            if out[j][0]=="op":deep+=(out[j][1]==")")-(out[j][1]=="(")
            if not deep and out[j][1]=="(":
                p=next((x[1] for x in reversed(out[:j]) if x[0]!="space"),"");return p in ("if","while","for")
        return False
    @staticmethod
    def is_pointer_cast(out):
        text="".join(x[1] for x in out).rstrip();return bool(re.search(r"\([^()]*\*\)$",text))
    def cast(self,t,i):
        """Where a cast that starts at i ends, if this is one: a type and then the closing bracket."""
        j=i;deep=0
        while j<len(t):
            v=t[j][1]
            if t[j][0]=="op":
                if v=="(":
                    if t[j+1:j+2]!=[("op","*")]:return None
                    deep+=1
                elif v==")":
                    if not deep:break
                    deep-=1
                elif v not in ("*","[","]"):return None
            elif t[j][0] not in ("name","space","number"):return None
            j+=1
        w=[x[1] for x in t[i:j] if x[0]!="space"]
        if j>=len(t) or w[-1] not in ("*","]",")") and len(w)>1 and not all(x in KEYWORDS or self.is_type(x) for x in w) or len(w)>1 and not self.is_type(w[0]) and w[-1] not in ("*","]",")"):return None
        # (name) stands for a type only when something follows that it can turn into it.
        n=next((x for x in t[j+1:] if x[0]!="space"),("",""))
        if len(w)==1 and w[0] not in _BASE and w[0] not in _FIXED and (w[0] in self.vars or w[0] in self.p.named or _AT.search(w[0])) or len(w)==1 and w[0] not in _BASE and not (n[0] in ("name","number","text") or n[1] in ("(","*","&","-","~")):return None
        try:_declared(t[i:j])
        except (ValueError,IndexError):return None
        return j
    def is_type(self,v):return v in _BASE or v in _FIXED or v in self.p.types or v in self.p.aliases or v=="code"
    def declare_types(self):
        """Definitions for every type that the text names, the inner ones first."""
        lines=[];done={};names={};follows={};inside=set()
        def known(name):
            """Give a structure, or another name of one, its name before anything says what is in it: structures point to each other. Whether that was possible."""
            c=plain(name);r=self.p.types.get(name)
            if r:
                if name not in done:done[name]="named";lines.append(f"typedef {r['record']} {c} {c};")
                return True
            if name in follows:return True
            r=self.p.aliases.get(name)
            if name in done or name in _FIXED or not r or r["record"]!="typedef":return False
            try:base,stars,_,dims,to=_declared(tokens(r["of"]))
            except (ValueError,IndexError):return False
            if base==name or dims and not to:return False
            done[name]="named"
            if not known(base):del done[name];return False
            follows[name]=(base,bool(stars),to);lines.append(f"typedef {self.spell(base,stars,c,dims,to)};");return True
        def want(name,pointed):
            c=plain(name)
            if name in _BASE or name in KEYWORDS or name=="code" or all(w in KEYWORDS for w in name.split()):return True
            if name in self.p.types:
                r=self.p.types[name]
                if done.get(name)=="full":return True
                known(name)
                if pointed and (r.get("undefined") or name not in self.direct or "open" in done.values()):return True  # inside another one the name is enough: that one can be a part of it. It follows below
                if done[name]=="open":return pointed
                done[name]="open";body=self.layout(r,want);lines.append(f"{r['record']} __attribute__((packed)) {c} {{{body}}};");done[name]="full";return True
            if name in done and name not in follows:return done[name]!="opaque" or pointed
            if name in self.p.aliases and name not in _FIXED:
                if known(name):
                    base,stars,to=follows[name]
                    if name in inside:return True
                    if name in self.direct:self.direct.add(base)
                    inside.add(name);ok=want(base,stars or to or pointed);inside.discard(name);return ok
                r=self.p.aliases[name];done[name]="named"
                if r["record"]=="enum":
                    lines.append(f"typedef {_unsigned(r['size']) if r['size'] in (1,2,4,8) else 'undefined4'} {c};")
                    for n,x in r.get("values",[])[:2000]:
                        if n in self.used:lines.append(f"#define {plain(n)} {int(x)}");self.settled.add(n)
                elif r["record"]=="callback":lines.append(f"typedef long (*{c})();")
                elif r["record"]=="function_type":lines.append(f"typedef long {c}();")
                else:
                    try:base,stars,_,dims,to=_declared(tokens(r["of"]))
                    except (ValueError,IndexError):lines.append(f"typedef struct {c} {c};");done[name]="opaque";return pointed
                    if base==name:lines.append(f"typedef struct {c} {c};");done[name]="opaque";return pointed
                    if name in self.direct:self.direct.add(base)
                    ok=want(base,bool(stars) or to or pointed);lines.append(f"typedef {self.spell(base,stars,c,dims,to)};");return ok
                return True
            if name in _FIXED:
                done[name]="named";lines.append(f"typedef {_FIXED[name]} {c};" if "wchar_t"!=name else "typedef __WCHAR_TYPE__ wchar_t;");return True
            done[name]="opaque";lines.append(f"typedef struct {c} {c};")
            if not pointed:self.doubt(f"the analysis does not say what the type {c} is")
            return pointed
        self.want=want
        while todo:=[x for x in sorted(self.types) if x not in names]:
            for x in todo:names[x]=True;want(*x)
        # Some are only pointed to at first, and a later one shows that their fields are used.
        while todo:=[x for x in sorted(self.direct) if x in self.p.types and done.get(x)=="named" and not self.p.types[x].get("undefined")]:
            for x in todo:want(x,False)
        return lines
    def layout(self,r,want):
        """The fields of a structure at their places, with the bytes between them kept free."""
        if r["record"]=="union" or not r["fields"]:
            parts=[self.piece(f,want) for f in r["fields"]];return "".join(parts)+(f"undefined1 rf_size[{r['size']}];" if r["size"] else "")
        at=0;parts=[]
        for f in sorted(r["fields"],key=lambda f:f["offset"]):
            if f["offset"]<at or not f["size"] or f["offset"]+f["size"]>r["size"]:continue
            if f["offset"]>at:parts.append(f"undefined1 rf_gap_{at:x}[{f['offset']-at}];")
            parts.append(self.piece(f,want));at=f["offset"]+f["size"]
        if r["size"]>at:parts.append(f"undefined1 rf_gap_{at:x}[{r['size']-at}];")
        return "".join(parts)
    def piece(self,f,want):
        name=self.member(f["name"] or f"field_{f['offset']:x}");raw=f"undefined1 {name}[{f['size']}];"
        try:base,stars,_,dims,to=(f["type"],0,None,[],False) if f["type"] in self.p.types else _declared(tokens(re.sub(r"\[(\d+)\]",r" [\1]",f["type"])))  # a name can hold a point
        except (ValueError,IndexError):return raw if f["size"] not in (2,4,8) else f"undefined{f['size']} {name};"
        if base in _VALUE_ONLY and not stars:return raw
        if (stars or to) and f["name"] in self.members:self.direct.add(base)
        elif not stars and not to:self.direct.add(base)
        if not want(base,bool(stars) or to):return raw if f["size"] not in (1,2,4,8) else f"undefined{f['size']} {name};"
        return self.spell(base,stars,name,dims,to)+";"
_CANARY=re.compile(r"(?:SUB|XOR|CMP) (R\w+|E\w+),(?:qword|dword) ptr (?:FS:\[0x28\]|GS:\[0x14\])")
_TEXTS=re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|\breturn\s*;")
def _number(kind,raw,big):
    """A constant of the program as C, or None."""
    n=int.from_bytes(raw,"big" if big else "little");size=len(raw)
    if kind in ("float","double") and size=={"float":4,"double":8}[kind]:
        x=struct.unpack((">" if big else "<")+{"float":"f","double":"d"}[kind],raw)[0]
        return x.hex()+("f" if kind=="float" else "") if x==x and abs(x)!=float("inf") else ("-" if x<0 else "")+("__builtin_nan(\"\")" if x!=x else "__builtin_inf()")
    return f"0x{n:x}"+("UL" if size==8 else "U" if size==4 else "")

def unit(program,address,placed=False):
    """{"c": the file, "doubts": [...], "functions": {name: address}, "data": {name: address}} of one function.

    placed: names stand for their places in the running program (rf_base plus the address), so that the function can take the place of the original."""
    row=program.rows.get(address)
    if row is None:raise ValueError("Unknown function")
    if row.get("status") not in (None,"ok") or not row["pseudo_c"].strip():raise ValueError("This function has no pseudo-C")
    u=_Unit(program,row);u.settled=set();back,params,many,lines,body=u.body();me=program.called(row["name"]);own=plain(row["name"]);functions={};data={};declared=[];d=program.detail
    if back==("void",0,None,[],False) and (ends:=u.handed_on()):
        text=body;n=0;kinds=[];to=ends[0]
        for g in ends:
            try:last=u.head(g["pseudo_c"],g["name"])[0]
            except (ValueError,IndexError):continue
            if last[:2]==("void",0):
                if len(ends)==1:kinds.append(last)
                continue
            text,m=re.subn(rf"(?<=[;{{}}\n])([ \t]*)({re.escape(plain(g['name']))}\([^;{{}}]*\);)(?=\s*(?:return;|\}}\s*$))",r"\1return \2",text);n+=m
            text,k=re.subn(rf"(?<=[;{{}}:\n])([ \t]*)({re.escape(plain(g['name']))}\([^;{{}}]*\);)(\s*if \([^;{{}}]*in_FS_OFFSET \+ 0x(?:28|14)\)\) \{{[^{{}}]*\}}\s*)return;",r"\1{__auto_type rf_result = \2\3return rf_result;}",text);n+=k;m+=k
            if m:kinds.append(last);to=g
        last=kinds[0] if kinds and all(k==kinds[0] for k in kinds) else ("undefined8",0,None,[],False) if kinds else back
        # Nothing but a jump: it takes what the other function takes.
        if not params and re.fullmatch(r"\s*(?:return )?"+re.escape(plain(to["name"]))+r"\(\);(?:\s*return;)?\s*\}\s*",text.lstrip("{ \n")) and all(re.match(r"JMP|ENDBR|NOP|BND",x[1]) for x in d.function(address)["asm"]):
            try:_,given,more=u.head(to["pseudo_c"],to["name"])
            except (ValueError,IndexError):given=[]
            if given and not more and all(not x[3] for x in given):params=[(b,s,f"param_{i+1}",[],False) for i,(b,s,*_) in enumerate(given)];text=re.sub(r"\(\);","("+",".join(x[2] for x in params)+");",text,count=1);u.calls[to["name"]]={len(params)};u.doubt(f"this only jumps to {plain(to['name'])}; its parameters are taken from there")
        if not n and params:body=text
        if n and last[:2]!=("void",0):back=last;body=text;u.doubt(f"the pseudo-C gives nothing back; the machine code gives back what {plain(to['name'])} gives"+(", or another function" if len(ends)>1 else ""))
    if back==("void",0,None,[],False) and (left:=u.leaves()):u.doubt(f"the pseudo-C gives nothing back; the machine code leaves a value in {left} at the end, which may be a result")
    if back==("void",0,None,[],False) and "WARNING: Treating indirect jump as call" in row["pseudo_c"]:
        text,n=re.subn(r"(?<=[;{}\n])([ \t]*)(\(\*[^;{}]*\);)(?=\s*return;)",r"\1return \2",body)
        if n:back=("undefined8",0,None,[],False);body=text;u.doubt("the pseudo-C gives nothing back; the machine code gives back what a function behind a pointer gives")
    if back!=("void",0,None,[],False):
        # A return without a value is an error for newer compilers. After a return it is never reached; elsewhere the analysis does not know the value.
        body=re.sub(r"(\breturn\b[^;{}\"']+;)\s*return\s*;",r"\1",body);text=_TEXTS.sub(lambda m:m[0] if m[0][0] in "\"'" else "return 0;",body)
        if text!=body:body=text;u.doubt("one path gives back a value that the analysis does not know; 0 is written there")
    # Ghidra could not turn the places behind a switch into its cases: they are addresses of the program, which moves when it is loaded.
    inside=[int(x,16) for x in re.findall(r"\bcase 0x([0-9a-f]{5,16}):",body)];end=min((int(a,16) for a in program.rows if ":" not in a and int(a,16)>int(address,16)),default=1<<64) if inside and ":" not in address else 0
    if inside and all(int(address,16)<=x<end for x in inside):
        if placed:
            t=tokens(body);n=next((i for i,x in enumerate(t) if x==("name","switch") and (o:=next(j for j in range(i,len(t)) if t[j][1]=="(")) and re.match(r"\s*\{\s*case 0x[0-9a-f]{5,}:","".join(x[1] for x in t[_match(t,o)+1:_match(t,o)+12]))),None)
            if n is not None:o=next(j for j in range(n,len(t)) if t[j][1]=="(");e=_match(t,o);t[e]=("op",")-(long)rf_base)");t[o]=("op","((long)(");body="".join(x[1] for x in t)
        else:u.doubt("the cases of a switch are addresses of the program; they fit only when it is loaded where the analysis put it")
    if u.unsure_casts():u.doubt("a cast between a whole number and one with a point may only read the bits; the pseudo-C shows both in the same way")
    if ends:=u.marks(body):u.doubt(f"a pointer is compared with the first place of {', '.join(ends[:5])}, which can be the end of the variable before it; C does not keep the two side by side")
    if big:=u.outgrown(body):u.doubt(f"{', '.join(big[:5])} is only the first part of something larger; the rest is in other variables")
    if never:=u.never_set(body):u.doubt(f"{', '.join(never[:5])} is used and never gets a value here")
    if u.lost_arguments():u.doubt("a call through a pointer seems to get more arguments than the pseudo-C shows; read the machine code before it")
    if row.get("truncated"):raise ValueError("the pseudo-C was cut at the size limit")
    levels=[v for k,v in tokens(row["pseudo_c"]) if k=="op"]
    if any(levels.count(x)!=levels.count(y) for x,y in ("{}","()","[]")):raise ValueError("Unbalanced brackets")
    if {"halt_baddata","invalidInstructionException","swi"}&u.macros.keys() or "WARNING: Could not recover jumptable" in row["pseudo_c"]:u.doubt("the analysis could not follow one of the paths")
    u.direct={b for b,p in u.types}|{x for x in (v[0] for v in params)};kind=u.result(back)
    # A caller may read the whole register of a result that is smaller. Ghidra does not know the declared size.
    if placed and not back[1] and not back[3] and _BASE.get(back[0],9)<4 and back[0]!="void":kind="int" if back[0] in ("char","short","sbyte") else "uint"
    def param(p):
        b,s,n,dims,to=p
        if dims and not to and not s and u.wide(b,dims[0]):u.need.add("bits");return "rf_wide "+plain(n or "")
        return u.spell(b,s,plain(n) if n else "",dims,to)
    head=f"{kind} {me}({','.join([param(p) for p in params]+['...']*(many and bool(params))) or 'void'})"
    seen=set()
    others=[r for r in program.named.get(row["name"],()) if r["address"]!=address]
    if row["name"] in u.calls and others and address not in (goes:=program.goes_to(address)):
        # The compiler cut a function in two, and both parts have its name. The text calls the other part.
        near=[r for r in others if r["address"] in goes] or others;me_=f"{me}_{near[0]['address']}";body=re.sub(rf"(?<![\w.>]){re.escape(own)}(?=\s*\()",me_,body);_,kind_,args=u.signature({**near[0],"name":me_},u.calls.get(row["name"]));functions[me_]=near[0]["address"];declared.append(("function",me_,kind_,args,near[0]["address"]))
        if len(near)>1:u.doubt(f"{me} is the name of {len(near)+1} functions; the first other one is taken")
    for name in u.used:
        c=program.called(name) if name in program.named else plain(name)
        if name in seen or name==row["name"] or name in u.labels or name in u.over:continue
        seen.add(name);rows=program.named.get(name) or []
        m=re.fullmatch(r"(?:thunk_)?FUN_([0-9a-f]+)|func_0x([0-9a-f]+)",name)
        if not rows and m and (m[1] or m[2]) in program.rows:rows=[program.rows[m[1] or m[2]]]
        if not rows and "::" in name and (one:=program.callee(name,u.goes)):rows=[one]
        if rows:
            real=[r for r in rows if "bad instruction" not in r["pseudo_c"]] or rows;rows=real
            if len(rows)>1:rows=[r for r in rows if r["address"] in program.goes_to(address)] or rows
            if len(rows)>1 and name!="__stack_chk_fail":u.doubt(f"{c} is the name of {len(rows)} functions; the first one is taken")
            _,kind_,args=u.signature({**rows[0],"name":name},u.calls.get(name));functions[c]=rows[0]["address"];declared.append(("function",c,kind_,args,rows[0]["address"]))
        elif name in u.calls:
            at=m and (m[1] or m[2]);functions[c]=at or program.place(name);u.doubt(f"{c} is called, and the analysis has no code of it");declared.append(("function",c,"undefined8","()",functions[c]))
        else:
            root=name[1:] if name.startswith("_") and name[1:] in u.vars else name;at=program.place(root);type_=u.vars.get(root);cell=d.data(at) if d and at else None
            if type_ is None and cell and cell["type"]!="undefined":type_=cell["type"]
            # The first field has the same place as the whole structure, and the analysis may give its type.
            if cell and cell["type"] in program.types and re.search(rf"(?<![\w.>]){re.escape(c)}\.(?!_\d)",body) and _declared(tokens(re.sub(r"\[(\d+)\]",r" [\1]",type_)))[:2]!=(cell["type"],0):type_=cell["type"]
            if type_ is None:type_="undefined1";u.unknown=True
            type_=type_.replace(".conflict","_conflict")
            if "struct_code" in program.types:type_=re.sub(r"^code(?=\[|$)","struct_code",type_)
            try:base,stars,_,dims,to=_declared(tokens(re.sub(r"\[(\d+)\]",r" [\1]",type_)))
            except (ValueError,IndexError):base,stars,dims,to="undefined1",0,[],False
            # The analysis knows only the first element of a table that the code reads by number.
            if not dims and not stars and not to and base not in program.types and re.search(rf"(?<![\w.>]){re.escape(c)}\[",body):base,dims="char" if base=="string" else base,[""]
            u.direct.add(base);u.spell(base,stars,"x",dims,to);declared.append(("data",name,(base,stars,dims,to),root,at,cell));data[plain(root)]=at
    u.direct|=u.direct_too;types=[*u.declare_types(),*u.results.values()];out=[];roots={x[3] for x in declared if x[0]=="data" and x[1]==x[3]}
    for x in declared:
        if x[0]=="function":
            _,c,kind_,args,at=x
            if placed:
                if at is None or ":" in at:u.doubt(f"{c} has no known place");out.append(f"extern {kind_} {c}{args};")
                else:out.append(f"#define {c} (*({kind_} (*){args})(rf_base+0x{at}))")
            else:out.append(f"extern {kind_} {c}{args};")
            continue
        _,name,(base,stars,dims,to),root,at,cell=x;c=plain(name)
        if name in u.settled:continue
        if cell and not cell["writable"] and re.search(rf"(?:^|[;{{}}]|\)\s)\s*(?:RF_PART\(\w+,{re.escape(c)},\d+\)|{re.escape(c)})\s*(?:[-+*/%&|^]|<<|>>)?=(?!=)",body):u.doubt(f"the pseudo-C writes to {c}, which the program can only read; the machine code keeps that value in a register")
        # A pointer to something unknown that the text calls points to a function.
        if (base,stars,dims,to)==("undefined",1,[],False) and re.search(rf"\(\s*\*\s*{re.escape(c)}\s*\)\s*\(",body):base="code"
        flat=u.spell(base,stars,"",dims,to) if not dims or to else None
        if placed:
            if at is None:u.doubt(f"{c} has no known place");out.append(f"extern {u.spell(base,stars,c,dims,to)};");continue
            out.append(f"#define {c} (*({u.spell(base,stars,'',[],to) if flat and not to else u.spell(base,stars,'rf_t',dims,to).replace('rf_t','(*)',1)}{' *' if flat and not to else ''})(rf_base+0x{at}))" if not to else f"#define {c} (*({u.spell(base,stars,'',dims,to+1)})(rf_base+0x{at}))")
        elif name!=root and root in roots:u.need.add("part");out.append(f"#define {c} RF_PART({flat or 'undefined1'},{plain(root)},0)")
        else:
            r=plain(root);size=program.pointer if stars else _BASE.get(base,0);value=None
            if cell and not cell["writable"] and not stars and not dims and not to and size and len(cell["bytes"])>=2*size and not re.search(r"&\s*"+re.escape(c)+r"\b",body) and not c.startswith("PTR_") and not re.search(rf"(?:\+\+|--)\s*{re.escape(c)}\b|\b{re.escape(c)}\s*(?:\+\+|--|(?:[-+*/%&|^]|<<|>>)?=(?!=))",body):value=_number(base,bytes.fromhex(cell["bytes"][:2*size]),d.program["big_endian"])
            out.append(f"static const {u.spell(base,stars,r)} = {value};" if value else f"extern {u.spell(base,stars,r,dims,to)};")
            if name!=root:out.append(f"#define {c} {r}")
    if hidden:=sorted(n for n,a in functions.items() if n in body and a and program.hidden(a)):u.doubt(f"{', '.join(hidden[:5])} reads a register that is no argument in the pseudo-C; what the caller puts there is missing")
    u.need|={"bits"} if any("rf_wide" in x for x in [*types,*out,head,lines,body,*u.macros.values()]) else set();parts=[BASE]
    if "bits" in u.need:parts.append(BITS)
    if "point" in u.need:parts.append(POINT)
    if "part" in u.need:parts.append(PART)
    if "whole" in u.need:parts.append(WHOLE)
    if "small" in u.need:parts.append(SMALL)
    if "large" in u.need:parts.append(LARGE)
    if "thread" in u.need:parts.append(THREAD)
    text=re.sub(r"\n[ \t]*\n+","\n",body);text=re.sub(r"[ \t]+\n","\n",text)
    file="".join(parts)+"\n".join([*u.macros.values(),*types,*(["extern unsigned long rf_base;"] if placed else []),*out])+"\n\n"+head+"\n{\n"+(lines+"\n" if lines else "")+text.lstrip("\n")+"\n"
    if u.calls.get(row["name"]) and any(n!=len(params) for n in u.calls[row["name"]]):file=file.replace("\n\n"+head,f"\n{head};\n#define rf_self (*({kind} (*)()){me})\n\n{head}",1);cut=file.rindex(head)+len(head);file=file[:cut]+re.sub(rf"\b{re.escape(me)}\(","rf_self(",file[cut:]);u.doubt("it calls itself with another number of arguments than its own code takes")
    return {"c":file,"name":me,"head":head,"doubts":u.doubts,"functions":functions,"data":data,"support_bytes":sum(map(len,parts))}
FLAGS=("-std=gnu11","-w","-O1","-fno-strict-aliasing","-fwrapv","-fno-builtin","-fno-strict-overflow")

def compiler():return shutil.which("gcc") or shutil.which("clang")
def check(text,program,timeout=20):
    """Whether a C compiler accepts the file: {"compiles": True, False or None, "error"}. Nothing is assembled, linked or run."""
    # The text comes from a program that may be hostile. Only macros of our own, and nothing that reads a file.
    ours=text
    for part in (BASE,BITS,POINT,PART,SMALL,LARGE,THREAD):ours=ours.replace(part,"",1)
    plain_text=re.sub(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'","0",ours)
    if any(not re.match(r"\s*#define ",l) for l in plain_text.splitlines() if l.lstrip()[:1]=="#") or re.search(r"\b(?:__asm__|__asm|asm|_Pragma|__attribute__\s*\(\(\s*(?!may_alias|aligned|packed))",plain_text) or "%:" in plain_text or "??" in plain_text:return {"compiles":None,"error":"not checked: the text has something else than plain C"}
    cc=compiler()
    if cc is None:return {"compiles":None,"error":"not checked: no C compiler here"}
    try:r=subprocess.run([cc,*FLAGS,*(["-m32"] if program.pointer==4 else []),"-fsyntax-only","-x","c","-"],input=text.encode(),capture_output=True,timeout=timeout,env={k:v for k,v in os.environ.items() if k.upper() in ("PATH","SYSTEMROOT","TEMP","TMP","TMPDIR")})
    except (OSError,subprocess.TimeoutExpired):return {"compiles":None,"error":"not checked: the compiler did not answer"}
    if not r.returncode:return {"compiles":True}
    m=re.search(rb"error: ([^\n]{1,200})",r.stderr);return {"compiles":False,"error":m[1].decode("utf-8","replace") if m else "the compiler refused it"}

def write(run,output,*,addresses=None,checked=False,authorized):
    """One C file for each function of a run, with an index that says what is doubtful in each one."""
    if not authorized:raise ValueError("Explicit authorization required")
    output=Path(output)
    if output.exists() or is_link(output):raise ValueError("Choose a fresh output folder")
    p=Program(run)
    if p.detail is None:raise ValueError("This analysis is from an older version and has no detail; analyze the program again")
    wanted=[a for a,r in p.rows.items() if r.get("status") in (None,"ok") and not a.startswith("EXTERNAL")] if addresses is None else list(dict.fromkeys(addresses))
    for a in wanted:
        if a not in p.rows:raise ValueError("No such function: "+str(a)[:40])
    made=[]
    for a in wanted:
        row={"address":a,"name":p.rows[a]["name"]}
        try:u=unit(p,a)
        except (ValueError,IndexError,KeyError) as e:made.append(({**row,"status":"left_out","why":str(e)[:200] or type(e).__name__},None));continue
        made.append(({**row,"status":"written","file":a+".c","sha256":digest_bytes(u["c"].encode()),"doubts":u["doubts"]},u["c"]))
    if checked:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(4,os.cpu_count() or 1)) as pool:
            for (row,_),c in zip([m for m in made if m[1]],pool.map(lambda m:check(m[1],p),[m for m in made if m[1]])):row.update(c)
    rows=[r for r,_ in made];good=[r for r in rows if r["status"]=="written"];output.mkdir(parents=True)
    for r,text in made:
        if text:(output/r["file"]).write_text(text,encoding="utf-8",newline="\n")
    summary={"schema_version":1,"status":"written","certainty":"inferred","program":(p.meta.get("input") or {}).get("sha256"),"functions_sha256":p.meta["functions_sha256"],"functions":len(rows),"written":len(good),"left_out":len(rows)-len(good),"without_doubts":sum(not r["doubts"] for r in good),
        **({"compiled":sum(r.get("compiles") is True for r in good),"refused":sum(r.get("compiles") is False for r in good),"not_checked":sum(r.get("compiles") is None for r in good)} if checked else {}),"limitations":"Pseudo-C of the analysis, made ready for a compiler. That a file compiles does not prove that it does the same as the program."}
    (output/"index.json").write_text(json.dumps({**summary,"rows":rows},ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");return summary

def show(program,address,max_chars=4000,offset=0):
    """The file of one function for a reader: without the general part, which is the same in all of them."""
    u=unit(program,address);text=u["c"][u["support_bytes"]:];page=text[offset:offset+max_chars];end=offset+len(page)
    return {"certainty":"inferred","doubts":u["doubts"],"text":page,**({"next_offset":end} if end<len(text) else {})}
