"""What the memory of packages saves, and whether it says the same as a new reading.

    python scripts/bench-memory.py FOLDER [--out RESULT.json]      FOLDER from scripts/samples.py get

Every package of the samples is studied with an empty memory, again, after one file of it changed, and at last without memory. Each time is the middle of three.
A saving counts only when the answer is the same: the rows of the study from memory are held against the ones of a reading that asks no memory."""
import argparse,json,os,statistics,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
def main():
    a=argparse.ArgumentParser();a.add_argument("folder",type=Path);a.add_argument("--out",type=Path);q=a.parse_args()
    with tempfile.TemporaryDirectory() as t:
        t=Path(t);os.environ["REVERSEFORGE_HOME"]=str(t/"home0")
        from reverseforge import inside,repack,studies
        packs=[];refused=0
        for p in sorted(x for x in q.folder.rglob("*") if x.suffix.lower() in (".bsa",".ba2",".pak",".utoc",".vbf",".archive") and x.is_file()):
            try:inside.PACKS[inside.pack_kind(p)](p);packs.append(p)
            except (ValueError,OSError):refused+=1
        def home(n):d=t/f"home{n}";d.mkdir(exist_ok=True);os.environ["REVERSEFORGE_HOME"]=str(d)
        def timed(f):s=time.perf_counter();r=f();return time.perf_counter()-s,r
        first={};again={};fresh={};wrong=[];cold={}
        for turn in range(3):
            for i,p in enumerate(packs):
                home(f"-{turn}-{i}");s,cold[p]=timed(lambda:studies.study(p));first.setdefault(p,[]).append(s);s,r=timed(lambda:studies.study(p));again.setdefault(p,[]).append(s)
                if r["rows"]!=cold[p]["rows"] or not r["from_memory"]["whole"]:wrong.append(p.name)
        mid=lambda d:sum(statistics.median(v) for v in d.values());row=lambda rs:{"files":sum(r["files"] for r in rs),"opened":sum(r["from_memory"]["unpacked"] for r in rs)}
        out={"schema_version":1,"kind":"bench-memory","packages":len(packs),"not_readable":refused,"bytes":sum(p.stat().st_size for p in packs),"alone":{"first":{**row(cold.values()),"seconds":round(mid(first),2)},"again":{"opened":0,"seconds":round(mid(again),2)}}}
        # One memory for all of them, in one order: what the packages of others know about each other.
        home("-all");rs=[];total=0
        for p in packs:
            s,r=timed(lambda:studies.study(p));total+=s;rs.append(r)
            if r["rows"]!=cold[p]["rows"]:wrong.append(p.name)
        out["one after the other"]={**row(rs),"from_memory":sum(r["from_memory"]["files"] for r in rs),"whole_from_memory":sum(r["from_memory"]["whole"] for r in rs),"seconds":round(total,2)}
        # A new version: the largest file of each archive that can be written gets other content.
        a_=[];b_=[];ra=[];rb=[];n=0
        for p in packs:
            kind=inside.pack_kind(p);rows=[r for r in inside.PACKS[kind](p).rows if not r["problem"]] if kind in repack.WRITES else []
            if len(rows)<2:continue
            r=max(rows,key=lambda r:r["size"]);pack=inside.PACKS[kind](p);b=b"".join(pack.pieces(r));out_=t/("v"+p.suffix)
            try:repack.change(p,out_,{r["path"]:b[:-1]+bytes([b[-1]^1])})
            except ValueError:continue
            s,x=timed(lambda:studies.study(out_));a_.append(s);ra.append(x);s,y=timed(lambda:studies.study(out_,fresh=True));b_.append(s);rb.append(y);n+=1
            if x["rows"]!=y["rows"]:wrong.append("new version of "+p.name)
            out_.unlink()
        out["new version, one file changed"]={"packages":n,"with_memory":{**row(ra),"seconds":round(sum(a_),2)},"without":{**row(rb),"seconds":round(sum(b_),2)}}
        out["answers_that_differ"]=wrong
    s=json.dumps(out,indent=1,ensure_ascii=False)+"\n";print(s)
    if q.out:q.out.write_text(s,encoding="utf-8",newline="\n")
    return bool(wrong)
sys.exit(main())
