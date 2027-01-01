"""Changed models of Unreal, and the small container that carries them. Everything is written here byte for byte; what the tools of Epic wrote is compared by scripts/pilot-unreal-back.py."""
import json,struct,unittest
from pathlib import Path
from unittest import mock
from reverseforge import blake3,gltf,repack,rework,uemesh,ueskin,uesmall,uestore,unreal_models as um,witness
from tests import test_packs as P
from tests.test_repack import Base

u=lambda *v:struct.pack(f"<{len(v)}I",*v);f3=lambda rows:b"".join(struct.pack("<3f",*r) for r in rows)
AT=[(0,0,0),(100,0,0),(100,200,0),(0,200,50),(0,0,0)];UV=[(0,0),(1,0),(1,1),(0,1),(0,0)];FACES=[(0,1,2),(4,2,3)]
def level(at=AT,uv=UV,faces=FACES,*,high=False,full=False,sets=1,old=False,bones=False,colors=False):
    """The lists of one level as Unreal keeps them. The first and the last vertex are equal."""
    n=len(at);form,top=("<4h",32767) if high else ("<4b",127);one=struct.pack(form,top,0,0,top)+struct.pack(form,0,0,top,top);one=bytes(x^128 for x in one) if old else one
    numbers=b"".join(struct.pack("<3H",*f) for f in faces);front=bytes([2])+u(2,3*len(faces))+numbers if bones else b""
    b=front+u(12,n,12,n)+f3(at)+b"\5\0"+u(sets,n,full,high)+u(len(one),n)+one*n+u(8 if full else 4,n*sets)+b"".join(struct.pack("<2f" if full else "<2e",*p)*sets for p in uv)
    if bones:return b+b"\5\0"+u(9,9,9,9)
    return b+b"\5\0"+(u(4,n,4,n)+b"\xff\0\0\xff"*n if colors else u(0,0))+u(0,1,len(numbers))+numbers+u(0)
def box(at,form="<7d"):
    lo=[min(p[i] for p in at) for i in range(3)];hi=[max(p[i] for p in at) for i in range(3)];e=[(b-a)/2 for a,b in zip(lo,hi)];return struct.pack(form,*((a+b)/2 for a,b in zip(lo,hi)),*e,sum(x*x for x in e)**.5)
def asset(*levels,more=b""):
    """An asset as the loader of Unreal 5 has it: how long the front is, the front, the content."""
    front=b"names and imports".ljust(40,b".");return u(0,8+len(front))+front+box(AT)+b"".join(levels)+more+b"behind"
