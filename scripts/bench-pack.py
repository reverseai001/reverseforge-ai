"""Would agents need fewer calls and bytes with a tool that gives a whole evidence packet (knowledge-pack), or are search and show enough?

Usage: bench-pack.py --work FOLDER [--programs a,b] [--out RESULT.json]        FOLDER is the one of bench-engine.py, with finished runs of Ghidra.
No model takes part: each way follows fixed rules over the fixed questions, on stripped programs. All sizes are bytes of JSON that an agent would read.
    pack      one call; its packet is the answer
    reader    one search, then show in the order of the results and of their callees and callers, until as many bytes are read as the packet has
    knowing   one search, then show of only the functions that the question needs. Nobody can read less this way, but a real agent does not know them
A real agent is between reader and knowing."""
import argparse
import importlib.util
import json
import shutil
import sys
import tempfile
from pathlib import Path
REPO=Path(__file__).resolve().parents[1];sys.path.insert(0,str(REPO))
from reverseforge import knowledge
from reverseforge.evidence import load_packet
from reverseforge.projects import init
s=importlib.util.spec_from_file_location("bench_engine",REPO/"scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
SHOW=4000  # what the tool show gives when nothing else is asked
size=lambda v:len(json.dumps(v,ensure_ascii=False).encode())

def program(work,name,scratch):
    target,full=b.build(work,name,"O2-stripped");t=b.truth(full,False);run=max(target.parent.parent.glob("run-*/ghidra-run.json"),key=lambda p:p.stat().st_mtime).parent;place=Path(tempfile.mkdtemp(dir=scratch))/"p";init(place,"bench","bench",authorized=True);shutil.copytree(run,place/"runs/one");knowledge.add(place,place/"runs/one",authorized=True)
    label=b.demangled(t["functions"]);owner=b._finder(t["functions"]);have=set(label.values());rows=[];ids={}
    def who(address):o=owner(int(address.split(":")[-1],16)-t["base"]);return label.get(o)
    for i,r in enumerate(b.rows_of(run),1):ids.setdefault(who(r["address"]),f"F{i:04d}")
    for q in b.ASKED[name]:
        need={n for n in q["needed"] if n in have}
        if not need:continue
        r=knowledge.pack(place,authorized=True,text=q["plain_text"]);pack={"calls":1,"bytes":0,"hit":0}
        if r["status"]=="ready":pack={"calls":1,"bytes":r["bytes"],"hit":len(need&{who(x["address"]) for x in load_packet(place/r["packet"])["selected_functions"]})}
        found=knowledge.find(place,q["plain_text"],limit=10);used=size(found);calls=1;got=set();wait=[x["id"] for x in found["results"] if x["kind"]=="function"];seen=set(wait);whole={"calls":None,"bytes":None}
        while wait and used<max(pack["bytes"],8000):
            i=wait.pop(0);e=knowledge.show(place,i,max_chars=SHOW);used+=size(e);calls+=1;got.add(who(e["address"]))
            if whole["calls"] is None and need<=got:whole={"calls":calls,"bytes":used}
            for side in ("calls","callers"):
                for x in e[side]:
                    j=x["id"]
                    if j and j.startswith("F") and j not in seen:seen.add(j);wait.append(j)
        best=[ids[n] for n in need if n in ids];rows.append({"id":q["id"],"needed":len(need),"pack":pack,"reader":{"calls":calls,"bytes":used,"hit":len(need&got),"whole_at":whole},"knowing":{"calls":1+len(best),"bytes":size(found)+sum(size(knowledge.show(place,i,max_chars=SHOW)) for i in best),"hit":len(best)}})
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--work",type=Path,required=True);p.add_argument("--programs",default="lua,cjson,tinyxml2,zlib,lz4,pugixml");p.add_argument("--out",type=Path);a=p.parse_args();out={}
    with tempfile.TemporaryDirectory() as scratch:
        for name in a.programs.split(","):
            rows=program(a.work.resolve(),name,scratch);total=lambda way,k:sum(r[way][k] for r in rows);need=sum(r["needed"] for r in rows)
            out[name]={"questions":len(rows),"needed":need,**{w:{"calls":round(total(w,"calls")/len(rows),1),"mean_bytes":total(w,"bytes")//len(rows),"recall":round(total(w,"hit")/need,3)} for w in ("pack","reader","knowing")},"rows":rows};print(name,json.dumps({k:v for k,v in out[name].items() if k!="rows"}),flush=True)
    if a.out:a.out.write_text(json.dumps(out,indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
