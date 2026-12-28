"""Symbols and identity from a PDB file, optionally tied to the program it was built with."""
from pathlib import Path
from .largefiles import stream_hash
from .pdb_reader import codeview_identity,is_pdb
from .type_layout import Session

KINDS=("function","data","public")

def _open(path,pdb):
    s=Session(path,pdb)
    if s.types.d.format!="PDB":raise ValueError("Give a PDB file, or a program with --pdb")
    return s

def info(path,*,authorized,pdb=None):
    """What a program or PDB says about itself. A program alone only names the PDB it needs."""
    if not authorized:raise ValueError("Explicit permission required")
    path=Path(path);base={"schema_version":1,"kind":"pdb-info"}
    if pdb is None and not is_pdb(path):
        wanted=codeview_identity(path);return {**base,"input":stream_hash(path),"separate_pdb":wanted,"status":"needs_pdb" if wanted else "no_pdb_recorded","scope":"Identity stored in the PE file. Use the PDB with the same GUID and age."}
    with _open(path,pdb) as s:
        d=s.types.d;tags=[e.tag for e in d.entries.values() if e.offset[0]=="tpi" and not e.get("declaration")]
        return {**base,"input":s.input,**s.extra,"abi":d.abi,"status":"matched" if pdb is not None else "read","modules":len(d.modules),"module_names":[m[0].replace("\\","/").rsplit("/",1)[-1][:200] for m in d.modules[:200]],
                "sections":[{"name":n.rstrip(b"\0").decode("latin-1"),"rva":at,"size_bytes":size} for n,size,at in d.sections],"records":sum(t in ("class","structure","union") for t in tags),"enums":tags.count("enum"),"stripped":bool(d.flags&2),
                "scope":"Container and identity data. A matching GUID and age means the linker produced both files together, not that the PDB is complete."}

def symbols(path,*,authorized,pdb=None,contains=None,kind=None,limit=500):
    if not authorized:raise ValueError("Explicit permission required")
    if type(limit) is not int or not 1<=limit<=5000 or kind is not None and kind not in KINDS:raise ValueError("Use a limit from 1 to 5000 and a known kind")
    with _open(path,pdb) as s:
        t=s.types;d=t.d;found={}
        for r in d.symbols():
            if kind and r["kind"]!=kind or contains and contains.casefold() not in r["name"].casefold():continue
            key=(r["kind"],r["name"],r["rva"])
            # Global data is listed both in the shared stream and in its module; keep the one that names the module.
            if key not in found or r["module"] and not found[key]["module"]:found[key]=r
            if len(found)>5_000_000:raise ValueError("PDB symbol cap")
        rows=sorted(found.values(),key=lambda r:(r["rva"] is None,r["rva"] or 0,r["kind"],r["name"]));total=len(rows);out=[]
        for r in rows[:limit]:
            index=r.pop("type_index");e=d.entry(index) if index else None;r["name"]=r["name"][:1000]
            out.append({**r,"type":t.label(e)[:500] if e is not None else None})
        return {"schema_version":1,"kind":"pdb-symbols","classification":"observed","input":s.input,**s.extra,"abi":d.abi,"status":"listed" if total<=limit else "partial","total":total,"symbols":out,
                "scope":"Names, addresses and sizes the linker recorded. RVAs count from the image base. Inlined, merged or removed functions may be missing, and one address can carry several names. Public names keep their decorated form."}
