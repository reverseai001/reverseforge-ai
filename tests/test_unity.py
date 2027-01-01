"""Bundles of Unity. The small ones here are written by the tests, and UnityPy opens them where it is installed. Unity itself opens none of them here."""
import contextlib,importlib.util,io,json,lzma,math,struct,unittest
from pathlib import Path
from unittest import mock
from reverseforge import cli,gltf,graphics,identify,inside,rework,studies,unity,unity_mesh
from tests.test_purpose import paint,pillow
from tests.test_repack import Base,texture

ENGINE="2022.3.16f1"
def fs(files,*,flags=0x40,engine=ENGINE,block=0,pack=lambda b:b,lie=0):
    """A bundle: [(name, content)] in one block."""
    body=b"".join(b for _,b in files);kept=pack(body);x=bytes(16)+struct.pack(">I",1)+struct.pack(">IIH",len(body)+lie,len(kept),block)+struct.pack(">I",len(files));at=0
    for n,b in files:x+=struct.pack(">qqI",at,len(b),4 if "." not in n else 0)+n.encode()+b"\0";at+=len(b)
    head=unity.MAGIC+struct.pack(">I",8)+b"5.x.x\0"+engine.encode()+b"\0";start=len(head)+20;pad=-start%16;return head+struct.pack(">qIII",start+pad+len(x)+len(kept),len(x),len(x),flags)+bytes(pad)+x+kept
def raw_lzma(b):
    return struct.pack("<BI",93,1<<20)+lzma.compress(b,lzma.FORMAT_RAW,filters=[{"id":lzma.FILTER_LZMA1,"dict_size":1<<20,"lc":3,"lp":0,"pb":2}])
class Index(Base):
    """What is known before anything of another program runs."""
    def test_the_index(self):
        d=unity.index(fs([("CAB-a",b"x"*40),("CAB-a.resS",b"yz")]));self.assertEqual((d["engine"],d["unpacked"],[(n,s) for n,_,s,_ in d["files"]]),(ENGINE,42,[("CAB-a",40),("CAB-a.resS",2)]))
    def test_what_is_refused(self):
        good=fs([("CAB-a",b"x"*40)])
        for b,why in ((good[:-1],"not whole"),(fs([("a",b"x")],flags=0x1040),"encrypted"),(fs([("a",b"x")],flags=0x240,engine="2019.4.1f1"),"encrypted"),(fs([("a",b"x")],lie=2**30),"too large"),(b"UnityFS\0"+bytes(9),"index"),(b"UnityRaw"+bytes(90),"no bundle")):
            with self.assertRaisesRegex(ValueError,why):unity.index(b)
        for i in range(0,len(good)):
            with contextlib.suppress(ValueError):unity.index(good[:i]+bytes([good[i]^255])+good[i+1:])
    def test_a_small_block_cannot_fill_the_memory(self):
        b=raw_lzma(bytes(5_000_000));self.assertEqual(len(unity._unlzma(b,5_000_000)),5_000_000)
        for n in (1000,5_000_001):
            with self.assertRaises(ValueError):unity._unlzma(b,n)
    def test_the_file_is_known_and_the_missing_program_is_named(self):
        p=self.put(fs([("CAB-a",b"x"*40)]),"own.bundle");self.assertEqual(inside.pack_kind(p),"UNITYFS");self.assertEqual(identify.identify(p)["format"],"UNITYFS")
        with mock.patch.object(unity,"here",return_value=False),self.assertRaisesRegex(ValueError,"pip install UnityPy=="):inside.look(p)
    def test_plain_pixels_in_every_order(self):
        rgba=bytes(range(16))
        for form in (4,5,14):self.assertEqual(unity._wide(form,unity._narrow(form,rgba)),rgba)
        self.assertEqual(unity._narrow(5,rgba)[:4],b"\3\0\1\2")
        for form in (1,3,8,63):
            with self.assertRaisesRegex(ValueError,"no place"):unity._narrow(form,rgba)
        self.assertEqual(unity._narrow(3,b"\1\2\3\xff"),b"\1\2\3");self.assertEqual(unity._narrow(1,b"\xff\xff\xff\7"),b"\7")

# ---- with UnityPy: a file of objects, written from its own description of the types

def blank(n):
    if n.m_Type=="string":return ""
    if n.m_Type=="TypelessData":return b""
    if n.m_Children and n.m_Children[0].m_Type=="Array":return []
    if n.m_Type=="pair":return tuple(map(blank,n.m_Children))
    return {c.m_Name:blank(c) for c in n.m_Children} if n.m_Children else 0
def asset(objects,engine=ENGINE,platform=19):
    """A file of objects (serialized file 22) without type trees, as the builds of games have it. objects: [(id, number of the class, {field: value})]"""
    from UnityPy.helpers.Tpk import get_typetree_node
    from UnityPy.helpers.TypeTreeHelper import write_typetree
    from UnityPy.helpers.UnityVersion import UnityVersion
    from UnityPy.streams import EndianBinaryWriter
    kinds=sorted({k for _,k,_ in objects});data=b"";rows=[]
    def put(d,new):
        for k,v in new.items():
            if isinstance(v,dict):put(d[k],v)
            else:d[k]=v
    for i,k,fields in objects:
        node=get_typetree_node(k,UnityVersion.from_str(engine));d=blank(node);put(d,fields);w=EndianBinaryWriter(endian="<");write_typetree(d,node,w);data+=bytes(-len(data)%16);rows.append((i,len(data),len(w.bytes),kinds.index(k)));data+=w.bytes
    m=engine.encode()+b"\0"+struct.pack("<iBi",platform,0,len(kinds))+b"".join(struct.pack("<iBh",k,0,-1)+bytes(16) for k in kinds)+struct.pack("<i",len(rows))
    for i,at,n,k in rows:m+=bytes(-(48+len(m))%4)+struct.pack("<qqIi",i,at,n,k)
    m+=struct.pack("<iii",0,0,0)+b"\0";start=48+len(m);start+=-start%16
    return struct.pack(">IIII",0,0,22,0)+bytes(4)+struct.pack(">Iqqq",len(m),start+len(data),start,0)+m+bytes(start-48-len(m))+data
