"""The check of packages with games that are installed on this computer, in one command. The games are only read; everything new goes to WORK.

    python scripts/local-games.py WORK --authorized                      Skyrim and FINAL FANTASY XII, where the stores say they are
    python scripts/local-games.py WORK --authorized --folder FOLDER      any other game, by its folder (can be given more than once)

What it does for each game: opens every package (index only), studies one of them twice (the second time comes from memory), changes one texture in a copy
of the smallest archive that has one, and leaves that texture as a loose mod to look at in the game. No game is started, nothing is sent, and no file of a game is in the report.
WORK/report.json holds counts, times and yes or no. WORK/mod holds the test mod and stays on this computer."""
import argparse,json,re,shutil,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
WANT=re.compile(r"skyrim|final fantasy xii(?!i)",re.I);ENDS=(".bsa",".ba2",".vbf",".pak",".utoc",".archive");GIB=1024**3
FIRST=("textures/landscape/dirt02.dds","textures/landscape/dirt01.dds","textures/landscape/snow01.dds","textures/landscape/grass01.dds")
def timed(f,*a,**k):
    t=time.monotonic()
    try:return f(*a,**k),round(time.monotonic()-t,2),None
    except (ValueError,OSError) as e:return None,round(time.monotonic()-t,2),str(e)[:200]
def game(folder,title,work,limit):
    from reverseforge import inside,studies
    out={"title":title,"packages":0,"opened":0,"refused":Counter(),"by_kind":Counter(),"files":0,"damaged":0,"names_disagree":0,"slowest_index_seconds":0};good=[];say=lambda t:print("   "+t,flush=True)
    for p in sorted(x for x in folder.rglob("*") if x.suffix.lower() in ENDS and x.is_file() and not x.is_symlink()):
        out["packages"]+=1;d,s,why=timed(lambda:inside.packed(p,inside.pack_kind(p),most=1,hashed=-1));out["slowest_index_seconds"]=max(out["slowest_index_seconds"],s)
        if why:out["refused"][re.sub(r"[A-Za-z]:\\\S*|/\S+","…",why)[:120]]+=1;continue
        out["opened"]+=1;out["by_kind"][d["kind"].upper()+" "+str(d["about"].get("version",""))]+=1;out["files"]+=d["count"];out["damaged"]+=d["damaged"];out["names_disagree"]+=d["header_agrees"] is False;good.append((p.stat().st_size,p,d["kind"].upper()))
    say(f"{out['opened']} de {out['packages']} pacotes abertos, {out['files']} arquivos listados");good.sort(key=lambda x:x[0]);pick=next((x for x in reversed(good) if x[0]<=limit),good[0] if good else None)
    if pick:
        a,s,why=timed(studies.study,pick[1],seconds=600)
        if why:out["study"]={"error":why}
        else:
            b,t,_=timed(studies.study,pick[1],seconds=600);k=studies.short(a,most=0);out["study"]={"package_bytes":pick[0],"seconds_first":s,"seconds_again":t,"from_memory_again":b["from_memory"]["whole"],"counts":k["counts"],"textures":k["textures"],"partial":a.get("partial")};say(f"estudo: {s} s na primeira vez, {t} s na segunda")
    if y:=phyres([(p,kind) for _,p,kind in good if kind=="VBF"]):out["phyre"]={k:dict(v) if isinstance(v,Counter) else v for k,v in y.items()};say(f"PhyreEngine: {y['same_bytes']} de {y['looked_at']} arquivos lidos por inteiro, {y['textures_back']} texturas vão e voltam iguais")
    did=None
    for size,p,kind in good:
        if kind not in ("BSA","BA2","VBF") or size>limit:continue
        s,_,why=timed(studies.study,p,seconds=600)
        if why:continue
        t=[x for x in s["rows"] if x.get("is",{}).get("what")=="texture" and x["is"].get("format","").split("_")[0] in ("BC1","BC3","BC7") and not x["is"].get("cube") and x["is"]["width"]*x["is"]["height"]>=65536 and not re.search(r"_(n|msn|m|s|g|p|e|sk)\.dds$",x["path"],re.I)]
        if t:did=p,sorted(t,key=lambda x:(x["path"].lower() not in FIRST,x["size"]))[0]["path"];break
    if did:out["change"]=change(*did,work,title);say("troca de uma textura em uma cópia: "+("certa" if out["change"].get("right") else "não deu certo: "+out["change"].get("error","")))
    else:out["change"]={"right":None,"why":"no archive up to the limit has a texture that can be written here"}
    return {k:dict(v) if isinstance(v,Counter) else v for k,v in out.items()}