NAME="Game/Content/Meshes/SM_Own.uasset"
def header(form,rows):
    """The list of packages, by hand. rows: {number: (imports, hashes)}"""
    each={0:32,1:24,2:24}.get(form,16);first=each-(8 if form==0 else 16);body=b"";late=b"";ids=sorted(rows)
    for i,k in enumerate(ids):
        body+={0:struct.pack("<QiiII",77,3,1,1,0),1:u(3,1),2:u(3,1)}.get(form,b"")
        for j,(x,size) in enumerate(zip(rows[k],(8,20))):
            if form or not j:body+=u(len(x)//size,len(ids)*each+len(late)-(i*each+first+8*j) if x else 0);late+=x
    out=(u(uesmall.HEAD,form) if form else b"")+struct.pack("<Q",5)+(u(len(ids)) if form<2 else b"")+(u(0,8)+b"A"*8 if form==0 else b"")+u(len(ids))+struct.pack(f"<{len(ids)}Q",*ids)+u(len(body+late))+body+late
    return out+bytes({0:8,1:12}.get(form,20))+(bytes(4) if form==4 else struct.pack("<qqI",len(out)+36,4,0) if form==5 else b"")
ROWS={7:(struct.pack("<2Q",70,71),b"h"*40),3:(b"",b""),9:(struct.pack("<Q",90),b"")}
class Small(Base):
    def container(self,files,*,version=5,form=2,rows=ROWS,name="game"):
        """files: [(path, number of the package, kind, content)]"""
        kinds=uesmall._kinds(version);all_=[(n,b) for n,*_,b in files]+[("(list)",header(form,rows))];toc,cas=P.store(all_,version=version);toc=bytearray(toc);n=len(all_)
        struct.pack_into("<I",toc,84,0);struct.pack_into("<I",toc,96,0);del toc[144+22*n:156+22*n]  # no numbers for a quick search, which older versions do not have
        for i,(_,k,kind,_) in enumerate(files):struct.pack_into("<QHBB",toc,144+12*i,k,0,0,kind)
        struct.pack_into("<QHBB",toc,144+12*len(files),5,0,0,kinds["head"]);(self.dir/(name+".ucas")).write_bytes(cas[0]);return self.put(bytes(toc),name+".utoc")
    def test_a_container_goes_through_the_queue_with_its_content(self):
        """The files of a container are imported one by one, and lie together again for the job. Without its content it is not even queued."""
        import os
        from reverseforge import artifacts,inside,jobs,projects,uetex,worker
        from tests.test_uetex import loaded
        soft=lambda n:(b"\x10\x84\x08\x42\0\0\0\0"*n)[:n];wall=loaded("DXT1",64,64,7,2,late=True,pixels=soft);n="Game/Content/Wall/T_Wall.uasset";p=self.container([(n,7,1,wall[0]),(n[:-6]+"ubulk",7,2,wall[1])])
        with mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir/"home")}):
            (self.dir/"home").mkdir(exist_ok=True);root=self.dir/"p";projects.init(root,"alvo","Alvo",authorized=True)
            def add(name,b):(root/"inputs"/name).write_bytes(b);return artifacts.add(root,f"inputs/{name}",authorized=True,origin="own test file")["id"]
            # The second one came when a file of its name was there already, as the import names it then.
            a=add("game.utoc",p.read_bytes());b=add("0123456789ab-game.ucas",p.with_suffix(".ucas").read_bytes());other=add("other.ucas",b"x")
            def run(kind,files,**params):
                spec=jobs.describe(root,kind,files,params=params,mode="local");jobs.Queue(root).submit(spec);worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=1);return next(x for x in jobs.Queue(root).list() if x["job_id"]==spec["job_id"]),root/"runs/jobs"/spec["job_id"]/"out"
            for files,why in (([a],"lies in game.ucas"),([a,b,other],"not clear")):
                with self.subTest(why),self.assertRaisesRegex(ValueError,why):run("package-study",files)
            row,out=run("package-study",[a,b],take=[n],**{"as":"png"});self.assertEqual(row["state"],"done",row);self.assertTrue(any(x.suffix==".png" for x in out.rglob("*")))
            row,out=run("package-graphics",[b,a],wish="textures of the wall 2x",change=True);self.assertEqual(row["state"],"done",row);self.assertEqual({x.name for x in out.iterdir()},{"graphics.json","ReverseForge_P.utoc.receipt.json",*(x.name for x in uesmall.beside(out/"ReverseForge_P.utoc"))})
            d=json.loads((out/"graphics.json").read_text(encoding="utf-8"))["result"];self.assertEqual((d["beside"],d["with"]),("game.utoc",["ReverseForge_P.ucas","ReverseForge_P.pak"]));new=inside.PACKS["UTOC"](out/"ReverseForge_P.utoc");r=next(x for x in new.rows if x["path"]==n);self.assertEqual(uetex.find(b"".join(new.pieces(r)),sum(x["size"] for x in new.rows if x["path"].endswith(".ubulk")))["width"],128)
            i=add("new.dds",uetex.dds(*loaded("DXT1",64,64,7,seed=5)));row,out=run("package-change",[a,b,i],put={n:i},only_changed=True);self.assertEqual(row["state"],"done",row);self.assertEqual({x.name for x in out.iterdir()},{"game_mod_P.utoc.receipt.json",*(x.name for x in uesmall.beside(out/"game_mod_P.utoc"))})
    def test_a_wish_for_larger_textures_of_unreal_5(self):
        """Three small files beside the ones of the game. The .ubulk may only have another size together with its asset, and never where the list of the game tells sizes."""
        from reverseforge import assets,graphics,inside,uetex
        from tests.test_uetex import loaded
        soft=lambda n:(b"\x10\x84\x08\x42\0\0\0\0"*n)[:n];wall=loaded("DXT1",64,64,7,2,late=True,pixels=soft);sea=loaded("DXT1",64,64,7,late=True,pixels=soft,name="T_Wave");n="Game/Content/Wall/T_Wall.uasset"
        files=[(n,7,1,wall[0]),(n[:-6]+"ubulk",7,2,wall[1]),("Game/Content/Sea/T_Wave.uasset",3,1,sea[0]),("Game/Content/UI/T_Wall_Button.uasset",9,1,sea[0])];p=self.container(files)
        d=graphics.plan(p,"textures of the wall 2x",self.dir/"plan",authorized=True);self.assertEqual((d["textures"],[x["why"][:21] for x in d["left_out"]]),(1,["part of the interface"]));d=graphics.run(self.dir/"plan",authorized=True);out=Path(d["result"]["package"]);self.assertEqual((out.name,d["steps"][10]["state"]),("ReverseForge_P.utoc","done"))
        for x in uesmall.beside(out):self.assertTrue(x.is_file());self.assertIn(x.name,d["result"]["install"][1]);self.assertIn(x.name,d["result"]["restore"][0])
        pack=inside.PACKS["UTOC"](out);got={r["path"]:b"".join(pack.pieces(r)) for r in pack.rows if not r["path"].startswith("(")};self.assertEqual(set(got),{n,n[:-6]+"ubulk"});t=uetex.find(got[n],len(got[n[:-6]+"ubulk"]));self.assertEqual((t["width"],len(t["levels"]),sum(x[0]=="bulk" for x in t["levels"]),assets.zen(got[n],{})["class"]),(128,8,3,"Texture2D"))
        # The guide names all three files for the game, and waits until each of them is there.
        import os,shutil
        from reverseforge import specialist
        paks=self.dir/"Own/Game/Content/Paks";paks.mkdir(parents=True);(self.dir/"Own/Engine").mkdir()
        for x in (p,p.with_suffix(".ucas")):shutil.copy(x,paks/("Game-Windows"+x.suffix))
        with mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir/"home")}):
            case=self.dir/"case";specialist.start(self.dir/"Own","textures of the wall 2x",case,authorized=True);r=specialist.go(case,authorized=True);self.assertEqual(r["next"]["step"],"install",r)
            for x in uesmall.beside(Path(r["result"]["package"])):self.assertIn(x.name,r["next"]["say"]);self.assertEqual(specialist.go(case,authorized=True)["next"]["step"],"install");shutil.copy(x,paks)
            self.assertEqual(specialist.go(case,authorized=True)["next"]["step"],"see")
            # An agent is told to ask for the content too, and for a job that exists.
            (paks/"ReverseForge_P.utoc").unlink();r=specialist.advice(self.dir/"Own",[("Game/Content/Paks/Game-Windows.utoc",1)],"textures of the wall 2x");self.assertEqual((r["package"],r["take_too"],r["job"]["type"]),("Game/Content/Paks/Game-Windows.utoc",["Game/Content/Paks/Game-Windows.ucas"],"package-graphics"))
        big=uetex.resize(None,*wall,uetex.dds(*loaded("DXT1",128,128,8,seed=2)))
        with self.assertRaisesRegex(ValueError,"keeps its size"):uesmall.make(p,self.dir/"a_P.utoc",{n[:-6]+"ubulk":big[2]})
        uesmall.make(p,self.dir/"b_P.utoc",{n:big[1],n[:-6]+"ubulk":big[2]});old=self.container([(a,k,{1:2,2:3}[t],b) for a,k,t,b in files[:2]],version=3,form=0,name="old")
        with self.assertRaises(ValueError):uesmall.make(old,self.dir/"c_P.utoc",{n:big[1],n[:-6]+"ubulk":big[2]})
        self.assertFalse((self.dir/"c_P.utoc").exists())
    def test_a_wish_in_the_form_of_unreal_5_0(self):
        from reverseforge import graphics,inside,uetex
        from tests.test_uetex import early
        soft=lambda n:(b"\x10\x84\x08\x42\0\0\0\0"*n)[:n];wall=early("DXT1",64,64,7,2,pixels=soft);n="Game/Content/Wall/T_Wall.uasset"
        for form in (1,2):
            p=self.container([(n,7,1,wall[0]),(n[:-6]+"ubulk",7,2,wall[1])],form=form,name=f"game{form}");plan=self.dir/f"plan{form}";d=graphics.plan(p,"textures of the wall 2x",plan,authorized=True);self.assertEqual(d["textures"],1,d)
            out=Path(graphics.run(plan,authorized=True)["result"]["package"]);pack=inside.PACKS["UTOC"](out);got={r["path"]:b"".join(pack.pieces(r)) for r in pack.rows if not r["path"].startswith("(")};t=uetex.find(got[n],len(got[n[:-6]+"ubulk"]));self.assertEqual((t["width"],len(t["levels"]),sum(x[0]=="bulk" for x in t["levels"])),(128,8,3))
    def test_blake3(self):
        # The numbers of its specification: bytes that count from 0 to 250 again and again.
        for n,want in ((0,"af1349b9f5f9a1a6a0404dea36dcc9499bcb25c9"),(1,"2d3adedff11b61f14c886e35afa036736dcd87a7"),(1024,"42214739f095a406f3fc83deb889744ac00df831"),(1025,"d00278ae47eb27b34faecf67b4fe263f82d54129"),(3072,"b98cb0ff3623be03326b373de6b9095218513e64"),(31744,"62b6960e1a44bcc1eb1a611a8d6235b6b4b78f32")):
            b=bytes(i%251 for i in range(n));self.assertEqual(blake3.digest(b).hex()[:40],want,n)
            with mock.patch.dict("sys.modules",numpy=None):self.assertEqual(blake3.digest(b).hex()[:40],want,n)
    def test_the_list_of_packages(self):
        for form in range(6):
            b=header(form,ROWS);h=uesmall._Header(b);self.assertEqual(sorted(h.ids),[3,7,9]);want=header(form,{7:ROWS[7]});got=h.small(5,[7])
            self.assertEqual(got[:len(want)],want,form);self.assertFalse(any(got[len(want):]));self.assertEqual(uesmall._Header(h.small(5,h.ids)).one(9),h.one(9))
            for n in range(0,len(b)-{0:8,1:12,4:24,5:40}.get(form,20),7):
                with self.assertRaises(ValueError):uesmall._Header(b[:n])
        with self.assertRaisesRegex(ValueError,"does not say"):h.one(4)
        with self.assertRaisesRegex(ValueError,"newer"):uesmall._Header(u(uesmall.HEAD,6)+bytes(99))
    def test_a_small_container(self):
        a=asset(level());new=a[:-6]+b"BEHIND";bulk=b"x"*70_000;old=bytes(52)+u(60,8,0)+bytes(8)
        for version,form in ((3,0),(4,1),(5,2),(6,3),(8,5)):
            k=uesmall._kinds(version);p=self.container([(NAME,7,k["asset"],a if version>4 else old+a),(NAME[:-6]+"ubulk",7,k["bulk"][0],bulk),("Game/Content/other.uasset",3,k["asset"],a)],version=version,form=form,name=f"v{version}");out=self.dir/f"v{version}_new_P.utoc"
            mine={NAME:new if version>4 else old+new,NAME[:-6]+"ubulk":bulk[:-1]+b"y"};r=uesmall.make(p,out,mine);x=uestore.Pack(out);self.assertEqual((r["files"],x.about["version"],x.about["mount"]),(2,version,"../../../"))
            got={r["path"]:b"".join(x.pieces(r)) for r in x.rows};lone=next(n for n in got if n.startswith("(no name)"));self.assertEqual({n:b for n,b in got.items() if n!=lone},mine);self.assertEqual(uesmall._Header(got[lone]).ids,(7,));self.assertEqual(uesmall._Header(got[lone]).one(7)[1][0][0],2)
            self.assertEqual(rework.inside.PACKS["PAK"](out.with_suffix(".pak")).rows,[]);metas=out.read_bytes()[-3*(24 if version>=8 else 33):];self.assertEqual(metas[:20],blake3.digest(mine[NAME])[:20])
    def test_what_is_refused_leaves_nothing(self):
        a=asset(level());p=self.container([(NAME,7,1,a),("Game/code.ushaderbytecode",8,8,b"code")]);before=sorted(x.name for x in self.dir.iterdir())
        for out,files,why in (("n.utoc",{NAME:a},"_P"),("n_P.utoc",{NAME:a+b"1"},"keeps its size"),("n_P.utoc",{NAME:a[:20]+b"!"+a[21:]},"in front"),("n_P.utoc",{"Game/code.ushaderbytecode":b"CODE"},"Only assets"),("n_P.utoc",{},"at least one"),("n_P.utoc",{"no":b""},"no file")):
            with self.assertRaisesRegex(ValueError,why):uesmall.make(p,self.dir/out,files)
        with mock.patch.object(uesmall,"agree",side_effect=ValueError("no")),self.assertRaises(ValueError):uesmall.make(p,self.dir/"n_P.utoc",{NAME:a})
        self.assertEqual(sorted(x.name for x in self.dir.iterdir()),before)
        q=self.container([(NAME,4,1,a)],name="strange")
        with self.assertRaisesRegex(ValueError,"does not say"):uesmall.make(q,self.dir/"n_P.utoc",{NAME:a})
