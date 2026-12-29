import json,sys
E="/tmp/claude-0/s/833650508693/scratchpad/engine/";tag,to=sys.argv[1:3];d=json.load(open(E+tag+"-find.json"))
for p in("cjson","zlib","lua"):
    for k,v in json.load(open(E+f"{tag}-compile-{p}.json"))["results"].items():d["results"][k]["compile"]={a:b for a,b in v["compile"].items() if a!="rows"}|{"not_same":[r["function"] for r in v["compile"]["rows"] if r.get("reached") and not r["same"]]}
open(to,"w").write(json.dumps(d,indent=1,sort_keys=True)+"\n")
