"""C++ classes from what the compiler left in a program: names, base classes and tables of virtual functions.

Observed: the class, its bases and its tables, read from the bytes of the runtime type information (RTTI).
Inferred: which class brought a virtual function, from a comparison of the tables. A class without such information is told as a table without a name, never guessed."""
from collections import defaultdict

def model(detail):
    """{classes: {address: {...}}, unknown: [tables without a class]}. Slots are numbered from 0 in every table."""
    rows=detail.tables();out={}
    for r in rows:
        if r.get("class"):out[r["address"]]={"address":r["address"],"abi":r["abi"],"name":r["name"] or r["mangled"],"mangled":r["mangled"],"bases":[{"class":b[0],"offset":b[1],"virtual":b[2],"public":b[3]} for b in r["bases"]],"tables":[],"derived":[]}
    unknown=[]
    for r in rows:
        if r.get("class"):continue
        of=r.get("of")
        if of and of["class"] in out:out[of["class"]]["tables"].append({"address":r["address"],"offset":of["offset"],"functions":r["functions"]})
        elif of is None and len(r["functions"])>1:unknown.append({"address":r["address"],"section":r["section"],"functions":r["functions"]})
    for a,c in out.items():
        c["tables"].sort(key=lambda t:t["offset"])
        for b in c["bases"]:
            if b["class"] in out and a not in out[b["class"]]["derived"]:out[b["class"]]["derived"].append(a)
    return {"classes":out,"unknown":unknown}
def _base_at(classes,c,offset,seen=()):
    """The direct base whose table stands at this place of the object, with the place inside that base."""
    fits=[b for b in c["bases"] if not b["virtual"] and b["class"] in classes and b["class"] not in seen and b["offset"]<=offset]
    for b in sorted(fits,key=lambda b:-b["offset"]):
        base=classes[b["class"]];table=next((t for t in base["tables"] if t["offset"]==offset-b["offset"]),None)
        if table:return base,table
        deeper=_base_at(classes,base,offset-b["offset"],(*seen,c["address"]))
        if deeper:return deeper
    return None
def slots(classes,c,table):
    """Every virtual function of a table: new, inherited as it is, or replaced. The kind is None when no table of a base is known, because then it cannot be told."""
    found=_base_at(classes,c,table["offset"]);out=[]
    known=found is not None or not c["bases"]
    for i,f in enumerate(table["functions"]):
        old=found[1]["functions"] if found else ();out.append({"slot":i,"function":f,"kind":("inherited" if old[i]==f else "replaced") if i<len(old) else "new" if known else None})
    return out,found[0]["name"] if found else None
def users(detail,address):
    """The functions that put the address of a table somewhere: constructors and destructors of the class, or code where they were put in line."""
    d=detail.data(address);return [u[0] for u in d["users"] if u[3]] if d else []
def owners(m):
    """{function: [(class, table offset, slot)]}, only for places where the class has this function new or replaced."""
    out=defaultdict(list)
    for c in m["classes"].values():
        for t in c["tables"]:
            for s in slots(m["classes"],c,t)[0]:
                if s["function"] and s["kind"]!="inherited":out[s["function"]].append((c["name"],t["offset"],s["slot"]))
    return dict(out)

def find(detail,asked):
    """The class with this name (the whole name, or its last part if only one class has it), address or table, or None."""
    m=model(detail);word=asked.strip();low=word.lower().removeprefix("0x").rjust(len(detail.program["image_base"]),"0");every=m["classes"]
    hits=[c for c in every.values() if word in (c["name"],c["mangled"]) or c["address"]==low or any(t["address"]==low for t in c["tables"])] or [c for c in every.values() if c["name"].split("::")[-1]==word]
    if len(hits)>1:raise ValueError("More than one class has this name: "+", ".join(f"{c['name']} at {c['address']}" for c in hits[:10]))
    return (hits[0],m) if hits else None
def show(detail,asked,names,most=60):
    """One class for a reader: what it derives from, what derives from it, and its virtual functions."""
    found=find(detail,asked)
    if found is None:return None
    c,m=found;every=m["classes"];name=lambda a:names.get(a) or a;called=lambda a:every[a]["name"] if a in every else a;tables=[]
    for t in c["tables"]:
        rows,base=slots(every,c,t);tables.append({"address":t["address"],"object_offset":t["offset"],**({"compared_with":base} if base else {}),"functions_total":len(rows),"slots":[{"slot":s["slot"],"function":name(s["function"]) if s["function"] else None,"address":s["function"],"kind":s["kind"]} for s in rows[:most]],"set_by":[name(a) for a in users(detail,t["address"])[:20]]})
    return {"kind":"class","certainty":"observed","inferred":["slots.kind","set_by"],"name":c["name"],"address":c["address"],"abi":c["abi"],"bases":[{**b,"class":called(b["class"])} for b in c["bases"]],"derived":[called(a) for a in c["derived"][:most]],"derived_total":len(c["derived"]),"tables":tables}
def listing(detail,offset=0,limit=100):
    """All classes in short, by name."""
    m=model(detail);rows=sorted(m["classes"].values(),key=lambda c:(c["name"],c["address"]));called=lambda a:m["classes"][a]["name"] if a in m["classes"] else a
    return {"total":len(rows),"classes":[{"name":c["name"],"address":c["address"],"bases":[called(b["class"]) for b in c["bases"]],"virtual":sum(len(t["functions"]) for t in c["tables"])} for c in rows[offset:offset+limit]],"tables_without_class":len(m["unknown"]),**({"next_offset":offset+limit} if offset+limit<len(rows) else {})}
def members(detail,most=4):
    """{function: ["Class virtual 3", ...]} for every function that is a virtual function of a class, without the classes that only inherit it."""
    if not detail.index["counts"].get("classes"):return {}
    return {f:[f"{name} virtual {slot}"[:300]+(f" of the base at {at}" if at else "") for name,at,slot in rows[:most]] for f,rows in owners(model(detail)).items()}
def facts(detail,most=5000):
    """The classes as facts for the index, so a search finds them. Only what was observed."""
    if not detail.index["counts"].get("classes"):return []
    every=model(detail)["classes"];called=lambda a:every[a]["name"] if a in every else a;out=[]
    for i,c in enumerate(sorted(every.values(),key=lambda c:(c["name"],c["address"]))[:most],1):
        out.append({"evidence_id":f"C{i:04d}","fact":c["name"][:512] or c["address"],"classification":"observed","value":{"class":c["name"],"address":c["address"],"bases":[called(b["class"])+(" virtual" if b["virtual"] else f" +{b['offset']}") for b in c["bases"][:50]],"derived":[called(a) for a in c["derived"][:50]],"tables":[{"address":t["address"],"object_offset":t["offset"],"functions":len(t["functions"])} for t in c["tables"][:50]]}})
    return out
