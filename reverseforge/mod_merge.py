"""The same settings file in several mods: which fields each one changes, where they disagree, and a merged file.

JSON and INI (also .cfg). With the original file, a change can be told from what a mod only carried along. Without it, a field that is missing in one mod is
unknown: left out, or added by the other. Two mods that give one field different values are a conflict, and only a person decides it. The last one never wins by itself.
What is written is read again and compared field by field. That a game accepts the file is not shown here."""
import json
import re
from decimal import Decimal,InvalidOperation
from pathlib import Path
from .evidence import digest_bytes,is_link,read_bounded

MOST_BYTES=4*1024*1024;MOST_MODS=8;MOST_DEEP=40;MOST_SHOWN=300
KINDS={".json":"json",".ini":"ini",".cfg":"ini",".conf":"ini"}
_KEYS=("id","Id","ID","name","Name","key","Key","EditorID")

class _Gone:
    def __repr__(self):return "(not there)"
GONE=_Gone()
UNKNOWN=object()  # there is no original to look at

class Num(str):
    """A number as it is written, so that 1.10 stays 1.10."""
class Records(dict):
    """A list whose entries have an ID of their own: {(field, ID): entry}, in order."""

def _same(a,b):
    if isinstance(a,Num) and isinstance(b,Num):
        try:return Decimal(a)==Decimal(b)
        except InvalidOperation:return str(a)==str(b)
    if type(a) is not type(b):return False
    if isinstance(a,dict):return a.keys()==b.keys() and all(_same(a[k],b[k]) for k in a) and (not isinstance(a,Records) or list(a)==list(b))
    if isinstance(a,(list,tuple)):return len(a)==len(b) and all(map(_same,a,b))
    return a==b

# ---- JSON
def _pairs(rows):
    out={}
    for k,v in rows:
        if k in out:raise ValueError(f"the name {k[:60]!r} stands twice in one object")
        out[k]=v
    return out
def _never(x):raise ValueError(f"{x} is no JSON")
def _records(v,deep=0):
    """Lists of objects with an ID each become Records, all the way down."""
    if deep>MOST_DEEP:raise ValueError("the file is nested too deeply")
    if isinstance(v,dict):return {k:_records(x,deep+1) for k,x in v.items()}
    if not isinstance(v,list):return v
    v=[_records(x,deep+1) for x in v]
    if v and all(type(x) is dict for x in v):
        for k in _KEYS:
            ids=[x.get(k) for x in v]
            if all(isinstance(i,str) and i for i in ids) and len({(type(i),str(i)) for i in ids})==len(ids):return Records({(k,i):x for i,x in zip(ids,v)})
    return v
def _json(raw):
    bom=raw.startswith(b"\xef\xbb\xbf")
    try:text=raw[3 if bom else 0:].decode("utf-8")
    except UnicodeDecodeError:raise ValueError("the file is not UTF-8") from None
    try:tree=json.loads(text,object_pairs_hook=_pairs,parse_int=Num,parse_float=Num,parse_constant=_never)
    except json.JSONDecodeError as e:raise ValueError(f"no plain JSON (comments and extra commas are not read): {e.msg}, line {e.lineno}") from None
    except RecursionError:raise ValueError("the file is nested too deeply") from None
    return _records(tree),{"bom":bom,"text":text}
def _dump(v,indent,at=0):
    if isinstance(v,Num):return str(v)
    if v is None or isinstance(v,(bool,str)):return json.dumps(v,ensure_ascii=False)
    items=[json.dumps(k,ensure_ascii=False)+(": " if indent is not None else ":")+_dump(x,indent,at+1) for k,x in v.items()] if isinstance(v,dict) and not isinstance(v,Records) else [_dump(x,indent,at+1) for x in (v.values() if isinstance(v,Records) else v)]
    a,b="{}" if isinstance(v,dict) and not isinstance(v,Records) else "[]"
    if not items:return a+b
    if indent is None:return a+",".join(items)+b
    return a+"\n"+",\n".join(indent*(at+1)+x for x in items)+"\n"+indent*at+b
