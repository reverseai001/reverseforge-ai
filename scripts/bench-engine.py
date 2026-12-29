"""Measure the engine on open-source programs that never guided it. docs/BENCHMARK.md explains every number.
Usage: bench-engine.py GHIDRA_HOME --work FOLDER [--programs a,b] [--builds a,b] [--stages find,query,compile] [--out RESULT.json]
The truth does not come from the engine: functions from the symbol table, references from the relocations that the linker keeps,
types from DWARF. The stripped program that is analyzed has the same code, byte for byte. Needs git, gcc, clang and pyelftools.
FOLDER keeps sources, builds and Ghidra runs, so a second measurement of the same engine is short."""
import argparse
import functools
import hashlib
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BENCH=ROOT/"benchmarks";PLAN=json.loads((BENCH/"programs.json").read_text());ASKED=json.loads((BENCH/"questions.json").read_text())["questions"]
RUNTIME={"_start","_init","_fini","deregister_tm_clones","register_tm_clones","__do_global_dtors_aux","frame_dummy","_dl_relocate_static_pie"}
SUFFIX=re.compile(r"\.(cold|part|constprop|isra|lto_priv)(\.\d+)*")

def sh(*a,**k):
    r=subprocess.run([str(x) for x in a],capture_output=True,text=True,**k)
    if r.returncode:raise SystemExit(f"{' '.join(map(str,a))[:300]}\n{r.stderr[-1500:]}")
    return r.stdout
def source(work,name,tag=None):
    p=PLAN["programs"][name];want=tag or p;to=work/"src"/f"{name}-{want['tag']}"
    if not to.is_dir():to.parent.mkdir(parents=True,exist_ok=True);sh("git","-c","advice.detachedHead=false","clone","-q","--depth","1","-b",want["tag"],p["url"],to,cwd=to.parent)
    if sh("git","-C",to,"rev-parse","HEAD").strip()!=want["commit"]:raise SystemExit(f"{name}: another commit than the fixed one")
    return to
def chosen(names,builds):
    for n in names:
        for b in builds:
            q=PLAN["builds"][b]
            if n in q.get("programs",[n]) and PLAN["programs"][n]["language"] in q.get("languages",["c","c++"]):yield n,b

def build(work,name,b,tag=None):
    """(program to analyze, same program with names, DWARF and relocations). Both have the same code."""
    p,q=PLAN["programs"][name],PLAN["builds"][b];src=source(work,name,tag);to=work/"build"/(f"{name}-{tag['tag']}" if tag else name)/b;target,full=to/"target"/name,to/"truth"/name;pre=q.get("compiler","")
    if target.is_file():return target,full
    for f in (target,full):f.parent.mkdir(parents=True,exist_ok=True)
    cc=pre+("g++" if p["language"]=="c++" else "gcc");files=[src/s for s in p["sources"]]+([BENCH/"drivers"/p["driver"]] if p["driver"] else []);objs=[]
    if pre:files=[f for f in files if f.name!="zlib_driver.c"]
    with ThreadPoolExecutor(4) as pool:
        for f in files:o=to/(f.name+".o");objs.append(o);pool.submit(sh,cc,"-c","-g","-w","-ffunction-sections",*q["flags"],*p["flags"],"-I",src,*(x for i in p.get("include",[]) for x in ("-I",src/i)),f,"-o",o)
    link=[cc,*q["flags"],*objs,*p["libraries"]]
    if pre:sh(*link,"-static","-o",str(full)+".exe");Path(str(full)+".exe").rename(full);sh(pre+"strip","-o",target,full)
    else:
        sh(*link,"-Wl,--emit-relocs","-o",full);sh(*link,"-o",to/"plain")
        if q["strip"]:sh("strip","-o",target,to/"plain")
        else:shutil.copy(to/"plain",target)
        if text(full)!=text(target):raise SystemExit(f"{name} {b}: the code of both builds differs")
    return target,full
def text(path):
    from elftools.elf.elffile import ELFFile
    with open(path,"rb") as f:s=ELFFile(f).get_section_by_name(".text");return s["sh_addr"],hashlib.sha256(s.data()).hexdigest()