def tex(name,dds,form,n,w=64,h=64,stream=None,**more):
    b=dds[128:] if form in (10,12) else dds
    return {"m_Name":name,"m_Width":w,"m_Height":h,"m_CompleteImageSize":len(b),"m_TextureFormat":form,"m_MipCount":n,"m_ImageCount":1,"m_TextureDimension":2,"m_ColorSpace":1,**({"m_StreamData":{"path":"archive:/CAB-a/CAB-a.resS","offset":stream,"size":len(b)}} if stream is not None else {"image data":b}),**more}
ref=lambda i:{"m_FileID":0,"m_PathID":i}
@unittest.skipUnless(unity.here() and pillow(),"needs UnityPy, Pillow and NumPy")
class Bundle(Base):
    def setUp(self):
        super().setUp();old=texture(64,64,7,code=b"DXT5");self.color,_=rework.texture(paint(self.dir/"c.png","color"),old,"a",use="color");self.normal,_=rework.texture(paint(self.dir/"n.png","vectors"),old,"b",use="data");self.plain=bytes(range(256))*64
        env=lambda t:{"m_Texture":ref(t),"m_Scale":{"x":1.,"y":1.},"m_Offset":{"x":0.,"y":0.}};body=self.color[128:];self.res=b"\5"*32+body
        self.objects=[(1,28,tex("wall",self.color,12,7,stream=32)),(2,28,tex("wall_b",self.normal,12,7,m_LightmapFormat=3,m_ColorSpace=0)),(3,28,tex("page",self.color,12,7)),(4,28,tex("panel",self.plain,4,1)),(5,28,tex("",b"",12,1,w=0,h=0)),(6,28,tex("wall",self.plain[:4096],1,1)),
            (7,21,{"m_Name":"stone","m_SavedProperties":{"m_TexEnvs":[("_MainTex",env(1)),("_BumpMap",env(2)),("_Detail",env(0))]}}),(8,213,{"m_Name":"icon","m_RD":{"texture":ref(3)}}),(9,49,{"m_Name":"text","m_Script":"own words"})]
        self.b=fs([("CAB-a",asset(self.objects)),("CAB-a.resS",self.res)]);self.p=self.put(self.b,"own.bundle")
    def rows(self,p=None):k=unity.Pack(p or self.p);return k,{r["path"]:r for r in k.rows}
    def test_every_object_is_a_row(self):
        k,r=self.rows();self.assertEqual(sorted(r),["Material/stone.object","Sprite/icon.object","TextAsset/text.object","Texture2D/(5).dds","Texture2D/page.dds","Texture2D/panel.dds","Texture2D/wall (1).dds","Texture2D/wall (6).dds","Texture2D/wall_b.dds"])
        self.assertEqual(b"".join(k.pieces(r["Texture2D/wall (1).dds"])),self.color);self.assertEqual(r["Texture2D/(5).dds"]["problem"],"empty");self.assertIn("same_size",r["Texture2D/page.dds"]);self.assertEqual(k.version,ENGINE)
        for x in k.rows:
            if not x["problem"]:self.assertEqual(sum(map(len,k.pieces(x))),x["size"],x["path"])
        self.assertEqual(k.uses(),{"Texture2D/wall (1).dds":({"color"},False),"Texture2D/wall_b.dds":({"normal"},False)});d=inside.look(self.p);self.assertEqual((d["count"],d["matched"]),(9,9))
    def test_a_picture_goes_out_and_comes_back_upright(self):
        from PIL import Image,ImageDraw
        r=rework.picture(self.p,"Texture2D/wall (1).dds",self.dir,authorized=True);i=Image.open(r["path"]).convert("RGBA");ImageDraw.Draw(i).rectangle((0,0,63,15),fill=(255,0,0,255));new=self.dir/"new.png";i.save(new);out=self.dir/"out.bundle"
        d=rework.edit(self.p,out,{"Texture2D/wall (1).dds":new},authorized=True);self.assertEqual((d["checks"]["files"],d["checks"]["changed"],d["checks"]["old_pixels_left"]),(9,1,len(self.color)-128));self.assertEqual(self.p.read_bytes(),self.b)
        # UnityPy opens it with a decoder of its own: the mark is on top, and every level is there.
        import UnityPy
        t=next(o.read() for o in UnityPy.load(out.read_bytes()).objects if o.path_id==1);self.assertEqual((t.m_MipCount,t.m_StreamData.size,t.m_CompleteImageSize),(7,len(self.color)-128,len(self.color)-128));x=t.image.convert("RGB");self.assertGreater(x.getpixel((30,7))[0],240);self.assertLess(x.getpixel((30,7))[1],20);self.assertNotEqual(x.getpixel((30,50)),x.getpixel((30,7)))
        old,new=self.rows()[0],self.rows(out)[0];same=[a["path"] for a,b in zip(old.rows,new.rows) if not a["problem"] and b"".join(old.pieces(a))==b"".join(new.pieces(b))];self.assertEqual(len(same),7);self.assertTrue(rework.again(d["receipt"],self.p)["result"])
    def test_a_larger_texture_and_what_must_not_change(self):
        big=texture(128,128,8,code=b"DXT5");p=self.put(big,"big.dds");out=self.dir/"out.bundle";rework.edit(self.p,out,{"Texture2D/wall_b.dds":p},authorized=True);k,r=self.rows(out);self.assertEqual(b"".join(k.pieces(r["Texture2D/wall_b.dds"]))[128:],big[128:])
        for name,new,why in (("Texture2D/page.dds",big,"cut out"),("Texture2D/wall_b.dds",texture(128,128,3,code=b"DXT5"),"all of them"),("Texture2D/wall_b.dds",texture(64,64,7),"has to be bc3"),("TextAsset/text.object",b"q","Only textures")):
            with self.assertRaisesRegex(ValueError,why):unity.change(self.p,self.dir/"no.bundle",{name:new})
        self.assertFalse((self.dir/"no.bundle").exists())
    def test_a_written_bundle_that_differs_is_thrown_away(self):
        other=[(i,k,{**f,"m_Script":"other"} if i==9 else f) for i,k,f in self.objects];b=fs([("CAB-a",asset(other)),("CAB-a.resS",self.res)])
        with self.assertRaisesRegex(ValueError,"thrown away: TextAsset/text"):unity.agree(self.b,b,{})
        with self.assertRaisesRegex(ValueError,"lost content"):unity.agree(self.b,fs([("CAB-a",asset(self.objects)),("CAB-a.resS",b"\6"+self.res[1:])]),{})
        self.assertEqual(unity.agree(self.b,self.b,{})["files"],9)
    def test_nothing_beside_the_bundle_is_read(self):
        """The pixels are said to lie in a file that is not in the bundle. One with this name is in the folder where the program runs."""
        import os
        self.put(self.res,"CAB-b.resS");o=tex("wall",self.color,12,7,stream=32);o["m_StreamData"]["path"]="CAB-b.resS";p=self.put(fs([("CAB-a",asset([(1,28,o)]))]),"other.bundle");was=os.getcwd()
        try:os.chdir(self.dir);k,r=self.rows(p);self.assertEqual(r["Texture2D/wall.dds"]["problem"],"elsewhere")
        finally:os.chdir(was)
    def test_the_plan_says_what_a_texture_is_for(self):
        p=rework.plan(self.p,"Texture2D/wall_b.dds");self.assertEqual((p["texture"]["for"],p["texture"]["purpose"]["purpose"],p["written"]),("data","normal",True));self.assertIn("cut out",rework.plan(self.p,"Texture2D/page.dds")["same_size"]);self.assertEqual(rework.plan(self.p,"Texture2D/wall (1).dds")["texture"]["purpose"]["trust"],"sure")
    def test_from_a_wish_to_a_bundle(self):
        r=graphics.plan(self.p,"texturas 2x",self.dir/"work",authorized=True);self.assertEqual({t["path"]:(t["class"],t["trust"]) for t in r["examples"]},{"Texture2D/wall (1).dds":("color","sure"),"Texture2D/wall_b.dds":("data","sure"),"Texture2D/panel.dds":(mock.ANY,mock.ANY)});self.assertEqual(sum(x["files"] for x in r["left_out"]),2)
        r=graphics.run(self.dir/"work",authorized=True);self.assertEqual(r["failed"],[]);k,x=self.rows(Path(r["result"]["package"]));self.assertEqual([x[n]["size"] for n in ("Texture2D/wall (1).dds","Texture2D/page.dds")],[128+sum(unity._levels(12,128,128,8)),len(self.color)])
        d=unity._safe(k.objects["Texture2D/panel.dds"].read);self.assertEqual((d.m_Width,d.m_MipCount),(128,1))
    def test_from_a_wish_to_a_bundle_in_the_queue(self):
        from reverseforge import artifacts,jobs,projects,worker
        root=self.dir/"p";projects.init(root,"alvo","Alvo",authorized=True);(root/"inputs/own.bundle").write_bytes(self.b);i=artifacts.add(root,"inputs/own.bundle",authorized=True,origin="own test file")["id"]
        spec=jobs.describe(root,"package-graphics",[i],params={"wish":"texturas 2x","change":True},mode="local");jobs.Queue(root).submit(spec);worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=1);row=next(x for x in jobs.Queue(root).list() if x["job_id"]==spec["job_id"]);self.assertEqual(row["state"],"done",row)
        _,x=self.rows(root/"runs/jobs"/spec["job_id"]/"out/own.bundle");self.assertEqual(x["Texture2D/wall (1).dds"]["size"],128+sum(unity._levels(12,128,128,8)))
    def test_the_commands(self):
        with contextlib.redirect_stdout(io.StringIO()) as o:cli.main(["pack-list",str(self.p)])
        self.assertIn("wall_b",o.getvalue());s=studies.study(self.p);self.assertEqual((s["package"],s["version"],s["files"]),("UNITYFS",ENGINE,9));self.assertTrue(studies.study(self.p)["from_memory"]["whole"])