def _json_write(tree,like):
    text=like["text"];m=re.search(r"[\[{]\r?\n([ \t]+)\S",text);out=_dump(tree,m[1] if m else None if "\n" not in text.strip() else "  ")+("\n" if text.endswith("\n") else "")
    return (b"\xef\xbb\xbf" if like["bom"] else b"")+(out.replace("\n","\r\n") if "\r\n" in text else out).encode()

# ---- INI: sections, names and values. A name that stands several times, as the lists of Unreal do, is one field with all its values.
_LINE=re.compile(r"\s*(?:\[(?P<s>[^\]\r\n]*)\]\s*(?:[;#].*)?|(?P<k>[^=\r\n;#\[][^=\r\n]*?)(?P<e>\s*=[ \t]*)(?P<v>[^\r\n]*?)\s*)$")
def _ini(raw):
    for bom,code in ((b"\xef\xbb\xbf","utf-8"),(b"\xff\xfe","utf-16-le"),(b"\xfe\xff","utf-16-be")):
        if raw.startswith(bom):break
    else:bom,code=b"","utf-8"
    try:text=raw[len(bom):].decode(code)
    except UnicodeDecodeError:
        if bom:raise ValueError("the file has damaged text") from None
        code="latin-1";text=raw.decode(code)  # an older code page: every byte comes back as it was
    if "\0" in text:raise ValueError("this is no text file")
    lines=re.split(r"(?<=\n)",text);lines=lines[:-1] if lines and not lines[-1] else lines;tree={"":{}};shown={"":{}};here="";names={"":""};rows=[]
    for n,line in enumerate(lines):
        bare=line.strip()
        if not bare or bare[0] in ";#" or bare.startswith("//"):continue
        m=_LINE.match(line.rstrip("\r\n"))
        if m is None:raise ValueError(f"line {n+1} is no section, no field and no comment")
        if m["s"] is not None:
            here=m["s"].strip().casefold()
            if names.setdefault(here,m["s"].strip())!=m["s"].strip():raise ValueError(f"the section {m['s'][:60]!r} is written in two ways")
            tree.setdefault(here,{});shown.setdefault(here,{});rows.append((n,here,None));continue
        k=m["k"].strip()
        if shown[here].setdefault(k.casefold(),k)!=k:raise ValueError(f"the name {k[:60]!r} is written in two ways")
        tree[here][k.casefold()]=(*tree[here].get(k.casefold(),()),m["v"]);rows.append((n,here,k.casefold()))
    if not tree[""]:del tree[""]
    return tree,{"bom":bom,"code":code,"lines":lines,"rows":rows,"names":names,"shown":shown}
def _ini_write(tree,like,others):
    lines=list(like["lines"]);end="\r\n" if any(l.endswith("\r\n") for l in lines) else "\n";was,_=_ini(like["bom"]+"".join(lines).encode(like["code"]));last={};drop=set();first={}
    name=lambda s,k=None:next((x["names"][s] if k is None else x["shown"][s][k] for x in (like,*others) if (s in x["names"] if k is None else k in x["shown"].get(s,{}))),k or s)
    for n,s,k in like["rows"]:
        last[s]=n;now=tree.get(s,GONE)
        if now is GONE:drop.add(n);continue
        if k is None:continue
        v=now.get(k,GONE)
        if v is GONE or not _same(v,was[s][k]):
            drop.add(n)
            if v is not GONE and (s,k) not in first:m=_LINE.match(lines[n].rstrip("\r\n"));first[s,k]=n;lines[n]="".join(m.group(0)[:m.start("k")]+m["k"]+m["e"]+x+end for x in v)
    drop-=set(first.values())
    if lines and not lines[-1].endswith("\n"):lines[-1]+=end
    more={s:[name(s,k)+" = "+x+end for k,v in now.items() if k not in was.get(s,{}) for x in v] for s,now in tree.items()};out=[]
    if "" in more and "" not in last:out+=more.pop("")
    for n,line in enumerate(lines):
        if n not in drop:out.append(line)
        for s,at in last.items():
            if at==n and s in more:out+=more.pop(s)
    for s,rows in more.items():
        if s not in was:out+=[end if out else "",f"[{name(s)}]{end}",*rows]
    text="".join(out)
    try:return like["bom"]+text.encode(like["code"])
    except UnicodeEncodeError:raise ValueError("A value has letters that the text form of the original file cannot hold") from None

