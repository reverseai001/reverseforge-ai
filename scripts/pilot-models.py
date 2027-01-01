"""Pilot: public models of Skyrim (.nif) to the open form, through Blender, and back. Blender is a program of others and runs apart.

    python scripts/pilot-models.py FOLDER_OF_samples.py --work FOLDER [--blender PROGRAM] [--witness PROGRAM] [--out RESULT.json]

Three ways for each model: nothing done to it, points moved, and (when every shape can get other vertices) every triangle parted into six. --skins takes only the models with a skin. What is held against what: the bytes when nothing was done;
the places that the known change should give against the ones that the new .nif holds; and what a second reader of .nif (scripts/nif-witness.cpp with Nifly) finds in the new file."""
import argparse,hashlib,json,math,subprocess,sys,time
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import gltf,inside,nif,rework,studies

def models(folder):
    """{hash: (name, bytes, png of a texture by its name)} of every .nif in the packages and loose in the folder."""
    out={};packs=[]
    for p in sorted(folder.rglob("*")):
        if p.suffix.lower()==".nif":b=p.read_bytes();out.setdefault(hashlib.sha256(b).hexdigest(),(p.stem,b))
        elif p.suffix.lower() in (".bsa",".ba2"):
            try:pack=inside.PACKS[inside.pack_kind(p)](p)
            except ValueError:continue
            packs.append((pack,{studies.plain(r["path"]):r for r in pack.rows}))
            for r in pack.rows:
                if r["path"].lower().endswith(".nif") and not r["problem"]:b=b"".join(pack.pieces(r));out.setdefault(hashlib.sha256(b).hexdigest(),(Path(r["path"].replace("\\","/")).stem,b))
    def look(name):
        for pack,rows in packs:
            if r:=rows.get(studies.plain(name)):
                try:return rework._png(b"".join(pack.pieces(r)))
                except ValueError:return None
        return None
    return out,look
def far(theirs,ours):
    """The largest distance from a place that Blender wrote to the nearest one of the new model, by a table of rounded places. Each vertex counts by where it is, not by its number."""
    cell=.01;table={};worst=0
    for p in ours:table.setdefault(tuple(round(v/cell) for v in p),[]).append(p)
    for p in theirs:
        k=tuple(round(v/cell) for v in p);d=min((math.dist(p,q) for x in (-1,0,1) for y in (-1,0,1) for z in (-1,0,1) for q in table.get((k[0]+x,k[1]+y,k[2]+z),())),default=math.inf);worst=max(worst,d)
    return worst
def witness(program,p):
    r=subprocess.run([program,str(p)],capture_output=True,text=True,timeout=120)
    if r.returncode:return None
    return json.loads(r.stdout)
def skins(ours,old,new,was):
    """What the bones hold after every triangle was parted into six. Judged from outside: the weights that Nifly finds against ours; and, both read by Nifly, old points against the same points in the
    old file, and the faces of each piece of the body, which have to be six times as many. A vertex of the old file may hang on more than four bones; the game takes four, so those are counted apart."""
    out={"shapes":sum(bool(s.skin) for s in ours.values()),"pieces":sum(len(s.skin.get("body") or ()) for s in ours.values() if s.skin)}
    if not new or not was:return out
    def held(z):
        rows=[{} for _ in range(z["vertices"])]
        for name,some in z["bones"].items():
            for v,w in some:
                if w>0:rows[v][name]=rows[v].get(name,0)+w
        return [{k:w/sum(r.values()) for k,w in r.items()} for r in rows]
    apart=lambda x,y:max((abs(x.get(k,0)-y.get(k,0)) for k in x.keys()|y.keys()),default=0);ours_=[s for s in ours.values()];mine=0;kept=0;count=0;less=0;five=0;whole=True;bare=0
    for i,s in enumerate(ours_):
        if not s.skin:continue
        z=next(x for x in new["shapes"] if x["name"]==s.name and x["vertices"]==len(s.at) and max(math.dist(p,q) for p,q in zip(x["at"],s.at))<1e-3);o=next(x for k,t in old.items() if k==list(ours)[i] for x in was["shapes"] if x["name"]==t.name and x["vertices"]==len(t.at) and max(math.dist(p,q) for p,q in zip(x["at"],t.at))<1e-3);a,b=held(z),held(o);key=lambda j:f"{j} {s.bones[j]}"
        bare+=sum(not x for x in a);mine=max(mine,*(apart(x,{k:sum(w for w,j in zip(ws,js) if key(j)==k) for k in map(key,js)}) for x,ws,js in zip(a,s.weights,s.joints)));table={}
        for p,x in zip(z["at"],a):table.setdefault(tuple(round(v,2) for v in p),[]).append((p,x))
        for p,x in zip(o["at"],b):
            if len(x)>4:five+=1;continue
            k=[round(v,2) for v in p];c=[w for i in (-1,0,1) for j in (-1,0,1) for l in (-1,0,1) for q,w in table.get(tuple(round(v+.01*e,2) for v,e in zip(k,(i,j,l))),()) if math.dist(p,q)<2e-3];d=min((apart(x,y) for y in c),default=1.0);count+=1;kept=max(kept,d);less+=d>.01
        whole&=Counter({k:6*v for k,v in Counter(o["face_parts"]).items()})==Counter(z["face_parts"]) and o["body"]==z["body"]
    return {**out,"nifly_and_we_apart":round(mine,5),"old_points":count,"old_points_farthest":round(kept,5),"old_points_off_by_more_than_0.01":less,"held_by_no_bone":bare,"old_points_on_more_than_four_bones":five,"each_piece_has_six_times_its_faces":whole}