AT=[(0,0,0),(2,0,0),(0,2,0),(2,2,0),(0,4,1),(2,4,1)];UV=[(x/2,y/4) for x,y,_ in AT];FACES=[(0,2,1),(1,2,3),(2,4,3),(3,4,5)]
def mesh(name,parts,*,more=False,stream=None,bones=0,**fields):
    """Six points in two streams: place, normal and tangent; then color, uv, and with more a second uv."""
    one=b"".join(struct.pack("<3f3f4f",*p,0,0,-1,1,0,0,-1) for p in AT);two=b"".join(struct.pack("<4B2f",i,i,i,255,*uv)+(struct.pack("<2e",*uv) if more else b"") for i,uv in enumerate(UV));body=one+bytes(-len(one)%16)+two;body+=bytes(-len(body)%16)
    c=[{"stream":0,"offset":0,"format":0,"dimension":0} for _ in range(14)]
    for i,s,o,f,d in ((0,0,0,0,3),(1,0,12,0,3),(2,0,24,0,4),(3,1,0,2,4),(4,1,4,0,2))+(((5,1,12,1,2),) if more else ()):c[i]={"stream":s,"offset":o,"format":f,"dimension":d}
    box={"m_Center":{"x":1.,"y":2.,"z":.5},"m_Extent":{"x":1.,"y":2.,"z":.5}};subs=[];flat=[]
    for p in parts:subs.append({"firstByte":2*len(flat),"indexCount":3*len(p),"topology":0,"baseVertex":0,"firstVertex":0,"vertexCount":6,"localAABB":box});flat+=[i for f in p for i in f]
    return {"m_Name":name,"m_SubMeshes":subs,"m_IndexFormat":0,"m_IndexBuffer":list(struct.pack(f"<{len(flat)}H",*flat)),"m_LocalAABB":box,"m_VertexData":{"m_VertexCount":6,"m_Channels":c,"m_DataSize":b"" if stream is not None else body},**({"m_StreamData":{"path":"archive:/CAB-a/CAB-a.resS","offset":stream,"size":len(body)}} if stream is not None else {}),**fields},body
