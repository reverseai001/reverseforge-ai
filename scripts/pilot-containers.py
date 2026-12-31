"""Pilot: containers (.utoc and .ucas) that retoc writes from files of our own, read by our reader. retoc is a program of others (MIT) and runs apart.

    python scripts/pilot-containers.py PATH/TO/retoc --work FOLDER [--out RESULT.json]"""
import argparse,hashlib,json,random,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import inside

VERSIONS=("Initial","DirectoryIndex","PartitionSize","PerfectHash","PerfectHashWithOverflow","OnDemandMetaData","RemovedOnDemandMetaData","ReplaceIoChunkHashWithIoHash")
def main():
    a=argparse.ArgumentParser();a.add_argument("retoc");a.add_argument("--work",type=Path,required=True);a.add_argument("--many",type=int,default=1500);a.add_argument("--out",type=Path);a=a.parse_args()
    r=random.Random(12);files={"Own/Content/noise.uasset":r.randbytes(200_003),"Own/Content/Maps/text.umap":b"written by us\n"*40_000,"Own/Content/exact.ubulk":b"ab"*32768,"Own/Content/a\u00e7\u00e3o/\u65e5\u672c.uasset":b"names beyond ASCII"*500,**{f"Own/Many/{i%50:02}/f{i:05}.uasset":f"file {i}\n".encode()*(i%90+1) for i in range(a.many)}}
    want={n:(len(b),hashlib.sha256(b).hexdigest()) for n,b in files.items()};rows=[]
    for v in VERSIONS:
        src=a.work/("raw-"+v);(src/"chunks").mkdir(parents=True,exist_ok=True);paths={}
        # The kind of a piece is its last byte. 2 and 3 are content in every version. One piece has no name.
        for i,(n,b) in enumerate(files.items()):k=(i+1).to_bytes(8,"little").hex()+"00000002";(src/"chunks"/k).write_bytes(b);paths[k]="../../../"+n
        lone=(9**9).to_bytes(8,"little").hex()+"00000003";(src/"chunks"/lone).write_bytes(b"a piece without a name")
        (src/"manifest.json").write_text(json.dumps({"chunk_paths":paths,"version":v,"mount_point":"../../../"}));to=a.work/(v+".utoc");p=subprocess.run([a.retoc,"pack-raw",str(src),str(to)],capture_output=True,text=True)
        if p.returncode:rows.append({"version":v,"status":"retoc cannot write it: "+p.stderr.strip()[:200]});continue
        back=subprocess.run([a.retoc,"list",str(to),"--path"],capture_output=True,text=True,encoding="utf-8");t=time.monotonic()
        try:d=inside.packed(to,inside.pack_kind(to),most=100_000)
        except ValueError as e:rows.append({"version":v,"status":str(e)});continue
        got={x["path"]:x for x in d["files"]};named={n:x for n,x in got.items() if not n.startswith("(no name)")}
        rows.append({"version":v,"status":"read","files":len(want),"named":len(named),"unnamed":d["about"]["unnamed"],"paths_that_retoc_lists_too":sum(n in back.stdout for n in named),"right_size":sum(got.get(n,{}).get("size")==s for n,(s,_) in want.items()),"right_content":sum(got.get(n,{}).get("sha256")==h for n,(_,h) in want.items()),"wrong_content":sum(x["sha256"] is not None and x["sha256"]!=want.get(n,(0,0))[1] for n,x in named.items()),"without_content":d["without_hash"],"seconds":round(time.monotonic()-t,2)})
    r={"schema_version":1,"kind":"containers","retoc":subprocess.run([a.retoc,"--version"],capture_output=True,text=True).stdout.strip(),"rows":rows}
    if a.out:a.out.write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n")
    for x in rows:print(json.dumps(x))
main()
