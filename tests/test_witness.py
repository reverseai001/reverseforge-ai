"""A second reader beside ours. The other program is played by the tests, so that a difference can be planted; scripts/pilot-openmw.py and pilot-packs.py ask the real ones."""
import contextlib,io,json,os,tempfile,unittest
from pathlib import Path
from unittest import mock
from reverseforge import cli,inside,repack,rework,witness

FILES={"Own/Config/a.ini":b"[a]\nx=1\n","Own/Content/b.bin":b"b"*500,"top.txt":b"t"}
class Witness(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name);p=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir/"home")});p.start();self.addCleanup(p.stop);(self.dir/"home").mkdir()
        self.pak=self.dir/"game.pak";repack.make(self.pak,FILES,"pak-11",mount="../../../Own/");self.bsa=self.dir/"game.bsa";repack.make(self.bsa,{k:v for k,v in FILES.items() if "/" in k},"bsa-105");self.asked=[];self.program=self.dir/"other";self.program.write_bytes(b"")
    def other(self,files,code=0):
        """Plays the other program over these files, with the questions that the real one gets."""
        def run(argv,to,seconds):
            argv=[str(x) for x in argv];self.asked.append(argv[1:]);to.write_bytes(b"")
            if argv[1]=="list":to.write_text("\n".join(files)+"\n",encoding="utf-8",newline="\n");return code,"no" if code else ""
            name=argv[3] if argv[1]=="get" else argv[4]
            if argv[1]=="get":to.write_bytes(files[name])
            else:p=Path(argv[5])/name.replace("\\","/");p.parent.mkdir(parents=True);p.write_bytes(files[name])
            return 0,""
        return mock.patch.object(witness,"_run",run)
    def ask(self,p,files,**k):
        with self.other(files):return witness.ask(p,program=self.program,**k)
    def test_both_say_the_same(self):
        r=self.ask(self.pak,{"Own/"+k:v for k,v in FILES.items()});self.assertEqual((r["status"],r["files"],r["compared"],r["same_content"]),("agrees",3,3,3))
        r=self.ask(self.bsa,{k.lower().replace("/","\\"):v for k,v in FILES.items() if "/" in k});self.assertEqual((r["status"],r["same_content"]),("agrees",2));self.assertIn("-f",self.asked[-1])
    def test_a_planted_difference_is_named(self):
        r=self.ask(self.pak,{"Own/Own/Config/a.ini":b"[a]\nx=2\n","Own/Own/Content/b.bin":FILES["Own/Content/b.bin"],"Own/more.txt":b"m"});self.assertEqual((r["status"],r["other_content"],r["only_we_list"],r["only_the_other_lists"]),("differs",["own/own/config/a.ini"],["own/top.txt"],["own/more.txt"]))
    def test_the_changed_files_come_first(self):
        with mock.patch.object(witness,"MOST",1):r=self.ask(self.pak,{"Own/"+k:v for k,v in FILES.items()},names=["top.txt"])
        self.assertEqual((r["compared"],self.asked[-1][-1]),(1,"Own/top.txt"))
    def test_what_the_other_cannot_read_is_no_difference(self):
        with self.other({},code=1):r=witness.ask(self.pak,program=self.program)
        self.assertEqual(r["status"],"cannot read it")
    def test_without_a_program_nothing_changes(self):
        new=self.dir/"new.ini";new.write_bytes(b"[a]\nx=2\n");out=self.dir/"mod_P.pak";note=rework.patch(self.pak,out,{"Own/Config/a.ini":new},authorized=True)["receipt"]
        with mock.patch.object(witness.shutil,"which",lambda n:None):self.assertIsNone(witness.ask(self.pak));r=rework.check(note,program="")
        self.assertIsNone(r["witness"]);self.assertEqual({k:v for k,v in r.items() if "witness" not in k},rework.again(note))
        with self.other({"Own/Own/Config/a.ini":b"[a]\nx=2\n"}),contextlib.redirect_stdout(io.StringIO()) as said:cli.main(["pack-check",str(note),"--witness",str(self.program)])
        self.assertEqual(json.loads(said.getvalue())["witness"]["status"],"agrees")
    def test_refused(self):
        with self.assertRaisesRegex(ValueError,"not there"):witness.ask(self.pak,program=self.dir/"none")
        with self.assertRaisesRegex(ValueError,"--witness"):rework.check(self.pak)
if __name__=="__main__":unittest.main()
