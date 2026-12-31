"""Pilot: movements inside public models of Skyrim and Fallout 4 (.nif) to the open form, through Blender, and back.

    python scripts/pilot-moves.py FOLDER_WITH_nif --work FOLDER [--blender PROGRAM] [--witness PROGRAM] [--most NUMBER] [--out RESULT.json]

Three ways for each model: nothing done to it, every place moved by a known step, and everything twice as slow. What the new .nif holds is measured against the old curve with that
change worked out here, moment by moment, and a second reader of .nif (scripts/nif-witness.cpp with Nifly) has to find the same keys. No game shows anything here."""
import argparse,hashlib,json,math,re,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,nif,nifmove
def lines(b):
    """{(movement, node, what): curve} as the engine reads it."""
    return {(m["name"],i,k):line for m in nifmove._File(nif.Nif(b)).moves for i,t in m["tracks"].items() for k,line in t["lines"].items()}
def apart(old,new,want,turn):
    """The largest distance between the new curve and the wanted one, away from the moments where the old one jumps."""
    end=max(old[1][-1][0],new[1][-1][0]/2);times=[end*i/97 for i in range(98)];jumps=[t for t,_ in old[1]] if old[0] else [];worst=0;when=0
    for t in times:
        if any(abs(t-j)<.06 for j in jumps):continue
        w,x=want(t);v=nifmove.value(new,x,turn);d=nifmove._angle(v,w) if turn else max(abs(a-b) for a,b in zip(v,w))
        if d>worst:worst,when=d,t
    return worst,when
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("folder",type=Path);a.add_argument("--work",type=Path,required=True);a.add_argument("--blender",default="blender");a.add_argument("--witness");a.add_argument("--most",type=int,default=200);a.add_argument("--out",type=Path,default=Path("moves.json"));a=a.parse_args()
    a.work.mkdir(parents=True,exist_ok=True);seen=set();rows=[];jobs=[];kept={};no=Counter();other=Counter();files=0
    for p in sorted(a.folder.rglob("*")):
        if p.suffix.lower()!=".nif":continue
        b=p.read_bytes();h=hashlib.sha256(b).hexdigest()
        if h in seen:continue
        seen.add(h);files+=1
        try:
            n=nif.Nif(b);other.update(nifmove._File(n).other)
            if not nifmove.any_(n):continue
            g,d=nif.to_glb(b)
        except ValueError as e:no[str(e)[:100]]+=1;continue
        if len(rows)>=a.most:continue
        i=len(rows);row={"model":str(p.relative_to(a.folder)).replace("\\","/"),"sha256":h,"stream":n.stream,"movements":[[m["name"],m["nodes"]] for m in d["movements"]],"rate":max((m["frames_each_second"] for m in d["movements"]),default=24),"too_fast":[m["name"] for m in d["movements"] if m.get("faster_than_any_editor_shows")],"same_bytes_at_once":nif.from_glb(b,g)[0]==b};rows.append(row);f=a.work/f"{i}.glb";f.write_bytes(g)
        for do in ("nothing","shift","slow"):jobs.append({"in":str(f),"out":str(a.work/f"{i}-{do}.glb"),"do":do,"rate":row["rate"]});kept[jobs[-1]["out"]]=(row,b,do)
    job=a.work/"job.json";job.write_text(json.dumps(jobs));t=time.monotonic();p=subprocess.run([a.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-moves.py"),"--",str(job)],capture_output=True,text=True,timeout=1500);(a.work/"blender.log").write_text(p.stdout[-200000:]+p.stderr[-200000:])
    r=json.loads(Path(str(job)+".out.json").read_text());total={k:Counter() for k in ("nothing","shift","slow")};far={"at":0,"scale":0,"turn":0};bad=[]
    for x,j in zip(r["rows"],jobs):
        row,b,do,=kept[j["out"]];c=total[do];e=row.setdefault("blender",{})[do]={}
        if do=="nothing":row["actions"]=x.get("actions",[])[:4]
        if x.get("error"):e["error"]=x["error"];c["not through Blender"]+=1;continue
        try:new,said=nif.from_glb(b,Path(j["out"]).read_bytes())
        except ValueError as err:e["refused"]=str(err);c["refused: "+str(err)[:70]]+=1;continue
        moves=[s for s in said if "movement" in s];e["states"]=dict(Counter(s["state"] for s in moves));c.update("movement "+s["state"] for s in moves);c["models"]+=1;c["same bytes"]+=new==b;e["not_possible"]=[y["why"][:60] for s in moves for y in s.get("not_possible",[])][:3]
        if do=="nothing":e["other_shapes"]=[{k:v for k,v in s.items()} for s in said if "shape" in s and s["state"]!="the same"][:3];e["changed"]=[z for s in moves for z in s.get("changed",[])][:4]
        old=lines(b);now=lines(new);names=nif.called(nif.Nif(b));touched={s["movement"] for s in moves if s["state"]!="not in the .glb, kept as it was"};q=a.work/(Path(j["out"]).stem+".nif");q.write_bytes(new)
        for key,line in old.items():
            name,i,k=key;turn=k=="turn";who=names.get(i)
            if name not in touched or len(line[1])<2 or do=="shift" and k!="at":continue
            # Blender names an action after the movement and the object, and cuts long names. Bones are not shifted, so they must have stayed.
            moved=do=="shift" and any(len(y)>len(name)+1 and f"{name}_{who}".startswith(y.rpartition(".")[0] if y.rpartition(".")[2].isdigit() else y) for y in x.get("shifted",[]))
            add=10 if moved else 0;want=lambda t:((lambda v:v if turn or not add else (v[0]+add,*v[1:]))(nifmove.value(line,t,turn)),2*t if do=="slow" else t);d,when=apart(line,now[key],want,turn)
            if name in row["too_fast"] and d>=(1 if turn else .02):c["curves of a movement that is too fast for any editor"]+=1;continue
            good=d<(1 if turn else .02*max(1,*(abs(x) for _,v in line[1] for x in v)));c["curves as wanted" if good else "curves not as wanted"]+=1
            if good:far[k]=max(far[k],d)
            elif len(bad)<40:bad.append({"model":row["model"],"do":do,"movement":name,"node":nif.Nif(b).part(i)["name"],"what":k,"apart":round(d,4),"at_second":round(when,4),"old":[[round(t,4),*(round(z,4) for z in v)] for t,v in line[1] if abs(t-when)<.12][:12],"new":[[round(t,4),*(round(z,4) for z in v)] for t,v in now[key][1] if abs(t/2-when)<.12][:24],"keys":len(line[1])})
        if a.witness:
            z=subprocess.run([a.witness,str(q)],capture_output=True,text=True,timeout=120)
            if z.returncode:c["the second reader refused"]+=1;continue
            n=nif.Nif(new);theirs={m["part"]:m for m in json.loads(re.sub(r"(?<=[\[,])-?(?:nan|inf)(?=[,\]])","0",z.stdout))["moves"]};good=True
            for i,k in enumerate(n.kinds):
                if k!="NiTransformData":continue
                try:mine,spans=nifmove._data(n.blocks[i])
                except ValueError:continue
                m=theirs.get(i)
                if m is None:good=False;continue
                for what in ("at","scale","turn"):
                    if what in mine and m[what]:
                        for t,*v in (m[what][0],m[what][-1]):w=nifmove.value(mine[what],t,what=="turn");good&=nifmove._angle(v,w)<.05 if what=="turn" else max(abs(p-q) for p,q in zip(v,w))<1e-3*max(1,*map(abs,v))
            c["the second reader finds the same" if good else "the second reader finds others"]+=1
    end={"schema_version":1,"kind":"movements","blender":r["blender"],"seconds_in_blender":round(time.monotonic()-t,1),"different_files":files,"with_movements":len(rows),"not_taken":dict(no),"moves_but_not_read":dict(other.most_common(20)),"total":{k:dict(v) for k,v in total.items()},"farthest":far,"not_as_wanted":bad,"rows":rows}
    a.out.write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps({k:v for k,v in end.items() if k!="rows"},indent=1))
main()