def truth(full,windows):
    """Functions, references between them, use of variables, tables of functions, parameters and structures."""
    if windows:
        fn={}
        for l in sh("x86_64-w64-mingw32-objdump","-t",full).splitlines():
            m=re.match(r"\[ *\d+\]\(sec +(\d+)\)\(fl 0x\w+\)\(ty +20\)\(scl +\d+\) \(nx \d+\) 0x(\w+) (\S+)$",l)
            if m and m[1]=="1":fn.setdefault(0x140001000+int(m[2],16),m[3])
        starts=sorted(fn);ends=dict(zip(starts,starts[1:]+[1<<60]));return {"base":0,"functions":{a:(n,ends[a]) for a,n in fn.items()}}
    from elftools.elf.elffile import ELFFile
    with open(full,"rb") as f:
        e=ELFFile(f);tab=e.get_section_by_name(".symtab");run={i for i,s in enumerate(e.iter_sections()) if s["sh_flags"]&4};fn={};obj={};names={}
        for i,s in enumerate(tab.iter_symbols()):
            names[i]=s;kind,at,size=s["st_info"]["type"],s["st_value"],s["st_size"]
            if s["st_shndx"] in ("SHN_UNDEF","SHN_ABS"):continue
            if kind=="STT_FUNC" and s["st_shndx"] in run:
                if at not in fn or s["st_info"]["bind"]=="STB_GLOBAL":fn[at]=(s.name,at+size)
            elif kind=="STT_OBJECT" and size:obj[at]=(s.name,at+size)
        code=e.get_section_by_name(".text");base,data=code["sh_addr"],code.data();calls=set();points=set();uses=set();tables=defaultdict(set);slots={}
        owner=_finder(fn);thing=_finder(obj)
        for r in e.iter_sections():
            if not r.name.startswith(".rela.") or r.name in (".rela.dyn",".rela.plt") or r.name.startswith((".rela.debug",".rela.eh")):continue
            for x in r.iter_relocations():
                s=names[x["r_info_sym"]];at=x["r_offset"];kind=x["r_info_type"];ext=s["st_shndx"]=="SHN_UNDEF"
                if r.name==".rela.text" and base<=at<base+len(data):
                    me=owner(at)
                    if me is None:continue
                    if ext:
                        if s.name and s["st_info"]["type"]!="STT_OBJECT" and kind in (2,4):calls.add((me,outside(s.name.split("@")[0])))
                        continue
                    pc=kind in (2,4,9,41,42);to=s["st_value"]+(0 if kind in (9,41,42) else x["r_addend"]+(4 if pc else 0));b=data[at-base-1];b2=data[at-base-2];jump=pc and (b in (0xe8,0xe9) or b2==0x0f and 0x80<=b<=0x8f)
                    if to in fn:
                        if root(fn[to][0])!=root(fn[me][0]):(calls if jump else points).add((me,to))
                    elif not jump and (t:=thing(to)) is not None:uses.add((me,t))
                elif not ext and r.name!=".rela.text":
                    to=s["st_value"]+x["r_addend"];t=thing(at)
                    if to in fn and t is not None:
                        tables[t].add(to)
                        if obj[t][0].startswith("_ZTV"):slots[at]=to
        params,structs=_dwarf(e);classes={_plain("_ZTI"+s.name[4:]).removeprefix("typeinfo for ") for s in names.values() if s.name.startswith("_ZTI") and "@" not in s.name and s["st_shndx"] not in ("SHN_UNDEF","SHN_ABS")};bases=_bases(e,classes) if classes else set()
    return {"base":0x100000,"functions":fn,"calls":calls,"points":points,"uses":uses,"tables":tables,"params":params,"structs":structs,"objects":obj,"slots":slots,"classes":classes,"bases":bases}
def _bases(e,classes):
    """(class, base class, place in the object) from DWARF, for the classes that the program describes at run time."""
    d=e.get_dwarf_info(relocate_dwarf_sections=False);out=set();name=lambda x:x.attributes["DW_AT_name"].value.decode() if "DW_AT_name" in x.attributes else None
    def whole(x):
        parts=[name(x)]
        while (x:=x.get_parent()) is not None and x.tag!="DW_TAG_compile_unit":
            if name(x):parts.append(name(x))
        return "::".join(reversed([q for q in parts if q]))
    for cu in d.iter_CUs():
        for x in cu.iter_DIEs():
            if x.tag not in ("DW_TAG_structure_type","DW_TAG_class_type") or whole(x) not in classes:continue
            for c in x.iter_children():
                if c.tag=="DW_TAG_inheritance":
                    y=c.get_DIE_from_attribute("DW_AT_type")
                    while y.tag=="DW_TAG_typedef":y=y.get_DIE_from_attribute("DW_AT_type")
                    at=c.attributes.get("DW_AT_data_member_location");out.add((whole(x),whole(y),at.value if at and type(at.value) is int and "DW_AT_virtuality" not in c.attributes else None))
    return out
