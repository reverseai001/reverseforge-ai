"""One step that a person does outside of the queue, on another computer: written down before, checked after.

The packet names the files by hash, the tool with its official page, the next step, how to see that it worked and how to undo it. No file lies in it, and no
folder of a computer. On the other computer `check` compares the files with the packet and writes an answer; `back` keeps this answer in the project.
Only then a step that waits for it can be made. Nothing here runs a tool, and that it worked is what the person says, never a proof."""
import json
import re
from datetime import date
from pathlib import Path
from . import stores
from .artifacts import _inside,_load
from .evidence import digest_object,is_link,load_object
from .largefiles import stream_hash
from .projects import _lock,_root,_text,status

PLACE="private/handover";MIB=1<<20;MOST=200;MOST_OUT=2000
_ID=re.compile(r"H-[0-9a-f]{16}");_SHA=re.compile(r"[0-9a-f]{64}");_PAGE=re.compile(r"https://[A-Za-z0-9.-]+(?:/[^\s<>\"\\]*)?");_NAME=re.compile(r"[^\x00-\x1f\\/:*?\"<>|]{1,200}")
_PATH=re.compile(r"(?:^|[\s\"'(=])(?:[A-Za-z]:[\\/]|\\\\\w|/(?:home|Users|root|mnt|media)/|~[\\/])")  # a folder of one computer tells who uses it, and is wrong on the other one
TEXTS={"next":500,"good":1000,"undo":1000}

def _say(v,most):
    v=_text(v,most)
    if _PATH.search(v):raise ValueError("Do not name a folder of one computer in the packet. Say instead which folder is meant")
    return v
def _name(v):
    if not isinstance(v,str) or not _NAME.fullmatch(v) or v in (".",".."):raise ValueError("Invalid file name")
    return v
def _packet(d):
    """A packet is data from another computer: every field is checked, and its id has to fit."""
    if set(d)!={"schema_version","kind","id","project","made","after","tool","inputs","expect",*TEXTS} or d["schema_version"]!=1 or d["kind"]!="handover":raise ValueError("This is not a handover packet")
    for k,n in TEXTS.items():_say(d[k],n)
    t=d["tool"]
    if not isinstance(t,dict) or set(t)!={"name","version","page"} or not isinstance(t["page"],str) or len(t["page"])>300 or not _PAGE.fullmatch(t["page"]):raise ValueError("The tool needs a name, a version and its official page (https)")
    _say(t["name"],100);_say(t["version"],100)
    if not isinstance(d["inputs"],list) or not 0<len(d["inputs"])<=MOST or not isinstance(d["expect"],list) or not 0<len(d["expect"])<=MOST:raise ValueError(f"A step needs 1 to {MOST} files to begin with and 1 to {MOST} expected files")
    for r in d["inputs"]:
        if not isinstance(r,dict) or set(r)!={"name","size","sha256"} or type(r["size"]) is not int or r["size"]<0 or not isinstance(r["sha256"],str) or not _SHA.fullmatch(r["sha256"]):raise ValueError("Invalid file in the packet")
        _name(r["name"])
    names=[r["name"].casefold() for r in d["inputs"]];[_name(x) for x in d["expect"]]
    if len(set(names))!=len(names):raise ValueError("Two files of a step have the same name")
    if not isinstance(d["project"],str) or not 0<len(d["project"])<=80 or not isinstance(d["made"],str) or not re.fullmatch(r"\d{4}-\d\d-\d\d",d["made"]) or d["after"] is not None and not (isinstance(d["after"],str) and _ID.fullmatch(d["after"])):raise ValueError("Invalid packet")
    if d["id"]!="H-"+digest_object({k:v for k,v in d.items() if k!="id"})[:16]:raise ValueError("The packet was changed after it was made")
    return d
def _at(root,ident,answer=False):
    if not isinstance(ident,str) or not _ID.fullmatch(ident):raise ValueError("Invalid id of a handover")
    return _inside(root,f"{PLACE}/{ident}{'.back' if answer else ''}.json")[1]
