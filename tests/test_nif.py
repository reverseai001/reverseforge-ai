"""Models of the Creation Engine: every one here is written by the tests, from the public description of the format."""
import contextlib,io,json,math,struct,unittest
from unittest import mock
from reverseforge import cli,gltf,inside,nif,nifskin,rework
from tests.test_creation import bsa
from tests.test_repack import Base,texture

s4=lambda b:struct.pack("<I",len(b))+b
short=lambda b:bytes([len(b)+1])+b+b"\0"
IDLE=struct.pack("<9f",1,0,0,0,1,0,0,0,1)
def model(blocks,strings,roots=(0,),stream=100):
    kinds=list(dict.fromkeys(k for k,_ in blocks));return b"Gamebryo File Format, Version 20.2.0.7\n"+struct.pack("<IBIII",0x14020007,1,12,len(blocks),stream)+short(b"own")*(4 if stream==130 else 3)+struct.pack("<H",len(kinds))+b"".join(s4(k.encode()) for k in kinds)+b"".join(struct.pack("<H",kinds.index(k)) for k,_ in blocks)+b"".join(struct.pack("<I",len(b)) for _,b in blocks)+struct.pack("<II",len(strings),max(map(len,strings)))+b"".join(map(s4,strings))+struct.pack("<I",0)+b"".join(b for _,b in blocks)+struct.pack(f"<I{len(roots)}i",len(roots),*roots)
def placed(name,at=(0,0,0),turn=IDLE,scale=1.0):return struct.pack("<iIiI3f",name,0,-1,14,*at)+turn+struct.pack("<fi",scale,-1)
def node(name,children=(),at=(0,0,0),stream=100,**k):return placed(name,at,**k)+struct.pack(f"<I{len(children)}i",len(children),*children)+(struct.pack("<I",0) if stream<130 else b"")
# A bent sheet: 3 by 3 points, 8 faces. The uv runs along x and y.
AT=[(float(x),float(y),float(x*y)/4) for y in range(3) for x in range(3)];UV=[(x/2,y/2) for y in range(3) for x in range(3)];FACES=[f for y in range(2) for x in range(2) for i in [y*3+x] for f in ((i,i+1,i+3),(i+1,i+4,i+3))]
DESC=(1|2|8|16|32)<<44|8|4<<8|5<<16|6<<20|7<<24
def row(at,uv,color=(1,2,3,4),more=b"",n=(0,0,1),t=(0,1,0),b=(1,0,0)):
    q=lambda v:max(0,min(255,round((v+1)*127.5)));return struct.pack("<4f2e",*at,b[0],*uv)+bytes([q(n[0]),q(n[1]),q(n[2]),q(b[1]),q(t[0]),q(t[1]),q(t[2]),q(b[2])])+bytes(color)+more
SHEET=b"".join(row(a,u,(i,i,i,255)) for i,(a,u) in enumerate(zip(AT,UV)));TRI=b"".join(struct.pack("<3H",*f) for f in FACES)
def shape(name,data=SHEET,faces=TRI,nv=9,nt=8,skin=-1,shader=-1,alpha=-1,desc=None,stream=100,tail=None,**k):
    d=DESC if desc is None else desc;return placed(name,**k)+struct.pack("<4f3iQ",1,1,0,2,skin,shader,alpha,d)+struct.pack("<H" if stream<130 else "<I",nt)+struct.pack("<HI",nv,len(data)+len(faces))+data+faces+(struct.pack("<I",0) if tail is None and stream==100 else tail or b"")
COLOR,BUMP=b"textures\\own\\a.dds",b"textures\\own\\a_n.dds"
SET=struct.pack("<I",9)+s4(COLOR)+s4(BUMP)+s4(b"")*7
def lighting(at):return struct.pack("<IiIiII4fi3ffI3f3ff",0,-1,0,-1,1,2,0,0,1,1,at,0,0,0,1,3,1,1,30,1,1,1,1)+b"what follows here depends on the kind"
def plain(**k):
    """Root, one sheet with a material, and a part that nobody knows."""
    return model([("BSFadeNode",node(0,(1,),at=(0,0,5))),("BSTriShape",shape(1,shader=2,alpha=4,**k)),("BSLightingShaderProperty",lighting(3)),("BSShaderTextureSet",SET),("NiAlphaProperty",struct.pack("<iIiHB",-1,0,-1,512|1<<2,128)),("ownSecretBlock",bytes(range(200)))],[b"Scene",b"Sheet"])