def root(name):return SUFFIX.split(name)[0]
def _finder(d):
    import bisect
    keys=sorted(d)
    def find(a):
        i=bisect.bisect_right(keys,a)-1;return keys[i] if i>=0 and a<max(d[keys[i]][1],keys[i]+1) else None
    return find
def _dwarf(e):
    params={};structs={};d=e.get_dwarf_info(relocate_dwarf_sections=False)
    for cu in d.iter_CUs():
        for x in cu.iter_DIEs():
            if x.tag=="DW_TAG_subprogram" and "DW_AT_low_pc" in x.attributes:
                y=x;n=[c for c in x.iter_children() if c.tag=="DW_TAG_formal_parameter"];more=any(c.tag=="DW_TAG_unspecified_parameters" for c in x.iter_children())
                while "DW_AT_abstract_origin" in y.attributes:y=y.get_DIE_from_attribute("DW_AT_abstract_origin")
                if "DW_AT_abstract_origin" in x.attributes:more=more or any(c.tag=="DW_TAG_unspecified_parameters" for c in y.iter_children())
                params[x.attributes["DW_AT_low_pc"].value]=None if more else len(n)
            elif x.tag in ("DW_TAG_structure_type","DW_TAG_class_type") and "DW_AT_byte_size" in x.attributes:
                name=x.attributes.get("DW_AT_name");label=name.value.decode() if name else None
                if label:structs[label]=(x.attributes["DW_AT_byte_size"].value,frozenset(c.attributes["DW_AT_data_member_location"].value for c in x.iter_children() if c.tag=="DW_TAG_member" and "DW_AT_data_member_location" in c.attributes))
        # A typedef gives a name to a structure without one.
        for x in cu.iter_DIEs():
            if x.tag=="DW_TAG_typedef" and "DW_AT_type" in x.attributes:
                y=x.get_DIE_from_attribute("DW_AT_type")
                if y.tag=="DW_TAG_structure_type" and "DW_AT_name" not in y.attributes and "DW_AT_byte_size" in y.attributes:structs[x.attributes["DW_AT_name"].value.decode()]=(y.attributes["DW_AT_byte_size"].value,frozenset(c.attributes["DW_AT_data_member_location"].value for c in y.iter_children() if c.tag=="DW_TAG_member" and "DW_AT_data_member_location" in c.attributes))
    return params,structs

CHILD="""import sys,json,time,resource;from pathlib import Path;from reverseforge.ghidra import decompile
t=time.perf_counter();r=decompile(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]),authorized=True,max_functions=5000,timeout=1200,max_types=5000);u=resource.getrusage(resource.RUSAGE_CHILDREN)
Path(sys.argv[2],"cost.json").write_text(json.dumps({"status":r["status"],"seconds":round(time.perf_counter()-t,1),"cpu_seconds":round(u.ru_utime+u.ru_stime,1),"peak_mib":u.ru_maxrss//1024}))"""
def engine():
    h=hashlib.sha256()
    for f in (ROOT/"reverseforge/ghidra.py",ROOT/"reverseforge/ghidra_types.py",*sorted((ROOT/"reverseforge/ghidra_scripts").glob("*.java"))):h.update(f.read_bytes().replace(b"\r\n",b"\n"))
    return h.hexdigest()[:12]
def analyze(work,ghidra,target):
    out=target.parent.parent/("run-"+engine())
    if not (out/"cost.json").is_file():
        if out.exists():shutil.rmtree(out)
        sh(sys.executable,"-c",CHILD,target,out,ghidra,cwd=ROOT)
    cost=json.loads((out/"cost.json").read_text())
    if cost["status"]!="ok":raise SystemExit(f"Ghidra failed on {target}: {(out/'ghidra-run.json').read_text()[-1500:]}")
    return out,cost