@unittest.skipUnless(unity.here() and pillow(),"needs UnityPy, Pillow and NumPy")
class Models(Base):
    def setUp(self):
        super().setUp();self.color,_=rework.texture(paint(self.dir/"c.png","color"),texture(64,64,7,code=b"DXT5"),"a",use="color");env={"m_Texture":ref(1),"m_Scale":{"x":1.,"y":1.},"m_Offset":{"x":0.,"y":0.}};flat,body=mesh("sheet",[FACES[:2],FACES[2:]],more=True,stream=16);plain,_=mesh("plain",[FACES])
        self.objects=[(1,28,tex("wall",self.color,12,7)),(2,21,{"m_Name":"stone","m_SavedProperties":{"m_TexEnvs":[("_MainTex",env)]}}),(3,43,flat),(4,43,plain),(5,1,{"m_Name":"thing"}),(6,33,{"m_GameObject":ref(5),"m_Mesh":ref(3)}),(7,23,{"m_GameObject":ref(5),"m_Materials":[ref(2),ref(0)]})]
        self.res=b"\7"*16+body;self.p=self.put(fs([("CAB-a",asset(self.objects)),("CAB-a.resS",self.res)]),"own.bundle")
    def out(self,name):return Path(rework.picture(self.p,f"Mesh/{name}.object",self.dir,"glb",authorized=True)["path"])
    def back(self,name,glb,p="out.bundle"):
        f=self.put(glb,name+"-new.glb");o=self.dir/p;r=rework.edit(self.p,o,{f"Mesh/{name}.object":f},authorized=True);k=unity.Pack(o);return r,unity_mesh._open(k,next(x for x in k.rows if x["path"]==f"Mesh/{name}.object")),k
    def test_the_open_form(self):
        r=rework.picture(self.p,"Mesh/sheet.object",self.dir,"glb",authorized=True);self.assertEqual((r["pictures"],r["textures_missing"],r["shapes"][0]["parts"][0]),(1,[],{"material":"stone","textures":{"color":"Texture2D/wall.dds"}}))
        (m,)=gltf.read(Path(r["path"]).read_bytes());self.assertEqual(m["at"][:6],[(-x,y,z) for x,y,z in AT]);self.assertEqual(m["uv"][:6],[(u,1-v) for u,v in UV]);self.assertEqual(set(m["normals"]),{(0,0,-1)});self.assertEqual(len(m["faces"]),4)
        for a,b,c in m["faces"]:p,q,s=m["at"][a],m["at"][b],m["at"][c];self.assertLess((q[0]-p[0])*(s[1]-p[1])-(q[1]-p[1])*(s[0]-p[0]),0)  # the front looks where the normals look
        s=studies.study(self.p);self.assertEqual({x["path"] for x in s["rows"] if x.get("is",{}).get("what")=="model"},{"Mesh/sheet.object","Mesh/plain.object"})
    def test_untouched_is_the_same_bytes(self):
        for name in ("sheet","plain"):
            k=unity.Pack(self.p);row=next(r for r in k.rows if r["path"]==f"Mesh/{name}.object");b,said=unity_mesh.from_glb(k,row,self.out(name).read_bytes());self.assertEqual((b,said["state"]),(b"".join(k.pieces(row)),"the same"))
    def test_a_moved_point(self):
        k=unity.Pack(self.p);g=gltf.Glb({});s=unity_mesh._open(k,next(r for r in k.rows if r["path"]=="Mesh/sheet.object"));at=[(x,y+3,z) if i==5 else (x,y,z) for i,(x,y,z) in enumerate(s.at)];g.d["nodes"].append({"name":"sheet","mesh":g.mesh("sheet",at=at,faces=s.faces,uv=s.uv,normals=s.normals,colors=s.colors,numbers=True)})
        r,new,k=self.back("sheet",bytes(g));self.assertEqual((r["changed"][0]["model"][0]["state"],r["changed"][0]["model"][0]["moved"]),("changed in place",1));self.assertEqual((new.at,new.uv,new.colors,new.faces,new.more),(at,s.uv,s.colors,s.faces,{5}));self.assertEqual((new.d.m_LocalAABB.m_Extent.y,new.d.m_SubMeshes[0].localAABB.m_Extent.y,new.d.m_StreamData.size),(3.5,1,0))
        diff=[i for i,(a,b) in enumerate(zip(s.data,new.data)) if a!=b];self.assertTrue(all(i<240 for i in diff));self.assertEqual(new.data[240:],s.data[240:]);self.assertEqual(b"".join(k.pieces(next(x for x in k.rows if x["path"]=="Mesh/plain.object"))),b"".join(unity.Pack(self.p).pieces(next(x for x in unity.Pack(self.p).rows if x["path"]=="Mesh/plain.object"))))
    def test_a_small_step_of_a_small_mesh_counts(self):
        """Unity counts in meters: a button is a hundredth, and a tenth of it is no rounding."""
        m,_=mesh("tiny",[FACES]);b=bytearray(m["m_VertexData"]["m_DataSize"])
        for i,p in enumerate(AT):struct.pack_into("<3f",b,40*i,*(v/4000 for v in p))
        m["m_VertexData"]["m_DataSize"]=bytes(b);k=unity.Pack.of(fs([("CAB-a",asset([(3,43,m)]))]));row=k.rows[0];s=unity_mesh._open(k,row)
        for step,state in ((1e-10,"the same"),(1e-4,"changed in place")):
            g=gltf.Glb({});g.d["nodes"].append({"name":"tiny","mesh":g.mesh("tiny",at=[(x,y+step*(i==5),z) for i,(x,y,z) in enumerate(s.at)],faces=s.faces,uv=s.uv,normals=s.normals,colors=s.colors,numbers=True)});self.assertEqual(unity_mesh.from_glb(k,row,bytes(g))[1]["state"],state)
    def test_another_geometry(self):
        k=unity.Pack(self.p);s=unity_mesh._open(k,next(r for r in k.rows if r["path"]=="Mesh/plain.object"))
        def glb(name):g=gltf.Glb({});g.d["nodes"].append({"name":name,"mesh":g.mesh(name,at=[*s.at,(-1,6,1)],faces=[*s.faces,(4,5,6)],uv=[*s.uv,(.5,-.5)],normals=[*s.normals,(0,0,-1)],colors=[*s.colors,(9,9,9,255)])});return bytes(g)
        r,new,_=self.back("plain",glb("plain"));self.assertEqual(r["changed"][0]["model"][0]["state"],"built anew");self.assertEqual((new.at,new.uv,new.colors,new.faces),([*s.at,(-1,6,1)],[*s.uv,(.5,-.5)],[*s.colors,(9,9,9,255)],[*s.faces,(4,5,6)]));self.assertEqual(new.d.m_LocalAABB.m_Extent.y,3)
        self.assertEqual({new._column("tangent")[i] for i in range(7)},{(1,0,0,-1)})  # as the old ones, which the test wrote by hand
        with self.assertRaisesRegex(ValueError,"further channels"):self.back("sheet",glb("sheet"),"no.bundle")
        with self.assertRaisesRegex(ValueError,"no mesh with the name"):self.back("plain",glb("other"),"no.bundle")
    def test_a_body_with_bones(self):
        """The same as Bones, with UnityPy and a real bundle: painted weights are all that differs."""
        number={"Mesh":43,"GameObject":1,"Transform":4,"SkinnedMeshRenderer":137};self.p=self.put(fs([("CAB-a",asset(sorted([(i,number[k],f) for i,k,f in figure(skinned("body"))],key=lambda x:x[0])))]),"body.bundle");k=unity.Pack(self.p);g=unity_mesh.to_glb(k,Bones.row)[0];self.assertEqual(unity_mesh.from_glb(k,next(r for r in k.rows if r["path"]==Bones.row["path"]),g)[1]["state"],"the same")
        r,new,k=self.back("body",Bones.again(self,g,lambda m:m["held"].__setitem__(5,{"Spine#1":.3,"Spine#2":.7})));self.assertEqual(r["changed"][0]["model"][0]["weights"],1);self.assertEqual({j:round(w,4) for j,w in zip(new.joints[5],new.weights[5]) if w},{1:.3,2:.7});self.assertEqual(new.names,{0:"Hip",1:"Spine#1",2:"Spine#2"})
    def test_what_is_not_read(self):
        k=lambda **f:unity.Pack.of(fs([("CAB-a",asset([(3,43,mesh("m",[FACES],**f)[0])]))]));row={"path":"Mesh/m.object"}
        with self.assertRaisesRegex(ValueError,"not in the bundle"):unity_mesh._open(k(stream=0),row)
        for n in (1,2):
            m,_=mesh("m",[FACES]);m["m_SubMeshes"][0].update({"indexCount":99} if n==1 else {"topology":3})
            with self.assertRaisesRegex(ValueError,"damaged" if n==1 else "triangles"):unity_mesh._open(unity.Pack.of(fs([("CAB-a",asset([(3,43,m)]))])),row)