def skinned(moving=False,parts=None,body=None,listed=False):
    kind="BSDynamicTriShape" if moving else "BSTriShape"
    full=(DESC>>44|64);d=(10|4<<8|5<<16|6<<20|7<<24|8<<28)&~0|full<<44;d=d&~15|11
    rows=[row(a,u,(i,i,i,255),struct.pack("<4e4B",*((1,0,0,0) if i<4 else (.5,.5,0,0)),0,1,0,0)) for i,(a,u) in enumerate(zip(AT,UV))];step=44
    if moving:d=(7|0<<8|1<<16|2<<20|3<<24|4<<28)|(full&~1)<<44;rows=[r[16:] for r in rows];step=28
    assert all(len(r)==step for r in rows);data=b"".join(rows)
    def piece(faces):t=b"".join(struct.pack("<3H",*f) for f in faces);return struct.pack("<5H2H",9,len(faces),2,0,4,0,1)+struct.pack("<B9H",1,*range(9))+b"\0\1"+t+b"\0"+struct.pack("<BBQ",0,0,d)+t
    parts=parts or (FACES,);part=struct.pack("<IIIQ",len(parts),len(data),step,d)+data+b"".join(map(piece,parts))
    bind=IDLE+struct.pack("<4f",0,0,0,1)+struct.pack("<IB",2,listed)+b"".join(IDLE+struct.pack("<4f4fH",0,0,-z,1,0,0,0,1,len(w) if listed else 0)+(b"".join(struct.pack("<Hf",*x) for x in w) if listed else b"") for z,w in ((0.0,[(i,1 if i<4 else .5) for i in range(9)]),(2.0,[(i,.5) for i in range(4,9)])))
    tail=struct.pack("<I",0)+(struct.pack("<I",9*16)+b"".join(struct.pack("<4f",*a,7.0) for a in AT) if moving else b"")
    return model([("NiNode",node(0,(1,2,3))),("NiNode",node(1)),("NiNode",node(2,at=(0,0,2))),(kind,shape(3,b"",b"",skin=4,desc=d,tail=tail)),("BSDismemberSkinInstance" if body else "NiSkinInstance",struct.pack("<3iI2i",5,6,0,2,1,2)+(struct.pack("<I",len(body))+b"".join(struct.pack("<2H",*x) for x in body) if body else b"")),("NiSkinData",bind),("NiSkinPartition",part)],[b"Root",b"Hip",b"Head",b"Body"])
def newer(segments=((0,2,()),(2,6,((2,4),(6,2)))),size=1):
    """The same sheet on two bones, as Fallout 4 keeps it: the faces in segments, and one of them in smaller ones."""
    d=(10|4<<8|5<<16|6<<20|7<<24|8<<28)|(DESC>>44|64|1024)<<44;d=d&~15|11;rows=b"".join(row(a,u,(i,i,i,255),struct.pack("<4e4B",*((1,0,0,0) if i<4 else (.5,.5,0,0)),0,1,0,0)) for i,(a,u) in enumerate(zip(AT,UV)))
    tail=struct.pack("<3I",8,len(segments),len(segments)+sum(len(x) for _,_,x in segments))+b"".join(struct.pack("<4I",3*a,k,0xffffffff,len(x))+b"".join(struct.pack("<4I",3*f,q,i,77) for f,q in x) for i,(a,k,x) in enumerate(segments))+b"what is shared stays"
    bind=struct.pack("<I",2)+b"".join(struct.pack("<4f",0,0,0,1)+IDLE+struct.pack("<4f",0,0,-z,size) for z in (0.0,2.0))
    return model([("NiNode",node(0,(1,2,3),stream=130)),("NiNode",node(1,(6,),stream=130)),("NiNode",node(2,at=(0,0,2),stream=130)),("BSSubIndexTriShape",shape(3,rows,stream=130,skin=4,desc=d,tail=tail)),("BSSkin::Instance",struct.pack("<2iI2iI",0,5,2,1,2,0)),("BSSkin::BoneData",bind),("NiNode",node(4,at=(3,0,0),stream=130))],[b"Root",b"Hip",b"Head",b"Body",b"Hand"],stream=130)
def older(skin=False,colors=True,faces=FACES,groups=b"\0\0",stream=83,kind="NiTriShape"):
    """The same sheet as Skyrim of 2011 keeps it: a list for each kind of number, and the weights with the bones."""
    v=lambda rows:b"".join(struct.pack(f"<{len(x)}f",*x) for x in rows);data=struct.pack("<iHBBB",0,9,3,5,1)+v(AT)+struct.pack("<HIB",1|0x1000,77,1)+v([(0,0,1)]*9)+v([(0,1,0)]*9)+v([(1,0,0)]*9)+struct.pack("<4fB",1,1,0,2,colors)+(v([(i/255,)*3+(1,) for i in range(9)]) if colors else b"")+v(UV)+struct.pack("<HiHIB",0x4000,-1,len(faces),3*len(faces),1)+b"".join(struct.pack("<3H",*f) for f in faces)+groups
    body=lambda name,skin,shader:placed(name)+struct.pack("<2iIiB2i",2 if not skin else 4,skin or -1,0,-1,0,shader,-1)+(struct.pack("<3I",8,0,0) if kind=="BSLODTriShape" else b"")
    if not skin:return model([("BSFadeNode",node(0,(1,),at=(0,0,5))),(kind,body(1,0,3)),("NiTriShapeData",data),("BSLightingShaderProperty",lighting(4)),("BSShaderTextureSet",SET),("ownSecretBlock",bytes(range(200)))],[b"Scene",b"Sheet"],stream=stream)
    bind=IDLE+struct.pack("<4f",0,0,0,1)+struct.pack("<IB",2,1)+b"".join(IDLE+struct.pack("<4f4fH",0,0,-z,1,0,0,0,1,len(w))+b"".join(struct.pack("<Hf",*x) for x in w) for z,w in ((0.0,[(i,1 if i<4 else .5) for i in range(9)]),(2.0,[(i,.5) for i in range(4,9)])))
    return model([("NiNode",node(0,(1,2,3))),("NiNode",node(1)),("NiNode",node(2,at=(0,0,2))),(kind,body(3,5,-1)),("NiTriShapeData",data),("NiSkinInstance",struct.pack("<3iI2i",6,-1,0,2,1,2)),("NiSkinData",bind)],[b"Root",b"Hip",b"Head",b"Body"],stream=stream)
