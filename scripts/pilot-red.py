"""Resources and archives of REDengine 4, held against WolvenKit 9.1.1 (GPL-3.0), which runs as a program of its own.

    python scripts/pilot-red.py SAMPLES WORK --wolvenkit "dotnet WolvenKit.CLI.dll" [--oodle LIBRARY] [--out RESULT.json]

SAMPLES holds the public mods that scripts/samples.py fetches. WORK has to be empty. What is asked:
  read     every resource of the mods read by our reader against the JSON that WolvenKit makes of the same resource, value by value, and written again byte for byte
  archive  every archive laid out again by our writer, byte for byte; with ooz also the content of each file against what WolvenKit takes out
  write    small archives of ours with changed materials and textures: listed and taken out by WolvenKit, and its JSON has to tell what we changed
  pictures (Windows only, WolvenKit turns no picture on Linux) our textures in every format turned into a .dds and a .png by WolvenKit, and its own textures read by us
Nothing here opens the game: that only the owner of a copy can do."""
import argparse,base64,collections,hashlib,json,math,os,platform,shlex,struct,subprocess,sys,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import assets,cr2w,dds,oodle,redarchive,redtex,repack
from reverseforge.cr2w import Node
val=lambda j:j["$value"] if isinstance(j,dict) and "$value" in j else j
class Count:
    def __init__(self):self.c=collections.Counter();self.bad=[]
    def __call__(self,ok,what,*about):
        self.c[what]+=1
        if not ok:
            self.c[what+" WRONG"]+=1
            if len(self.bad)<20:self.bad.append([what,*(repr(x)[:120] for x in about)])
    def told(self):return {"checked":sum(v for k,v in self.c.items() if not k.endswith(" WRONG")),"wrong":sum(v for k,v in self.c.items() if k.endswith(" WRONG")),"by_kind":dict(sorted(self.c.items())),"first_wrong":self.bad}
def same(f,n,j,at,seen,note):
    """One value of ours and everything below it against the JSON of WolvenKit."""
    k=n.kind
    if k=="class":
        if not isinstance(j,dict):return note(False,"class",at,n.type,j)
        note(j.get("$type",n.type)==n.type,"class",at,n.type,j.get("$type"))
        for a,x in n.v.items():
            if a=="(values)":
                js={next(z for z in y if z!="$type"):y for y in j.get("values",[])}
                for q,y in x.v.items():same(f,y,js[q][q],f"{at}/={q}",seen,note) if q in js else note(False,"value",at,q)
            elif a in j:same(f,x,j[a],f"{at}/{a}",seen,note)
            else:note(False,"property",at,a)
    elif k=="list":
        j=j["Elements"] if isinstance(j,dict) and "Elements" in j else j
        if not isinstance(j,list):return note(False,"list",at,len(n.v),j)
        note(len(j)==len(n.v),"list",at,len(n.v),len(j))
        for i,(x,y) in enumerate(zip(n.v,j)):same(f,x,y,f"{at}[{i}]",seen,note)
    elif k=="number":
        v=val(j);real=n.type in ("Float","Double")
        try:v=bool(v) if n.type=="Bool" else float(v) if real else int(v)
        except (TypeError,ValueError):return note(False,"number",at,n.v,j)
        note(math.isclose(v,n.v,rel_tol=1e-6,abs_tol=1e-9) if real else v==n.v,"number",at,n.v,j)
    elif k=="name":note((val(j) or "") in (n.v,"None" if n.v in ("","None") else n.v),"name",at,n.v,j)
    elif k=="names":note(sorted(x.strip() for x in str(val(j)).split(",") if x.strip())==sorted(n.v),"name",at,n.v,j)
    elif k=="text":note((val(j) or "")==n.v,"text",at,n.v,j)
    elif k=="file":u=f.uses[n.v][0] if n.v is not None else "";v=(val(j.get("DepotPath")) if isinstance(j,dict) else j) or "";note(("" if v in ("0",0) else v) in (u,u.lower(),str(redarchive.key(u))),"file",at,u,j)
    elif k=="object":
        if n.v is None:note(j is None,"object",at,None,j)
        elif isinstance(j,dict) and "Data" in j and n.v not in seen:seen.add(n.v);note(True,"object",at);same(f,f.objects[n.v],j["Data"],at+"*",seen,note)
    elif k=="buffer" and isinstance(j,dict) and isinstance(j.get("Bytes"),str) and n.v is not None:
        b=f.buffers[n.v][1]
        if b is not None and len(b)==f.buffers[n.v][2]:note(base64.b64decode(j["Bytes"])==b,"buffer",at,len(b))