def matrix(at,turn=(1,0,0,0,1,0,0,0,1)):return {f"e{r}{c}":float(turn[3*r+c] if r<3 and c<3 else at[r] if r<3 else c==3) for r in range(4) for c in range(4)}
HOLDS=[[(0,1.0)],[(0,1.0)],[(0,.5),(1,.5)],[(1,1.0)],[(1,.25),(2,.75)],[(2,1.0)]]
def skinned(name,*,old=False):
    """The six points on three bones: a hip at 0, a spine 2 higher that is turned a quarter, a head 4 high. Unity 2018 and newer keep the weights with the vertices."""
    d,body=mesh(name,[FACES]);row=lambda x:(x+[(0,0.0)]*4)[:4];d["m_BindPose"]=[matrix((0,0,0)),matrix((-2,0,0),(0,1,0,-1,0,0,0,0,1)),matrix((0,-4,0))];d["m_BoneNameHashes"]=[1,2,3];d["m_BonesAABB"]=[{"m_Min":dict.fromkeys("xyz",9.),"m_Max":dict.fromkeys("xyz",9.)} for _ in range(3)]
    if old:c=d["m_VertexData"]["m_Channels"];c[2],c[3],c[4],c[7]=c[3],c[4],c[7],c[2]  # the order of the channels before 2018
    if old:d["m_Skin"]=[{**{f"weight_{k}_":w for k,(_,w) in enumerate(row(x))},**{f"boneIndex_{k}_":j for k,(j,_) in enumerate(row(x))}} for x in HOLDS];del d["m_BonesAABB"];return d
    c=d["m_VertexData"]["m_Channels"];c[12]={"stream":2,"offset":0,"format":4,"dimension":4};c[13]={"stream":2,"offset":8,"format":6,"dimension":4};d["m_VertexData"]["m_DataSize"]=body+b"".join(struct.pack("<4H4B",*(round(w*65535) for _,w in row(x)),*(j for j,_ in row(x))) for x in HOLDS);return d
class _Told:
    """Fields of an object as UnityPy gives them. One that it does not have is None."""
    def __init__(self,d):self.__dict__.update({k:_told(v) for k,v in d.items()})
    def __getattr__(self,k):
        if k.startswith("__"):raise AttributeError(k)
def _told(v):return _Told(v) if isinstance(v,dict) else [_told(x) for x in v] if isinstance(v,list) else v
def _state(x):return {k:_state(v) for k,v in x.__dict__.items()} if isinstance(x,_Told) else [_state(v) for v in x] if isinstance(x,list) else x
class _Object:
    """An object of a bundle without UnityPy: its bytes are the words of its fields."""
    def __init__(self,f,i,kind,fields,version):self.assets_file=f;self.path_id=i;self.type=_Told({"name":kind});self.version=version;self.byte_order="<";self.fields=fields;self.data=repr(_state(_told(fields))).encode()
    def read(self):
        import ast
        d=_told(ast.literal_eval(self.data.decode()));d.__dict__["save"]=lambda:setattr(self,"data",repr({k:_state(v) for k,v in d.__dict__.items() if k!="save"}).encode());return d
    def peek_name(self):return self.fields.get("m_Name")
    def get_raw_data(self):return self.data