def main():
    a=argparse.ArgumentParser();a.add_argument("folder",type=Path);a.add_argument("--work",type=Path,required=True);a.add_argument("--blender",default="blender");a.add_argument("--witness");a.add_argument("--out",type=Path);a.add_argument("--skins",action="store_true");a=a.parse_args();a.work.mkdir(parents=True,exist_ok=True);w=a.work.absolute();found,look=models(a.folder);jobs=[];rows=[];have={}
    for i,(h,(name,b)) in enumerate(sorted(found.items(),key=lambda x:x[1][0])):
        row={"model":name,"sha256":h,"bytes":len(b)};rows.append(row);t=time.monotonic()
        try:n=nif.Nif(b);g,d=nif.to_glb(b,look)
        except ValueError as e:row["status"]=str(e);continue
        good=nif.shapes(n)[0];fixed=[why for s in good if s.skin and (why:=nif._fixed(n,s))]
        if a.skins and (not any(s.skin for s in good) or fixed):
            rows.pop()
            if fixed:rows.append({**row,"status":"a skin that stays as it is: "+fixed[0]})
            continue
        row.update(status="read",stream=n.stream,parts=len(n.blocks),unknown_parts=sorted(Counter(k for j,k in enumerate(n.kinds) if n.part(j) is None).items()),shapes=len(good),vertices=sum(len(s.at) for s in good),skins=sum(bool(s.bones) for s in good),pictures=d["pictures"],same_bytes_untouched=(nif.from_glb(b,g)[0]==b if good else bytes(n)==b),seconds=round(time.monotonic()-t,2));f=w/f"{i:02}";(f.with_suffix(".nif")).write_bytes(b);(f.with_suffix(".glb")).write_bytes(g)
        if good:
            for do in ("nothing","move",*(() if row["skins"] and (fixed or not all(s.weights for s in good if s.skin)) else ("more",))):jobs.append({"in":str(f)+".glb","out":f"{f}-{do}.glb","do":do,**({"picture":f"{f}-{do}.png"} if do!="more" else {})});have[jobs[-1]["out"]]=(row,b,do,f)
    job=w/"job.json";job.write_text(json.dumps(jobs));t=time.monotonic();p=subprocess.run([a.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(job)],capture_output=True,text=True,timeout=1500);(w/"blender.log").write_text(p.stdout+p.stderr);r=json.loads((w/"job.json.out.json").read_text());again=[]
    for x,j in zip(r["rows"],jobs):
        row,b,do,f=have[j["out"]];e=row.setdefault("blender",{})[do]={k:x[k] for k in ("error","moved","bones","images") if x.get(k)};e["vertices"]=sum(m["vertices"] for m in x.get("meshes",[]));e["keeps_numbers"]=all(m["attributes"] for m in x.get("meshes",[]))
        if x.get("error"):continue
        try:new,said=nif.from_glb(b,Path(j["out"]).read_bytes())
        except ValueError as err:e["back"]=str(err);continue
        q=Path(f"{f}-{do}.nif");q.write_bytes(new);e["back"]=dict(Counter(s["state"] for s in said));e["changed_parts"]=sum(m!=n for m,n in zip(nif.Nif(b).blocks,nif.Nif(new).blocks));e["same_bytes"]=new==b;ours={nif._key(s):s for s in nif.shapes(nif.Nif(new))[0]};old={nif._key(s):s for s in nif.shapes(nif.Nif(b))[0]};e["changed"]={k:sum(s.get(k,0) for s in said) for k in ("moved","uv","normals","colors") if any(s.get(k) for s in said)}
        if do=="more":
            # Every old point has to be there still, and the new ones lie inside the old box.
            e["old_points_farthest"]=max(far(s.at,ours[k].at) for k,s in old.items());box=lambda s:[f(p[i] for p in s.at) for f in (min,max) for i in range(3)];e["box_differs"]=max(abs(x-y) for k,s in old.items() for x,y in zip(box(s),box(ours[k])))
        else:
            # What Blender was told is known: the upper half of each mesh goes up by a tenth (its z is the second number of the file). So the right answer does not come from our own reader of the .glb.
            wrong=0
            for k,s in old.items():
                z=[p[1] for p in s.at];lo,hi=min(z),max(z);up=((hi-lo)/10 or 1) if do=="move" else 0;wrong=max(wrong,max(math.dist(q,(p[0],p[1]+(up if p[1]>(lo+hi)/2 else 0),p[2])) for p,q in zip(s.at,ours[k].at)))
            e["farthest_from_the_right_place"]=wrong
        if a.witness:
            z=witness(a.witness,q);mine=[(s.name,len(s.at),len(s.faces)) for s in ours.values()];e["witness"]=None if z is None else {"same_shapes":sorted((s["name"],s["vertices"],s["faces"]) for s in z["shapes"])==sorted(mine),"farthest_place":max((far(s["at"],next(o for o in ours.values() if o.name==s["name"] and len(o.at)==s["vertices"]).at) for s in z["shapes"] if any(o.name==s["name"] and len(o.at)==s["vertices"] for o in ours.values())),default=None)}
        if do=="more" and row["skins"]:e["skins"]=skins(ours,old,witness(a.witness,q) if a.witness else None,witness(a.witness,Path(str(f)+".nif")) if a.witness else None)
        if do=="nothing":g2,_=nif.to_glb(new,look);(w/f"{f.name}-again.glb").write_bytes(g2);again.append({"in":str(w/f"{f.name}-again.glb"),"do":"nothing","picture":f"{f}-again.png"})
    job=w/"again.json";job.write_text(json.dumps(again));p=subprocess.run([a.blender,"-b","--factory-startup","-P",str(ROOT/"scripts/blender-models.py"),"--",str(job)],capture_output=True,text=True,timeout=1500);(w/"again.log").write_text(p.stdout+p.stderr)
    from PIL import Image,ImageChops,ImageStat
    for row,b,do,f in have.values():
        if do!="move" or not row.get("blender"):continue
        im={k:Image.open(q).convert("RGB") for k in ("nothing","again","move") if (q:=Path(f"{f}-{k}.png")).is_file()};diff=lambda x,y:round(sum(ImageStat.Stat(ImageChops.difference(im[x],im[y])).mean)/3/255,5) if x in im and y in im else None;row["pictures_differ"]={"original_and_back":diff("nothing","again"),"original_and_moved":diff("nothing","move"),"spread_of_the_original":round(max(ImageStat.Stat(im["nothing"]).stddev),2) if "nothing" in im else None}
    out={"schema_version":1,"kind":"models","blender":r["blender"],"seconds_in_blender":round(time.monotonic()-t,1),"witness":bool(a.witness),"rows":rows};text=json.dumps(out,indent=1)
    if a.out:a.out.write_text(text+"\n",encoding="utf-8",newline="\n")
    for x in rows:print(json.dumps(x))
main()
