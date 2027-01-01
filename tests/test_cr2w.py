import hashlib,json,struct,tempfile,unittest
from pathlib import Path
from unittest import mock
from reverseforge import assets,cr2w,creation,gltf,graphics,redmesh,purpose,inside,oodle,redarchive,redtex,repack,rework,studies
from tests import red_files as R
from tests.test_packs import rdar
def chain(w,h,block):
    out=[]
    while 1:
        row=(w+3)//4*block;out.append((row,row*((h+3)//4)))
        if w==h==1:return out
        w,h=max(1,w//2),max(1,h//2)
def plain(w,h,size=4):
    out=[]
    while 1:
        out.append((w*size,w*h*size))
        if w==h==1:return out
        w,h=max(1,w//2),max(1,h//2)
def noise(n,seed=b"a"):return b"".join(hashlib.sha256(seed+struct.pack("<I",i)).digest() for i in range(n//32+1))[:n]
def sheet(levels,seed=b"a"):return noise(sum(n for _,n in levels),seed)
class Case(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name);p=mock.patch("reverseforge.diagnostics.home",lambda:self.dir/"home");p.start();self.addCleanup(p.stop)
    def put(self,b,name):p=self.dir/name;p.write_bytes(b);return p
class Resources(Case):
    def test_a_resource_is_read_by_its_own_types_and_comes_back_byte_for_byte(self):
        m=R.Made();text=lambda s:(lambda e:bytes([128|len(e)&63|(64 if len(e)>63 else 0)])+(bytes([len(e)>>6]) if len(e)>63 else b"")+e)(s.encode())
        inner=m.obj({"x":("Float",struct.pack("<f",1.5))});props={"n":("Int32",struct.pack("<i",-7)),"on":("Bool",b"\1"),"who":("CName",m.n("someone")),"s":("String",text("words")),"long":("String",text("é"*40)),"kind":("EKind",m.n("K_One")),"flags":("EFlags",m.n("K_One")+m.n("K_Two")+b"\0\0"),
            "p":("Vector",inner),"many":("array:Vector",struct.pack("<I",2)+inner*2),"fixed":("[2]Uint8",struct.pack("<I",2)+b"\7\7"),"next":("handle:IThing",struct.pack("<i",2)),"none":("handle:IThing",bytes(4)),"file":("raRef:CMesh",struct.pack("<H",1)),"data":("DataBuffer",struct.pack("<I",3)+b"abc"),"far":("SharedDataBuffer",struct.pack("<I",1<<31|1)),"odd":("Variant",b"\1\2\3\4\5")}
        b=m.file([("CThing",m.obj(props)),("CThing",m.obj({}))],[("base\\a.mesh","CMesh",4)],[b"buffer"]);f=cr2w.File(b);o=f.objects[0];self.assertEqual(bytes(f),b);self.assertTrue(f.same(b))
        self.assertEqual({k:n.plain() for k,n in o.v.items()},{"n":-7,"on":True,"who":"someone","s":"words","long":"é"*40,"kind":"K_One","flags":["K_One","K_Two"],"p":{"$type":"Vector","x":1.5},"many":[{"$type":"Vector","x":1.5}]*2,"fixed":[7,7],"next":1,"none":None,"file":0,"data":"616263","far":0,"odd":"0102030405"})
        self.assertEqual((f.uses,f.buffers,o.get("p","x"),o.get("p","y",default=3)),([["base\\a.mesh","CMesh",4]],[[131072,b"buffer",6]],1.5,3));self.assertEqual(f.parts(),[b[:-6],b"buffer"])
    def test_a_value_changed_gives_a_whole_resource_with_new_names_and_paths(self):
        f=cr2w.File(R.material({"Normal":"base\\n.xbm"}));o=f.objects[0];self.assertEqual(f.uses[o["(values)"].v["Normal"].v][0],"base\\n.xbm")
        f.uses[1][0]="my\\own.xbm";o["cookingPlatform"].v="PLATFORM_New";g=cr2w.File(bytes(f));self.assertEqual((g.uses[1][0],g.objects[0].get("cookingPlatform"),g.uses[0]),("my\\own.xbm","PLATFORM_New",["base\\metal.mt","IMaterial",0]));self.assertEqual(cr2w.name_hash("PLATFORM_New"),g._names[g.names.index("PLATFORM_New")][1])
    def test_damaged_or_other_files_are_refused_and_never_hang(self):
        b=R.texture(sheet(plain(4,4)),4,4,plain(4,4))
        for x in (b"",b"CR2W",b"CR2W"+bytes(200),b[:200],b[:4]+struct.pack("<I",163)+b[8:]):
            with self.assertRaises(ValueError):cr2w.File(x)
        for i in range(0,len(b),7):
            try:f=cr2w.File(b[:i]+bytes([b[i]^255])+b[i+1:]);bytes(f)
            except (ValueError,struct.error):pass
            assets.one(b[:i]+bytes([b[i]^255])+b[i+1:],{})
    def test_buffers_out_of_an_archive_are_whole_while_the_table_tells_packed_sizes(self):
        l=plain(4,4);px=sheet(l);b=R.texture(px,4,4,l,stale=[30]);f=cr2w.File(b);self.assertEqual(f.buffers[0][1],px);self.assertTrue(f.same(b));r=cr2w.ready(b);self.assertNotEqual(r,b);self.assertEqual(cr2w.ready(r),r);self.assertEqual(redarchive.split(r)[0][1],r[-len(px):])
        with self.assertRaisesRegex(ValueError,"does not come back"):redarchive.split(b)
        k=b"KARK"+struct.pack("<I",len(px))+b"squeezed";whole=cr2w.File(R.texture(px,4,4,l));whole.buffers[0][1]=k;packed=bytes(whole)
        with mock.patch.object(oodle,"unpack",lambda b,n:px if b==b"squeezed" and n==len(px) else b""):self.assertEqual(cr2w.ready(packed),r)
        with mock.patch.object(oodle,"here",lambda:None),self.assertRaisesRegex(ValueError,"Oodle"):cr2w.ready(packed)
class Values(Case):
    def change(self,b,do):f=cr2w.File(b);t=json.loads(json.dumps(cr2w.tree(f)));do(t["objects"]);return cr2w.plant(f,t),bytes(f)
    def test_a_material_as_json_goes_back_with_only_the_changed_values(self):
        b=R.material({"Normal":"base\\n.xbm","BaseColor":"base\\c.xbm"});self.assertEqual(self.change(b,lambda o:None),([],b))
        def do(o):v=o[0]["(values)"];v["Normal"]="my/own.xbm";v["roughness:Float"]=.4;v["Mask:rRef:ITexture"]="my\\mask.xbm";o[0]["resourceVersion:Uint32"]=3;o[0]["cookingPlatform"]="PLATFORM_None"
        said,n=self.change(b,do);f=cr2w.File(n);t=cr2w.tree(f)["objects"][0];self.assertEqual([x[0].rsplit("/",1)[1] for x in said],["cookingPlatform","Normal","roughness","Mask","resourceVersion"]);self.assertEqual({k:v if isinstance(v,str) else round(v,3) for k,v in t["(values)"].items()},{"Normal":"my\\own.xbm","BaseColor":"base\\c.xbm","roughness":.4,"Mask":"my\\mask.xbm"});self.assertEqual((t["resourceVersion"],t["baseMaterial"],list(t)[-1]),(3,"base\\metal.mt","(values)"));self.assertEqual([u[0] for u in f.uses],["base\\metal.mt","my\\own.xbm","base\\c.xbm","my\\mask.xbm"]);self.assertEqual(self.change(n,lambda o:None),([],n))
        self.assertEqual(redmesh.textures(f)["Mask"],"my\\mask.xbm")
    def test_lists_grow_and_shrink_and_a_shared_path_changes_in_one_place_only(self):
        m=R.Made();one=lambda x:m.obj({"x":("Float",struct.pack("<f",x)),"f":("rRef:CMesh",struct.pack("<H",1))});b=m.file([("CThing",m.obj({"many":("array:Thing",struct.pack("<I",2)+one(1)+one(2)),"fixed":("[2]Uint8",struct.pack("<I",2)+b"\7\7"),"flags":("EFlags",m.n("K_One")+m.n("K_Two")+b"\0\0"),"on":("Bool",b"\1"),"nan":("Float",struct.pack("<I",0x7fc00000)),"data":("DataBuffer",struct.pack("<I",1)+b"z")}))],[("a.mesh","CMesh",4)])
        def do(o):o=o[0];o["many"].append({"$type":"Thing","x":5.,"f":"b.mesh"});o["flags"]=["K_Two"];o["on"]=False;o["fixed"][1]=9
        _,n=self.change(b,do);f=cr2w.File(n);t=cr2w.tree(f)["objects"][0];self.assertEqual(([(x["x"],x["f"]) for x in t["many"]],t["flags"],t["on"],t["fixed"]),([(1,"a.mesh"),(2,"a.mesh"),(5,"b.mesh")],["K_Two"],False,[7,9]));self.assertEqual(f.uses,[["a.mesh","CMesh",4],["b.mesh","CMesh",4]])
        _,n=self.change(n,lambda o:o[0]["many"].pop(0));self.assertEqual([x["x"] for x in cr2w.tree(cr2w.File(n))["objects"][0]["many"]],[2,5])
        for do,why in ((lambda o:o[0].pop("on"),"on is missing"),(lambda o:o[0].update(fixed=[1]),"always has 2"),(lambda o:o[0].update(on=1),"type Bool"),(lambda o:o[0]["fixed"].__setitem__(0,300),"does not fit"),(lambda o:o[0].update(new=1),"write its type behind"),(lambda o:o[0].update({"new:Thing":{}}),"not added here"),(lambda o:o[0].update(data={"$bytes":"00"}),"cannot be changed here"),(lambda o:o[0]["many"].__setitem__(0,4),"expected Thing"),(lambda o:o[0].update(flags="K_One"),"list of names"),(lambda o:o[0]["many"][0].update(f=""),"path of a file"),(lambda o:o[0]["many"][0].update(f="日本"),"no such letters"),(lambda o:o.pop(),"no JSON that came"),(lambda o:o[0]["many"][0].update(x="1"),"type Float")):
            with self.assertRaisesRegex(ValueError,why):self.change(b,do)
    def test_json_goes_through_an_archive(self):
        p=self.put(rdar([("own\\rust.mi",[R.material({"Normal":"base\\n.xbm"})])]),"g.archive");r=rework.picture(p,"own/rust.mi",self.dir,"json",authorized=True);j=Path(r["path"]);t=json.loads(j.read_text(encoding="utf-8"));t["objects"][0]["(values)"]["Normal"]="my\\n.xbm";j.write_text(json.dumps(t));o=self.dir/"m.archive";d=rework.patch(p,o,{"own/rust.mi":j},authorized=True);self.assertEqual(d["changed"][0]["values"],[["0 CMaterialInstance/(values)/Normal","base\\n.xbm","my\\n.xbm"]])
        with self.assertRaisesRegex(ValueError,"Only resources"):rework.picture(self.put(rdar([("a.txt",[b"x"])]),"t.archive"),"a.txt",self.dir,"json",authorized=True)
class Textures(Case):
    def test_every_format_says_itself_and_goes_out_and_in(self):
        for how,(block,_,number,srgb,name) in redtex.PACKED.items():
            l=chain(16,8,block);px=sheet(l);b=R.texture(px,16,8,l,compression=how,gamma=number!=srgb);f=cr2w.File(b);d=redtex.dds(f);is_=assets.dds(d);self.assertEqual((is_["width"],is_["height"],is_["mips"],struct.unpack_from("<I",d,128)[0],d[148:]),(16,8,5,srgb,px),how)
            self.assertEqual(bytes(redtex.put(cr2w.File(b),d)),b);self.assertTrue(assets.one(b,{})["format"].startswith(name+"_U"));new=d[:148]+sheet(l,b"b");self.assertEqual(redtex.dds(cr2w.File(bytes(redtex.put(cr2w.File(b),new)))),new)
        for raw,(size,_,number,_,name) in redtex.PLAIN.items():l=plain(6,4,size);b=R.texture(sheet(l),6,4,l,raw=raw);self.assertEqual((assets.one(b,{})["format"],struct.unpack_from("<I",redtex.dds(cr2w.File(b)),128)[0]),(creation.FORMATS[number],number))
    def test_another_size_is_told_in_every_place(self):
        l=chain(8,8,16);b=R.texture(sheet(l),8,8,l,compression="TCM_QualityColor");big=chain(32,16,16);d=redtex.header(98,32,16,6,big[0][1],True)+sheet(big)
        g=bytes(redtex.put(cr2w.File(b),d));self.assertEqual(redtex.dds(cr2w.File(g)),d);self.assertEqual(g,R.texture(sheet(big),32,16,big,compression="TCM_QualityColor"))
        one=redtex.header(98,8,8,1,64,True)+noise(64);self.assertEqual(assets.one(bytes(redtex.put(cr2w.File(b),one)),{})["mips"],1)
    def test_what_does_not_fit_is_refused(self):
        l=chain(8,8,16);px=sheet(l);b=R.texture(px,8,8,l,compression="TCM_QualityColor");ok=redtex.dds(cr2w.File(b))
        for d,why in ((ok[:-1],"shorter or longer"),(ok[:128]+struct.pack("<I",71)+ok[132:],"another format"),(b"PNG"+ok,"Expected a .dds"),(ok[:12]+struct.pack("<II",6,8)+ok[20:],"multiples of 4"),(ok[:136]+struct.pack("<I",4)+ok[140:],"single picture"),(ok[:12]+struct.pack("<II",0,8)+ok[20:],"not possible")):
            with self.assertRaisesRegex(ValueError,why):redtex.put(cr2w.File(b),d)
        for x in (R.texture(px,8,8,l,compression="TCM_Strange"),R.texture(px,8,8,l,compression="TCM_QualityColor",kind="TEXTYPE_CUBE"),R.texture(px,8,8,l,compression="TCM_QualityColor",slices=2),R.texture(px,8,8,l),R.texture(px,8,8,[(32,64),*l[2:]],compression="TCM_QualityColor")):
            with self.assertRaisesRegex(ValueError,"way that is not handled"):redtex.find(cr2w.File(x))
            r=assets.one(x,{});self.assertEqual(r["what"],"texture");self.assertIn("not handled",r["note"])
        with self.assertRaisesRegex(ValueError,"no texture"):redtex.find(cr2w.File(R.material({})))
SQUARE=([(-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)],[(0,0),(1,0),(1,1),(0,1)],[(0,2,1),(0,3,2)])
class Models(Case):
    def setUp(self):super().setUp();self.b=R.mesh([SQUARE,([(x/2,y/2,1) for x,y,_ in SQUARE[0]],*SQUARE[1:])],own=[R.material({"DiffuseTexture":"own\\skin_d.xbm","NormalTexture":"own\\skin_n.xbm"})])
    def glb(self,**change):
        g=gltf.Glb({});said=redmesh.to_glb(self.b)[0]
        for i,m in enumerate(gltf.read(said)):
            m={k:m[k] for k in ("name","at","faces","uv","normals","colors")};m["colors"]=[tuple(round(v*255) for v in x) for x in m["colors"]];m.update(change.get(f"p{i}",{}));name=m.pop("name");g.d["nodes"].append({"name":name,"mesh":g.mesh(name,**m)})
        g.d["scenes"][0]["nodes"]=[0,1];return bytes(g)
    def test_a_model_opens_with_its_axes_materials_and_comes_back_unchanged(self):
        self.assertEqual(bytes(cr2w.File(self.b)),self.b);g,said=redmesh.to_glb(self.b);a,b=gltf.read(g);self.assertEqual([(x["vertices"],x["faces"],x["material"]) for x in said["shapes"]],[(4,2,"skin"),(4,2,"far")]);self.assertEqual(said["shapes"][0]["textures"],{"":"base\\metal.mt","DiffuseTexture":"own\\skin_d.xbm","NormalTexture":"own\\skin_n.xbm"});self.assertEqual(said["shapes"][1]["textures"],{"":"base\\far.mi"})
        self.assertEqual([tuple(round(v,3) for v in p) for p in a["at"]],[(1,.5,2),(3,.5,2),(3,.5,-2),(1,.5,-2)]);self.assertEqual((a["uv"][0],a["faces"],b["faces"]),((0,1),[(2,0,1),(3,0,2)],[(2,0,1),(3,0,2)]));self.assertTrue(all(abs(x-y)<.01 for x,y in zip(a["normals"][0],(0,1,0))));self.assertEqual(redmesh.from_glb(self.b,g)[0],self.b)
        r=assets.one(self.b,{});self.assertEqual((r["what"],r["class"],r["names"]),("model","CMesh",["base\\far.mi","base\\metal.mt","own\\skin_d.xbm","own\\skin_n.xbm"]))
    def test_a_moved_point_changes_only_itself_and_a_far_one_widens_the_corners(self):
        at=[list(p) for p in gltf.read(redmesh.to_glb(self.b)[0])[0]["at"]];at[1][1]=.75;n,said=redmesh.from_glb(self.b,self.glb(p0={"at":at}));self.assertEqual((said[0]["state"],said[0]["moved"],said[1]["state"]),("changed in place",1,"the same"));f,g=cr2w.File(self.b),cr2w.File(n);self.assertEqual(sum(f.buffers[1][1][i:i+8]!=g.buffers[1][1][i:i+8] for i in range(0,32,8)),1);self.assertEqual(f.objects[0]["boundingBox"].plain(),g.objects[0]["boundingBox"].plain())
        at[1][0]=7.;n,said=redmesh.from_glb(self.b,self.glb(p0={"at":at}));a,b=gltf.read(redmesh.to_glb(n)[0]);self.assertLess(max(abs(x-y) for p,q in zip(a["at"],at) for x,y in zip(p,q)),3e-4);old=gltf.read(redmesh.to_glb(self.b)[0])[1]["at"];self.assertLess(max(abs(x-y) for p,q in zip(b["at"],old) for x,y in zip(p,q)),3e-4)
        box=cr2w.File(n).objects[0]["boundingBox"];self.assertEqual([round(box.get(k,a),2) for k in ("Min","Max") for a in "XYZ"],[1,-2,0,7,2,1])
    def test_other_vertices_and_faces_lay_the_buffer_out_again(self):
        at=[(1,.5,2),(3,.5,2),(3,.5,-2),(1,.5,-2),(2,1,0)];faces=[(0,1,4),(1,2,4),(2,3,4),(3,0,4)];m={"at":at,"faces":faces,"uv":[(0,1),(1,1),(1,0),(0,0),(.5,.5)],"normals":[(0,1,0)]*5,"colors":[(9,8,7,255)]*5}
        for which,other in ((0,1),(1,0)):
            n,said=redmesh.from_glb(self.b,self.glb(**{f"p{which}":m}));self.assertEqual((said[which]["state"],said[which]["vertices"],said[other]["state"]),("built anew",5,"the same"));x=gltf.read(redmesh.to_glb(n)[0]);old=gltf.read(redmesh.to_glb(self.b)[0]);self.assertEqual((x[which]["faces"],x[other]["at"],x[other]["faces"],x[other]["uv"]),(faces,old[other]["at"],old[other]["faces"],old[other]["uv"]))
            self.assertLess(max(abs(a-b) for p,q in zip(x[which]["at"],at) for a,b in zip(p,q)),1e-4);self.assertEqual(bytes(cr2w.File(n)),n);self.assertEqual(redmesh.from_glb(n,redmesh.to_glb(n)[0])[0],n);h=cr2w.File(n).objects[2]["header"];self.assertEqual(h.get("indexBufferOffset")+h.get("indexBufferSize"),len(cr2w.File(n).buffers[1][1]))
    def test_what_hangs_on_old_vertices_is_not_lost_silently(self):
        m={"at":[(1,.5,2),(3,.5,2),(3,.5,-2)],"faces":[(0,1,2)],"uv":[(0,0)]*3,"normals":[(0,1,0)]*3,"colors":[]}
        for more in ({"bones":True},{"parameters":True}):
            self.b=R.mesh([SQUARE,SQUARE],**more)
            with self.assertRaisesRegex(ValueError,"without bones"):redmesh.from_glb(self.b,self.glb(p0=m))
            at=[list(p) for p in gltf.read(redmesh.to_glb(self.b)[0])[0]["at"]];at[0][1]=.7;self.assertEqual(redmesh.from_glb(self.b,self.glb(p0={"at":at}))[1][0]["moved"],1)
        with self.assertRaisesRegex(ValueError,"no model"):redmesh.to_glb(R.material({}))
        for i in range(160,len(self.b),11):
            try:redmesh.to_glb(self.b[:i]+bytes([self.b[i]^255])+self.b[i+1:])
            except (ValueError,struct.error):pass
    def test_a_model_in_an_archive_shows_its_texture_and_teaches_what_textures_are_for(self):
        l=chain(8,8,8);tex=R.texture(sheet(l),8,8,l,compression="TCM_DXTNoAlpha");p=self.put(rdar([("own\\a.mesh",redarchive.split(self.b)[0]),("own\\skin_d.xbm",redarchive.split(tex)[0])]),"m.archive");r=rework.picture(p,"own/a.mesh",self.dir,"glb",authorized=True);self.assertEqual((r["pictures"],r["textures_missing"]),(1,[]))
        self.assertEqual(purpose.slots(p)[0],{("own","skin_d.xbm"):("color","redengine"),("own","skin_n.xbm"):("normal","redengine")});at=[list(x) for x in gltf.read(Path(r["path"]).read_bytes())[0]["at"]];at[1][1]=.8;(self.dir/"b.glb").write_bytes(self.glb(p0={"at":at}));o=self.dir/"n.archive";d=rework.patch(p,o,{"own/a.mesh":self.dir/"b.glb"},authorized=True);self.assertEqual((d["changed"][0]["model"][0]["moved"],rework.again(d["receipt"])["result"]),(1,True))
class Archives(Case):
    def box(self,**more):
        self.px=sheet(chain(16,16,16));self.tex=R.texture(self.px,16,16,chain(16,16,16),compression="TCM_QualityColor",gamma=True);self.mat=R.material({"BaseColor":"own\\rust_d.xbm"})
        files=[("own\\rust_d.xbm",redarchive.split(self.tex)[0]),("own\\rust.mi",[self.mat]),("own\\notes.txt",[b"words "*50])];return self.put(rdar(files,**more),"game.archive")
    def test_the_index_tells_a_number_about_itself(self):self.assertEqual(redarchive.check(b"123456789"),0x995dc9bbdf1939fa)
    def test_an_archive_with_one_file_changed_keeps_the_rest_where_it_was(self):
        p=self.box();old=redarchive.Pack(p);out=self.dir/"new.archive";r=repack.change(p,out,{"own/notes.txt":b"other"});new=redarchive.Pack(out);self.assertEqual((r["files"],r["changed"],new.size%4096,new.at%4096),(3,1,0,0));self.assertEqual(struct.unpack_from("<Q",new.index,8)[0],redarchive.check(new.index[16:]))
        a,b=({x["path"]:x for x in k.rows} for k in (old,new));self.assertEqual(a["own\\rust_d.xbm"]["parts"],b["own\\rust_d.xbm"]["parts"]);self.assertEqual(b"".join(new.pieces(b["own\\notes.txt"])),b"other");self.assertEqual([x[0] for x in new.raw],sorted(x[0] for x in new.raw));self.assertEqual(new.raw[[x["path"] for x in new.rows].index("own\\notes.txt")][7],hashlib.sha1(b"other").digest())
        twice=self.dir/"twice.archive";repack.change(out,twice,{"own/rust_d.xbm":self.tex});t=redarchive.Pack(twice);self.assertEqual(b"".join(t.pieces(next(x for x in t.rows if x["path"].endswith("xbm")))),self.tex);self.assertEqual({x["path"] for x in t.rows},set(a))
    def test_a_small_archive_holds_only_what_changed_and_what_has_to_come_along(self):
        out=self.dir/"mod.archive";files={"own/rust_d.xbm":self.box() and self.tex,"Own\\Rust.mi":self.mat,"(no name)/00000000000000ff":b"raw"};repack.make(out,files,"archive-12");k=redarchive.Pack(out);self.assertEqual({x["path"] for x in k.rows},{"own\\rust_d.xbm","own\\rust.mi","(no name)/00000000000000ff"});self.assertEqual(k.needs,[redarchive.key("base\\metal.mt")]);self.assertEqual(k.raw[0][0],255)
        again=self.dir/"again.archive";repack.make(again,files,"archive-12");self.assertEqual(again.read_bytes(),out.read_bytes())
        for bad,why in (({"a":b"1","A":b"2"},"named twice|twice"),({"a.xbm":b"CR2W"+bytes(300)},"REDengine")):
            with self.assertRaisesRegex(ValueError,why):repack.make(self.dir/"bad.archive",bad,"archive-12")
            self.assertFalse((self.dir/"bad.archive").exists())
    def test_a_picture_goes_through_the_whole_flow(self):
        from PIL import Image
        p=self.box();self.sub=self.dir/"sub";self.sub.mkdir();before=p.read_bytes();plan=rework.plan(p,"own/rust_d.xbm");self.assertEqual((plan["written"],plan["texture"]["as"],plan["used_by"],plan["file"]["format"]),(True,"bc7",["own/rust.mi"],"BC7_UNORM_SRGB"))
        got=rework.picture(p,"own/rust_d.xbm",self.dir,"dds",authorized=True);self.assertEqual(Path(got["path"]).read_bytes()[148:],self.px);self.assertEqual(rework.picture(p,"own/rust_d.xbm",self.dir,authorized=True)["width"],16)
        Image.new("RGBA",(32,32),(200,90,20,255)).save(self.dir/"new.png");o=self.dir/"zz_mod.archive";r=rework.patch(p,o,{"own/rust_d.xbm":self.dir/"new.png"},authorized=True);self.assertEqual((r["changed"][0]["differs_in"]["width"],r["changed"][0]["texture"]["format"],r["checks"]["files"]),([16,32],"BC7_UNORM_SRGB",1))
        self.assertEqual(rework.again(r["receipt"],p),{"result":True,"original":True,"files":{"own/rust_d.xbm":True}});x=rework.picture(o,"own/rust_d.xbm",self.sub,"png",authorized=True);im=Image.open(x["path"]).convert("RGB");self.assertEqual(im.size,(32,32));self.assertTrue(all(abs(a-b)<4 for a,b in zip(im.getpixel((9,9)),(200,90,20))))
        e=self.dir/"whole.archive";r=rework.edit(p,e,{"own/rust_d.xbm":Path(got["path"])},authorized=True);self.assertEqual((r["checks"]["files"],r["checks"]["changed"]),(3,1));self.assertEqual(p.read_bytes(),before)
    def test_a_picture_stands_upright_although_the_game_keeps_it_upside_down(self):
        from PIL import Image
        l=plain(4,4);rows=b"".join(bytes([40*y,0,0,255])*4 for y in range(4));px=rows+sheet(l[1:]);p=self.put(rdar([("own\\a.xbm",redarchive.split(R.texture(px,4,4,l))[0]),("own\\m.mesh",redarchive.split(R.mesh([SQUARE],own=[R.material({"DiffuseTexture":"own\\a.xbm"})]))[0])]),"u.archive");i=Image.open(rework.picture(p,"own/a.xbm",self.dir,authorized=True)["path"]).convert("RGB");self.assertEqual([i.getpixel((0,y))[0] for y in range(4)],[120,80,40,0])
        n=self.dir/"n.png";i.save(n);o=self.dir/"o.archive";rework.patch(p,o,{"own/a.xbm":n},authorized=True);self.assertEqual(redtex.dds(cr2w.File(rework._one(o,"own/a.xbm")[2]))[148:212],rows)
        g=Path(rework.picture(p,"own/m.mesh",self.dir,"glb",authorized=True)["path"]).read_bytes();d,_=gltf._open(g);v=d["bufferViews"][d["images"][0]["bufferView"]];n,=struct.unpack_from("<I",g,12);png=g[28+n+v["byteOffset"]:][:v["byteLength"]];import io;self.assertEqual(Image.open(io.BytesIO(png)).convert("RGB").getpixel((0,0))[0],120)
    def test_a_wish_in_words_enlarges_textures_by_what_their_materials_say(self):
        l=chain(16,16,16);make=lambda how,seed:R.texture(sheet(l,seed),16,16,l,compression=how);files=[("own\\rust.mi",[R.material({"BaseColor":"own\\x1.xbm","Normal":"own\\x2.xbm"})]),("own\\x1.xbm",redarchive.split(make("TCM_QualityColor",b"a"))[0]),("own\\x2.xbm",redarchive.split(make("TCM_Normalmap",b"b"))[0]),("base\\gui\\i.xbm",redarchive.split(make("TCM_QualityColor",b"c"))[0]),("own\\odd.xbm",redarchive.split(R.texture(sheet(l),16,16,l,compression="TCM_Strange"))[0])]
        p=self.put(rdar(files),"w.archive");d=graphics.plan(p,"2x todas as texturas",self.dir/"plan",authorized=True);self.assertEqual({x["path"]:(x["class"],x["trust"]) for x in d["examples"]},{"own/x1.xbm":("color","sure"),"own/x2.xbm":("normal-xy","sure")});self.assertEqual([x["files"] for x in d["left_out"]],[1]);r=graphics.run(self.dir/"plan",authorized=True)
        out=Path(r["result"]["package"]);self.assertEqual({x["path"]:(x["is"].get("width"),x["is"].get("mips")) for x in studies.study(out)["rows"] if x["is"]["what"]=="texture" and "width" in x["is"]},{"own/x1.xbm":(32,6),"own/x2.xbm":(32,6),"base/gui/i.xbm":(16,5)});self.assertEqual([s["state"] for s in r["steps"] if s["n"]==11],["done"])
    def test_names_packed_with_oodle_are_read_when_they_can_be(self):
        text=b"own\\a.txt\0";h=redarchive.key("own\\a.txt");b=bytearray(rdar([("own\\a.txt",[b"x"])],names=False));extra=b"SRXL"+struct.pack("<IIII",1,len(text),3,1)+b"\x8c\6z";room=bytes(b[172:172+len(extra)])
        out=self.dir/"k.archive";redarchive.make(out,{"own\\a.txt":b"x"});k=redarchive.Pack(out);redarchive._put(self.dir/"p.archive",None,extra,[b"x"],172+len(extra)+1,redarchive._index([(h,0,0,0,1,0,0,bytes(20))],[(172+len(extra),1,1)],[]),len(extra))
        with mock.patch.object(redarchive,"readable",lambda:{"Oodle"}),mock.patch.object(oodle,"unpack",lambda b,n:text):self.assertEqual(redarchive.Pack(self.dir/"p.archive").rows[0]["path"],"own\\a.txt")
        self.assertEqual(redarchive.Pack(self.dir/"p.archive").rows[0]["path"],f"(no name)/{h:016x}")
if __name__=="__main__":unittest.main()