# ---- merge
def _part(k):
    k=f"[{k[0]}={k[1]}]" if isinstance(k,tuple) else str(k);return k.replace("~","~0").replace("/","~1")
def _path(p):return "/"+"/".join(map(_part,p))
def _show(v):
    if v is GONE:return None
    text=" | ".join(v) if isinstance(v,tuple) else str(v) if isinstance(v,Num) else _dump(v,None);return text if len(text)<=200 else text[:197]+"..."
def _maps(values):return all(type(v) is type(values[0]) and isinstance(v,dict) for v in values) and (type(values[0]) is not Records or len({k[0] for v in values for k in v})<=1)
def _keys(sides):
    """All names, in the order of the first side; a new one comes after the one that stands before it in its own file."""
    out=list(sides[0])
    for s in sides[1:]:
        before=None
        for k in s:
            if k not in out:
                at=out.index(before)+1 if before is not None else 0
                while at<len(out) and out[at] not in s:at+=1
                out.insert(at,k)
            before=k
    return out
def _merge(base,mods,choices,path,out,shown=None):
    """The merged value of one place. mods: {mod: value}. out collects changes, conflicts and what cannot be known."""
    known=base is not UNKNOWN;at=_path(path);name=shown(path) if shown else at
    if known:changed={m:v for m,v in mods.items() if not _same(v,base)}
    else:changed=dict(mods)
    if not changed:return base
    values=list(changed.values());have=[v for v in values if v is not GONE];alike=all(_same(v,values[0]) for v in values[1:])
    deep=[*have,*([base] if known and base is not GONE else [])]
    if have and len(have)==len(values) and _maps(deep) and at not in choices and not (alike and base is GONE):
        everyone={m:v for m,v in mods.items() if v is not GONE};first=base if known and base is not GONE else next(iter(everyone.values()));kind=type(have[0]);result=kind()
        for k in _keys([first,*everyone.values()]):
            old=UNKNOWN if not known else base.get(k,GONE) if base is not GONE else GONE;v=_merge(old,{m:x.get(k,GONE) for m,x in everyone.items()},choices,(*path,k),out,shown)
            if v is not GONE:result[k]=v
        if kind is Records and any([k for k in x if k in first]!=[k for k in first if k in x] for x in everyone.values()):out["unknown"].append({"field":name,"value":"the entries stand in another order; the order of the first file is kept","in":list(everyone),"not_in":[]})
        return result
    if known and alike:out["changes"].append({"field":name,"was":_show(base),"now":_show(values[0]),"by":list(changed)});return values[0]
    if not known and alike:return values[0]
    if not known and have and all(_same(v,have[0]) for v in have[1:]) and at not in choices:
        out["unknown"].append({"field":name,"value":_show(have[0]),"in":[m for m,v in mods.items() if v is not GONE],"not_in":[m for m,v in mods.items() if v is GONE]});return have[0]
    row={"field":name,**({"original":_show(base)} if known else {}),"values":{m:_show(v) for m,v in changed.items()}};pick=choices.get(at)
    if pick is not None:
        if pick not in mods and not (pick=="original" and known):raise ValueError(f"{pick[:60]} has no value for {name[:120]}")
        out["used"].add(at);v=mods[pick] if pick in mods else base;out["decided"].append({**row,"chosen":pick});return v
    out["conflicts"].append(row);return have[0] if have else GONE

