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
from reverseforge import assets,cr2w,dds,gltf,oodle,redarchive,redmesh,redtex,repack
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
def whole(c,j):
    """A resource with its buffers open. Without ooz they come from the JSON of WolvenKit, where it gives them as bytes; what it opened itself is left empty."""
    f=cr2w.File(c);have=[]
    def walk(x):
        if isinstance(x,dict):
            if isinstance(x.get("Bytes"),str):have.append(base64.b64decode(x["Bytes"]))
            for v in x.values():walk(v)
        elif isinstance(x,list):
            for v in x:walk(v)
    walk(j)
    for k in f.buffers:
        if len(k[1])!=k[2]:k[1]=next((h for h in have if len(h)==k[2]),b"");k[2]=len(k[1])
    x=f.objects[0].v.get("localMaterialBuffer")
    if x is not None and not f.buffers[x.get("rawData")][1]:x.v.pop("rawData")
    return bytes(f)
def finer(m):
    """Every face as four, with the points half way."""
    at,uv,no,co=([list(x) for x in m[k]] for k in ("at","uv","normals","colors"));half={};faces=[]
    def mid(a,b):
        k=(min(a,b),max(a,b))
        if k not in half:
            half[k]=len(at)
            for r in (at,uv,co):r.append([(x+y)/2 for x,y in zip(r[a],r[b])])
            no.append(gltf._unit([x+y for x,y in zip(no[a],no[b])]))
        return half[k]
    for a,b,c in m["faces"]:x,y,z=mid(a,b),mid(b,c),mid(c,a);faces+=[(a,x,z),(x,b,y),(z,y,c),(x,y,z)]
    return {"at":at,"uv":uv,"normals":no,"colors":co,"faces":faces}
def made_glb(all_):
    g=gltf.Glb({})
    for m in all_:g.d["nodes"].append({"name":m["name"],"mesh":g.mesh(m["name"],**{k:m[k] for k in ("at","uv","normals","faces")},colors=[[round(v*255) for v in x] for x in m["colors"]])})
    g.d["scenes"][0]["nodes"]=list(range(len(all_)));return bytes(g)