def editor(parts,change=lambda i,p:p,level=0,keep=True,**more):
    """The .glb that comes out, numbered, and after an editor had it."""
    _,s=uemesh.levels(parts)[level];used=sorted({i for f in s.faces for i in f});to={i:k for k,i in enumerate(used)};g=gltf.Glb({})
    g.d["nodes"].append({"name":"SM_Own","mesh":g.mesh("SM_Own",at=[s.at[i] for i in used],uv=[s.uv[i] for i in used],normals=[s.normals[i] for i in used],faces=[tuple(to[i] for i in f) for f in s.faces]),**more});b=uemesh.number(bytes(g),parts);m=gltf.read(b)[0];g=gltf.Glb({})
    k=g.mesh("SM_Own",at=[change(round(n[0]),p) for n,p in zip(m["numbers"],m["at"])],uv=m["uv"],normals=m["normals"],faces=m["faces"][::-1])
    if keep:g.d["meshes"][k]["primitives"][0]["attributes"]["_RF_VERTEX"]=g.column([n[0] for n in m["numbers"]],"SCALAR",5126)
    g.d["nodes"].append({"name":"SM_Own","mesh":k,**more});return bytes(g)
    def test_there_and_back(self):
        """From the package to the package, with the reader of others replaced by a small one."""
        self.out=self.dir/"one";self.out.mkdir();a=asset(level());p=self.container([(NAME,7,1,a)]);clean=gltf.Glb({});s=uemesh.levels({".uasset":a})[0][1];clean.d["nodes"].append({"name":"SM_Own","mesh":clean.mesh("SM_Own",at=s.at[:4],uv=s.uv[:4],normals=s.normals[:4],faces=s.faces)})
        with mock.patch.object(um,"to_glb",lambda *a,**k:(bytes(clean),{"model":"SM_Own"})):r=rework.picture(p,NAME,self.out,"glb",authorized=True)
        self.assertTrue(r["goes_back"]);out=self.dir/"mine_P.utoc";new=self.dir/"new.glb";new.write_bytes(editor({".uasset":a},lambda i,p:(p[0],p[1]+1,p[2]) if i==2 else p))
        with self.assertRaisesRegex(ValueError,"small package"):rework.edit(p,self.dir/"whole.utoc",{NAME:new},authorized=True)
        r=rework.patch(p,out,{NAME:new},authorized=True);x=r["changed"][0];self.assertEqual((x["what"],x["model"][0]["moved"],[w["name"] for w in r["to"]["with"]]),("model",1,["mine_P.ucas","mine_P.pak"]));got=rework._one(out,NAME)[2];self.assertEqual(round(uemesh.levels({".uasset":got})[0][1].at[2][1],4),1)
        c=rework.again(r["receipt"],p);self.assertEqual((c["result"],c["original"],c["files"]),(True,True,{NAME:True}))
        newer=self.container([(NAME,7,1,a),("Game/more.uasset",3,1,a)],name="newer");self.assertEqual(rework.carry(r["receipt"],newer,self.dir/"again_P.utoc",authorized=True)["fits"],1)
        out.with_suffix(".ucas").write_bytes(b"other");self.assertFalse(rework.again(r["receipt"])["result"])
        with self.assertRaisesRegex(ValueError,"_P"):rework.patch(p,self.dir/"mine.utoc",{NAME:new},authorized=True)
        page=self.container([(NAME,7,1,asset(level(),more=u(300)+b"NF"+bytes(300)))],name="page")
        with mock.patch.object(um,"to_glb",lambda *a,**k:(bytes(clean),{"model":"SM_Own"})):
            self.out=self.dir/"two";self.out.mkdir();r=rework.picture(page,NAME,self.out,"glb",authorized=True);self.assertFalse(r["goes_back"]);self.assertIn("Nanite",r["why_not"])
    def test_retoc_beside_ours(self):
        a=asset(level());p=self.container([(NAME,7,1,a)]);out=self.dir/"w_P.utoc";uesmall.make(p,out,{NAME:a});asked=[]
        def run(lines,code=0,said=""):
            def go(argv,to,seconds):asked.append([str(x) for x in argv][1:]);to.write_text("\n".join(lines) if argv[1]=="list" else "verified");return code,said
            return mock.patch.object(witness,"_run",go)
        exe=self.put(b"","retoc");line="w_P   07000000 ExportBundleData     ../../../"+NAME
        with run([line,"w_P 05 ContainerHeader      -"]):r=witness.ask(out,program=exe);self.assertEqual((r["status"],r["files"],r["listed_by_both"],r["pieces_with_the_right_hash"]),("agrees",1,1,2));self.assertEqual([x[0] for x in asked],["verify","list"])
        with run([line+"x"]):r=witness.ask(out,program=exe);self.assertEqual((r["status"],len(r["only_we_list"]),len(r["only_the_other_lists"])),("differs",1,1))
        with run([],1,"Error: hash mismatch for chunk #0"):self.assertEqual(witness.ask(out,program=exe)["status"],"differs")
        asked.clear();toc,cas=P.store(P.FILES,how="Oodle");(self.dir/"o.ucas").write_bytes(cas[0])
        with run([]):self.assertEqual(witness.ask(self.put(toc,"o.utoc"),program=exe)["status"],"not asked")
        self.assertEqual(asked,[])