def _get(root,ident):
    p=_at(root,ident)
    if not p.is_file():raise ValueError("This project has no such handover")
    return _packet(load_object(p,MIB))
def _state(root,ident):
    p=_at(root,ident,True)
    return load_object(p,4*MIB)["state"] if p.is_file() else "open"

def make(root,files,*,next,tool,version,page,expect,good,undo,after=None,authorized):
    """Write down one step for imported files (ids). after: the step that has to be back and to have worked first."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);rows={r["id"]:r for r in _load(root)["items"]}
    if bad:=[f for f in files if f not in rows]:raise ValueError("Not imported in this project: "+", ".join(bad[:5]))
    if after is not None:
        _get(root,after);s=_state(root,after)
        if s!="worked":raise ValueError(f"The step before this one is not finished: {s}")
    d={"schema_version":1,"kind":"handover","project":status(root)["project_id"],"made":date.today().isoformat(),"after":after,"next":next,"good":good,"undo":undo,"tool":{"name":tool,"version":version,"page":page},
       "inputs":[{"name":Path(rows[f]["path"]).name,"size":rows[f]["size"],"sha256":rows[f]["sha256"]} for f in dict.fromkeys(files)],"expect":list(dict.fromkeys(expect))}
    d=_packet({**d,"id":"H-"+digest_object(d)[:16]});p=_at(root,d["id"])
    with _lock(root):stores._make(root,p.parent);stores._write(root,p,d)
    return {"status":"made","id":d["id"],"packet":p.relative_to(root).as_posix(),"files":len(d["inputs"])}
def page(d):
    """The packet as a page for the person who does the step."""
    t=d["tool"];line=lambda r:f"| {r['name'].replace('|','/')} | {r['size']} | `{r['sha256']}` |"
    return "\n".join([f"# Passo {d['id']}","",f"**O que fazer:** {d['next']}","",f"**Ferramenta:** {t['name']}, versão {t['version']}, da página oficial: {t['page']}","",
        "**Pastas:** ponha os arquivos abaixo em uma pasta de entrada, sozinhos, e use outra pasta, vazia, para a saída. Trabalhe em cópias.","","| Arquivo de entrada | Bytes | SHA-256 |","| --- | --- | --- |",*map(line,d["inputs"]),"",
        "**Deve aparecer na saída:** "+", ".join(d["expect"]),"",f"**Deu certo se:** {d['good']}","",f"**Para desfazer:** {d['undo']}","",
        "**No fim**, escreva a resposta e leve só ela de volta. Ela tem nomes e hashes, nenhum arquivo:","","```",f"reverseforge handover-check {d['id']}.json PASTA_DE_ENTRADA PASTA_DE_SAIDA --worked yes --out {d['id']}.back.json","```","",
        "Use `--worked no --note \"o que aconteceu\"` se não deu certo.",""])
def _hashes(folder,most):
    folder=Path(folder)
    if is_link(folder) or not folder.is_dir():raise ValueError("Expected a real folder")
    out=[]
    for p in sorted(folder.rglob("*")):
        if is_link(p):raise ValueError("Links are not followed: "+p.name)
        if p.is_file():
            if len(out)>=most:raise ValueError(f"More than {most} files in this folder")
            out.append({"name":p.relative_to(folder).as_posix(),**stream_hash(p)})
    return out
def check(packet,given,made,*,worked,note=None):
    """On the computer where the step was done: are the files the ones of the packet, and is there what was expected?"""
    d=_packet(load_object(Path(packet),MIB))
    if type(worked) is not bool or not worked and note is None:raise ValueError("Say whether it worked, and what happened if it did not")
    if Path(given).resolve()==Path(made).resolve():raise ValueError("The folder of the result has to be another one than the folder of the files")
    have={r["name"].casefold():r for r in _hashes(given,MOST_OUT)};out=_hashes(made,MOST_OUT)
    wrong=[{"name":r["name"],"what":"missing" if r["name"].casefold() not in have else "changed"} for r in d["inputs"] if have.get(r["name"].casefold(),{}).get("sha256")!=r["sha256"]]
    there={r["name"].rsplit("/",1)[-1].casefold() for r in out if r["size"]};missing=[x for x in d["expect"] if x.casefold() not in there]
    return _answer({"schema_version":1,"kind":"handover-answer","id":d["id"],"day":date.today().isoformat(),"worked":worked,"note":None if note is None else _say(note,1000),"inputs_wrong":wrong,"missing":missing,"outputs":out,"state":_judge(worked,wrong,missing)},d)
def _judge(worked,wrong,missing):return "other_files" if wrong else "failed" if not worked else "incomplete" if missing else "worked"
def _answer(a,d):
    """An answer too comes from another computer. What it concludes is worked out again from what it lists."""
    if set(a)!={"schema_version","kind","id","day","worked","note","inputs_wrong","missing","outputs","state"} or a["schema_version"]!=1 or a["kind"]!="handover-answer" or a["id"]!=d["id"]:raise ValueError("This is not an answer to this handover")
    rows,wrong,names=a["outputs"],a["inputs_wrong"],[r["name"] for r in d["inputs"]]
    if type(a["worked"]) is not bool or not isinstance(a["day"],str) or not re.fullmatch(r"\d{4}-\d\d-\d\d",a["day"]) or not isinstance(rows,list) or len(rows)>MOST_OUT or not isinstance(wrong,list) or any(not isinstance(x,dict) or set(x)!={"name","what"} or x["name"] not in names or x["what"] not in ("missing","changed") for x in wrong):raise ValueError("Invalid answer")
    if a["note"] is not None:_say(a["note"],1000)
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"name","size","sha256"} or type(r["size"]) is not int or r["size"]<0 or not isinstance(r["sha256"],str) or not _SHA.fullmatch(r["sha256"]) or not isinstance(r["name"],str) or len(r["name"])>500:raise ValueError("Invalid file in the answer")
        for part in r["name"].split("/"):_name(part)
    there={r["name"].rsplit("/",1)[-1].casefold() for r in rows if r["size"]};missing=[x for x in d["expect"] if x.casefold() not in there]
    if a["missing"]!=missing or a["state"]!=_judge(a["worked"],wrong,missing):raise ValueError("The answer does not fit what it lists")
    return a
def back(root,answer,*,authorized):
    """Keep the answer in the project. One that did not work can be followed by a newer one; one that worked stays."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);a=load_object(Path(answer),4*MIB);d=_get(root,a.get("id"));_answer(a,d);p=_at(root,d["id"],True)
    with _lock(root):
        old=load_object(p,4*MIB) if p.is_file() else None
        if old and old["state"]=="worked" and old!=a:raise ValueError("This step has an answer that worked already. Nothing was changed")
        stores._write(root,p,a)
    return {"status":"kept","id":d["id"],"state":a["state"],"outputs":len(a["outputs"]),"missing":a["missing"],"inputs_wrong":a["inputs_wrong"],"said_by":"the person who did it"}
def listing(root):
    root=_root(root);folder=_inside(root,PLACE)[1];out=[]
    for p in sorted(folder.glob("H-*.json")) if folder.is_dir() else ():
        if _ID.fullmatch(p.stem):d=_get(root,p.stem);out.append({"id":d["id"],"made":d["made"],"next":d["next"],"tool":d["tool"]["name"],"after":d["after"],"state":_state(root,p.stem)})
    return sorted(out,key=lambda r:(r["made"],r["id"]))
def show(root,ident):
    root=_root(root);d=_get(root,ident);p=_at(root,ident,True);return {**d,"state":_state(root,ident),**({"answer":load_object(p,4*MIB)} if p.is_file() else {})}
