"""What does the same question cost an agent with the memory of the engine, and without? docs/TOKENS.md.
Usage: measure-memory.py OLD NEW [--functions 20] [--json FILE]
OLD and NEW are two versions of one native program. Nothing asks a model: fixed rules ask the real tools of the MCP server, and this counts calls and bytes.
Sizes are bytes of the texts that the tools answer, without the questions. Needs capstone and Ghidra. The folder with the programs is deleted afterwards."""
import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import artifacts,knowledge,mcp_server,projects,worker

class Agent:
    """Asks the tools of one project and counts what comes back."""
    def __init__(self,home,root):self.g=mcp_server.Grants(home);self.p=projects.status(root)["project_id"];self.start()
    def start(self):self.calls=self.bytes=0
    def __call__(self,tool,**a):
        r=mcp_server._call(self.g,{"name":tool,"arguments":{"project":self.p,**a}});t=r["content"][0]["text"]
        if r["isError"]:raise SystemExit(f"{tool} {a}: {t}")
        self.calls+=1;self.bytes+=len(t.encode());return json.loads(t)
    def cost(self):r={"calls":self.calls,"bytes":self.bytes};self.start();return r
def project(base,name,home,files):
    root=base/name;projects.init(root,name,name,authorized=True);ids=[]
    for n,p in files:shutil.copyfile(p,root/"inputs"/n);ids.append(artifacts.add(root,f"inputs/{n}",authorized=True,origin="program of the measurement")["id"])
    mcp_server.Grants(home).allow(root,types=["map","decompile"],index=True,data=True,authorized=True);return root,ids
def done(root):
    r=worker.work(root,location="local",authorized=True,keep_free=0,log=lambda *a:None)
    if not r["jobs"]:raise SystemExit(f"The worker did nothing: {r}")
def read(ask,root,files,**params):
    """What an agent does to have a program read: it asks for the job, and looks once whether it is done. Really it looks more often."""
    r=ask("job_submit",type="map",files=files,**({"params":params} if params else {}))
    if r["status"]!="known":done(root);ask("jobs",job=r["job_id"])
    return r["status"]
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("old",type=Path);p.add_argument("new",type=Path);p.add_argument("--functions",type=int,default=20);p.add_argument("--json",type=Path);a=p.parse_args();out={}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        base=Path(t).resolve();os.environ["REVERSEFORGE_HOME"]=str(home:=base/"home");home.mkdir()
        # 1. The program is read, and another agent wants the same later.
        root,(new,old)=project(base,"with",home,[("new.bin",a.new),("old.bin",a.old)]);ask=Agent(home,root)
        first=read(ask,root,[old]);cold=ask.cost();second=read(ask,root,[old]);warm=ask.cost()
        if first=="known" or second!="known":raise SystemExit(f"Unexpected answers: {first}, {second}")
        out["the same program again"]={"without":cold,"with":warm}
        # 2. A new version came. An agent had read some functions of the old one: which of its findings are still right?
        # With the memory Ghidra reads only what changed, and the agent reads the code of only those. Without it, Ghidra reads the program whole, and the agent
        # compares the code of both. Which function is which it is told for nothing, so the real difference is larger.
        go=lambda files,kind,**params:(ask("job_submit",type=kind,files=files,**({"params":params} if params else {})),done(root))
        go([old],"decompile");go([new,old],"map",since=old,deepen="auto");sha={r["id"]:r["sha256"][:16] for r in mcp_server._load(root)["items"]}
        rows=[(f,v) for f in functions(root,sha[new]).values() if (v:=knowledge.show(root,f,binary=sha[new],max_chars=100).get("older_version"))];rows=rows[::max(1,len(rows)//a.functions)][:a.functions];at={i:k for k,i in functions(root,sha[new]).items()}
        code=lambda b,i:ask("show",binary=b,ident=i,max_chars=12000);same=0;ask.start()
        for i,_ in rows:
            v=ask("show",binary=sha[new],ident=i,max_chars=100)["older_version"]
            if v["code_is"]=="same":same+=1
            else:code(sha[old],v["id"]);code(sha[new],i)
        warm=ask.cost();go([new],"decompile");now=functions(root,sha[new]);ask.start()
        for i,v in rows:code(sha[old],v["id"]);code(sha[new],now[at[i]])
        out["a new version"]={"functions":len(rows),"still_right":same,"without":ask.cost(),"with":warm}
    print(json.dumps(out,indent=1))
    if a.json:a.json.write_text(json.dumps({"schema_version":1,**out},indent=1)+"\n",encoding="utf-8",newline="\n")
def functions(root,sha):
    """{address: id} of the reading that the tools show."""
    _,db,_,r=knowledge._open(root,sha)
    with contextlib.closing(db):return dict(db.execute("SELECT address,id FROM entries WHERE run=? AND kind='function' ORDER BY seq",(r["run"],)).fetchall())
if __name__=="__main__":main()