class Mesh(Base):
    def test_every_form_of_the_lists(self):
        for k in ({},{"high":True},{"full":True},{"sets":3},{"old":True},{"bones":True},{"colors":True}):
            b=asset(level(**k));found=uemesh.levels({".uasset":b});self.assertEqual(len(found),1,k);s=found[0][1];self.assertEqual((s.count,s.faces,s.at[2],s.uv[2],s.old),(5,[(0,1,2),(0,2,3)],(1.0,0.0,2.0),(1.0,1.0),bool(k.get("old"))),k)
            self.assertTrue(all(abs(x-y)<1e-6 for n in s.normals for x,y in zip(n,(0,1,0))))
            now,r=uemesh.put({".uasset":b},editor({".uasset":b},lambda i,p:(p[0],p[1]+.5,p[2]) if i==0 else p));x=uemesh.levels(now)[0][1];self.assertEqual((r["state"],r["moved"]),("changed in place",1),k);self.assertEqual([round(p[1],4) for p in x.at],[.5,0,0,.5,.5],k);self.assertEqual(len(now[".uasset"]),len(b))
    def test_nothing_changed_is_the_same_bytes(self):
        parts={".uasset":asset(level(high=True))};now,r=uemesh.put(parts,editor(parts));self.assertEqual((now,r["state"]),(parts,"the same"))
    def test_the_size_that_the_game_knows_grows(self):
        parts={".uasset":asset(level(),more=box(AT,"<7f"))};now,r=uemesh.put(parts,editor(parts,lambda i,p:(9,0,0) if i==1 else p));self.assertEqual(r["size_written"],2);self.assertEqual(struct.unpack_from("<6d",now[".uasset"],48),(450,100,25,450,100,25));self.assertNotIn("note",r)
        now,r=uemesh.put(parts,editor(parts,lambda i,p:(.5,0,0) if i==1 else p));self.assertNotIn("size_written",r)
        # A middle of zero is left out of the named values, and what lies before the rest is no part of the size: bytes that read as numbers near zero stay.
        before=struct.pack("<2f",1,1)*2+struct.pack("<Q",3);old=(0,0,0,100,50,25,114.6);b=bytearray(before+b"\1\5"+struct.pack("<4d",*old[3:])+b"behind"+struct.pack("<7d",*old));lists=len(b);b+=struct.pack("<7f",*old)
        self.assertEqual(uemesh._boxes(b,old[:6],(10,0,0,110,50,25),[(lists,len(b))]),2);self.assertEqual(bytes(b[:26]),before+b"\1\5");self.assertEqual(struct.unpack_from("<3d",b,26),(120,50,25));self.assertEqual(b[58:64],b"behind");self.assertEqual(struct.unpack_from("<6d",b,64),(10,0,0,110,50,25));self.assertEqual(struct.unpack_from("<4f",b,lists+12)[0],100)
        parts={".uasset":parts[".uasset"][48+56:-34]};self.assertIn("vanish",uemesh.put(parts,editor(parts,lambda i,p:(9,0,0) if i==1 else p))[1]["note"])
    def test_other_levels_follow(self):
        far=[AT[0],AT[1],AT[2]];parts={".uasset":asset(level(far,UV[:3],[(0,1,2)])),".ubulk":level()};b=editor(parts,lambda i,p:(p[0]+1,p[1],p[2]) if i==1 else p,level=1);now,r=uemesh.put(parts,b);self.assertEqual(r["other_levels"],[{"vertices":3,"moved":1}]);self.assertEqual([p[0] for p in uemesh.levels(now)[0][1].at],[0,2,1])
    def test_what_is_refused(self):
        parts={".uasset":asset(level())}
        for b,why in ((editor(parts,keep=False),"_RF_VERTEX"),(bytes(gltf.Glb({})),"no model")):
            with self.assertRaisesRegex(ValueError,why):uemesh.put(parts,b)
        two=[];s=uemesh.levels(parts)[0][1];g=gltf.Glb({});g.d["nodes"].append({"name":"x","mesh":g.mesh("x",at=s.at[:3],uv=s.uv[:3],normals=s.normals[:3],faces=[(0,1,2)],numbers=True)})
        with self.assertRaisesRegex(ValueError,"other vertices"):uemesh.put(parts,bytes(g))
        with self.assertRaisesRegex(ValueError,"known here"):uemesh.put({".uasset":b"nothing"*50},editor(parts))
        page={".uasset":asset(level(),more=u(300)+b"NF"+bytes(300))}
        with self.assertRaisesRegex(ValueError,"Nanite"):uemesh.put(page,editor(parts))
        self.assertFalse(uemesh.nanite(parts[".uasset"]+b"UNFINISHED"));self.assertIsNone(uemesh.number(editor(parts),{".uasset":asset(level([(x+3,y,z) for x,y,z in AT]))}))
    def test_an_object_moved_as_a_whole(self):
        parts={".uasset":asset(level())};now,r=uemesh.put(parts,editor(parts,translation=[0,1,0]));self.assertEqual({round(p[1],3) for p in uemesh.levels(now)[0][1].at},{1.0,1.5});self.assertEqual(r["moved"],4)
    def test_a_bone_that_is_a_hundred_times_larger(self):
        """As in a public game: the root has a size, and Blender drops the size of a bone at rest. Then nothing may shrink."""
        parts={".uasset":asset(level())};_,x=uemesh.levels(parts)[0];used=sorted({i for f in x.faces for i in f});to={i:k for k,i in enumerate(used)};g=gltf.Glb({});n=g.d["nodes"];far=.5**.5
        n+=[{"name":"all","children":[1]},{"name":"Root","translation":[1,0,0],"rotation":[0,0,0,-1],"scale":[100,100,100],"children":[2,4]},{"name":"Tip","translation":[0,.01,0],"rotation":[far,0,0,far],"scale":[1,1,1.0000001]},{"name":"body","skin":0},{"name":"hat","translation":[0,.02,0]}]
        world=gltf._worlds(n,{1:0,2:1,4:1});g.d["skins"].append({"joints":[1,2],"inverseBindMatrices":g.column([gltf.back(world(j)) for j in (1,2)],"MAT4",5126,target=None)})
        n[3]["mesh"]=g.mesh("body",at=[x.at[i] for i in used],uv=[x.uv[i] for i in used],normals=[x.normals[i] for i in used],faces=[tuple(to[i] for i in f) for f in x.faces],joints=[(0,1,0,0)]*len(used),weights=[(.5,.5,0,0)]*len(used))
        def rests(b):
            """Where the points stand for a program that knows no size of a bone at rest."""
            d,column=gltf._open(b);bare=[{k:v for k,v in y.items() if k!="scale"} if i in (1,2) else y for i,y in enumerate(d["nodes"])];w=gltf._worlds(bare,{1:0,2:1,4:1});k=column(d["skins"][0]["inverseBindMatrices"])
            return [tuple((a+c)/2 for a,c in zip(*(gltf.at(gltf.times(w(j),m),p) for j,m in zip((1,2),k)))) for p in gltf.read(b)[0]["at"]]
        off=lambda b:max(abs(p-q) for v,w in zip(rests(b),gltf.read(b)[0]["at"]) for p,q in zip(v,w));b=bytes(g);self.assertGreater(off(b),.5);now=uemesh.number(b,parts);self.assertLess(off(now),1e-5)
        d=gltf._open(now)[0];self.assertNotIn("scale",d["nodes"][1]);self.assertAlmostEqual(d["nodes"][2]["translation"][1],1,places=5);hat=gltf._worlds(d["nodes"],{1:0,2:1,4:1})(4);self.assertAlmostEqual(hat[13],2,places=5);self.assertAlmostEqual(hat[0],100,places=3)
        for m in gltf.read(now)[0]["where"].values():self.assertLess(max(abs(p-q) for p,q in zip(m,gltf.SAME)),1e-5)
        self.assertEqual(uemesh.put(parts,now)[1]["state"],"the same")