def glb(shapes,base=None,by=None):
    """A .glb as an editor would write it. The meshes stand where to_glb puts them, unless by (a matrix) moves them in space."""
    where={x["node"]:x["where"] for x in gltf.read(nif.to_glb(base)[0])} if base else {};g=gltf.Glb({});g.d["nodes"].append({"children":list(range(1,len(shapes)+1))})
    for name,m in shapes:
        numbers=m.pop("ids",None);i=g.mesh(name,**{"uv":UV,"normals":[(0,0,1)]*len(m["at"]),**m},numbers=numbers is not None)
        if numbers is not None:a=g.d["accessors"][g.d["meshes"][i]["primitives"][0]["attributes"]["_RF_VERTEX"]];struct.pack_into(f"<{len(numbers)}f",g.b,g.d["bufferViews"][a["bufferView"]]["byteOffset"],*numbers)
        at=where.get(name.split(".")[0],{});g.d["nodes"].append({"name":name,"mesh":i,**({"matrix":gltf.times(at[""],by) if by else at[""]} if "" in at else {})})
    for i,(name,m) in enumerate(shapes):
        at=where.get(name.split(".")[0],{})
        if at and "" not in at:
            # The bones stand in the scene itself, and the rest is in the matrices of the skin.
            n=len(g.d["nodes"]);g.d["nodes"]+=[{"name":k} for k in at];g.d["skins"].append({"joints":list(range(n,n+len(at))),"inverseBindMatrices":g.column([gltf.times(v,by) if by else v for v in at.values()],"MAT4",5126,target=None)});g.d["nodes"][i+1]["skin"]=len(g.d["skins"])-1
    return bytes(g)
class Read(unittest.TestCase):
    def test_what_a_model_holds(self):
        b=plain();n=nif.Nif(b);self.assertEqual(bytes(n),b);good,no=nif.shapes(n);self.assertEqual((len(good),no),(1,[]));s=good[0];self.assertEqual((s.name,s.at,s.uv,s.faces),("Sheet",AT,UV,FACES));self.assertEqual(s.colors[3],(3,3,3,255));self.assertIsNone(n.part(5))
        self.assertEqual(s.material(),{"shader":"BSLightingShaderProperty","type":0,"textures":{"color":COLOR.decode(),"normal":BUMP.decode()},"alpha":{"blend":False,"test":True,"threshold":128}})
        for x in (skinned(),skinned(True)):
            n=nif.Nif(x);self.assertEqual(bytes(n),x);(s,),no=nif.shapes(n);self.assertEqual((s.at,s.faces,s.bones,no),(AT,FACES,["Hip","Head"],[]));self.assertEqual(s.weights[8],(.5,.5,0,0))
    def test_skyrim_of_2011_gives_the_same_shape(self):
        new=nif.shapes(nif.Nif(plain()))[0][0]
        for b in (older(),older(stream=100),older(kind="BSLODTriShape"),older(groups=struct.pack("<HH2H",1,2,0,1))):
            n=nif.Nif(b);self.assertEqual(bytes(n),b);(s,),no=nif.shapes(n);self.assertEqual(([],"Sheet"),(no,s.name));self.assertEqual((s.at,s.uv,s.faces,s.colors),(new.at,new.uv,new.faces,new.colors));self.assertEqual(s.material()["textures"],new.material()["textures"]);self.assertEqual(nif.from_glb(b,nif.to_glb(b)[0]),(b,[{"shape":"Sheet#1","state":"the same","vertices":9}]))
        b=older(True);(s,),_=nif.shapes(nif.Nif(b));old=nif.shapes(nif.Nif(skinned()))[0][0];self.assertEqual((s.bones,s.weights[8],{s.bones[j] for j in s.joints[8][:2]},s.weights[0]),(old.bones,(.5,.5,0,0),{"Hip","Head"},(1,0,0,0)));self.assertEqual(nif.from_glb(b,nif.to_glb(b)[0])[0],b)
        self.assertEqual([x[1] for x in nif.shapes(nif.Nif(older(faces=[(0,1,99)])))[1]],["NiTriShape"]);self.assertEqual([x[1] for x in nif.shapes(nif.Nif(older(groups=b"")))[1]],["NiTriShape"])
        for i in range(0,len(b),7):
            c=bytearray(b);c[i]^=255
            try:nif.from_glb(bytes(c),nif.to_glb(bytes(c))[0])
            except ValueError:pass
    def test_fallout_4_has_half_places(self):
        d=6|2<<8|3<<16|4<<20|5<<24|(1|2|8|16|32)<<44;h=b"".join(struct.pack("<4e2e",*a,1,*u)+bytes(8)+bytes((9,9,9,9)) for a,u in zip(AT,UV));b=model([("NiNode",node(0,(1,),stream=130)),("BSTriShape",shape(1,h,desc=d,stream=130))],[b"R",b"S"],stream=130);(s,),_=nif.shapes(nif.Nif(b));self.assertEqual((s.at,s.uv,s.faces),(AT,UV,FACES))
        r,said=nif.from_glb(b,glb([("S#1",{"at":[(x,y,z+1) for x,y,z in AT],"faces":FACES,"normals":[(-1,-1,-1)]*9})],b));self.assertEqual(said[0]["moved"],9);self.assertEqual(nif.shapes(nif.Nif(r))[0][0].at[0],(0,0,1))
    def test_what_is_damaged_or_foreign_is_said(self):
        b=plain()
        for bad in (b"",b"no",b[:60],b[:-3],b+b"x",b.replace(b"20.2.0.7",b"20.0.0.5",1)):
            with self.assertRaises(ValueError):nif.Nif(bad)
        with self.assertRaisesRegex(ValueError,"not there"):nif.Shape(nif.Nif(plain(faces=TRI[:-2]+b"\x63\0")),1)
        n=nif.Nif(plain(faces=TRI[:-6]));self.assertEqual([x[:2] for x in nif.shapes(n)[1]],[(1,"BSTriShape")]);self.assertEqual(bytes(n),plain(faces=TRI[:-6]))
        for i in range(0,len(b),7):
            c=bytearray(b);c[i]^=255
            try:nif.from_glb(bytes(c),nif.to_glb(bytes(c))[0])
            except ValueError:pass