def score(found,true):
    hit=len(found&true);return {"found":len(found),"true":len(true),"hit":hit,"recall":round(hit/len(true),4) if true else None,"precision":round(hit/len(found),4) if found else None}
def rows_of(run):return [json.loads(l) for l in (run/"functions.jsonl").read_text(encoding="utf-8").splitlines()]
def find(run,t,detail=None):
    """Compare one export with the truth."""
    rows=rows_of(run);base=t["base"];fn=t["functions"];owner=_finder(fn);good={a for a,(n,_) in fn.items() if n not in RUNTIME};whole={a for a in good if ".cold" not in fn[a][0]};lo,hi=min(fn),max(v[1] for v in fn.values() if v[1]<1<<59)
    address=lambda s:int(s.split(":")[-1],16)-base if re.fullmatch(r"(?:\w+:)?[0-9a-f]+",s or "") else None
    at={a:r for r in rows if (a:=address(r["address"])) is not None};inside={a for a in at if owner(a) is not None};starts={a for a in inside if fn[owner(a)][0] not in RUNTIME and ".cold" not in fn[owner(a)][0]}
    out={"functions":score(starts,whole),"exported":len(rows),"failed":sum(r["status"]!="ok" for r in rows),"export_bytes":(run/"functions.jsonl").stat().st_size,"cut_reference_lists":sum(bool(r.get("xref_partial")) for r in rows)}
    if "calls" not in t:return out
    whose=defaultdict(int);[whose.__setitem__(root(n),a) for a,(n,_) in sorted(fn.items(),reverse=True) if ".cold" not in n];top=lambda a:whose.get(root(fn[a][0]),a);real=lambda a:fn[a][0] not in RUNTIME;thing=_finder(t["objects"])
    clean=lambda pairs:{(top(a),top(b) if type(b) is int and b in fn else b) for a,b in pairs if real(a)}
    calls,points,uses=set(),set(),set();through=0;tables=defaultdict(set)
    for a in inside:
        me=owner(a);r=at[a]
        for x in r.get("xrefs",[]):
            to=address(x["target"]);o=owner(to) if to is not None else None
            if x["kind"]=="computed_call":through+=1  # through a pointer: the relocations cannot tell whether the target is right
            elif x["kind"]=="call":
                if o is not None and o==to:calls.add((me,o))
                elif x["target_name"]:calls.add((me,outside(x["target_name"])))
            elif x["kind"]=="data" and to is not None:
                if o==to and o is not None:points.add((me,o))
                elif (g:=thing(to)) is not None:uses.add((me,g))
        for x in r.get("code_refs",[]):
            to=address(x["target"])
            if to in fn:(points.add((me,to)) if x["how"]=="direct" else tables[me].add(to))
        for g in r.get("globals",[]):
            if (to:=address(g["address"])) is not None and (o:=thing(to)) is not None:uses.add((me,o))
    self=lambda s:{(a,b) for a,b in s if a!=b}
    if detail is not None:detail.update(calls=(self(clean(calls)),self(clean(t["calls"]))),points=(self(clean(points)),self(clean(t["points"]))),uses=({(top(a),b) for a,b in uses if real(a)},{(top(a),b) for a,b in t["uses"] if real(a)}))
    out["calls"]=score(self(clean(calls)),self(clean(t["calls"])));out["calls_through_pointers_with_a_target"]=through;out["function_pointers"]=score(self(clean(points)),self(clean(t["points"])))
    out["variables"]=score({(top(a),b) for a,b in uses if real(a)},{(top(a),b) for a,b in t["uses"] if real(a)})
    out["functions_in_tables"]=score({(top(a),top(g)) for a,s in tables.items() if real(a) for g in s},{(top(a),top(g)) for a,b in t["uses"] if real(a) for g in t["tables"].get(b,())})
    if t["classes"] and (run/"detail.json").is_file():
        from reverseforge import classes,detail as kept
        d=kept.Detail(run);m=classes.model(d);every=m["classes"];own=[c for c in every.values() if any(c["address"]==r["address"] and r["kind"]!="other library" for r in d.tables() if r.get("class"))]
        out["classes"]={"described":score({c["name"] for c in own},t["classes"]),"bases":score({(c["name"],every[b["class"]]["name"] if b["class"] in every else b["class"],None if b["virtual"] else b["offset"]) for c in own for b in c["bases"]},t["bases"]),
            "virtual_functions":score({(address(x["address"])+8*i,address(f)) for c in every.values() for x in c["tables"] for i,f in enumerate(x["functions"]) if f and address(f) in fn},set(t["slots"].items()))}
    n=right=0
    for a,want in t["params"].items():
        if want is None or a not in at or a not in fn or SUFFIX.search(fn[a][0]) or at[a]["status"]!="ok":continue
        got=parameters(at[a]["pseudo_c"]);n+=1;right+=got==want
    out["parameter_count"]={"checked":n,"right":right,"share":round(right/n,4) if n else None}
    types={}
    if (run/"types.jsonl").is_file():
        for l in (run/"types.jsonl").read_text(encoding="utf-8").splitlines():
            x=json.loads(l)
            if x.get("record")=="struct":types[_spelled(x["name"])]=(x["size"],frozenset(f["offset"] for f in x["fields"]))
    known={_spelled(k):v for k,v in t["structs"].items() if v[1]};out["structures"]={"true":len(known),"named":sum(k in types for k in known),"same_layout":sum(k in types and types[k][0]==v[0] and v[1]<=types[k][1] for k,v in known.items())}
    return out