def skinned(rows,parts=((0,3,(4,7)),(3,2,(7,2,9))),*,wide=1,deep=1,flags=2,loose=False,most=4):
    """The content of a model with bones: sections, numbers, places, and for each vertex its [(place in the list of its section, weight)]."""
    def section(first,n,own):return b"\5\1"+struct.pack("<h",0)+u(0,1,0)+b"\3"+u(1,1,first,0,len(own))+struct.pack(f"<{len(own)}H",*own)+u(n,2)+b"\xff\xff"+bytes(16)+b"\xff"*4+u(0)
    data=b"";spots=[];form=("B","H")
    for r in rows:
        k=len(r) if loose else most;r=[*r,*[(0,0)]*(k-len(r))];spots.append(len(data)<<8|k);data+=struct.pack(f"<{k}{form[wide-1]}",*(x for x,_ in r))+struct.pack(f"<{k}{form[deep-1]}",*(w for _,w in r))
    n=len(rows);body=level(bones=True);body=body[:-16]  # what stood for the lists behind the uv
    return b"".join(section(*p) for p in parts)+u(1)+body+u(loose,max(map(len,rows)) if loose else most,len(data)//(wide+deep),n)+u(*(wide-1,deep-1)[:flags])+u(1,len(data))+data+b"\5\0"+u(n if loose else 0)+(u(4,n)+u(*spots) if loose else u(4,0))+b"\5\0"+bytes(40)
HOLD=[[(0,255)],[(0,155),(1,100)],[(1,255)],[(0,200),(2,55)],[(0,255)]]
class Skin(unittest.TestCase):
    def glb(self,parts,change=lambda i,h:h):
        """The .glb of another reader, named and numbered, then with other weights."""
        _,s=uemesh.levels(parts)[0];w=ueskin.Weights(parts[".uasset"],s).rows;bones=[{"name":f"b{i}"} for i in range(10)];used=sorted({i for f in s.faces for i in f});to={i:k for k,i in enumerate(used)};out=[]
        for f in (lambda i,h:h,change):
            g=gltf.Glb({});n=g.d["nodes"];n.append({"name":"all","children":list(range(1,11))});n+=[{"name":b["name"]} for b in bones];g.d["skins"].append({"joints":list(range(1,11))});held=[sorted(f(i,{k:x/sum(w[i].values()) for k,x in w[i].items()}).items(),key=lambda x:-x[1])[:4] for i in used];held=[[(k,x/sum(y for _,y in h)) for k,x in h] for h in held];held=[h+[(0,0.0)]*(4-len(h)) for h in held]
            n.append({"name":"SK","skin":0,"mesh":g.mesh("SK",at=[s.at[i] for i in used],uv=[s.uv[i] for i in used],normals=[s.normals[i] for i in used],faces=[tuple(to[i] for i in f) for f in s.faces],joints=[tuple(k for k,_ in h) for h in held],weights=[tuple(x for _,x in h) for h in held])});out.append(uemesh.number(ueskin.named(bytes(g),bones),parts))
        return out
    def test_every_form_is_read(self):
        for how in ({},{"flags":1},{"flags":0},{"wide":2},{"deep":2},{"loose":True},{"loose":True,"wide":2,"deep":2},{"most":8}):
            b=asset(skinned(HOLD,**how));s=uemesh.levels({".uasset":b})[0][1];w=ueskin.Weights(b,s);self.assertEqual(w.rows,[{4:255},{4:155,7:100},{7:255},{7:200,9:55},{7:255}],how);self.assertEqual([x[:3] for x in w.sections],[(0,3,(4,7)),(3,2,(7,2,9))])
    def test_weights_go_back(self):
        for how in ({},{"deep":2},{"wide":2}):
            parts={".uasset":asset(skinned(HOLD,**how))};same,new=self.glb(parts,lambda i,h:{4:.25,7:.75} if i==1 else h);self.assertEqual(uemesh.put(parts,same),(parts,{"state":"the same","vertices":5}));self.assertEqual(ueskin.agree(same,parts)["as_here"],4)
            now,r=uemesh.put(parts,new);self.assertEqual((r["weights"],r["state"]),(1,"changed in place"));w=ueskin.Weights(now[".uasset"],uemesh.levels(now)[0][1]);self.assertEqual([round(w.rows[1][k]/w.top,2) for k in (7,4)],[.75,.25]);self.assertEqual([w.rows[i] for i in (0,2,3,4)],[ueskin.Weights(parts[".uasset"],uemesh.levels(parts)[0][1]).rows[i] for i in (0,2,3,4)])
        _,three=self.glb(parts,lambda i,h:{7:.5,2:.25,9:.25} if i==3 else h);now,_=uemesh.put(parts,three);self.assertEqual(struct.unpack_from("<I",now[".uasset"],ueskin.Weights(now[".uasset"],uemesh.levels(now)[0][1]).sections[1][3])[0],3)
    def test_more_bones_than_a_glb_holds(self):
        """An editor gives back the strongest four. That alone is no change, and a real one is written."""
        six=[HOLD[0],[(0,90),(1,60),(2,40),(3,30),(4,20),(5,15)],*HOLD[2:]];parts={".uasset":asset(skinned(six,parts=((0,3,(4,7,1,3,5,6)),(3,2,(7,2,9))),most=8))};same,new=self.glb(parts,lambda i,h:{4:1} if i==1 else h)
        self.assertEqual(uemesh.put(parts,same),(parts,{"state":"the same","vertices":5}));z=ueskin.agree(same,parts);self.assertEqual((z["as_here"],z["more_than_four"]),(z["vertices"],1))
        now,r=uemesh.put(parts,new);self.assertEqual((r["weights"],ueskin.Weights(now[".uasset"],uemesh.levels(now)[0][1]).rows[1]),(1,{4:255}))
        _,weak=self.glb(parts,lambda i,h:{k:h[k] for k in (4,7,1,6)} if i==1 else h);self.assertEqual(uemesh.put(parts,weak)[1]["weights"],1)
    def test_what_is_refused(self):
        parts={".uasset":asset(skinned(HOLD))};_,far=self.glb(parts,lambda i,h:{9:1} if i==0 else h)
        with self.assertRaisesRegex(ValueError,"bone number 9"):uemesh.put(parts,far)
        with self.assertRaisesRegex(ValueError,"no number"):uemesh.put(parts,far.replace(b"#",b"_"))
        odd={".uasset":asset(skinned(HOLD,parts=((0,3,(4,7)),(3,1,(7,2,9)))))};self.assertRaisesRegex(ValueError,"do not lie",ueskin.Weights,odd[".uasset"],uemesh.levels(odd)[0][1])
if __name__=="__main__":unittest.main()
