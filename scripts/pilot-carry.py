"""Pilot: a change made in one version of a package, carried into the next one, with the public packages (scripts/samples.py get FOLDER).

    python scripts/pilot-carry.py FOLDER --work FOLDER [--out RESULT.json]

The next versions are made here from the public package, because no public one has two versions with an archive in each: in one, another file changed;
in the other, the very file under the change. The first has to end with both changes and nothing else, the second has to be refused without a trace."""
import argparse,hashlib,json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import inside,repack,rework

def sums(p):
    k=inside.PACKS[inside.pack_kind(p)](p);out={}
    for r in k.rows:
        if r["problem"]:out[r["path"]]=r["problem"];continue
        h=hashlib.sha256();[h.update(b) for b in k.pieces(r)];out[r["path"]]=h.hexdigest()
    return out
def one(p,work):
    k=inside.PACKS[inside.pack_kind(p)](p);n={};[n.__setitem__(r["path"].lower(),n.get(r["path"].lower(),0)+1) for r in k.rows]
    # Files without a known kind of their own, so that any bytes may go in.
    good=[r["path"] for r in k.rows if not r["problem"] and 0<r["size"]<4<<20 and n[r["path"].lower()]==1 and not r["path"].lower().endswith((".dds",".nif",".mat",".esp",".esm",".uasset",".uexp"))]
    if len(good)<2:return None
    a,b=good[0],good[-1]
    with tempfile.TemporaryDirectory(dir=work) as t:
        t=Path(t);end=p.suffix;mine=t/"mine.bin";mine.write_bytes(b"changed by the pilot");before=sums(p);note=rework.edit(p,t/f"mod{end}",{a:mine},authorized=True)["receipt"]
        repack.change(p,t/f"next{end}",{b:b"changed by the update"});repack.change(p,t/f"clash{end}",{a:b"changed by the update"})
        r=rework.carry(note,t/f"next{end}",t/f"mod2{end}",authorized=True);after=sums(t/f"mod2{end}");want={**before,a:hashlib.sha256(b"changed by the pilot").hexdigest(),b:hashlib.sha256(b"changed by the update").hexdigest()}
        try:rework.carry(note,t/f"clash{end}",t/f"no{end}",authorized=True);refused=False
        except ValueError:refused=not (t/f"no{end}").exists()
        return {"files":len(before),"both_changes_and_nothing_else":after==want,"clash_refused_without_a_trace":refused,"seconds":r["result"]["seconds"]}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--work",type=Path,required=True);a.add_argument("--out",type=Path);a=a.parse_args();a.work.mkdir(parents=True,exist_ok=True);rows=[]
    for p in sorted(x for x in a.folder.rglob("*") if x.suffix.lower() in (".bsa",".ba2")):
        try:r=one(p,a.work)
        except ValueError as e:r={"status":str(e)[:160]}
        if r:rows.append({"package":p.relative_to(a.folder).as_posix(),**r})
    done=[r for r in rows if "files" in r];d={"schema_version":1,"kind":"carry","total":{"packages":len(done),"files":sum(r["files"] for r in done),"both_changes_and_nothing_else":sum(r["both_changes_and_nothing_else"] for r in done),"clash_refused":sum(r["clash_refused_without_a_trace"] for r in done),"not_tried":len(rows)-len(done)},"rows":rows}
    if a.out:a.out.write_text(json.dumps(d,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(d["total"]));[print(json.dumps(r)[:300]) for r in rows if not r.get("both_changes_and_nothing_else")]
main()