def compare(files,base=None,choices=None,kind=None):
    """files: {name of the mod: bytes}. choices: {field: name of the mod, or "original"}. (report, merged bytes or None)."""
    if not 2<=len(files)<=MOST_MODS or not all(isinstance(m,str) and 0<len(m)<=120 and m!="original" for m in files):raise ValueError(f"Give the file of 2 to {MOST_MODS} mods, each with a name of its own")
    if any(len(x)>MOST_BYTES for x in (*files.values(),base or b"")):raise ValueError(f"A file is larger than {MOST_BYTES>>20} MB")
    if kind not in ("json","ini"):raise ValueError("Only JSON and INI files can be read field by field")
    read={"json":_json,"ini":_ini}[kind];trees={};like={}
    for m,raw in [*([(None,base)] if base is not None else []),*files.items()]:
        try:trees[m],like[m]=read(raw)
        except ValueError as e:raise ValueError(f"{'The original file' if m is None else m} cannot be read field by field: {e}") from None
    original=trees.pop(None,UNKNOWN);ways=list(like.values());shown=None
    if kind=="ini":
        def shown(path):
            s=path[0] if path else "";out=[next((x["names"][s] for x in ways if s in x["names"]),s)] if path else []
            if len(path)>1:out.append(next((x["shown"][s][path[1]] for x in ways if path[1] in x["shown"].get(s,{})),path[1]))
            return _path(out)
    fold=(lambda x:x.casefold()) if kind=="ini" else (lambda x:x);wanted={fold(k):v for k,v in (choices or {}).items()};out={"changes":[],"conflicts":[],"decided":[],"unknown":[],"used":set()};tree=_merge(original,trees,wanted,(),out,shown)
    if unused:=sorted(set(wanted)-out["used"]):raise ValueError("There is nothing to decide at "+", ".join(x[:80] for x in unused[:5]))
    first=like[None] if None in like else next(iter(like.values()));merged=None
    if not out["conflicts"] and tree is not GONE:
        merged=_json_write(tree,first) if kind=="json" else _ini_write(tree,first,ways)
        again=read(merged)[0]
        if not _same(_plain(again),_plain(tree)):raise ValueError("The merged file does not read back as it was meant; nothing was written")
    report={"status":"conflicts" if out["conflicts"] else "merged" if out["changes"] or out["decided"] or out["unknown"] else "same","kind":kind,"with_original":original is not UNKNOWN,"mods":list(files),
        **{f"{k}_count":len(out[k]) for k in ("changes","conflicts","unknown")},**{k:out[k][:MOST_SHOWN] for k in ("changes","conflicts","decided","unknown")},
        "inputs":{**({"original":digest_bytes(base)} if base is not None else {}),**{m:digest_bytes(x) for m,x in files.items()}},**({"merged_sha256":digest_bytes(merged)} if merged is not None else {}),
        "scope":"Fields and values in the files only."+("" if original is not UNKNOWN else " Without the original file nobody can tell whether a mod removed a field or never had it; such fields are kept and listed as unknown.")+" No game was run, and a merged file is not proof that the mods work together."}
    return report,merged
def _plain(v):
    """Without empty sections, which an INI file may lose or keep."""
    return {k:x for k,x in v.items() if x!={}} if type(v) is dict and all(isinstance(x,dict) and all(isinstance(y,tuple) for y in x.values()) for x in v.values()) else v

def merge(files,*,base=None,choices=None,output=None,authorized):
    """files: {name of the mod: path}. Writes a new file only when nothing is left to decide."""
    if not authorized:raise ValueError("Explicit authorization required")
    paths=[Path(p) for p in (*files.values(),*([base] if base else []))];kinds={KINDS.get(p.suffix.lower()) for p in paths}
    if any(is_link(p) or not p.is_file() for p in paths):raise ValueError("Expected ordinary files")
    if len(kinds)!=1 or None in kinds:raise ValueError("Only JSON and INI files (.json, .ini, .cfg, .conf) can be read field by field, all of the same kind")
    get=lambda p:read_bounded(Path(p),MOST_BYTES);report,merged=compare({m:get(p) for m,p in files.items()},get(base) if base else None,choices,kinds.pop())
    if output is not None and merged is not None:
        output=Path(output)
        if output.exists() or is_link(output):raise ValueError("Choose a new file for the result; nothing is overwritten")
        with output.open("xb") as f:f.write(merged)
        report["written"]=str(output)
    return report