def parameters(c):
    """Parameters in the head of the pseudo-C: the last group of brackets before the body."""
    head=c.partition("\n{")[0].rstrip();end=head.rfind(")");depth=angle=0;parts=0
    if end<0:return None
    for j in range(end,-1,-1):
        depth+=(head[j]==")")-(head[j]=="(");angle+=(head[j]==">")-(head[j]=="<")
        if depth==1 and not angle and head[j]==",":parts+=1
        if depth==0:inner=head[j+1:end].strip();return 0 if inner in ("","void") else parts+1

def _spelled(name):return re.sub(r"^\d+(?=[A-Za-z_])","",re.sub(r"[\s_]+","",name))
def outside(name):
    """One spelling for a function of another library: _ZdaPv, operator.delete[] and operator delete[](void*) are the same."""
    if name.startswith("_Z"):name=_plain(name)
    return name.partition("(")[0].replace("operator ","operator.").split("::")[-1]
@functools.lru_cache(None)
def _plain(name):return sh("c++filt",name).strip()
def demangled(fn):
    names=[n for n,_ in fn.values()];out=sh("c++filt","-p",input="\n".join(names)).splitlines();return {a:root(d) for (a,_),d in zip(fn.items(),out)}
def plain_name(label):
    """a::B::c(int) and a::B<x>::c → c, as Ghidra writes it."""
    depth=0;out=""
    for ch in label:
        depth-=ch==">";out+=ch if not depth and ch not in "<>" else "";depth+=ch=="<"
    return out.split("(")[0].split("::")[-1]
