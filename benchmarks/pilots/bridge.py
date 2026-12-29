exec(open("/tmp/claude-0/s/833650508693/scratchpad/engine/look.py").read())
P=Path("/tmp/claude-0/s/833650508693/scratchpad/engine/pilot/bridge")
for n,bd in(("cjson","O2-stripped"),("zlib","O2-stripped"),("tinyxml2","O2")):
    o=P/f"{n}-{bd}"/"out";t,rows,run=get(n,bd);G=json.loads((o/"_global_refs_by_function.json").read_text());out=[]
    for f in o.glob("*.json"):
        if f.name[0]=="_":continue
        x=json.loads(f.read_text());a=x["address"];out.append({"name":x["name"],"address":a,"status":"ok" if x["decompiled"][:2]!="//" else "error","pseudo_c":x["decompiled"],"xrefs":[{"kind":"call","target":c["addr"],"target_name":c["name"],"site":""} for c in x["callees"]]+[{"kind":"data","target":g,"target_name":""} for g in set(G.get(a,[]))],"ops":len(x["pcode"]),"cfg":len(x["cfg"])})
    d=P/f"{n}-{bd}"/"conv";d.mkdir(exist_ok=True);(d/"functions.jsonl").write_text("".join(json.dumps(r)+"\n" for r in out))
    x=b.find(d,t);y=b.find(run,t)
    for k in("functions","calls","function_pointers","variables","functions_in_tables","parameter_count"):print(n,bd,k,"| bridge",{a:v for a,v in x[k].items() if a in("recall","precision","share","found")},"| ours",{a:v for a,v in y[k].items() if a in("recall","precision","share","found")})
    print("  size bridge",sum(f.stat().st_size for f in o.glob("*.json")),"ours",sum(f.stat().st_size for f in run.glob("*.jsonl")),"p-code ops",sum(r["ops"] for r in out),"blocks",sum(r["cfg"] for r in out))
    v=json.loads((o/"_vtables.json").read_text());print("  vtables",len(v),[(k,w["entry_count"]) for k,w in list(v.items())[:6]],"true",sum(1 for a,(m,_) in t["objects"].items() if m.startswith("_ZTV")))