class _Few:
    version=ENGINE;env=None
    def __init__(self,objects,version=(2022,3,16)):
        f=_Told({"name":"CAB-a"});self.objects={f"{k}/{d.get('m_Name') if k=='Mesh' else i}.object":_Object(f,i,k,d,version) for i,k,d in objects};self.by_id={("CAB-a",o.path_id):p for p,o in self.objects.items()}
    def wears(self,_):return {}
def figure(d):
    """The mesh with a renderer and its bones. Between spine and head stands an object that is no bone, and a second spine elsewhere has the same name."""
    out=[(3,d),(10,{"m_Name":"figure"}),(11,{"m_GameObject":ref(10),"m_Mesh":ref(3),"m_Bones":[ref(21),ref(22),ref(24)],"m_Materials":[]})]
    for i,name,up in ((20,"root",0),(21,"Hip",20),(22,"Spine",21),(23,"between",22),(24,"Spine",23)):out+=[(i,{"m_GameObject":ref(i+20),"m_Father":ref(up)}),(i+20,{"m_Name":name})]
    return [(i,{3:"Mesh",10:"GameObject",11:"SkinnedMeshRenderer"}.get(i) or ("Transform" if i<40 else "GameObject"),x) for i,x in out]
class Bones(Base):
    """A mesh with a skeleton, without UnityPy: the fields are the same, and so is the way."""
    row={"path":"Mesh/body.object"}
    def again(self,glb,change):
        """The same .glb as an editor writes it, with other weights or points."""
        (m,)=gltf.read(glb);change(m);d,_=gltf._open(glb);names=[x["name"] for x in d["nodes"]];g=gltf.Glb({});g.d["nodes"]=[{"name":"Unity","children":[1]},{"name":"body","skin":0}]+[{k:v for k,v in x.items()} for x in d["nodes"][2:]];g.d["nodes"][0]["children"]=d["nodes"][0]["children"];bones=names[2:]
        held=[sorted(h.items(),key=lambda x:-x[1]) for h in m["held"]];pad=lambda x,z:(*x,z,z,z,z)[:4];g.d["nodes"][1]["mesh"]=g.mesh("body",at=m["at"],faces=m["faces"],uv=m["uv"],normals=m["normals"],colors=[[round(255*c) for c in x] for x in m["colors"]],joints=[pad([bones.index(n) for n,_ in h],0) for h in held],weights=[pad([w for _,w in h],0.0) for h in held])
        g.d["skins"]=[{"joints":list(range(2,5)),"inverseBindMatrices":g.column([gltf.back(w) for w in (gltf._worlds(d["nodes"],{c:i for i,x in enumerate(d["nodes"]) for c in x.get("children",())})(i) for i in range(2,5))],"MAT4",5126,target=None)}];return bytes(g)
    def both(self):return (("new",_Few(figure(skinned("body")))),("old",_Few(figure(skinned("body",old=True)),(2017,4,1))))
    def test_the_skeleton_stands_where_the_mesh_was_bound(self):
        for age,k in self.both():
            with self.subTest(age):
                g,said=unity_mesh.to_glb(k,self.row);self.assertEqual(said["shapes"][0]["bones"],3);d,_=gltf._open(g);n=d["nodes"];self.assertEqual([x["name"] for x in n],["Unity","body","Hip","Spine#1","Spine#2"]);self.assertEqual([x.get("children") for x in n],[[1,2],None,[3],[4],None])
                world=gltf._worlds(n,{c:i for i,x in enumerate(n) for c in x.get("children",())});self.assertEqual([tuple(round(v,5)+0 for v in world(i)[12:15]) for i in (2,3,4)],[(0,0,0),(0,2,0),(0,4,0)]);(m,)=gltf.read(g)
                for w in m["where"].values():self.assertLess(max(abs(a-b) for a,b in zip(w,gltf.SAME)),1e-6)
                names=["Hip","Spine#1","Spine#2"]
                for h,x in zip(m["held"],HOLDS):self.assertEqual({a:round(b,4) for a,b in h.items()},{names[j]:w for j,w in x})
                b,r=unity_mesh.from_glb(k,self.row,g);self.assertEqual((b,r["state"]),(k.objects["Mesh/body.object"].data,"the same"));self.assertEqual(unity_mesh.from_glb(k,self.row,self.again(g,lambda m:None))[1]["state"],"the same")
    def put(self,k,b):o=k.objects["Mesh/body.object"];o.data=b;return unity_mesh._open(k,self.row)
    def test_painted_weights_go_back(self):
        for age,k in self.both():
            with self.subTest(age):
                def paint(m):m["held"][5]={"Spine#1":.3,"Spine#2":.7}
                was=unity_mesh._open(k,self.row);b,r=unity_mesh.from_glb(k,self.row,self.again(unity_mesh.to_glb(k,self.row)[0],paint));self.assertEqual((r["state"],r["weights"]),("changed in place",1));s=self.put(k,b)
                self.assertEqual({j:round(w,4) for j,w in zip(s.joints[5],s.weights[5]) if w},{1:.3,2:.7});self.assertEqual((s.joints[:5],s.weights[:5],s.at,s.faces),(was.joints[:5],was.weights[:5],was.at,was.faces))
                if age=="new":
                    o,form,step,_,_=s.places["weight"];self.assertEqual(sum(struct.unpack_from("<4H",s.data,o+5*step)),65535)
                    # The spine is turned a quarter and stands at 2: from there, the point (2,4,1) of Unity lies at (2,-2,1).
                    x=s.d.m_BonesAABB[1];self.assertEqual(([x.m_Min.x,x.m_Min.y,x.m_Min.z],[x.m_Max.x,x.m_Max.y,x.m_Max.z]),([0,-2,0],[2,0,1]))
    def test_another_geometry_brings_its_weights(self):
        def more(m):m["at"].append((-1,6,1));m["faces"].append((4,5,6));m["uv"].append((.5,-.5));m["normals"].append((0,0,-1));m["colors"].append((0,0,0,1));m["numbers"]=[];m["held"].append({"Spine#2":1.0})
        for age,k in self.both():
            with self.subTest(age):
                g=self.again(unity_mesh.to_glb(k,self.row)[0],more);b,r=unity_mesh.from_glb(k,self.row,g);self.assertEqual((r["state"],r["vertices"]),("built anew",7));s=self.put(k,b);self.assertEqual([{j:round(w,4) for j,w in zip(x,y) if w} for x,y in zip(s.joints,s.weights)],[dict(x) for x in HOLDS]+[{2:1.0}]);self.assertEqual((len(s.at),s.at[6],len(s.faces)),(7,(-1,6,1),5))
                if age=="new":self.assertEqual(s.d.m_BonesAABB[2].m_Max.y,2)
    def test_what_is_refused(self):
        _,k=self.both()[0];g=unity_mesh.to_glb(k,self.row)[0]
        def strange(m):m["at"]=m["at"][:5];m["uv"]=m["uv"][:5];m["normals"]=m["normals"][:5];m["colors"]=m["colors"][:5];m["faces"]=m["faces"][:3];m["held"]=m["held"][:5];m["numbers"]=[];m["held"][0]={}
        with self.assertRaisesRegex(ValueError,"hang on no bone"):unity_mesh.from_glb(k,self.row,self.again(g,strange))
        d=skinned("body");d["m_VariableBoneCountWeights"]={"m_Data":[1,2]};k=_Few(figure(d));self.assertTrue(unity_mesh.to_glb(k,self.row)[1]["shapes"][0]["more_than_four_bones"])
        with self.assertRaisesRegex(ValueError,"more than four bones"):unity_mesh.from_glb(k,self.row,self.again(g,lambda m:m["held"].__setitem__(0,{"Spine#2":1.0})))
        d=skinned("body");d["m_BindPose"]=d["m_BindPose"][:2]
        with self.assertRaisesRegex(ValueError,"damaged"):unity_mesh.to_glb(_Few(figure(d)),self.row)
    def test_without_the_object_that_shows_it_the_bones_have_numbers(self):
        k=_Few([(3,"Mesh",skinned("body"))]);g,_=unity_mesh.to_glb(k,self.row);self.assertEqual([x["name"] for x in gltf._open(g)[0]["nodes"]][2:],["bone 0","bone 1","bone 2"]);self.assertEqual(unity_mesh.from_glb(k,self.row,g)[1]["state"],"the same")
