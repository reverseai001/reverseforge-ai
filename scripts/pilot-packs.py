"""Pilot: packages that repak writes from files of our own, read by our reader, and the ones that we write, held against the ones of repak byte by byte. repak is a program of others (Apache-2.0 or MIT) and runs apart.

    python scripts/pilot-packs.py PATH/TO/repak --work FOLDER [--samples FOLDER_OF_samples.py] [--out RESULT.json]"""
import argparse,hashlib,json,random,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import inside,repack,rework,uepak

VERSIONS=("V1","V2","V3","V4","V5","V6","V7","V8A","V8B","V9","V10","V11");HOW=(None,"Zlib","Gzip","Zstd","LZ4")
# repak 0.2.3 writes a broken index when an empty file is packed with compression, and cannot read it back itself. So the empty file is only in the plain packages.
def content(folder,many,empty):
    r=random.Random(11);files={"Own/Content/noise.uasset":r.randbytes(200_003),"Own/Content/Maps/text.umap":b"written by us\n"*40_000,**({"Own/Config/empty.ini":b""} if empty else {}),"Own/Config/one.ini":b"1","Own/Content/exact.bin":b"ab"*32768,"Own/Content/a\u00e7\u00e3o/\u65e5\u672c.txt":b"names beyond ASCII"*500}
    files|={f"Own/Many/{i%50:02}/f{i:05}.txt":f"file {i}\n".encode()*(i%90+1) for i in range(many)}
    for n,b in files.items():p=folder/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
    return {n:(len(b),hashlib.sha256(b).hexdigest()) for n,b in files.items()}
def small(repak,folder,work):
    """A small package for each public PAK: up to five files that can be read, the last byte of each one changed, listed and taken out by repak, which puts the root of the package before each name."""
    work.mkdir(parents=True,exist_ok=True);rows=[]
    for i,p in enumerate(sorted(folder.rglob("*.pak"))):
        row={"package":p.relative_to(folder).as_posix()};rows.append(row)
        try:pack=uepak.Pack(p)
        except ValueError as e:row["status"]=str(e);continue
        puts={}
        for r in pack.rows:
            if r["problem"] or not 0<r["size"]<4<<20 or len(puts)==5:continue
            try:b=b"".join(pack.pieces(r))
            except ValueError:continue
            puts[r["path"]]=work/f"{i}-{len(puts)}.new";puts[r["path"]].write_bytes(b[:-1]+bytes([b[-1]^1]))
        row.update(version=pack.version,files=len(puts))
        if not puts:row["status"]="no file that can be read here";continue
        root=pack.about["mount"].removeprefix("../../../");want={root+n:f for n,f in puts.items()};before=hashlib.sha256(p.read_bytes()).hexdigest();out=work/f"small{i}_P.pak";out.unlink(missing_ok=True);rework.patch(p,out,puts,authorized=True);names=[x for x in subprocess.run([repak,"list",str(out)],capture_output=True,text=True,encoding="utf-8").stdout.splitlines() if x]
        row.update(status="written",written_version=uepak.Pack(out).version,same_list_in_repak=sorted(names)==sorted(want),same_content_in_repak=sum(n in want and subprocess.run([repak,"get",str(out),n],capture_output=True).stdout==want[n].read_bytes() for n in names),original_untouched=hashlib.sha256(p.read_bytes()).hexdigest()==before)
    return rows
def main():
    a=argparse.ArgumentParser();a.add_argument("repak");a.add_argument("--work",type=Path,required=True);a.add_argument("--many",type=int,default=1500);a.add_argument("--samples",type=Path);a.add_argument("--out",type=Path);a=a.parse_args()
    a.work.mkdir(parents=True,exist_ok=True);sets={e:(a.work/f"own-{e}",content(a.work/f"own-{e}",a.many,e)) for e in (True,False)};rows=[]
    for v in VERSIONS:
        for how in HOW:
            src,want=sets[how is None];to=a.work/f"{v}-{how}.pak";p=subprocess.run([a.repak,"pack",str(src),str(to),"--version",v,*(["--compression",how] if how else []),"-q"],capture_output=True,text=True)
            if p.returncode:rows.append({"version":v,"compression":how,"status":"repak cannot write it"});continue
            theirs=[x for x in subprocess.run([a.repak,"list",str(to)],capture_output=True,text=True,encoding="utf-8").stdout.splitlines() if x]
            t=time.monotonic()
            try:d=inside.packed(to,inside.pack_kind(to),most=100_000)
            except ValueError as e:rows.append({"version":v,"compression":how,"status":str(e)});continue
            got={x["path"]:x for x in d["files"]}
            rows.append({"version":v,"compression":how,"status":"read","files":len(want),"same_list_as_repak":sorted(theirs)==sorted(got),"right_size":sum(got.get(n,{}).get("size")==s for n,(s,_) in want.items()),"right_content":sum(got.get(n,{}).get("sha256")==h for n,(_,h) in want.items()),"wrong_content":sum(x["sha256"] is not None and x["sha256"]!=want.get(n,(0,0))[1] for n,x in got.items()),"without_content":d["without_hash"],"index_agrees":d["header_agrees"],"seconds":round(time.monotonic()-t,2)})
    ours=[];src,want=sets[True]
    for n,v in (("V3",3),("V4",4),("V5",5),("V7",7),("V8B",8),("V11",11)):
        # repak puts the content in the order in which its threads end, so ours is asked for the same order. The index has one order in both.
        his,mine=a.work/f"{n}-None.pak",a.work/f"ours-{v}.pak";mine.unlink(missing_ok=True);order=[x["path"] for x in sorted(uepak.Pack(his).rows,key=lambda x:x["offset"])];t=time.monotonic();repack.make(mine,{x:(src/x).read_bytes() for x in order},f"pak-{v}")
        ours.append({"version":n,"files":len(order),"seconds":round(time.monotonic()-t,2),"same_bytes_as_repak":mine.read_bytes()==his.read_bytes(),"repak_lists_all":len([x for x in subprocess.run([a.repak,"list",str(mine)],capture_output=True,text=True,encoding="utf-8").stdout.splitlines() if x])==len(want)})
    r={"schema_version":1,"kind":"packs","written_by_us":ours,"small_for_public":small(a.repak,a.samples,a.work/"small") if a.samples else None,"repak":subprocess.run([a.repak,"--version"],capture_output=True,text=True).stdout.strip(),"rows":rows}
    if a.out:a.out.write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n")
    for x in [*rows,*ours,*(r["small_for_public"] or [])]:print(json.dumps(x))
main()
