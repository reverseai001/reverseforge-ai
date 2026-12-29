exec(open("/tmp/claude-0/s/833650508693/scratchpad/engine/look.py").read())
import subprocess,time,os
from concurrent.futures import ThreadPoolExecutor
E=Path("/tmp/claude-0/s/833650508693/scratchpad/engine");W=E/"bench";OLD=b.PLAN["older"]["zlib"]
def files(n,bd,tag=None):return b.build(W,n,bd,tag)
ALL=[("zlib","O2",OLD),("zlib","O2",None),("zlib","O2-stripped",None),("zlib","O3-stripped",None),("cjson","O0",None),("cjson","O2",None),("cjson","O2-stripped",None),("cjson","O3-stripped",None),("lua","O2",None),("lua","O2-stripped",None),("lua","O3-stripped",None),("lua","O2-bare",None),("tinyxml2","O2",None),("tinyxml2","O3-stripped",None)]
def sign(x):
    n,bd,tag=x;t,_=files(*x);out=E/"pilot"/f"{n}{'-old' if tag else ''}-{bd}";out.mkdir(exist_ok=True)
    if (out/"b.BinExport").is_file():return
    at=time.time();r=subprocess.run([os.environ["GH"]+"/support/analyzeHeadless",str(out),"P","-import",str(t),"-scriptPath",str(E/"pilot/scripts"),"-postScript","PilotSign.java",str(out/"sig.jsonl"),str(out/"b.BinExport"),"-deleteProject"],capture_output=True,text=True);(out/"log.txt").write_text(r.stdout+r.stderr);print(out.name,round(time.time()-at,1),[l.split("PILOT")[1][:40] for l in r.stdout.splitlines() if "PILOT" in l],flush=True)
if __name__=="__main__":
    [files(*x) for x in ALL]
    with ThreadPoolExecutor(2) as p:list(p.map(sign,ALL))
