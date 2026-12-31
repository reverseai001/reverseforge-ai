"""Pilot: the textures in the public packages of Unreal Engine (scripts/samples.py get FOLDER), taken apart and put back, and one change from the picture to the package.

    python scripts/pilot-unreal-textures.py FOLDER --work FOLDER [--repak PROGRAM] [--out RESULT.json]

For each texture: do its levels close in one way, does a decoder of others (Pillow) open them, and does putting them back give the same bytes?
For each PAK with a texture that can be written: its picture turned into its negative, a small package made, read by repak, and the picture taken out again."""
import argparse,hashlib,io,json,sys,tempfile
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image,ImageChops,ImageOps,ImageStat
from reverseforge import assets,inside,rework,uetex,witness

def package(p):
    pack=inside.PACKS[inside.pack_kind(p)](p);by={r["path"]:r for r in pack.rows};c=Counter();why=Counter();forms=Counter();first=None
    for n,r in by.items():
        if r["problem"] or not n.endswith((".uasset",".uexp")):continue
        b=b"".join(pack.pieces(r))
        if not assets.pixels(b):continue
        c["textures"]+=1;u=by.get(n.rsplit(".",1)[0]+".ubulk")
        if u and u["problem"]:why["its .ubulk cannot be read here"]+=1;continue
        q=b"".join(pack.pieces(u)) if u else b""
        try:t=uetex.find(b,len(q))
        except ValueError as e:why[str(e)]+=1;continue
        d=uetex.dds(b,q);forms[t["format"]]+=1;c["levels"]+=len(t["levels"]);c["with_ubulk"]+=bool(q);c["same_bytes_again"]+=uetex.put(b,q,d)==(b,q)
        with Image.open(io.BytesIO(d)) as i:i.load();c["opened_by_pillow"]+=i.size==(t["width"],t["height"])
        if uetex.FORMATS[t["format"]][1] and (first is None or q):first=n
    return {"version":str(pack.about["version"]),**c,"formats":dict(forms),"refused":dict(why)},first
def change(p,name,work,repak):
    """The negative of a picture put into a small package. The two pictures are compared after one more compression."""
    with tempfile.TemporaryDirectory(dir=work) as t:
        t=Path(t);old=t/"old";old.mkdir();new=t/"new";new.mkdir();out=t/"Pilot_P.pak";before=hashlib.sha256(p.read_bytes()).hexdigest()
        one=Path(rework.picture(p,name,old,authorized=True)["path"])
        with Image.open(one) as i:want=ImageOps.invert(i.convert("RGB"));want.save(t/"negative.png")
        r=rework.patch(p,out,{name:t/"negative.png"},authorized=True);two=Path(rework.picture(out,name,new,authorized=True)["path"])
        with Image.open(two) as i:gap=ImageStat.Stat(ImageChops.difference(i.convert("RGB"),want)).mean
        w=witness.ask(out,program=repak,names=[x["path"] for x in r["changed"]]) if repak else None
        return {"file":name,"changed":[x["path"].rsplit(".",1)[1] for x in r["changed"] if x["before"]!=x["after"]],"mean_difference_of_255":round(sum(gap)/3,2),"original_untouched":hashlib.sha256(p.read_bytes()).hexdigest()==before,**({"repak":{k:w[k] for k in ("status","files","compared","same_content")}} if w else {})}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--work",type=Path,required=True);a.add_argument("--repak");a.add_argument("--out",type=Path);a=a.parse_args();a.work.mkdir(parents=True,exist_ok=True);rows=[]
    for p in sorted(x for x in a.folder.rglob("*") if x.suffix in (".pak",".utoc")):
        try:r,first=package(p)
        except ValueError as e:rows.append({"package":p.relative_to(a.folder).as_posix(),"status":str(e)[:120]});continue
        if not r.get("textures"):continue
        row={"package":p.relative_to(a.folder).as_posix(),"status":"read",**r};rows.append(row)
        if p.suffix==".pak" and first:row["change"]=change(p,first,a.work,a.repak)
    read=[r for r in rows if r["status"]=="read"];total=Counter()
    for r in read:total.update({k:r.get(k,0) for k in ("textures","levels","with_ubulk","same_bytes_again","opened_by_pillow")})
    d={"schema_version":1,"kind":"unreal-textures","total":{**total,"formats":dict(sum((Counter(r["formats"]) for r in read),Counter()).most_common()),"refused":dict(sum((Counter(r["refused"]) for r in read),Counter()).most_common()),"changes":sum("change" in r for r in read)},"rows":rows}
    if a.out:a.out.write_text(json.dumps(d,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(d["total"],indent=1));[print(json.dumps(r["change"])) for r in read if "change" in r]
main()