def bits(x,k):
    """Whole numbers of k bits in a row, the lowest bit first, as Unity packs them."""
    return sum(v<<i*k for i,v in enumerate(x)).to_bytes((len(x)*k+7)//8,"little")
def shares(x,k):low=min(x,default=0.0);size=max(x,default=0.0)-low;return {"m_NumItems":len(x),"m_Range":size,"m_Start":low,"m_Data":bits([round((v-low)/(size or 1)*((1<<k)-1)) for v in x],k),"m_BitSize":k}
def numbers(x):k=max(1,max(x,default=0).bit_length());return {"m_NumItems":len(x),"m_Data":bits(x,k),"m_BitSize":k}
def packed(name,*,held=True,old=False,info=True,two=True,k=16):
    """The six points in the packed form. The second and the fifth normal look back."""
    turned=[(.6,0,.8),(0,.6,-.8),(0,0,1),(1,0,0),(.6,.48,-.64),(0,1,0)];d=skinned(name,old=old);d.pop("m_Skin",None);flat=[i for f in FACES for i in f];w=[];j=[]
    if not held:[d.pop(x,None) for x in ("m_BindPose","m_BoneNameHashes","m_BonesAABB")]
    for row in HOLDS if held else ():
        parts=[round(31*y) for _,y in row];parts[0]+=31-sum(parts);full=[*zip(parts,(x for x,_ in row))];w+=[x for x,_ in full[:3]];j+=[y for _,y in full]
    return {**d,"m_MeshCompression":2,"m_IndexBuffer":[],"m_VertexData":{"m_VertexCount":0,"m_Channels":[{"stream":0,"offset":0,"format":0,"dimension":0} for _ in range(8 if old else 14)],"m_DataSize":b""},"m_CompressedMesh":{"m_Vertices":shares([c for p in AT for c in p],k),"m_UV":shares([c for p in UV for c in p]+[c for p in UV for c in p[::-1]]*two,k),"m_Normals":shares([c for p in turned for c in p[:2]],k),"m_NormalSigns":numbers([int(p[2]>=0) for p in turned]),
        "m_Tangents":shares([0.0]*12,k),"m_TangentSigns":numbers([1,0]*6),"m_FloatColors":shares([c/255 for i in range(6) for c in (i,i,i,255)],k),"m_Weights":numbers(w),"m_BoneIndices":numbers(j),"m_Triangles":numbers(flat),**({"m_UVInfo":5|(5<<4)*two} if info else {})}},turned
class Packed(Base):
    """The same figure, kept by Unity in fewer bits."""
    row=Bones.row;again=Bones.again;put=Bones.put
    def both(self):return (("new",_Few(figure(packed("body")[0]))),("2018",_Few(figure(packed("body",info=False)[0]),(2018,4,1))))
    def near(self,a,b,far=2e-4):self.assertEqual(len(a),len(b));self.assertLess(max(abs(x-y) for p,q in zip(a,b) for x,y in zip(p,q)),far)
    def test_what_was_packed_is_read(self):
        for held,old in ((True,False),(False,False),(False,True)):
            with self.subTest(held=held,old=old):
                d,turned=packed("body",held=held,old=old);k=_Few(figure(d),(2017,4,1) if old else (2022,3,16));s=unity_mesh._open(k,self.row);self.near(s.at,[(-x,y,z) for x,y,z in AT]);self.near(s.normals,[(-x,y,z) for x,y,z in turned],.01);self.near(s.uv,[(u,1-v) for u,v in UV]);self.assertEqual(s.colors,[(i,i,i,255) for i in range(6)])
                self.assertEqual((s.faces,s.more,s.d.m_MeshCompression,s.d.m_CompressedMesh.m_Vertices.m_NumItems),([f[::-1] for f in FACES],{4 if old else 5},0,0));self.assertEqual(s._column("tangent")[0],(0.0,0.0,1.0,-1.0))
                if held:self.near([[dict(zip(x,y)).get(b,0) if b else sum(w for j,w in zip(x,y) if j==0) for b in range(3)] for x,y in zip(s.joints,s.weights)],[[dict(h).get(b,0) for b in range(3)] for h in HOLDS],.03)
    def test_a_moved_point_makes_it_plain(self):
        for age,k in self.both():
            with self.subTest(age):
                def up(m):x,y,z=m["at"][5];m["at"][5]=(x,y+3,z)
                g,said=unity_mesh.to_glb(k,self.row);self.assertTrue(said["shapes"][0]["packed"]);was=unity_mesh._open(k,self.row);b,r=unity_mesh.from_glb(k,self.row,self.again(g,up));self.assertEqual((r["moved"],r["no_longer_packed"]),(1,True));s=self.put(k,b);self.assertFalse(s.packed);self.near(s.at[:5],was.at[:5],1e-6);self.assertAlmostEqual(s.at[5][1],was.at[5][1]+3,5);self.assertEqual((s.faces,s.joints,s.weights,s.normals),(was.faces,was.joints,was.weights,was.normals))
    def test_untouched_painted_and_another_geometry(self):
        for age,k in self.both():
            with self.subTest(age):
                def paint(m):m["held"][5]={"Spine#1":.3,"Spine#2":.7}
                g,_=unity_mesh.to_glb(k,self.row);o=k.objects["Mesh/body.object"];raw=o.data
                for x in (g,self.again(g,lambda m:None)):b,r=unity_mesh.from_glb(k,self.row,x);self.assertEqual((b,r["state"]),(raw,"the same"))
                b,r=unity_mesh.from_glb(k,self.row,self.again(g,paint));self.assertEqual((r["state"],r["weights"]),("changed in place",1));s=self.put(k,b);self.near([[w for _,w in sorted(zip(s.joints[5],s.weights[5])) if w]],[[.3,.7]])
        def more(m):m["at"].append((-1,6,1));m["faces"].append((4,5,6));m["uv"].append((.5,-.5));m["normals"].append((0,0,-1));m["colors"].append((0,0,0,1));m["numbers"]=[];m["held"].append({"Spine#2":1.0})
        k=_Few(figure(packed("body",two=False)[0]));b,r=unity_mesh.from_glb(k,self.row,self.again(unity_mesh.to_glb(k,self.row)[0],more));self.assertEqual((r["state"],r["vertices"]),("built anew",7));s=self.put(k,b);self.assertEqual((len(s.faces),s.at[6],s.joints[6][0],s.weights[6][0]),(5,(-1,6,1),2,1.0))
    def test_what_is_damaged(self):
        from reverseforge import unity_packed
        for part,field,v in (("m_Vertices","m_NumItems",17),("m_Vertices","m_Data",b""),("m_Vertices","m_BitSize",40),("m_Triangles","m_NumItems",11),("m_Weights","m_NumItems",3),("m_Normals","m_NumItems",10),("m_Vertices","m_Range",math.nan),("m_UV","m_NumItems",22)):
            d,_=packed("body");d["m_CompressedMesh"][part][field]=v
            with self.subTest(part=part,field=field),self.assertRaisesRegex(ValueError,"damaged"):unity_packed.plain(_told(d),2022)
        with self.assertRaisesRegex(ValueError,"2017"):unity_packed.plain(_told(packed("body",old=True)[0]),2017)
@unittest.skipUnless(unity.here(),"needs UnityPy")
class Movements(Base):
    def test_a_movement_goes_out_and_comes_back(self):
        """One object of the clip goes 1 up in the .glb. In the new bundle only the clip differs, and every other curve has its bits."""
        from reverseforge import nifmove,unity_move
        from tests import test_unity_move as u
        t=u.own()
        for g in t["m_ClipBindingConstant"]["genericBindings"]:g.update(isIntCurve=0,isSerializeReferenceCurve=0)
        number={"Transform":4,"GameObject":1,"Animator":95};p=self.put(fs([("CAB-a",asset(sorted([(9,74,t)]+[(i,number[k],f) for i,(k,f) in u.world().items()],key=lambda x:x[0])))]),"own.bundle");name="AnimationClip/walk.object"
        r=rework.picture(p,name,self.dir,"glb",authorized=True);self.assertEqual((r["objects"],r["curves"]),(4,16));g=Path(r["path"]);out=self.dir/"same.bundle";d=rework.edit(p,out,{name:g},authorized=True);self.assertEqual((d["changed"][0]["model"][0]["state"],d["changed"][0]["before"]),("the same",d["changed"][0]["after"]))
        g.write_bytes(u.moved(g.read_bytes(),{("box","at"):lambda t,v:(v[0],v[1]+1,v[2])}));r=graphics.plan(p,"animações melhores",self.dir/"work",put={name:g},authorized=True);self.assertEqual((r["not_possible"],r["given"][0]["what"],r["feasible"]),([],"movement","done"));r=graphics.run(self.dir/"work",authorized=True)
        k=unity.Pack(Path(r["result"]["package"]));row=next(x for x in k.rows if x["path"]==name);_,c=unity_move._of(k,row);old=unity_move.Clip(u.own());self.assertEqual([i for i in range(16) if c.curves[i]!=old.curves[i]],[1]);self.assertAlmostEqual(c.value(1,1.0),4,4)
        with self.assertRaisesRegex(ValueError,"Only textures, meshes"):unity.change(p,self.dir/"no.bundle",{"GameObject/box.object":b"x"})
if __name__=="__main__":unittest.main()