def models(w,work,mods,ready,can):
    """Our .glb of public models against the one of WolvenKit, then the same models changed by us and read by it again."""
    seen=Count();rows=[];game=work/"play";(game/"archive/pc/content").mkdir(parents=True);made={};want={};show=lambda p:{q.relative_to(d).as_posix().casefold():gltf.read(q.read_bytes()) for d in [w("uncook",p,"-w","*.mesh","--mesh-export-type","MeshOnly","-gp",game)] for q in files(d,".glb")}
    def near(a,b,name):
        seen(len(a)==len(b),"parts",name,len(a),len(b))
        for x,y in zip(a,b):
            seen(len(x["at"])==len(y["at"]) and x["faces"]==y["faces"],"faces",name,len(x["at"]),len(y["at"]))
            for k,by in (("at",1e-6),("uv",1e-6),("normals",2e-6),("colors",1e-6)):
                if x[k] or y[k]:far=max((abs(s-t) for p,q in zip(x[k],y[k]) for s,t in zip(p,q)),default=9);seen(len(x[k])==len(y[k]) and far<=by*max(1,*(abs(v) for p in x["at"] for v in p)),k,name,far)
    for p,(d,js) in zip(mods,ready):
        own={}
        for q in files(d,".mesh"):
            try:c=whole(q.read_bytes(),js[q.as_posix().casefold()]) if not can else cr2w.ready(q.read_bytes());redmesh.Model(c);own[q.relative_to(d).as_posix()]=c
            except (ValueError,KeyError) as e:rows.append({"mod":p.name,"model":q.name,"not_shown":str(e)[:120]})
        if not own:continue
        theirs=show(p)
        for n,c in own.items():
            t=theirs.get(n.casefold()[:-5]+".glb");seen(t is not None,"made by both",n)
            if t is None:continue
            m=gltf.read(redmesh.to_glb(c)[0]);near(m,t,n);rows.append({"mod":p.name,"model":n,"vertices":sum(len(x["at"]) for x in m),"faces":sum(len(x["faces"]) for x in m)});seen(redmesh.from_glb(c,redmesh.to_glb(c)[0])[0]==c,"unchanged comes back byte for byte",n)
            moved=[{**x,"at":[[v[0]*1.5,v[1]+.25,v[2]] for v in x["at"]]} for x in m];fine=[{**x,**finer(x)} for x in m]
            for key,x in (("moved",moved),("finer",fine)):k=f"reverseforge\\pilot\\{key}_{len(made)}.mesh";made[k],said=redmesh.from_glb(c,made_glb(x));want[k]=x;rows[-1][key]=said
    if made:
        p=work/"models.archive";repack.make(p,made,"archive-12");theirs=show(p);js=asked(w,w("unbundle",p))
        for k,b in made.items():
            t=theirs.get(k.replace("\\","/").casefold()[:-5]+".glb");seen(t is not None,"our changed model made by WolvenKit",k);seen(any(j.endswith(k.replace("\\","/").casefold()) for j in js),"understood",k)
            if t:
                near(gltf.read(redmesh.to_glb(b)[0]),t,k)
                for x,y in zip(want[k],t):
                    size=max(abs(v) for p in x["at"] for v in p);far=max(abs(s-u) for p,q in zip(x["at"],y["at"]) for s,u in zip(p,q));seen(far<=size*4e-5,"the points that we asked for",k,far)
    return {**seen.told(),"rows":rows}
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("samples",type=Path);a.add_argument("work",type=Path);a.add_argument("--wolvenkit",required=True);a.add_argument("--oodle");a.add_argument("--models",action="store_true",help="the part with models also without ooz: a model then loses its own materials");a.add_argument("--out",type=Path);a=a.parse_args()
    began=time.monotonic();a.work=a.work.resolve();a.work.mkdir(parents=True,exist_ok=True)
    if any(a.work.iterdir()):raise SystemExit("WORK has to be empty")
    if a.oodle:os.environ["REVERSEFORGE_OODLE"]=str(Path(a.oodle).resolve())
    w=Wolven(a.wolvenkit,a.work);can=oodle.here() is not None;out={"system":platform.system(),"wolvenkit":w("--version",out=False).strip()[:40],"ooz":can,"archives":[]};note=Count();content=Count();taken={};texture=material=None;kinds={}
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
            f=cr2w.File(c);note(bytes(f)==c,"resource written again",name);note(cr2w.plant(f,json.loads(json.dumps(cr2w.tree(f))))==[] and bytes(f)==c,"through JSON unchanged",name)
            if q.suffix not in kinds or len(c)<len(kinds[q.suffix]) and f.objects[0].kind=="class" and len(c)>900:kinds[q.suffix]=c
            plain=all(x[1] is None or len(x[1])==x[2] for x in f.buffers) or can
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
    if can or a.models:out["models"]=models(w,a.work,mods,ready,can)
    out["read"]=note.told();out["content"]=content.told()
    # ---- what we write
    made={};pictures={};wrote=Count();small=a.work/"textures";small.mkdir();sizes=((64,32),(256,256),(16,128))
    for i,how in enumerate([None,*redtex.PACKED]):
        if how and redtex.PACKED[how][1] is None:continue
        gamma=bool(how) and redtex.PACKED[how][2]!=redtex.PACKED[how][3]
        for g in ((False,True) if gamma else (False,)):
            im=grid(*sizes[i%3],i+2);name=f"reverseforge\\pilot\\t_{(how or 'plain').lower()}{'_srgb' if g else ''}.xbm";made[name],pictures[name]=xbm(texture,how,im,small,mips=i%2==0 or g,gamma=g)
    for end,c in sorted(kinds.items()):
        # one resource of each kind of the public mods, one number, one word and one list of it changed through JSON
        f=cr2w.File(c)
        if not all(x[1] is not None and len(x[1])==x[2] for x in f.buffers):
            if not can:continue
            f.unpacked()
        t=json.loads(json.dumps(cr2w.tree(f)));left={float:1,str:1};todo=t["objects"][:];touched=0
        while todo and any(left.values()):
            x=todo.pop(0)
            for k,v in (list(x.items()) if isinstance(x,dict) else []):
                if type(v) is float and left[float]:x[k]=0.375 if v!=0.375 else 0.5;left[float]=0;touched+=1
                elif k=="name" and isinstance(v,str) and v and left[str]:x[k]="reverseforge_"+v[:20];left[str]=0;touched+=1
            todo+=[v for v in (x.values() if isinstance(x,dict) else x if isinstance(x,list) else ()) if isinstance(v,(dict,list))]
        said=cr2w.plant(f,t);wrote(len(said)==touched,"changed through JSON",end,said)
        if touched:made[f"reverseforge\\pilot\\own{end}"]=bytes(f)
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
                o=dds.decode(dds.parse(b));o=(o if isinstance(o,Image.Image) else Image.fromarray(o)).convert("RGBA").transpose(Image.Transpose.FLIP_TOP_BOTTOM);y=assets.dds(b);one=y["format"][:3]=="BC4";count=1 if one else 2 if y["format"][:3]=="BC5" else 4
                if form=="dds":
                    # WolvenKit opens the blocks and turns the picture, so its .dds holds plain pixels.
                    c=q.read_bytes();x=assets.dds(c);ten=c[84:88]==b"DX10";plain={"BC4":"R8_UNORM","BC5":"R8G8_UNORM"}.get(y["format"][:3],"R8G8B8A8_UNORM"+("_SRGB" if "SRGB" in y["format"] else ""));w_,h_=y["width"],y["height"];px=c[148 if ten else 128:][:w_*h_*count]
                    seen((x["width"],x["height"],x["format"])==(w_,h_,plain),"size and format",name,x,y);mine=b"".join(bytes(p[:count]) for p in o.getdata());far=max(abs(s-t) for s,t in zip(mine,px));rows.append({"name":name,"ours":y["format"],"theirs":x["format"],"levels":[y["mips"],x["mips"]],"largest_difference":far});seen(len(px)==len(mine) and far<=3,"every pixel, turned",name,far)
                else:
                    i=Image.open(q).convert("RGBA");far=max(abs(s-t) for p,r in zip(i.getdata(),o.getdata()) for s,t in zip(p[:count],r[:count]));rows.append({"name":name,"png_largest_difference":far});seen(i.size==o.size and far<=3,"every pixel of the .png",name,far)
        src=a.work/"raw";src.mkdir();im=grid(64,32,3)
        for n in ("own_d","own_n","own_r"):im.convert("RGB").save(src/f"{n}.png")
        d=w("import",src);out["said_import"]=w.said[-400:]
        for q in files(d,".xbm"):
            f=cr2w.File(q.read_bytes());r={"name":q.name,"setup":f.objects[0]["setup"].plain() if "setup" in f.objects[0].v else None,**assets.one(q.read_bytes(),{})};seen(bytes(f)==q.read_bytes(),"made by WolvenKit, written again",q.name);seen("format" in r,"made by WolvenKit, read",r)
            if can and "format" in r:
                o=dds.decode(dds.parse(redtex.dds(f))) if r["format"].startswith(("BC1","BC3","BC4","BC5","BC7","R8G8B8A8")) else None
                if o is not None:o=(o if isinstance(o,Image.Image) else Image.fromarray(o)).convert("RGBA");m=lambda u:sum(abs(s-t) for x,y in zip(o.getdata(),u.getdata()) for s,t in zip(x[:2],y[:2]))/(2*64*32);r["difference_when_turned"]=round(m(im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)),3);seen(r["difference_when_turned"]<2,"made by WolvenKit, pixels",q.name,r["difference_when_turned"])
            rows.append(r)
        out["pictures"]={**seen.told(),"rows":rows}
    out["seconds"]=round(time.monotonic()-began,1);out["scope"]="WolvenKit is no game. That Cyberpunk 2077 loads these files is not shown here."
    print(json.dumps(out,indent=1,ensure_ascii=False,default=str)[:9000])
    if a.out:a.out.write_text(json.dumps(out,indent=1,ensure_ascii=False,default=str)+"\n",encoding="utf-8",newline="\n")
    bad=out["read"]["wrong"]+out["content"]["wrong"]+out["written"]["wrong"]+out.get("pictures",{}).get("wrong",0)+out.get("models",{}).get("wrong",0)+sum(not x["written_again_byte_for_byte"] for x in out["archives"]);return bool(bad)
if __name__=="__main__":raise SystemExit(main())
