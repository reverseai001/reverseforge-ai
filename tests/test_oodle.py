"""Content packed with Oodle, with a stand-in for the program of others: it gives back what zlib unpacks. No Oodle and no ooz is used here."""
import os,struct,sys,unittest,zlib
from pathlib import Path
from unittest import mock
from tests import test_packs as P
from reverseforge import inside,oodle,redarchive

STAND_IN="""import sys,struct,zlib,time
i,o=sys.stdin.buffer,sys.stdout.buffer
while 1:
    h=i.read(8)
    if len(h)<8:break
    n,plain=struct.unpack("<II",h);b=i.read(n)
    if b[:5]==b"crash":sys.exit(3)
    if b[:5]==b"sleep":time.sleep(30)
    if b[:5]==b"bluff":o.write(struct.pack("<I",plain+5)+bytes(plain+5));o.flush();continue
    try:r=zlib.decompress(b)
    except zlib.error:r=b""
    r=r if len(r)==plain else b""
    o.write(struct.pack("<I",len(r))+r);o.flush()
"""
class OodleTests(P.Base):
    def setUp(self):
        super().setUp();self.library=self.put(b"no library",oodle.NAMES[0]);self.addCleanup(oodle.close)
        for p in (mock.patch.dict(os.environ,{"REVERSEFORGE_OODLE":str(self.library)}),mock.patch.object(oodle,"_command",lambda library:[sys.executable,"-I","-c",STAND_IN])):p.start();self.addCleanup(p.stop)
    def test_a_container_and_a_package_open_with_it(self):
        toc,cas=P.store(P.FILES,how="Oodle");p=self.put(toc,"own.utoc")
        for i,c in enumerate(cas):self.put(c,"own.ucas" if not i else f"own_s{i}.ucas")
        for path in (p,self.put(P.pak(P.FILES,11,how="Oodle"),"own.pak")):
            pack=inside.PACKS[inside.pack_kind(path)](path);self.assertEqual({r["problem"] for r in pack.rows},{None});self.assertEqual(sorted(b"".join(pack.pieces(r)) for r in pack.rows),sorted(c for _,c in P.FILES))
    def test_without_it_nothing_changes(self):
        p=self.put(P.pak(P.FILES[:2],11,how="Oodle"),"own.pak")
        for told in (str(self.dir/"not there"),"relative/libooz.so"):
            with mock.patch.dict(os.environ,{"REVERSEFORGE_OODLE":told}):
                self.assertEqual({x["note"] for x in inside.look(p)["files"]},{"unsupported"})
                with self.assertRaisesRegex(ValueError,"not installed"):oodle.unpack(zlib.compress(b"a"),1)
    def test_it_is_found_in_its_folder(self):
        with mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir)}):
            del os.environ["REVERSEFORGE_OODLE"];self.assertIsNone(oodle.here());(self.dir/"tools"/"ooz").mkdir(parents=True);f=self.dir/"tools"/"ooz"/oodle.NAMES[1];f.write_bytes(b"x");self.assertEqual(oodle.here(),f)
    def test_a_crash_a_lie_and_a_wait_end_only_that_block(self):
        good=zlib.compress(P.TEXT)
        with mock.patch.object(oodle,"WAIT",1):
            for bad in (b"crash",b"bluff",b"sleep",b"other",good[:-9]):
                with self.assertRaisesRegex(ValueError,"could not be opened"):oodle.unpack(bad,len(P.TEXT))
                self.assertEqual(oodle.unpack(good,len(P.TEXT)),P.TEXT)
            for b,n in ((good,0),(b"",5),(good,oodle.MOST+1),(good,len(P.TEXT)-1)):
                with self.assertRaises(ValueError):oodle.unpack(b,n)
    def test_an_archive_of_redengine(self):
        def archive(front=b"KARK",told=len(P.TEXT)):
            z=front+struct.pack("<I",told)+zlib.compress(P.TEXT);b=bytearray(P.rdar([("base\\a.ent",[z,b"end"])]));at=b.index(struct.pack("<II",len(z),len(z)));struct.pack_into("<I",b,at+4,len(P.TEXT));return self.put(bytes(b),"own.archive")
        pack=redarchive.Pack(archive());r=pack.rows[0];self.assertEqual((r["problem"],r["size"],pack.about["compressions"]),(None,len(P.TEXT)+3,["Oodle"]));self.assertEqual(b"".join(pack.pieces(r)),P.TEXT+b"end")
        for wrong in (archive(b"KARX"),archive(told=5)):
            pack=redarchive.Pack(wrong)
            with self.assertRaisesRegex(ValueError,"damaged"):b"".join(pack.pieces(pack.rows[0]))
        with mock.patch.dict(os.environ,{"REVERSEFORGE_OODLE":""}),mock.patch("reverseforge.diagnostics.home",lambda:self.dir):self.assertEqual(redarchive.Pack(archive()).rows[0]["problem"],"unsupported")
if __name__=="__main__":unittest.main()