def query(run,t,name,b,scratch,word=None):
    """Ask the fixed questions, one search each, and see which needed functions are in the pack, and how many functions of the packs have their real name."""
    from reverseforge.evidence import load_packet
    from reverseforge.knowledge import add,pack
    from reverseforge.projects import init
    place=Path(tempfile.mkdtemp(dir=scratch))/"p";init(place,"bench","bench",authorized=True);shutil.copytree(run,place/"runs/one");at=time.perf_counter();add(place,place/"runs/one",authorized=True);took=time.perf_counter()-at
    label=demangled(t["functions"]);have=set(label.values());word=word or ("plain_text" if PLAN["builds"][b]["strip"] else "text");rows=[];spelled={};owner=_finder(t["functions"])
    for q in ASKED[name]:
        need={n for n in q["needed"] if n in have};at=time.perf_counter();r=pack(place,authorized=True,text=q[word]);slow=time.perf_counter()-at;got=set();names=[0,0,0]
        if r["status"]=="ready":
            for x in load_packet(place/r["packet"])["selected_functions"]:a=int(x["address"].split(":")[-1],16)-t["base"] if re.fullmatch(r"(?:\w+:)?[0-9a-f]+",x["address"]) else -1;o=owner(a);got.add(label[o] if o is not None else x["name"]);names[0 if o is None or re.match(r"FUN_|thunk_FUN_",x["name"]) else 1 if root(x["name"].split("::")[-1])==root(plain_name(label[o])) else 2]+=1
        rows.append({"id":q["id"],"needed":len(need),"hit":len(need&got),"selected":len(got),"bytes":r.get("bytes",0) if r["status"]=="ready" else 0,"seconds":round(slow,2),"names":dict(zip(("without","right","wrong"),names)),"missed":sorted(need-got)})
    total=lambda k:sum(x[k] for x in rows)
    return {"questions":len(rows),"complete":sum(x["hit"]==x["needed"] for x in rows),"recall":round(total("hit")/total("needed"),4),"precision":round(total("hit")/total("selected"),4) if total("selected") else None,"no_match":sum(not x["selected"] for x in rows),"mean_bytes":total("bytes")//len(rows),"estimated_tokens":total("bytes")//len(rows)//3,"import_seconds":round(took,2),"names":{k:sum(x["names"][k] for x in rows) for k in ("without","right","wrong")},"rows":rows}

# Names and operations that Ghidra writes into pseudo-C, after its own help pages. Nothing of the program is in here.
SUPPORT="""
typedef unsigned char undefined,undefined1,byte,uchar;typedef unsigned short undefined2,ushort,word;typedef unsigned int undefined4,uint,dword;typedef unsigned long undefined8,ulong,qword;typedef long long longlong;typedef unsigned long long ulonglong;typedef signed char sbyte;typedef long code();
#ifndef bool
#define bool _Bool
#endif
#ifndef true
#define true 1
#define false 0
#endif
typedef unsigned __int128 rf_u16;typedef struct {unsigned char b[3];} undefined3;typedef struct {unsigned char b[5];} undefined5;typedef struct {unsigned char b[6];} undefined6;typedef struct {unsigned char b[7];} undefined7;typedef rf_u16 undefined16;
#define CONCAT11(a,b) ((undefined2)(((undefined2)(undefined1)(a)<<8)|(undefined1)(b)))
#define CONCAT22(a,b) ((undefined4)(((undefined4)(undefined2)(a)<<16)|(undefined2)(b)))
#define CONCAT44(a,b) ((undefined8)(((undefined8)(undefined4)(a)<<32)|(undefined4)(b)))
#define CONCAT88(a,b) (((rf_u16)(undefined8)(a)<<64)|(undefined8)(b))
#define CONCAT31(a,b) ((undefined4)(((undefined4)(a)<<8)|(undefined1)(b)))
#define CONCAT71(a,b) ((undefined8)(((undefined8)(a)<<8)|(undefined1)(b)))
#define CONCAT62(a,b) ((undefined8)(((undefined8)(a)<<16)|(undefined2)(b)))
#define SUB41(x,n) ((undefined1)((undefined4)(x)>>((n)*8)))
#define SUB42(x,n) ((undefined2)((undefined4)(x)>>((n)*8)))
#define SUB81(x,n) ((undefined1)((undefined8)(x)>>((n)*8)))
#define SUB84(x,n) ((undefined4)((undefined8)(x)>>((n)*8)))
#define SUB168(x,n) ((undefined8)((rf_u16)(x)>>((n)*8)))
#define ZEXT14(x) ((undefined4)(undefined1)(x))
#define ZEXT18(x) ((undefined8)(undefined1)(x))
#define ZEXT48(x) ((undefined8)(undefined4)(x))
#define ZEXT816(x) ((rf_u16)(undefined8)(x))
#define SEXT48(x) ((long)(int)(x))
#define SEXT816(x) ((__int128)(long)(x))
#define CARRY4(a,b) ((undefined4)(a)+(undefined4)(b)<(undefined4)(a))
#define CARRY8(a,b) ((undefined8)(a)+(undefined8)(b)<(undefined8)(a))
#define SBORROW4(a,b) ({int rf_;__builtin_sub_overflow((int)(a),(int)(b),&rf_);})
#define SBORROW8(a,b) ({long rf_;__builtin_sub_overflow((long)(a),(long)(b),&rf_);})
#define SCARRY4(a,b) ({int rf_;__builtin_add_overflow((int)(a),(int)(b),&rf_);})
#define NAN(x) __builtin_isnan(x)
#define ABS(x) __builtin_fabs(x)
#define SQRT(x) __builtin_sqrt(x)
#define POPCOUNT(x) __builtin_popcountl(x)
#define builtin_memcpy __builtin_memcpy
#define builtin_strncpy __builtin_strncpy
"""
def places(src,file,flags):
    """{function: (first byte, start of the body, end)} in one source file, from clang."""
    tree=json.loads(sh("clang","-Xclang","-ast-dump=json","-fsyntax-only","-w",*flags,"-I",src,file));out={};here=None
    def spot(x):x=x.get("expansionLoc",x);return x.get("offset"),x.get("tokLen",1)
    for d in tree["inner"]:
        loc=d.get("loc",{});loc=loc.get("expansionLoc",loc);here=loc.get("file",here);body=[c for c in d.get("inner",[]) if c.get("kind")=="CompoundStmt"]
        if d.get("kind")=="FunctionDecl" and body and here==str(file):a,_=spot(d["range"]["begin"]);m,_=spot(body[0]["range"]["begin"]);z,n=spot(d["range"]["end"]);out[d["name"]]=(a,m,z+n)
    return out
def replaced(s,a,m,z,name,code,support=SUPPORT):
    """The file with a prototype in the place of the function, and the pseudo-C at the end under the same symbol. A lost const then does not count as an error."""
    head,sep,body=code.partition("{");head=re.sub(r"/\*.*?\*/","",head,flags=re.S).strip();new=re.sub(rf"\b{re.escape(name)}\b(?=\s*\()","rf_new_"+name,head,count=1)
    return s[:a]+s[a:m].rstrip()+b";\n"+s[z:]+(support+f'\n{new} __asm__("{name}");\n{new}\n{sep}{body}\n').encode()
def compiled(work,run,t,name,b,full):
    """Put the pseudo-C of one function in the place of the original, compile the file, link it and run the fixed cases. A trap in the same place tells whether the cases reach the function."""
    p,q=PLAN["programs"][name],PLAN["builds"][b];src=source(work,name);objs=full.parent.parent;files=[src/s for s in p["sources"]];flags=["-w",*p["flags"]];where={}
    with ThreadPoolExecutor(4) as pool:
        for f,found in zip(files,pool.map(lambda f:places(src,f,p["flags"]),files)):where.update({n:(f,v) for n,v in found.items()})
    code={t["functions"][a][0]:r for r in rows_of(run) if (a:=int(r["address"].split(":")[-1],16)-t["base"]) in t["functions"]} if t["base"] else {}
    names=[n for n in sorted(code) if n in where and int(hashlib.sha256(n.encode()).hexdigest(),16)%p["sample"]==0];others={f:[o for g in [*files,*([BENCH/"drivers"/p["driver"]] if p["driver"] else [])] if (o:=objs/(g.name+".o")).name!=f.name+".o"] for f in files}
    quiet=["setpriv","--reuid=65534","--regid=65534","--clear-groups"] if os.geteuid()==0 and shutil.which("setpriv") else []
    with tempfile.TemporaryDirectory(prefix="rf-bench-") as td:
        os.chmod(td,0o755);shutil.copytree(BENCH/"drivers",Path(td,"drivers"));os.chmod(Path(td,"drivers"),0o755);run_=[x.format(program="{program}",drivers=Path(td,"drivers")) for x in p["run"]]  # the cases run as a user without rights, who may not see the repository
        def go(exe):
            try:r=subprocess.run([*quiet,*(x.replace("{program}",str(exe)) for x in run_)],capture_output=True,timeout=20,cwd="/tmp");return r.returncode,r.stdout
            except subprocess.TimeoutExpired:return "timeout",b""
        def make(tag,file,body):
            c=Path(td,tag+".c");c.write_bytes(body);o,exe=c.with_suffix(".o"),c.with_suffix("")
            r=subprocess.run(["gcc","-c","-O1","-std=gnu11",*flags,"-I",src,c,"-o",o],capture_output=True,text=True)
            if r.returncode:return None,(re.findall(r"error: (.*)",r.stderr) or ["?"])[0]
            r=subprocess.run(["gcc",o,*others[file],*p["libraries"],"-o",exe],capture_output=True,text=True);o.unlink();return (exe,None) if not r.returncode else (None,"link: "+(re.findall(r"undefined reference to (.*)",r.stderr) or ["?"])[0])
        good=go(make("original",files[0],files[0].read_bytes())[0])
        if good[0] or good!=go(Path(td,"original")):raise SystemExit(f"{name}: the original does not pass its own cases")
        def one(n):
            f,(a,m,z)=where[n];s=f.read_bytes();row={"function":n}
            exe,why=make("x_"+n,f,replaced(s,a,m,z,n,code[n]["pseudo_c"]))
            if exe is None and "conflicting types for" in why and "code" in why:exe,why=make("x_"+n,f,replaced(s,a,m,z,n,code[n]["pseudo_c"],SUPPORT.replace("typedef long code();","")))  # zlib has a type of its own with this name
            row["compiled"]=exe is not None
            if exe:row["same"]=go(exe)==good;exe.unlink()
            else:row["why"]=re.sub(r"[‘’']","'",why)[:120];return row
            exe,why=make("t_"+n,f,s[:m]+b"{__builtin_trap();"+s[m+1:]);row["reached"]=exe is not None and go(exe)!=good
            if exe:exe.unlink()
            return row
        with ThreadPoolExecutor(4) as pool:rows=list(pool.map(one,names))
    ok=[r for r in rows if r["compiled"]];reached=[r for r in ok if r["reached"]];why=defaultdict(int)
    for r in rows:
        if "why" in r:why[re.sub(r"'[^']*'","'…'",r["why"])]+=1
    return {"functions":len(rows),"compiled":len(ok),"compiled_share":round(len(ok)/len(rows),4),"reached_by_cases":len(reached),"same_behavior":sum(r["same"] for r in reached),"same_share_of_reached":round(sum(r["same"] for r in reached)/len(reached),4) if reached else None,
            "why_not_compiled":dict(sorted(why.items(),key=lambda x:-x[1])[:12]),"rows":rows}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--programs",default=",".join(PLAN["programs"]));p.add_argument("--builds",default=",".join(PLAN["builds"]));p.add_argument("--stages",default="find,query,compile");p.add_argument("--out",type=Path);a=p.parse_args()
    work=a.work.resolve();stages=a.stages.split(",");todo=list(chosen(a.programs.split(","),a.builds.split(",")));made={x:build(work,*x) for x in todo}
    with ThreadPoolExecutor(2) as pool:
        # The first start creates Ghidra's settings folder, so it runs alone.
        first=[analyze(work,a.ghidra,made[todo[0]][0])];runs=dict(zip(todo,[*first,*pool.map(lambda x:analyze(work,a.ghidra,made[x][0]),todo[1:])]))
    from reverseforge import __version__
    from reverseforge.ghidra import ghidra_version
    out={"schema_version":1,"engine":__version__,"export":engine(),"ghidra":ghidra_version(a.ghidra),"compiler":sh("gcc","--version").splitlines()[0],"processors":os.cpu_count(),"note":"Two analyses ran at the same time. peak_mib is the largest single process.","results":{}}
    with tempfile.TemporaryDirectory(prefix="rf-bench-") as td:
        for name,b in todo:
            run,cost=runs[name,b];t=truth(made[name,b][1],"compiler" in PLAN["builds"][b]);r={"size":made[name,b][0].stat().st_size,"cost":cost}
            if "find" in stages:r["find"]=find(run,t)
            if "query" in stages and name in ASKED:r["query"]=query(run,t,name,b,td)
            if "compile" in stages and PLAN["programs"][name]["sample"] and not PLAN["builds"][b]["strip"]:r["compile"]=compiled(work,run,t,name,b,made[name,b][1])
            out["results"][f"{name} {b}"]=r;show(name,b,r)
    out["own_peak_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024
    if a.out:a.out.write_text(json.dumps(out,indent=1,sort_keys=True)+"\n")
    print("BENCH_MEASURED")
def show(name,b,r):
    pct=lambda x:"  -  " if x is None else f"{x*100:5.1f}";print(f"\n{name} {b}: {r['size']} bytes, {r['cost']}")
    if "find" in r:
        for k,v in r["find"].items():
            if isinstance(v,dict) and "recall" in v:print(f"  {k:20} recall {pct(v['recall'])}  precision {pct(v['precision'])}  ({v['hit']} of {v['true']}, {v['found']} found)")
            else:print(f"  {k:20} {v}")
    if "query" in r:print("  questions            ",{k:v for k,v in r["query"].items() if k!="rows"})
    if "compile" in r:print("  pseudo-C             ",{k:v for k,v in r["compile"].items() if k!="rows"})
    sys.stdout.flush()
if __name__=="__main__":main()
