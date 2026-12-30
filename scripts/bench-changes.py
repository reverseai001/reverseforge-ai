#!/usr/bin/env python3
"""Measure reverseforge/changes.py: does it call a function the same only when it is, and how much need not be read again?

The truth comes from the linker: the bytes of a function in the twin with names, and what each address in them stands for (a function, a variable, a text, the cases of a
switch), by name and content and not by place. The engine sees only the programs. Same requirements and work folder as bench-engine.py."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import bisect
import importlib.util
import json
import re
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
_s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");bench=importlib.util.module_from_spec(_s);_s.loader.exec_module(bench)
PAIRS=[("zlib old O2","zlib O2-stripped"),("lz4 old O2","lz4 O2-stripped"),("pugixml old O2","pugixml O2-stripped"),("lua O2","lua O2-stripped"),("lua O2","lua O2-bare"),("zlib O2","zlib O3-stripped"),("cjson O2","cjson O3-stripped")]

def meaning(path):
    """{start: (name, what the function is, without places)}."""
    from elftools.elf.elffile import ELFFile
    with open(path,"rb") as f:
        e=ELFFile(f);sections=[(s["sh_addr"],s["sh_addr"]+s["sh_size"],s.name,s.data() if s["sh_type"]!="SHT_NOBITS" else None) for s in e.iter_sections() if s["sh_flags"]&2 and s["sh_size"]]
        tab=e.get_section_by_name(".symtab");names={};fn={};obj={}
        for i,s in enumerate(tab.iter_symbols()):
            names[i]=s;kind=s["st_info"]["type"]
            if s["st_shndx"] in ("SHN_UNDEF","SHN_ABS") or not s["st_size"]:continue
            if kind=="STT_FUNC":fn[s["st_value"]]=(s.name,s["st_value"]+s["st_size"])
            elif kind=="STT_OBJECT":obj[s["st_value"]]=(s.name,s["st_value"]+s["st_size"])
        moved=defaultdict(dict)
        for r in e.iter_sections():
            if r.name.startswith(".rela.") and r.name not in (".rela.dyn",".rela.plt") and not r.name.startswith((".rela.debug",".rela.eh")):
                for x in r.iter_relocations():moved[r.name[5:]][x["r_offset"]]=x
    owner=bench._finder(fn);thing=bench._finder(obj)
    def raw(a,n):
        for lo,hi,_,d in sections:
            if lo<=a<hi and d is not None:return d[a-lo:min(hi,a+n)-lo]
        return None
    def section(a):return next((n for lo,hi,n,_ in sections if lo<=a<hi),"?")
    def stands(a,me):
        o=owner(a)
        if o is not None:return ("here",a-o) if o==me else ("function",bench.root(fn[o][0]),a-o)
        t=thing(a);where=section(a)
        if t is not None:return ("variable",bench.root(obj[t][0]),a-t,raw(t,obj[t][1]-t) if where==".rodata" and not any(t<=x<obj[t][1] for x in moved[where]) else None)
        if a in moved[where]:
            cases=[];b=a
            while (x:=moved[where].get(b)) is not None and (o:=owner(to:=names[x["r_info_sym"]]["st_value"]+x["r_addend"]-(b-a if x["r_info_type"]==2 else 0)))==me:cases.append(to-o);b+=4 if x["r_info_type"]==2 else 8
            return ("cases",tuple(cases))
        if where!=".rodata":return ("place",where,a if where in (".text",".plt") else None)
        d=raw(a,4096) or b"";text=d.partition(b"\0")[0];return ("text",text) if len(text)>1 and all(9<=c<127 for c in text) else ("number",d[:8])
    out={}
    for a,(n,end) in fn.items():
        if section(a)!=".text" or n in bench.RUNTIME:continue
        body=bytearray(raw(a,end-a));refs=[];rel=moved[".text"]
        for b in _inside(sorted(rel),a,end) if rel else ():
            x=rel[b];s=names[x["r_info_sym"]];kind=x["r_info_type"];wide=8 if kind==1 else 4;tail=0
            body[b-a:b-a+wide]=bytes(wide)
            if s["st_shndx"]=="SHN_UNDEF":refs.append((b-a,"outside",s.name.split("@")[0]));continue
            if kind in (9,41,42):to=s["st_value"]
            elif kind in (2,4):to=s["st_value"]+x["r_addend"]+4
            else:to=s["st_value"]+x["r_addend"]
            refs.append((b-a,*stands(to,a)))
        out[a]=(n,(bytes(body),tuple(refs)))
    return out
_SORTED={}
def _inside(keys,a,b):return keys[bisect.bisect_left(keys,a):bisect.bisect_left(keys,b)]

def _empty(v):
    """The same meaning, with an empty text for every constant that starts with zero. The linker does not say which of them are texts, so what follows the zero may not belong to it."""
    return v[0],tuple((*x[:1],"zero") if x[1:2]==("number",) and x[2][:1]==b"\0" else x for x in v[1])
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--only",default="");p.add_argument("--out",type=Path);p.add_argument("--show",action="store_true");a=p.parse_args()
    from reverseforge import changes,detail,match
    work=a.work.resolve();todo=[x for x in PAIRS if a.only in " ".join(x)];made={};out={}
    for side in dict.fromkeys(s for x in todo for s in x):name,*old,b=side.split();made[side]=bench.build(work,name,b,bench.PLAN["older"][name] if old else None)
    with ThreadPoolExecutor(2) as pool:runs=dict(zip(made,pool.map(lambda s:bench.analyze(work,a.ghidra,made[s][0])[0],made)))
    for x,y in todo:
        A,B=meaning(made[x][1]),meaning(made[y][1]);d=[detail.Detail(runs[s]) for s in (x,y)];at=time.monotonic();r=changes.compared(runs[x],runs[y],d,authorized=True);took=time.monotonic()-at
        named=defaultdict(list);[named[n].append(v) for n,v in A.values()];base=0x100000;tally=Counter();bad=[];open_=[];read=[0,0];why=Counter()
        for j,(state,reason) in r["state"].items():
            f=r["b"][j];real=B.get(f["offset"]-base);size=len(f["row"]["pseudo_c"]) if "row" in f else 0
            if real is None:continue
            n,v=real;pair=A.get(r["a"][r["pairs"][j][0]]["offset"]-base) if j in r["pairs"] else None;same=v in named.get(n,()) or bool(pair and state=="same" and pair[1]==v)  # the compiler names a function after another one, and that name can change
            if state=="same" and not same and pair and _empty(pair[1])==_empty(v):tally["open"]+=1;open_.append(n);continue
            tally[state,"same" if same else "changed" if n in named else "new"]+=1
            if state=="same" and r["a"][r["pairs"][j][0]]["offset"]-base in A and A[r["a"][r["pairs"][j][0]]["offset"]-base][0]!=n:tally["paired with another name"]+=1
            if state=="same" and not same:bad.append([n,A.get(r["a"][r["pairs"][j][0]]["offset"]-base,("not in the symbols",))[0]])
            if state!="same" and same:why[reason or state]+=1
        rows={q["address"]:len(q["pseudo_c"]) for q in bench.rows_of(runs[y])};own=[j for j in r["state"]];total=sum(rows[r["b"][j]["address"]] for j in own);left=sum(rows[r["b"][j]["address"]] for j in own if r["state"][j][0]!="same")
        right=tally["same","same"];said=sum(v for k,v in tally.items() if k[0]=="same" and type(k) is tuple);true=sum(v for k,v in tally.items() if type(k) is tuple and k[1]=="same")
        row={"functions":sum(v for k,v in tally.items() if type(k) is tuple),"really_same":true,"said_same":said,"right":right,"wrongly_same":said-right,"same_but_for_what_follows_a_zero":open_,"same_under_another_name":tally["paired with another name"],"found_share":round(right/true,4) if true else None,"why_not_told_as_same":dict(why.most_common()),"text_of_all":total,"text_to_read":left,"seconds":round(took,1),"wrong":bad[:40]};out[f"{x} -> {y}"]=row
        print(f"{x:16}-> {y:20} same {right:4} of {true:4}  wrongly same {said-right:3}  open {len(open_):3}  text {total//1000:5} kB -> {left//1000:5} kB  {took:.1f} s  missed: {dict(why.most_common(4))}",flush=True)
        if a.show:print("   ",bad[:12])
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"export":bench.engine(),"pairs":out},indent=1,sort_keys=True)+"\n")
    print("CHANGES_MEASURED")
if __name__=="__main__":main()