def phyres(packages,most=400,seconds=120):
    """Files of PhyreEngine in the packages of a game, spread over each list: how many are read, in which formats, and whether they come back byte for byte. Only counts, and the words that the engine uses for streams, curves and samplers."""
    from reverseforge import assets,inside,phyre,phyre_mesh
    out={"listed":0,"looked_at":0,"kinds":Counter(),"formats":Counter(),"same_bytes":0,"textures_back":0,"size_told_as":Counter(),"models":Counter(),"streams":Counter(),"samplers":Counter(),"not_read":Counter()};end=time.monotonic()+seconds
    for p,kind in packages:
        pack=inside.PACKS[kind](p);rows=[r for r in pack.rows if r["path"].lower().endswith(".phyre") and not r["problem"] and r["size"]<=64*1024**2];out["listed"]+=len(rows)
        for r in rows[::max(1,len(rows)//most)][:most]:
            if time.monotonic()>end:out["stopped_by_time"]=True;break
            b=b"".join(pack.pieces(r));out["looked_at"]+=1;x=assets.one(b,{}) or {"what":"unknown"};out["kinds"][x["what"]]+=1
            try:
                f=phyre.File(b);out["same_bytes"]+=bytes(f)==b
                if x["what"] in ("model","movement"):
                    m=out["models"];m["files"]+=1;s=phyre_mesh.Model(f);m["parts"]+=len(s.parts);m["parts_with_bones"]+=sum(bool(q.skin) for q in s.parts);m["parts_not_read"]+=len(s.no)
                    for _,why in s.no:out["not_read"][why[:120]]+=1
                    for v in f.all("PVertexStream"):out["streams"][f"{v.user('m_renderDataType')} {v.get('m_type')}"]+=1
                    for use in phyre_mesh.materials(f).values():out["samplers"].update(list(use))
                    for c in phyre_mesh.clips(f):m["movements"]+=1;m["curves"]+=len(c.tracks);m["other_curves"]+=c.others
                    m["came_back_the_same"]+=phyre_mesh.from_glb(b,phyre_mesh.to_glb(b)[0])[0]==b
                if x["what"]!="texture":continue
                t=phyre.find(f);out["formats"][t["format"]]+=1;n=f.head["texture_bytes"];out["size_told_as"]["all levels" if n==phyre._chain(t["format"],t["width"],t["height"],t["levels"]) else "first level" if n==phyre._chain(t["format"],t["width"],t["height"],1) else "another way"]+=1;out["textures_back"]+=bytes(phyre.put(f,phyre.dds(f)))==b
            except ValueError as e:out["not_read"][str(e)[:120]]+=1
    return out if out["listed"] else None
def change(p,name,work,title):
    """One texture turned red in a copy of the archive. The same file, loose, is the mod to look at."""
    from reverseforge import dds,rework
    here=work/"copy";here.mkdir(exist_ok=True);out=here/("new"+p.suffix.lower())
    for x in (out,Path(str(out)+".receipt.json")):x.unlink(missing_ok=True)
    try:
        import numpy as np
        from PIL import Image
        old=rework._one(p,name)[2];a=dds.decode(dds.parse(old)).astype(float);a[...,0]=(a[...,0]*.5+128).clip(0,255);a[...,1:3]*=.35;Image.fromarray(a.astype("uint8")).save(here/"new.png")
        r=rework.edit(p,out,{name:here/"new.png"},authorized=True);again=rework.again(r["receipt"],p);mod=work/"mod"/re.sub(r"\W+","-",title).strip("-")/"Data"/Path(*name.lower().split("/"));mod.parent.mkdir(parents=True,exist_ok=True);mod.write_bytes(rework._one(out,name)[2])
        return {"right":again["result"] and again["original"] and all(again["files"].values()),"seconds":r["seconds"],"format":r["changed"][0]["texture"]["format"],"archive_bytes":r["to"]["size"]}
    except ImportError:return {"right":False,"error":"instale o extra das texturas: python -m pip install -e .[textures,bc7]"}
    except (ValueError,OSError) as e:return {"right":False,"error":str(e)[:200]}
    finally:
        for x in (out,here/"new.png"):x.unlink(missing_ok=True)
def main():
    a=argparse.ArgumentParser();a.add_argument("work",type=Path);a.add_argument("--authorized",action="store_true",help="The games are yours, and you may read their packages");a.add_argument("--folder",type=Path,action="append",default=[]);a.add_argument("--limit-gib",type=float,default=2,help="Largest archive that is studied and copied");q=a.parse_args()
    if not q.authorized:a.error("Say with --authorized that the games are yours")
    from reverseforge import gamefind
    found=[(x,x.name) for x in q.folder] or [(Path(g["folder"]),g["title"]) for g in gamefind.installed(authorized=True)["games"] if WANT.search(g["title"])];work=q.work.absolute()
    if not found:a.error("Neither Skyrim nor FINAL FANTASY XII was found. Give the folder of the game with --folder")
    if any(work==f or f in work.parents for f in (x.absolute() for x,_ in found)) or ROOT in (work,*work.parents):a.error("Choose a work folder outside of the games and of the repository")
    work.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(work).free<(q.limit_gib*2+1)*GIB:a.error(f"The work folder needs {q.limit_gib*2+1:.0f} GiB of free space")
    from reverseforge import __version__
    out={"schema_version":1,"kind":"local-games","engine":__version__,"system":sys.platform,"games":[]}
    for folder,title in found:print(title,flush=True);out["games"].append(game(folder,title,work,int(q.limit_gib*GIB)))
    (work/"report.json").write_text(json.dumps(out,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");print(f"\nPronto. Mande só o arquivo {work/'report.json'}. A pasta {work/'mod'} fica com você: é o mod de teste.")
if __name__=="__main__":main()