class Exchange(unittest.TestCase):
    def test_untouched_gives_the_same_bytes(self):
        for b in (plain(),skinned(),skinned(True)):
            g,d=nif.to_glb(b);r,said=nif.from_glb(b,g);self.assertEqual(r,b);self.assertEqual([x["state"] for x in said],["the same"])
    def test_an_untold_number_in_the_file_stays(self):
        g=glb([("Sheet#1",{"at":AT,"faces":FACES,"colors":[(i+1,i,i,255) for i in range(9)]})],plain());self.assertEqual(nif.from_glb(plain(),g)[1][0]["state"],"the same")  # one step of 255 is the rounding of an editor
        # A public model has uv that are no numbers. The open form gets 0, and the file keeps what it had.
        b=plain(data=SHEET[:16]+struct.pack("<2e",math.nan,1)+SHEET[20:]);g,_=nif.to_glb(b);self.assertEqual(gltf.read(g)[0]["uv"][0],(0,1));self.assertEqual(nif.from_glb(b,g)[0],b)
    def test_the_open_form(self):
        g,d=nif.to_glb(skinned());n=struct.unpack_from("<I",g,12)[0];j=json.loads(g[20:20+n]);self.assertEqual(j["asset"]["version"],"2.0");self.assertEqual(struct.unpack_from("<I",g,8)[0],len(g));names=[x["name"] for x in j["nodes"]];self.assertEqual(names,["Z up","Root","Hip","Head","Body#3"]);self.assertEqual([names[i] for i in j["skins"][0]["joints"]],["Hip","Head"])
        a=j["accessors"][j["skins"][0]["inverseBindMatrices"]];m=struct.unpack_from("<16f",g,28+n+j["bufferViews"][a["bufferView"]]["byteOffset"]+64);self.assertEqual(m[12:],(0,0,-2,1))  # the head stands at 2
        for t in ((1,0,0,0,1,0,0,0,1),(0,-1,0,1,0,0,0,0,1),(1,0,0,0,-1,0,0,0,-1),(-1,0,0,0,1,0,0,0,-1),(-1,0,0,0,-1,0,0,0,1)):
            x,y,z,w=gltf.turned(t);back=(1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y));[self.assertAlmostEqual(p,q) for p,q in zip(back,t)]
    def test_moved_points_touch_only_what_they_must(self):
        up=[(x,y,z+(3 if i==0 else 0)) for i,(x,y,z) in enumerate(AT)]
        for b,name,touched in ((plain(),"Sheet#1",{1}),(skinned(),"Body#3",{3,6}),(skinned(True),"Body#3",{3,6})):
            r,said=nif.from_glb(b,glb([(name,{"at":up,"faces":FACES})],b));old,new=nif.Nif(b),nif.Nif(r);self.assertEqual(said[0]["moved"],1);self.assertEqual({i for i,(x,y) in enumerate(zip(old.blocks,new.blocks)) if x!=y},touched);s=nif.shapes(new)[0][0];o=nif.shapes(old)[0][0];self.assertEqual(s.at,up);self.assertEqual((s.colors,s.weights,s.joints,s.uv,s.faces),(o.colors,o.weights,o.joints,o.uv,o.faces));self.assertEqual(s.tangents[8],o.tangents[8]);self.assertAlmostEqual(s.part["ball"][3],max(math.dist(p,s.part["ball"][:3]) for p in up),5)
        self.assertEqual(struct.unpack_from("<f",new.blocks[3],new.part(3)["moving_at"]+12)[0],7.0)
    def test_skyrim_of_2011_moved_and_built_anew(self):
        up=[(x,y,z+(3 if i==0 else 0)) for i,(x,y,z) in enumerate(AT)]
        for b,name,part in ((older(),"Sheet#1",2),(older(True),"Body#3",4)):
            r,said=nif.from_glb(b,glb([(name,{"at":up,"faces":FACES,"colors":[(255,0,0,255) if i==5 else (i,i,i,255) for i in range(9)]})],b));self.assertEqual((said[0]["state"],said[0]["moved"],said[0]["colors"]),("changed in place",1,1));old,new=nif.Nif(b),nif.Nif(r);self.assertEqual([i for i,(x,y) in enumerate(zip(old.blocks,new.blocks)) if x!=y],[part])
            s=nif.shapes(new)[0][0];o=nif.shapes(old)[0][0];self.assertEqual((s.at,s.uv,s.faces,s.weights,s.colors[5],s.colors[4]),(up,o.uv,o.faces,o.weights,(255,0,0,255),o.colors[4]));self.assertAlmostEqual(s.lists["ball"][3],max(math.dist(p,s.lists["ball"][:3]) for p in up),5);self.assertEqual((s.tangents[8],math.hypot(*s.tangents[0])>.99),(o.tangents[8],True))
        at=AT+[(1.0,1.0,4.0)];uv=UV+[(.5,.5)];faces=FACES+[(0,1,9)]
        for colors in (True,False):
            b=older(colors=colors,groups=struct.pack("<HH2H",1,2,0,1));r,said=nif.from_glb(b,glb([("Sheet#1",{"at":at,"uv":uv,"faces":faces})],b));self.assertEqual((said[0]["state"],said[0]["vertices"],said[0].get("white")),("built anew",10,1 if colors else None));s=nif.shapes(nif.Nif(r))[0][0];self.assertEqual((s.at,s.uv,s.faces,s.colors),(at,uv,faces,[(i,i,i,255) for i in range(9)]+[(255,)*4] if colors else []));self.assertEqual([x for i,x in enumerate(nif.Nif(r).blocks) if i!=2],[x for i,x in enumerate(nif.Nif(b).blocks) if i!=2])
            again,said=nif.from_glb(r,nif.to_glb(r)[0]);self.assertEqual((again,said[0]["state"]),(r,"the same"))
        with self.assertRaisesRegex(ValueError,"no weights"):nif.from_glb(older(True),glb([("Body#3",{"at":at,"uv":uv,"faces":faces})],older(True)))
    def test_an_editor_that_numbers_anew(self):
        # Order turned around, and vertex 4 parted into two with other normals.
        order=[8,7,6,5,4,3,2,1,0,4];of={k:i for i,k in reversed(list(enumerate(order)))};faces=[tuple(of[i] for i in f) for f in FACES];faces[0],faces[5]=faces[5],faces[0];faces=[tuple(9 if i==4 else i for i in f) if n==1 else f for n,f in enumerate(faces)]
        up=[(x,y,z+(1 if i==4 else 0)) for i,(x,y,z) in enumerate(AT)];m={"at":[up[i] for i in order],"uv":[UV[i] for i in order],"faces":faces,"ids":order}
        for b,name in ((plain(),"Sheet#1"),(skinned(),"Body#3")):r,said=nif.from_glb(b,glb([(name,dict(m))],b));self.assertEqual((said[0]["state"],said[0]["moved"]),("changed in place",1));s=nif.shapes(nif.Nif(r))[0][0];self.assertEqual((s.at,s.faces),(up,FACES))
        # Without numbers, by the order of the faces.
        r,said=nif.from_glb(skinned(),glb([("Body#3.001",{"at":[up[i] for i in order[:9]],"uv":[UV[i] for i in order[:9]],"faces":[tuple(of[i] for i in f) for f in FACES]})],skinned()));self.assertEqual(said[0]["state"],"changed in place");self.assertEqual(nif.shapes(nif.Nif(r))[0][0].at,up)
    def test_a_mesh_in_another_space(self):
        # Turned by 90 degrees about x, twice as large, and moved: how an editor may write a skin, and what a person does to an object.
        by=[2,0,0,0,0,0,2,0,0,-2,0,0,5,6,7,1];self.assertEqual([round(x,6) for x in gltf.times(gltf.back(by),by)],gltf.SAME);inner=[gltf.at(gltf.back(by),p) for p in AT]
        for b in (skinned(),skinned(True)):
            r,said=nif.from_glb(b,glb([("Body#3",{"at":inner,"faces":FACES,"normals":[(0,1,0)]*9})],b,by));self.assertEqual((r,said[0]["state"]),(b,"the same"))
        r,said=nif.from_glb(plain(),glb([("Sheet#1",{"at":AT,"faces":FACES})],plain(),by));s=nif.shapes(nif.Nif(r))[0][0];self.assertTrue(said[0]["moved_as_a_whole"])
        for p,q,n in zip(s.at,AT,s.normals):[self.assertAlmostEqual(x,y,5) for x,y in zip(p,gltf.at(by,q))];self.assertLess(n[1],-.99)
        mirror=[-1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
        with self.assertRaisesRegex(ValueError,"mirrored"):nif.from_glb(plain(),glb([("Sheet#1",{"at":AT,"faces":FACES})],plain(),mirror))
        self.assertEqual(nif.from_glb(skinned(),glb([("Body#3",{"at":AT,"faces":FACES})]))[1][0]["state"],"the same")  # the skin was left out
    def test_the_bones_stand_where_the_skin_was_bound(self):
        # The nodes of a part of a body may lie anywhere. The open form shows them in the pose of the skin, and both bones lead to the same place.
        b=skinned().replace(node(1),node(1,at=(9,9,9)));w=gltf.read(nif.to_glb(b)[0])[0]["where"];[self.assertAlmostEqual(x,y,5) for x,y in zip(w["Hip"],w["Head"])];self.assertEqual(nif.from_glb(b,nif.to_glb(b)[0])[0],b)
    def test_two_faces_with_the_same_corners(self):
        b=plain(faces=TRI+struct.pack("<3H",3,1,0),nt=9);r,said=nif.from_glb(b,glb([("Sheet#1",{"at":AT,"faces":FACES,"ids":list(range(9))})],b));self.assertEqual((r,said[0]["state"]),(b,"the same"))
    def test_another_pose_is_refused(self):
        with self.assertRaisesRegex(ValueError,"another pose"):nif.from_glb(skinned(),nif.to_glb(skinned().replace(struct.pack("<4f",0,0,-2,1),struct.pack("<4f",0,0,-3,1)))[0].replace(struct.pack("<4f",0,0,-3,1),struct.pack("<4f",0,0,-2,1)))
    def test_other_faces(self):
        at=AT+[(1.0,1.0,4.0)];uv=UV+[(.5,.5)];faces=FACES+[(0,1,9)];b=plain();new=glb([("Sheet#1",{"at":at,"uv":uv,"faces":faces})],b);r,said=nif.from_glb(b,new);self.assertEqual((said[0]["state"],said[0]["vertices"],said[0]["white"]),("built anew",10,1));n=nif.Nif(r);s=nif.shapes(n)[0][0];self.assertEqual((s.at,s.faces,s.colors[3],s.colors[9]),(at,faces,(3,3,3,255),(255,)*4));self.assertEqual([x for i,x in enumerate(n.blocks) if i!=1],[x for i,x in enumerate(nif.Nif(b).blocks) if i!=1])
        for t in s.tangents:self.assertAlmostEqual(math.hypot(*t),1,1)
        with self.assertRaisesRegex(ValueError,"no weights"):nif.from_glb(skinned(),glb([("Body#3",{"at":at,"uv":uv,"faces":faces})],skinned()))
        with self.assertRaisesRegex(ValueError,"65535"):nif.from_glb(b,glb([("Sheet#1",{"at":[(0,0,0)]*65536,"uv":[(0,0)]*65536,"faces":FACES[:1]})],b))
        with self.assertRaisesRegex(ValueError,"no uv"):nif.from_glb(b,glb([("Sheet#1",{"at":at,"uv":(),"faces":faces})],b))
    HELD={"joints":[(0,1,0,0)]*10,"weights":[(1,0,0,0)]*4+[(.5,.5,0,0)]*5+[(.25,.75,0,0)]}
    def test_a_skin_gets_other_vertices(self):
        at=AT+[(1.5,1.5,.5625)];uv=UV+[(.75,.75)];a,z=FACES[:6],FACES[6:];faces=[f for f in FACES if f!=(4,5,7)]+[(4,5,9),(5,7,9),(7,4,9)];m={"at":at,"uv":uv,"faces":faces,**self.HELD}
        for listed in (False,True):
            b=skinned(parts=(a,z),body=((257,32),(1,38)),listed=listed);r,said=nif.from_glb(b,glb([("Body#3",dict(m))],b));self.assertEqual((said[0]["state"],said[0]["vertices"],said[0]["parts"]),("built anew",10,[{"body":32,"faces":6},{"body":38,"faces":4}]));n=nif.Nif(r);s=nif.shapes(n)[0][0];old=nif.Nif(b)
            self.assertEqual((s.at,sorted(s.faces)),(at,sorted(faces)));self.assertEqual((s.weights[9],s.joints[9]),((.75,.25,0,0),(1,0,0,0)));self.assertEqual([i for i,(x,y) in enumerate(zip(old.blocks,n.blocks)) if x!=y],[3,5,6]);front,parts=nifskin.read(n,6);self.assertEqual([p["bones"] for p in parts],[[0,1],[0,1]]);self.assertEqual(sorted(parts[1]["faces"]),sorted([z[1],(4,5,9),(5,7,9),(7,4,9)]))
            bones=n.part(5)["bones"];self.assertEqual([len(q["weights"]) for q in bones],[10,6] if listed else [0,0])
            # The ball of the second bone stands in the space of that bone, two below, and holds all of its vertices.
            c=bones[1]["ball"]
            for p in at[4:]:self.assertLessEqual(math.dist((p[0],p[1],p[2]-2),c[:3]),c[3]+1e-5)
    def test_a_part_of_the_body_that_lost_all_its_faces(self):
        b=skinned(parts=(FACES[:6],FACES[6:]),body=((257,32),(1,38)));r,said=nif.from_glb(b,glb([("Body#3",{"at":AT,"faces":FACES[6:],**{k:v[:9] for k,v in self.HELD.items()}})],b));self.assertEqual((said[0]["parts_gone"],said[0]["parts"]),([32],[{"body":38,"faces":2}]));n=nif.Nif(r);self.assertEqual(n.part(4)["body"],[(257,38)]);self.assertEqual(len(nifskin.read(n,6)[1]),1)
    def test_skyrim_of_2011_gets_other_vertices_in_a_skin(self):
        b=older(True);at=AT+[(1.0,1.0,4.0)];r,said=nif.from_glb(b,glb([("Body#3",{"at":at,"uv":UV+[(.5,.5)],"faces":FACES+[(0,1,9)],**self.HELD})],b));s=nif.shapes(nif.Nif(r))[0][0];self.assertEqual((s.at,s.faces),(at,FACES+[(0,1,9)]));self.assertEqual((s.weights[9],s.joints[9]),((.75,.25,0,0),(1,0,0,0)))
    def test_fallout_4_gets_other_vertices_in_a_skin(self):
        b=newer();g=nif.to_glb(b)[0];self.assertEqual(nif.from_glb(b,g)[0],b);self.assertEqual(sorted(gltf.read(g)[0]["held"][8].items()),[("Head",.5),("Hip",.5)]);at=AT+[(1.5,1.5,.5625)];faces=[(4,5,9),(5,7,9),(7,4,9),*reversed([f for f in FACES if f!=(4,5,7)])]
        r,said=nif.from_glb(b,glb([("Body#3",{"at":at,"uv":UV+[(.75,.75)],"faces":faces,**self.HELD})],b));self.assertEqual((said[0]["state"],said[0]["segments"]),("built anew",[2,8]));n=nif.Nif(r);s=nif.shapes(n)[0][0];self.assertEqual([[x[1:] for x in some] for _,some in nifskin.segments(n,s)],[[(0,2)],[(2,4),(6,4)]])
        for a,k in ((0,2),(2,4)):self.assertEqual(sorted(s.faces[a:a+k]),sorted(FACES[a:a+k]))
        self.assertEqual(sorted(s.faces[6:]),sorted([FACES[7],(4,5,9),(5,7,9),(7,4,9)]));self.assertEqual((s.weights[9],s.joints[9][:2]),((.75,.25,0,0),(1,0)));self.assertTrue(r.find(b"what is shared stays")>0);self.assertEqual([i for i,(x,y) in enumerate(zip(nif.Nif(b).blocks,n.blocks)) if x!=y],[3,5])
        odd=newer(((0,2,()),(3,5,())));self.assertEqual(nif.from_glb(odd,nif.to_glb(odd)[0])[0],odd)
        with self.assertRaisesRegex(ValueError,"more than its geometry"):nif.from_glb(odd,glb([("Body#3",{"at":at,"uv":UV+[(.75,.75)],"faces":faces,**self.HELD})],odd))
    def test_a_bone_has_no_size_at_rest(self):
        """Blender drops the size of a resting bone. So it goes into the matrix of the skin, and what hangs on the bone keeps its own."""
        b=newer(size=2);g=nif.to_glb(b)[0];d=json.loads(g[20:20+struct.unpack_from("<I",g,12)[0]]);by={x["name"]:x for x in d["nodes"]};one=gltf.read(nif.to_glb(newer())[0])[0]["where"]
        for k in ("Hip","Head"):
            for v in by[k].get("scale",(1,1,1)):self.assertAlmostEqual(v,1,6)
        m=gltf.read(g)[0]["where"]
        for k in one:
            for x,y in zip(m[k],one[k]):self.assertAlmostEqual(x,y,6)
        self.assertAlmostEqual(by["Hand"]["matrix"][0],.5,6);self.assertAlmostEqual(by["Hand"]["matrix"][12],1.5,6);self.assertEqual(nif.from_glb(b,g)[0],b)
    def test_only_the_weights_were_painted(self):
        b=skinned();m={"at":AT,"faces":FACES,"joints":[(0,1,0,0)]*9,"weights":[(1,0,0,0)]*4+[(.5,.5,0,0)]*5};same=lambda **k:nif.from_glb(b,glb([("Body#3",{**m,**k})],b));self.assertEqual(same()[0],b);r,said=same(weights=[(1,0,0,0)]*4+[(.5,.5,0,0)]*4+[(0,1,0,0)]);self.assertEqual((said[0]["state"],said[0]["weights"]),("built anew",1));s=nif.shapes(nif.Nif(r))[0][0];self.assertEqual((s.at,s.faces,s.weights[8][:2],s.joints[8][0]),(AT,FACES,(1,0),1))
        face=skinned(True);r,said=nif.from_glb(face,glb([("Body#3",{**m,"weights":[(1,0,0,0)]*9})],face));self.assertEqual((r,said[0]["weights_left_out"]),(face,5));self.assertIn(".tri",said[0]["why"])
    def test_a_skin_that_cannot_be_written_says_why(self):
        at=AT+[(1.0,1.0,4.0)];m={"at":at,"uv":UV+[(.5,.5)],"faces":FACES+[(0,1,9)],**self.HELD}
        for b,more,why in ((skinned(True),{},".tri"),(skinned(),{"weights":[(1,0,0,0)]*9+[(0,0,0,0)]},"1 vertices of the shape Body hang on no bone")):
            with self.assertRaisesRegex(ValueError,why):nif.from_glb(b,glb([("Body#3",{**m,**more})],b))
        b=skinned();new=glb([("Body#3",dict(m))],b).replace(b'"name":"Head"',b'"name":"Tail"')
        with self.assertRaisesRegex(ValueError,"Tail"):nifskin.weights(nif.shapes(nif.Nif(b))[0][0],gltf.read(new)[0],nif.called(nif.Nif(b)))
    def test_a_back_side_that_the_editor_dropped_is_said(self):
        faces=FACES+[(0,3,1)];b=plain(faces=b"".join(struct.pack("<3H",*f) for f in faces),nt=9);new=lambda f:nif.from_glb(b,glb([("Sheet#1",{"at":AT+[(1.0,1.0,4.0)],"uv":UV+[(.5,.5)],"faces":f+[(0,1,9)]})],b))[1][0];self.assertEqual(new(FACES)["back_sides_gone"],1);self.assertNotIn("back_sides_gone",new(faces))
    def test_the_nearest_part(self):
        """Two sheets that lie upon each other and look apart: the way of the face says which one it is."""
        at=[(0,0,0),(4,0,0),(0,4,0)];parts=[{"faces":[(0,1,2)]},{"faces":[(0,2,1)]}];new=[(1,1,.01),(2,1,.01),(1,2,.01),(90,90,0),(91,90,0),(90,91,0)];self.assertEqual(nifskin.nearest(at,parts,new,[(0,1,2),(0,2,1),(3,4,5)]),[0,1,0])
    def test_what_is_refused(self):
        b=plain();m={"at":AT,"faces":FACES}
        for new,why in ((glb([("Other",m)]),"Keep the names"),(glb([("Sheet#1",m),("Sheet#1.001",m)]),"twice"),(b"glTF",".glb"),(glb([("Sheet#1",{"at":[(math.nan,0,0)]*9,"faces":FACES})]),"none")):
            with self.assertRaisesRegex(ValueError,why):nif.from_glb(b,new)
        bones=model([("NiNode",node(0))],[b"Root"])
        with self.assertRaisesRegex(ValueError,"only bones"):nif.from_glb(bones,nif.to_glb(bones)[0])
        g=nif.to_glb(b)[0]
        for i in range(12,len(g),5):
            c=bytearray(g);c[i]^=255
            try:nif.from_glb(b,bytes(c))
            except ValueError:pass
    def test_tangents_follow_the_uv(self):
        t,b=nif.tangents(AT,UV,[(0,0,1)]*9,FACES)
        for x,y in zip(t,b):
            for p,q in zip((*x,*y),(0,1,0,1,0,0)):self.assertAlmostEqual(p,q,places=6)
class InAPackage(Base):
    def test_from_the_package_to_the_editor_and_back(self):
        p=self.put(bsa([("meshes\\own\\sheet.nif",plain()),("textures\\own\\a.dds",texture(8,8,4))],105),"own.bsa");q=self.put(bsa([("textures\\own\\a_n.dds",texture(8,8,4))],105),"more.bsa")
        with contextlib.redirect_stdout(io.StringIO()) as o:self.assertEqual(cli.main(["pack-take",str(p),"meshes/own/sheet.nif",str(self.dir),"--as","glb","--textures",str(q),"--authorized"]),0)
        d=json.loads(o.getvalue());self.assertEqual((d["pictures"],d["textures_missing"],d["shapes"][0]["name"]),(2,[],"Sheet#1"));at=rework.Path(d["path"]);out=self.dir/"new.bsa"
        g=self.put(glb([("Sheet#1",{"at":[(x,y,z+1) for x,y,z in AT],"faces":FACES})],plain()),"moved.glb");r=rework.edit(p,out,{"meshes/own/sheet.nif":g},authorized=True);self.assertEqual(r["changed"][0]["model"][0]["moved"],9)
        pack=inside.PACKS["BSA"](out) if "BSA" in inside.PACKS else inside.PACKS[inside.pack_kind(out)](out);b=b"".join(pack.pieces(next(x for x in pack.rows if x["path"].endswith("nif"))));self.assertEqual(nif.shapes(nif.Nif(b))[0][0].at[0],(0,0,1))
        with self.assertRaisesRegex(ValueError,"no model"):rework.picture(p,"textures/own/a.dds",self.dir,"glb",authorized=True)
        with self.assertRaisesRegex(ValueError,"already"):rework.picture(p,"meshes/own/sheet.nif",self.dir,"glb",authorized=True)
        self.assertTrue(at.read_bytes().startswith(b"glTF"))
if __name__=="__main__":unittest.main()
