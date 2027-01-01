"""Packages of games. Every package here is written by this file, from the documented layout: no game is needed and none is included."""
import contextlib,gzip,hashlib,io,json,random,struct,tempfile,unittest,zlib
from pathlib import Path
from reverseforge import cli,inside
from reverseforge.identify import identify

def vbf(files,*,tail=True,spoil=None):
    """files: [(path, content)]. Each block of 64 KiB is zlib when that is smaller, or plain."""
    names=b"";rows=[];blocks=[];data=b"";head=16+48*len(files)+4+sum(len(n.encode())+1 for n,_ in files)+2*sum((len(c)+65535)//65536 for _,c in files)
    for n,c in files:
        rows.append(struct.pack("<IIQQQ",len(blocks),0,len(c),head+len(data),len(names)));names+=n.encode()+b"\0"
        for i in range(0,len(c),65536):
            raw=c[i:i+65536];z=zlib.compress(raw,9);b=z if len(z)<len(raw) else raw;blocks.append(len(b)%65536);data+=b
    h=b"SRYK"+struct.pack("<IQ",head,len(files))+b"".join(hashlib.md5(n.encode()).digest() for n,_ in files)+b"".join(rows)+struct.pack("<I",len(names)+4)+names+struct.pack(f"<{len(blocks)}H",*blocks)
    assert len(h)==head
    sum_=hashlib.md5(h).digest()
    if spoil:h=spoil(h)
    return h+data+(sum_ if tail else b"")
def text(v):return struct.pack("<i",len(v)+1)+v.encode()+b"\0" if v.isascii() else struct.pack("<i",-len(v)-1)+v.encode("utf-16-le")+b"\0\0"
def pak(files,version,*,how="Zlib",locked=False,flag=0,spoil=None,index=None):
    """The layout of versions 3 to 11. files: [(folder/name, content)]; how: Zlib, Gzip or any other name, which is then only claimed."""
    old=version<8;slot=0 if how is None else {"Zlib":1,"Gzip":2,"Oodle":3}[how] if old else 1;data=b"";rows=[];each=65536
    for n,c in files:
        use=slot if c else 0;parts=[c[i:i+each] for i in range(0,len(c),each)] if use else [c];stored=[gzip.compress(x) if how=="Gzip" else zlib.compress(x) for x in parts] if use else parts;at=len(data);head=48+5+(4+16*len(stored) if use else 0);places=[];k=head+(at if version<5 else 0)
        for x in stored:places.append((k,k+len(x)));k+=len(x)
        whole=b"".join(stored);entry=lambda o:struct.pack("<QQQI",o,len(whole),len(c),use)+hashlib.sha1(whole).digest()+(struct.pack("<I",len(places))+b"".join(struct.pack("<QQ",*p) for p in places) if use else b"")+struct.pack("<BI",flag,each if use else 0)
        short=struct.pack("<I",(each>>11 if use else 0)|(len(places) if use else 0)<<6|(flag&1)<<22|use<<23|7<<29)+struct.pack("<II",at,len(c))+(struct.pack("<I",len(whole))+(b"".join(struct.pack("<I",b-a) for a,b in places) if len(places)>1 or flag&1 else b"") if use else b"")
        rows.append((n,entry(at),short));data+=entry(0)+whole
    top=text("../../../")+struct.pack("<I",len(files));extra=b""
    if version<10:body=top+b"".join(text(n)+e for n,e,_ in rows)
    else:
        folders={};packed=b""
        for n,_,x in rows:d,_,leaf=n.rpartition("/");folders.setdefault("/"+d+"/",[]).append((leaf,len(packed)));packed+=x
        extra=struct.pack("<I",len(folders))+b"".join(text(d)+struct.pack("<I",len(v))+b"".join(text(n)+struct.pack("<i",o) for n,o in v) for d,v in folders.items())
        body=top+struct.pack("<QI",0,0)+struct.pack("<IQQ",1,0,len(extra))+hashlib.sha1(extra).digest()+struct.pack("<I",len(packed))+packed+struct.pack("<I",0);body=body.replace(struct.pack("<IQQ",1,0,len(extra)),struct.pack("<IQQ",1,len(data)+len(body),len(extra)))
    if index:body=index(body)
    end=(bytes(16) if version>=7 else b"")+(bytes([locked]) if version>=4 else b"")+struct.pack("<IIQQ",0x5A6F12E1,version,len(data),len(body))+hashlib.sha1(body).digest()+(b"\0" if version==9 else b"")+(b"" if old else (how or "").encode().ljust(160,b"\0"))
    r=data+body+extra+end;return spoil(r) if spoil else r
def store(files,*,how="Zlib",version=5,flags=8,part=None,change=None):
    """(.utoc, [.ucas, ...]). The last file gets no name."""
    each=65536;ids=places=table=b"";cas=[b""];k=0;first=0
    for i,(n,c) in enumerate(files):
        ids+=struct.pack("<QI",i+1,0x02000000);places+=(first*each).to_bytes(5,"big")+len(c).to_bytes(5,"big")
        for j in range(0,len(c),each):
            raw=c[j:j+each];z=raw if how is None else gzip.compress(raw) if how=="Gzip" else zlib.compress(raw)
            if part and len(cas[-1])+len(z)>part:cas.append(b"")
            at=(len(cas)-1)*(part or 0)+len(cas[-1]);cas[-1]+=z;table+=at.to_bytes(5,"little")+len(z).to_bytes(3,"little")+len(raw).to_bytes(3,"little")+bytes([how is not None]);first+=1
    words=[];dirs=[[0xffffffff]*4];leaves=[];word=lambda w:words.index(w) if w in words else (words.append(w),len(words)-1)[1]
    for i,(n,_) in enumerate(files[:-1]):
        d=0
        for w in n.split("/")[:-1]:
            new=len(dirs);dirs.append([word(w),0xffffffff,dirs[d][1],0xffffffff]);dirs[d][1]=new;d=new
        leaves.append([word(n.split("/")[-1]),dirs[d][3],i]);dirs[d][3]=len(leaves)-1
    if change:change(dirs,leaves)
    tree=text("../../../")+struct.pack("<I",len(dirs))+b"".join(struct.pack("<4I",*d) for d in dirs)+struct.pack("<I",len(leaves))+b"".join(struct.pack("<3I",*x) for x in leaves)+struct.pack("<I",len(words))+b"".join(text(w) for w in words)
    head=b"-==--==--==--==-"+struct.pack("<BBH9I",version,0,0,144,len(files),len(table)//12,12,how is not None,32,each,len(tree),len(cas))+struct.pack("<Q",1)+bytes(16)+struct.pack("<BBHIQI",flags,0,0,2,part or 2**64-1,1);head=head.ljust(144,b"\0")
    return head+ids+places+bytes(12)+table+((how or "").encode().ljust(32,b"\0") if how else b"")+tree+bytes(33*len(files)),cas
def rdar(files,*,names=True,packed=()):
    """files: [(path with \\, [parts])]. packed: numbers of the files that claim a compression."""
    from reverseforge.redarchive import check,key
    files=sorted(files,key=lambda x:key(x[0])) if not packed else files;said=b"".join(n.encode()+b"\0" for n,_ in files);extra=b"SRXL"+struct.pack("<IIII",1,len(said),len(said),len(files))+said if names else b"";data=b"";rows=b"";parts=b"";k=0;at=172+len(extra)
    for i,(n,own) in enumerate(files):
        rows+=struct.pack("<QqIIIII20s",key(n),0,max(0,len(own)-2),k,k+len(own),0,0,bytes(20));k+=len(own)
        for b in own:parts+=struct.pack("<QII",at+len(data),len(b),len(b)+(9 if i in packed else 0));data+=b
    body=struct.pack("<III",len(files),k,0)+rows+parts;index=struct.pack("<IIQ",8,len(body)+8,check(body))+body;place=at+len(data)
    return (b"RDAR"+struct.pack("<IQIQIQI",12,place,len(index),0,0,place+len(index),len(extra))).ljust(172,b"\0")+extra+data+index
R=random.Random(7);NOISE=R.randbytes(65536*2+77);TEXT=b"a line of our own\n"*9000
FILES=[("ffx_data/gamedata/a.bin",NOISE),("ffx_data/text/b.txt",TEXT),("ffx_data/text/empty.txt",b""),("ffx_data/text/small.txt",b"x"),("ffx_data/exact.bin",NOISE[:65536])]
class Base(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name)
    def put(self,b,name="own.vbf"):p=self.dir/name;p.write_bytes(b);return p
    def run_cli(self,*a):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):code=cli.main([str(x) for x in a])
        self.assertEqual(code,0);return json.loads(out.getvalue())
class Packs(Base):
    def test_every_file_is_read_to_its_end(self):
        p=self.put(vbf(FILES));self.assertEqual(identify(p)["format"],"VBF");d=inside.look(p)
        self.assertEqual({x["path"]:(x["size"],x["sha256"],x["note"]) for x in d["files"]},{n:(len(c),hashlib.sha256(c).hexdigest(),None) for n,c in FILES})
        self.assertEqual((d["count"],d["matched"],d["bytes"],d["damaged"],d["header_agrees"],d["partial"]),(5,5,sum(len(c) for _,c in FILES),0,True,False));self.assertLess(d["packed"],d["bytes"])
    def test_a_short_list_says_that_it_is_short(self):
        p=self.put(vbf(FILES));d=self.run_cli("pack-list",p,"--find","TEXT/","--limit",2);self.assertEqual((d["count"],d["matched"],len(d["files"]),d["partial"]),(5,3,2,True))
        self.assertNotIn("sha256",d["files"][0]);self.assertIn({"type":".txt","files":3,"bytes":len(TEXT)+1},d["types"]);self.assertIn("No content was read",d["scope"])
        self.assertTrue(self.run_cli("pack-list",p,"--hash")["files"][0]["sha256"])
    def test_one_file_is_taken_and_nothing_is_replaced(self):
        p=self.put(vbf(FILES));to=self.dir/"out";to.mkdir();before=p.read_bytes();r=self.run_cli("pack-take",p,"ffx_data/gamedata/a.bin",to,"--authorized");self.assertEqual((to/"a.bin").read_bytes(),NOISE);self.assertEqual(r["sha256"],hashlib.sha256(NOISE).hexdigest());self.assertEqual(p.read_bytes(),before)
        for name,ok,why in (("ffx_data/gamedata/a.bin",True,"already has"),("no/such",True,"no file"),("ffx_data/text/b.txt",False,"authorization")):
            with self.assertRaisesRegex(ValueError,why):inside.take(p,name,to,authorized=ok)
        self.assertEqual([x.name for x in to.iterdir()],["a.bin"])
    def test_a_name_never_leaves_the_folder(self):
        p=self.put(vbf([("../../evil.txt",b"1"),("C:\\x\\nul.txt",b"2")]));to=self.dir/"out";to.mkdir();self.assertEqual([x["note"] for x in inside.look(p)["files"]],["outside","outside"])
        for n in ("../../evil.txt","C:\\x\\nul.txt"):inside.take(p,n,to,authorized=True)
        self.assertEqual(sorted(x.name for x in to.iterdir()),["_nul.txt","evil.txt"]);self.assertEqual(sorted(x.name for x in self.dir.iterdir()),["out","own.vbf"])
    def test_damage_is_said_and_leaves_no_half_file(self):
        good=vbf(FILES);at=struct.unpack_from("<Q",good,16+5*16+32+16)[0];bad=bytearray(good);bad[at+40]^=255;p=self.put(bytes(bad));d=inside.look(p);self.assertEqual([x["path"] for x in d["files"] if x["note"]=="damaged"],["ffx_data/text/b.txt"]);self.assertEqual(d["without_hash"],{"damaged":1})
        to=self.dir/"out";to.mkdir()
        with self.assertRaisesRegex(ValueError,"damaged"):inside.take(p,"ffx_data/text/b.txt",to,authorized=True)
        self.assertEqual(list(to.iterdir()),[])
        d=inside.look(self.put(good[:-65536],"cut.vbf"));self.assertFalse(d["header_agrees"]);self.assertGreater(d["damaged"],0)
    def test_a_header_that_lies_is_refused_or_named(self):
        def at(n,fmt,v):return lambda h:h[:n]+struct.pack(fmt,v)+h[n+struct.calcsize(fmt):]
        for n,fmt,v in ((4,"<I",2**32-1),(4,"<I",3),(8,"<Q",2**60),(8,"<Q",4000),(16+5*48,"<I",2**31),(16+5*48,"<I",0)):
            with self.assertRaises(ValueError,msg=(n,v)):inside.look(self.put(vbf(FILES,spoil=at(n,fmt,v)),"lie.vbf"))
        row=16+5*16
        for n,fmt,v in ((row,"<I",2**32-1),(row+8,"<Q",2**63),(row+16,"<Q",2**63),(row+16,"<Q",0),(row+24,"<Q",2**63)):
            d=inside.look(self.put(vbf(FILES,spoil=at(n,fmt,v)),"lie.vbf"));self.assertEqual((d["files"][0]["note"],d["header_agrees"],d["damaged"]),("damaged",False,1),(n,v));self.assertTrue(d["files"][1]["sha256"])
        d=inside.look(self.put(vbf(FILES,spoil=at(16,"<I",1)),"lie.vbf"));self.assertEqual(d["files"][0]["note"],"unfound")
        with self.assertRaisesRegex(ValueError,"no package"):inside.pack_kind(self.put(b"PK\3\4","x.zip"))
OWN=[("Own/Content/a.uasset",NOISE),("Own/Content/Maps/b.umap",TEXT),("Own/Config/c.ini",b"x"),("Own/Content/\u65e5.uasset",b"two\n"*50),("Own/empty.txt",b"")]
def sums(files):return {n:(len(c),hashlib.sha256(c).hexdigest(),None) for n,c in files}
def seen(d):return {x["path"]:(x["size"],x["sha256"],x["note"]) for x in d["files"]}
class Unreal(Base):
    def test_an_empty_vbf_file_needs_no_place_and_odd_entries_are_told_apart(self):
        from reverseforge import repack,vbf as v
        rec=lambda i:16+5*16+32*i
        def lie(h,*marks):
            h=bytearray(h)
            for at,fmt,x in marks:struct.pack_into(fmt,h,at,x)
            return bytes(h)
        def whole(*marks):b=vbf(FILES,tail=False,spoil=lambda h:lie(h,*marks));n=struct.unpack_from("<I",b,4)[0];return b+hashlib.md5(b[:n]).digest()
        for place in (0,2**63):
            p=self.put(whole((rec(2)+16,"<Q",place),(rec(2),"<I",9999)),f"empty{place}.vbf");d=inside.look(p);self.assertEqual((d["damaged"],d["header_agrees"]),(0,True));self.assertEqual(next(x["sha256"] for x in d["files"] if "empty" in x["path"]),hashlib.sha256(b"").hexdigest())
            out=self.dir/f"new{place}.vbf";repack.change(p,out,{"ffx_data/text/b.txt":TEXT*3});n=v.Pack(out);self.assertEqual([b"".join(n.pieces(r)) for r in n.rows],[TEXT*3 if "/b.txt" in a else c for a,c in FILES]);self.assertEqual(n.rows[2]["offset"],place)
            self.assertEqual(v.odd(p)["empty_without_a_place"],1)
        end=len(whole())-16;p=self.put(whole((rec(0)+16,"<Q",0),(rec(1)+16,"<Q",end+70),(rec(3),"<I",500)),"odd.vbf");d=v.odd(p);self.assertEqual({k:x["files"] for k,x in d["why"].items()},{"no place":1,"place behind the end":1,"blocks beyond the list":1});self.assertNotIn("ffx_data",json.dumps(d));self.assertIn("ffx_data/text/b.txt",json.dumps(v.odd(p,names=True)))
        with self.assertRaisesRegex(ValueError,"written again safely"):repack.change(p,self.dir/"no.vbf",{"ffx_data/exact.bin":b"x"})
    def test_every_file_is_read_to_its_end(self):
        for v in (3,4,5,7,9,10,11):
            for how in (None,"Zlib","Gzip"):
                p=self.put(pak(OWN,v,how=how),"own.pak");self.assertEqual(identify(p)["format"],"PAK",(v,how));d=inside.look(p);self.assertEqual(seen(d),sums(OWN),(v,how));self.assertEqual((d["header_agrees"],d["about"]["version"],d["about"]["mount"]),(True,v,"../../../"))
    def test_what_is_not_read_is_named_and_no_key_is_asked_for(self):
        for v in (7,11):
            d=inside.look(self.put(pak(OWN[:3],v,how="Oodle"),"own.pak"));self.assertEqual([x["note"] for x in d["files"]],["unsupported"]*3);self.assertEqual(d["damaged"],0);self.assertIn("Oodle",d["about"]["compressions"])
            self.assertEqual({x["note"] for x in inside.look(self.put(pak(OWN[:3],v,flag=1),"own.pak"))["files"]},{"password"})
            with self.assertRaisesRegex(ValueError,"encrypted"):inside.look(self.put(pak(OWN,v,locked=True),"own.pak"))
        self.assertEqual({x["note"] for x in inside.look(self.put(pak(OWN[:3],7,flag=2),"own.pak"))["files"]},{"deleted"})
    def test_damage_is_said_and_leaves_no_half_file(self):
        to=self.dir/"out";to.mkdir()
        for v in (7,11):
            def hit(b):b=bytearray(b);b[53+100]^=1;return bytes(b)
            p=self.put(pak(OWN[:3],v,how=None,spoil=hit),"own.pak");d=inside.look(p);self.assertEqual([x["note"] for x in d["files"]],["damaged",None,None])
            with self.assertRaisesRegex(ValueError,"SHA-1"):inside.take(p,OWN[0][0],to,authorized=True)
            self.assertEqual(list(to.iterdir()),[])
            whole=pak(OWN,v);self.assertEqual(identify(self.put(whole[:-9],"cut.pak"))["format"],"unknown")
        # Any one byte of the index may lie: the answer is a list or a ValueError, never another error and never a wrong content.
        r=random.Random(3);good={h for _,h,_ in sums(OWN).values()}
        for v in (4,11):
            for _ in range(150):
                def lie(b):b=bytearray(b);b[r.randrange(len(b))]=r.choice((0,1,127,128,255));return bytes(b)
                try:d=inside.look(self.put(pak(OWN,v,index=lie),"own.pak"))
                except ValueError:continue
                self.assertLessEqual({x["sha256"] for x in d["files"]}-{None},good)
    def keep(self,made,name="own"):
        toc,cas=made
        for i,b in enumerate(cas):(self.dir/(name+(f"_s{i}" if i else "")+".ucas")).write_bytes(b)
        return self.put(toc,name+".utoc")
    def test_containers(self):
        for how in (None,"Zlib","Gzip"):
            for part in (None,70_000):
                p=self.keep(store(OWN,how=how,part=part));self.assertEqual(identify(p)["format"],"UTOC");d=inside.look(p);got=seen(d);lone=[n for n in got if n.startswith("(no name)/")]
                self.assertEqual(len(lone),1);self.assertEqual({n:v for n,v in got.items() if n not in lone},sums(OWN[:-1]),(how,part));self.assertEqual((d["about"]["unnamed"],d["header_agrees"]),(1,None));self.assertEqual(d["about"]["parts"]>1,bool(part))
        to=self.dir/"out";to.mkdir();inside.take(p,OWN[0][0],to,authorized=True);self.assertEqual((to/"a.uasset").read_bytes(),NOISE)
        p.with_name("own_s1.ucas").unlink();self.assertIn("elsewhere",{x["note"] for x in inside.look(p)["files"]})
        d=inside.look(self.keep(store(OWN[:3],how="Oodle"),"oodle"));self.assertEqual({x["note"] for x in d["files"]},{"unsupported"})
        with self.assertRaisesRegex(ValueError,"encrypted"):inside.look(self.keep(store(OWN,flags=10),"locked"))
    def test_a_container_that_lies(self):
        def ring(dirs,files):dirs[1][1]=0
        def twice(dirs,files):files[0][1]=0
        def far(dirs,files):files[0][2]=99
        for f in (ring,twice,far):
            with self.assertRaisesRegex(ValueError,"names",msg=f.__name__):inside.look(self.keep(store(OWN,change=f),"lie"))
        toc,cas=store(OWN);good={h for _,h,_ in sums(OWN).values()};r=random.Random(5);n=0
        for _ in range(300):
            b=bytearray(toc);b[r.randrange(16,len(b))]=r.choice((0,1,127,128,255))
            try:d=inside.look(self.keep((bytes(b),cas),"lie"))
            except ValueError:n+=1;continue
            self.assertLessEqual(len(d["files"]),len(OWN)+1)
        self.assertGreater(n,20)
        self.assertEqual({x["note"] for x in inside.look(self.keep((toc,[cas[0][:50]]),"cut"))["files"] if x["size"]},{"damaged"})
class Red(Base):
    def test_an_archive_is_listed_with_and_without_names(self):
        files=[("own\\data\\a.csv",[TEXT,NOISE]),("own\\b.xbm",[NOISE])];p=self.put(rdar(files,packed=(1,)),"m.archive");self.assertEqual(identify(p)["format"],"RDAR");d=inside.look(p)
        self.assertEqual(seen(d),{"own/data/a.csv":(len(TEXT+NOISE),hashlib.sha256(TEXT+NOISE).hexdigest(),None),"own/b.xbm":(len(NOISE)+9,None,"unsupported")});self.assertEqual(d["about"]["unnamed"],0)
        p=self.put(rdar(files,names=False),"n.archive");d=self.run_cli("pack-list",p,"--find","Own/data/a.csv");self.assertEqual((d["count"],d["matched"],d["about"]["unnamed"]),(2,1,2));self.assertEqual(self.run_cli("pack-list",p,"--find","own/data/c.csv")["matched"],0)
        # The hash that WolvenKit 9.1.1 wrote for this path.
        from reverseforge.redarchive import key
        self.assertEqual(f"{key('own/data/onscreens.json'):x}","bfe5f99326004f31")
    def test_an_archive_that_lies(self):
        good=rdar([("own\\a.csv",[TEXT[:999]]),("own\\b.xbm",[NOISE[:999]])]);r=random.Random(9);n=0
        for _ in range(300):
            b=bytearray(good);b[r.choice((r.randrange(4,48),r.randrange(len(b)-172,len(b))))]=r.choice((0,1,127,128,255))
            try:self.assertLessEqual(len(inside.look(self.put(bytes(b),"lie.archive"))["files"]),2)
            except ValueError:n+=1
        self.assertGreater(n,20)
if __name__=="__main__":unittest.main()
