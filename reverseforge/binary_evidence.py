"""Bounded, static ELF evidence. Never launches the analyzed executable."""
from pathlib import Path
import re
from .evidence import is_link
from .largefiles import stream_hash

def _target(path, name, authorized):
    if not authorized:
        raise ValueError("Explicit permission required")
    path = Path(path)
    if is_link(path) or not path.is_file() or not 0 < path.stat().st_size <= 64*1024*1024:
        raise ValueError("Expected non-symlink ELF file up to 64 MiB")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}",name):
        raise ValueError("Use an exact C identifier")
    with path.open("rb") as f:
        if f.read(4)!=b'\x7fELF':
            raise ValueError("Only ELF is supported")
    return path

def _attr(die, key):
    a=die.attributes.get(key)
    return a.value if a else None

def _name(die):
    n=_attr(die,"DW_AT_name")
    return n.decode("utf-8",errors="replace") if isinstance(n,bytes) else None

def _type_info(die):
    seen=set()
    cur=die
    for _ in range(16):
        if "DW_AT_type" not in cur.attributes:
            break
        cur=cur.get_DIE_from_attribute("DW_AT_type")
        if cur is None or cur.offset in seen:
            break
        seen.add(cur.offset)
        if cur.tag=="DW_TAG_pointer_type":
            return "pointer", _attr(cur,"DW_AT_byte_size") or cur.cu["address_size"]
        size=_attr(cur,"DW_AT_byte_size")
        if type(size) is int:
            return _name(cur) or cur.tag,size
    return None,None

def dwarf_layout(path,name,*,authorized):
    path=_target(path,name,authorized)
    try:
        import elftools
        from elftools.elf.elffile import ELFFile
    except ImportError as e:
        raise ValueError("Install the optional dwarf extra: pip install -e .[dwarf]") from e
    report={"schema_version":1,"input":stream_hash(path),"tool":"pyelftools","version":elftools.__version__,
            "structure":name,"matches":[],"scope":"ELF DWARF declarations, not inferred from access patterns; incomplete fields remain unknown."}
    with path.open("rb") as f:
        elf=ELFFile(f)
        report["abi"]={"machine":elf["e_machine"],"class":elf.elfclass,"little_endian":elf.little_endian}
        if not elf.has_dwarf_info(strict=True):
            return {**report,"status":"no_debug_info"}
        info=elf.get_dwarf_info(follow_links=False)
        count=0
        for cu in info.iter_CUs():
            for die in cu.iter_DIEs():
                count+=1
                if count>100000:
                    return {**report,"status":"partial_limit"}
                if die.tag!="DW_TAG_structure_type" or _name(die)!=name or _attr(die,"DW_AT_declaration"):
                    continue
                if len(report["matches"])>=32:
                    return {**report,"status":"partial_limit"}
                fields=[]
                for child in die.iter_children():
                    if child.tag!="DW_TAG_member":
                        continue
                    if len(fields)>=256:
                        return {**report,"status":"partial_limit"}
                    loc=child.attributes.get("DW_AT_data_member_location")
                    offset=loc.value if loc and loc.form in ("DW_FORM_data1","DW_FORM_data2","DW_FORM_data4","DW_FORM_data8","DW_FORM_udata","DW_FORM_sdata","DW_FORM_implicit_const") and type(loc.value) is int and loc.value>=0 else None
                    typ,size=_type_info(child)
                    bit=_attr(child,"DW_AT_bit_size")
                    fields.append({"name":_name(child),"offset_bytes":offset if bit is None else None,"type":typ,
                                   "size_bytes":size if bit is None else None,"bit_size":bit,
                                   "die_offset":hex(child.offset)})
                report["matches"].append({"die_offset":hex(die.offset),"size_bytes":_attr(die,"DW_AT_byte_size"),"fields":fields})
    return {**report,"status":"found" if len(report["matches"])==1 else ("ambiguous" if report["matches"] else "not_found")}

def angr_cfg(path,name,*,authorized):
    path=_target(path,name,authorized)
    try:
        import angr
    except ImportError as e:
        raise ValueError("Install the optional binary extra in a separate environment: pip install -e .[binary]") from e
    project=angr.Project(str(path),auto_load_libs=False)
    if project.arch.name!="AMD64":
        raise ValueError("Initial static adapter supports Linux/System V AMD64 ELF")
    sym=project.loader.main_object.get_symbol(name)
    if sym is None or not sym.is_function or not 0<sym.size<=65536:
        raise ValueError("Expected named function symbol with size 1–65536 bytes")
    start,end=sym.rebased_addr,sym.rebased_addr+sym.size
    cfg=project.analyses.CFGFast(regions=[(start,end)],function_starts=[start],start_at_entry=False,
          force_complete_scan=False,force_smart_scan=False,resolve_indirect_jumps=False,
          function_prologues=False,normalize=True,data_references=False)
    nodes=sorted((n for n in cfg.graph.nodes if start<=n.addr<end),key=lambda n:n.addr)
    if len(nodes)>4096:
        raise ValueError("Basic block cap exceeded")
    addresses={n.addr for n in nodes}
    blocks=[{"address":hex(n.addr),"offset":n.addr-start,"size":n.size} for n in nodes]
    edges=sorted({(a.addr,b.addr) for a,b in cfg.graph.edges if a.addr in addresses and b.addr in addresses})
    outside=sum(1 for a,b in cfg.graph.edges if a.addr in addresses and b.addr not in addresses)
    return {"schema_version":1,"input":stream_hash(path),"tool":"angr CFGFast","version":angr.__version__,
            "symbol":name,"start":hex(start),"symbol_bytes":sym.size,"blocks":blocks,
            "edges":[{"from":hex(a),"to":hex(b)} for a,b in edges],"outside_edges":outside,
            "status":"observed" if blocks else "empty",
            "scope":"Static recovery of named symbol only. External libraries not loaded, indirect jumps unresolved. Not a complete control-flow proof."}