class Wolven:
    def __init__(self,command,work):self.c=shlex.split(command,posix=os.name!="nt");self.c=[x.strip('"') for x in self.c];self.work=work;self.n=0;self.lock=threading.Lock()
    def __call__(self,*a,out=True):
        args=[*self.c,*map(str,a)]
        if out:
            with self.lock:self.n+=1;to=self.work/f"w{self.n:03}"
            to.mkdir();args+=["-o",str(to)]
        r=subprocess.run(args,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=300);self.said=(r.stdout+r.stderr)[-1500:]
        return (to if out else r.stdout)
def files(d,end=""):return sorted(p for p in d.rglob("*"+end) if p.is_file())
def asked(w,folder):
    """{path in the JSON: the JSON} of every resource below a folder."""
    out={}
    for p in files(w("convert","serialize",folder),".json"):
        if p.stat().st_size>3:d=json.loads(p.read_text(encoding="utf-8-sig"));out[Path(d["Header"]["ArchiveFileName"]).as_posix().casefold()]=d["Data"]["RootChunk"]
    return out
def grid(w,h,seed):
    """A picture with a clear up, left, and colours: no two corners are alike."""
    from PIL import Image
    i=Image.new("RGBA",(w,h));i.putdata([(x*255//w,y*255//h,(x*seed+y)%64*2,255 if x+y>min(w,h)//3 else 128) for y in range(h) for x in range(w)]);return i
def xbm(like,how,image,work,mips=True,gamma=False):
    """A texture of ours: the public one with another compression, and our picture in it."""
    f=cr2w.File(like);f.unpacked();root=f.objects[0];form=redtex.PACKED.get(how) or redtex.PLAIN["TRF_TrueColor"];props={}
    if how:props["compression"]=Node("ETextureCompression","name",how)
    if gamma:props["isGamma"]=Node("Bool","number",True)
    if "setup" in root.v:root["setup"].v.update(props)
    else:
        rest=dict(root.v);last=rest.popitem();root.v={**rest,"setup":Node("STextureGroupSetup","class",props),last[0]:last[1]}
    p=work/f"{how or 'plain'}-{image.width}x{image.height}-{mips}-{gamma}.dds"
    flat=image.convert("RGB") if form[1] in ("bc1","bc5") else image.convert("L").convert("RGB") if form[1]=="bc4" else image
    dds.write(flat,p,kind={"bc4":"data","bc5":"normal-xy"}.get(form[1],"color"),format=form[1],header="dx10",mips=mips);b=bytearray(p.read_bytes());struct.pack_into("<I",b,128,form[3 if gamma else 2]);b=bytes(b)
    # The old pixels do not fit to the new name of the format any more, so they give way to one level of nothing first.
    blob=redtex._blob(f);head=blob["header"];row,n=redtex._level(form,bool(how),4,4)
    for node,k,v in ((root,"width",4),(root,"height",4),(head["sizeInfo"],"width",4),(head["sizeInfo"],"height",4),(head["textureInfo"],"mipCount",1),(head["textureInfo"],"textureDataSize",n),(head["textureInfo"],"sliceSize",n)):node.v[k].v=v
    one=head["mipMapInfo"].v[0];head["mipMapInfo"].v=[one];one["layout"].v["rowPitch"].v=row;one["layout"].v["slicePitch"].v=one["placement"].v["size"].v=n;f.buffers[blob.get("textureData")][1:]=[bytes(n),n]
    return bytes(redtex.put(f,b)),b
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("samples",type=Path);a.add_argument("work",type=Path);a.add_argument("--wolvenkit",required=True);a.add_argument("--oodle");a.add_argument("--out",type=Path);a=a.parse_args()
    began=time.monotonic();a.work.mkdir(parents=True,exist_ok=True)
    if any(a.work.iterdir()):raise SystemExit("WORK has to be empty")
    if a.oodle:os.environ["REVERSEFORGE_OODLE"]=str(Path(a.oodle).resolve())
    w=Wolven(a.wolvenkit,a.work);can=oodle.here() is not None;out={"system":platform.system(),"wolvenkit":w("--version",out=False).strip()[:40],"ooz":can,"archives":[]};note=Count();content=Count();taken={};texture=material=None
    mods=files(a.samples,".archive")
    def first(p):d=w("unbundle",p);return d,asked(w,d)
    with ThreadPoolExecutor(3) as pool:ready=list(pool.map(first,mods))
    print("WolvenKit read the mods",round(time.monotonic()-began,1),file=sys.stderr)
    for p,(d,js) in zip(mods,ready):
        k=redarchive.Pack(p);b=p.read_bytes();told,=struct.unpack_from("<I",b,40);at=sorted(k.parts);start,end=(at[0][0],at[-1][0]+at[-1][1]) if at else (172+told,)*2;t=a.work/"again.archive"
        redarchive._put(t,None,b[172:start],[b[start:end]],end,redarchive._index(k.raw,k.parts,k.needs),told);row={"name":p.name,"sha256":hashlib.sha256(b).hexdigest(),"files":len(k.rows),"index_agrees":k.agrees,"written_again_byte_for_byte":t.read_bytes()==b};t.unlink();theirs=files(d);row["taken_out_by_wolvenkit"]=len(theirs);ours={x["path"]:x for x in k.rows if not x["problem"]};row["readable_here"]=len(ours)
        by={r[0]:x for r,x in zip(k.raw,k.rows)};row["values_held"]=0
        for q in theirs:
            c=q.read_bytes();name=q.relative_to(d).as_posix();h=int(q.stem) if q.stem.isdigit() else redarchive.key(name);r=by.get(h)
            if c[:4]!=b"CR2W":
                if r and not r["problem"]:content(b"".join(k.pieces(r))==c,"file",name)
                continue
            f=cr2w.File(c);note(bytes(f)==c,"resource written again",name);plain=all(x[1] is None or len(x[1])==x[2] for x in f.buffers) or can
            if plain and r and not r["problem"]:m=cr2w.ready(c);content(cr2w.ready(b"".join(k.pieces(r)))==m,"resource",name)
            if plain:f.unpacked()
            j=js.get(q.as_posix().casefold())
            if j is not None:n=sum(note.c.values());same(f,f.objects[0],j,name,{0},note);row["values_held"]+=sum(note.c.values())-n
            if f.objects[0].type=="CBitmapTexture" and (texture is None or len(c)<len(texture)) and j is not None:
                # Without ooz the pixels come from the JSON.
                if not plain:f.buffers[0][1]=base64.b64decode(j["renderTextureResource"]["renderResourceBlobPC"]["Data"]["textureData"]["Bytes"])
                texture=bytes(f)
            if material is None and f.objects[0].type=="CMaterialInstance" and any(x.kind=="file" and x.v is not None for x in (f.objects[0].v.get("(values)") or Node("","class",{})).v.values()):material=c
        out["archives"].append(row)
    out["read"]=note.told();out["content"]=content.told()
    # ---- what we write
    made={};pictures={};wrote=Count();small=a.work/"textures";small.mkdir();sizes=((64,32),(256,256),(16,128))
    for i,how in enumerate([None,*redtex.PACKED]):
        if how and redtex.PACKED[how][1] is None:continue
        gamma=bool(how) and redtex.PACKED[how][2]!=redtex.PACKED[how][3]
        for g in ((False,True) if gamma else (False,)):
            im=grid(*sizes[i%3],i+2);name=f"reverseforge\\pilot\\t_{(how or 'plain').lower()}{'_srgb' if g else ''}.xbm";made[name],pictures[name]=xbm(texture,how,im,small,mips=i%2==0 or g,gamma=g)
    f=cr2w.File(material);values=f.objects[0]["(values)"].v;k,n=next((k,n) for k,n in values.items() if n.kind=="file" and n.v is not None);f.uses[n.v][0]="reverseforge\\pilot\\t_plain.xbm"
    for x in values.values():
        if x.kind=="number" and x.type=="Float":x.v=0.625
    made["reverseforge\\pilot\\m.mi"]=bytes(f);mod=a.work/"reverseforge_pilot.archive";repack.make(mod,made,"archive-12");listed=w("archiveinfo",mod,"--list",out=False);d=w("unbundle",mod);js=asked(w,d)
    for name,b in made.items():
        q=d/name.replace("\\","/");wrote(name in listed,"listed",name);wrote(q.is_file() and q.read_bytes()==b,"taken out byte for byte",name);j=js.get(q.as_posix().casefold());wrote(j is not None,"understood",name)
        if j is None:continue
        x=cr2w.File(b);same(x,x.objects[0],j,name,{0},wrote)
        # A name that WolvenKit does not know would come back as another one or as none.
        if name.endswith("xbm") and x.objects[0].get("setup","compression"):wrote(j["setup"]["compression"]==x.objects[0].get("setup","compression"),"name of the compression",j["setup"]["compression"])
    # the same archive changed: one file of it, with everything else where it was
    two=a.work/"changed.archive";n="reverseforge\\pilot\\t_plain.xbm";new=bytes(redtex.put(cr2w.File(made[n]),pictures[n][:148]+bytes(255-x for x in pictures[n][148:])));repack.change(mod,two,{n:new});d=w("unbundle",two)
    for name,b in made.items():wrote((d/name.replace("\\","/")).read_bytes()==(new if name==n else b),"taken out of the changed archive",name)
    out["written"]={"files":len(made),"size":mod.stat().st_size,**wrote.told()}
    # ---- pictures
    if os.name=="nt":
        from PIL import Image
        seen=Count();game=a.work/"game";(game/"archive/pc/content").mkdir(parents=True);rows=[]
        for form in ("dds","png"):
            d=w("uncook",mod,"--uext",form,"-gp",game);got={p.stem:p for p in files(d,"."+form)};out["said_"+form]=w.said[-400:]
            for name,b in pictures.items():
                q=got.get(name.rsplit("\\",1)[1][:-4]);seen(q is not None,form+" made",name)
                if q is None:continue
                if form=="dds":
                    c=q.read_bytes();x,y=assets.dds(c),assets.dds(b);ten=c[84:88]==b"DX10";rows.append({"name":name,"ours":y["format"],"theirs":x["format"],"levels":[y["mips"],x["mips"]],"pixels":c[148 if ten else 128:]==b[148:]});seen((x["width"],x["height"],x["mips"])==(y["width"],y["height"],y["mips"]),"size and levels",x,y);seen(x["format"].replace("_SRGB","")==y["format"].replace("_SRGB",""),"format",x,y)
                    seen(rows[-1]["pixels"],"pixels byte for byte",name)
                else:
                    o=dds.decode(dds.parse(b));i=Image.open(q).convert("RGBA");i2=o if isinstance(o,Image.Image) else Image.fromarray(o);i2=i2.convert("RGBA")
                    way=lambda u:sum(abs(s-t) for m,n in zip(i.resize((16,16)).getdata(),u.resize((16,16)).getdata()) for s,t in zip(m[:2],n[:2]))/512
                    rows.append({"name":name,"png_as_ours":round(way(i2),2),"png_upside_down":round(way(i2.transpose(Image.Transpose.FLIP_TOP_BOTTOM)),2)})
        src=a.work/"raw";src.mkdir();im=grid(64,32,3)
        for n in ("own_d","own_n","own_r"):im.convert("RGB").save(src/f"{n}.png")
        d=w("import",src);out["said_import"]=w.said[-400:]
        for q in files(d,".xbm"):
            f=cr2w.File(q.read_bytes());r={"name":q.name,"setup":f.objects[0]["setup"].plain() if "setup" in f.objects[0].v else None,**assets.one(q.read_bytes(),{})};seen(bytes(f)==q.read_bytes(),"made by WolvenKit, written again",q.name);seen("format" in r,"made by WolvenKit, read",r)
            if can and "format" in r:
                o=dds.decode(dds.parse(redtex.dds(f))) if r["format"].startswith(("BC1","BC3","BC4","BC5","BC7","R8G8B8A8")) else None
                if o is not None:o=(o if isinstance(o,Image.Image) else Image.fromarray(o)).convert("RGBA");m=lambda u:sum(abs(s-t) for x,y in zip(o.getdata(),u.getdata()) for s,t in zip(x[:2],y[:2]))/(2*64*32);r["as_the_picture"]=round(m(im),2);r["upside_down"]=round(m(im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)),2)
            rows.append(r)
        out["pictures"]={**seen.told(),"rows":rows}
    out["seconds"]=round(time.monotonic()-began,1);out["scope"]="WolvenKit is no game. That Cyberpunk 2077 loads these files is not shown here."
    print(json.dumps(out,indent=1,ensure_ascii=False,default=str)[:9000])
    if a.out:a.out.write_text(json.dumps(out,indent=1,ensure_ascii=False,default=str)+"\n",encoding="utf-8",newline="\n")
    bad=out["read"]["wrong"]+out["content"]["wrong"]+out["written"]["wrong"]+out.get("pictures",{}).get("wrong",0)+sum(not x["written_again_byte_for_byte"] for x in out["archives"]);return bool(bad)
if __name__=="__main__":raise SystemExit(main())
