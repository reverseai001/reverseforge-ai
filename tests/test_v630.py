"""An analysis that goes on from an earlier one. Ghidra is a stand-in here, which writes what the export scripts write; scripts/verify-continue.py does it with the real one."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from reverseforge import detail,ghidra,knowledge,worker
from reverseforge.cli import main
from reverseforge.evidence import MAX_FUNCTIONS,digest_bytes
from reverseforge.projects import init
from tests.test_v550 import HEAD,function

PLACES=[f"{0x101000+i*16:08x}" for i in range(7)]
def cell(address,name):return {"record":"data","address":address,"name":name,"given":False,"section":".rodata","writable":False,"size":4,"type":"int","bytes":"01000000","text":None}
class GoOn(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.target=self.root/"game.bin";self.target.write_bytes(b"\x7fELF"+bytes(60));self.calls=[];self.correct=()
        self.home=self.root/"ghidra";(self.home/"support").mkdir(parents=True)
        for n in ("analyzeHeadless","analyzeHeadless.bat"):(self.home/"support"/n).touch()
        (self.home/"Ghidra").mkdir();(self.home/"Ghidra/application.properties").write_text("application.version=12.2\n")
    def run_tool(self,args,timeout):
        """The export scripts: the first functions that are not in the list of known ones, and known ones that the new ones correct."""
        self.calls.append(args);(Path(args[1])/"RFProject.gpr").touch();at=args.index("RFExport.java");out,most,more=args[at+1:at+4];known=[]
        if len(args)>at+4 and args[at+4].endswith("known.txt"):known=Path(args[at+4]).read_text().split()
        new=[a for a in PLACES if a not in known][:int(most)];again=[a for a in self.correct if a in known]
        row=lambda a:{"name":"FUN_"+a,"address":a,"status":"ok","pseudo_c":f"{'int' if a in again else 'void'} FUN_{a}(void)\n{{\n  return;\n}}\n","xrefs":[],"xref_partial":False,"found_by":"analysis","truncated":False}
        Path(out).write_text("".join(json.dumps(row(a))+"\n" for a in new+again))
        records=[HEAD,*(function(a,data=[["00103000" if a<PLACES[3] else "00103010",1,0,0]]) for a in new+again),cell("00103010" if known else "00103000","table"),{"record":"end"}]
        if more!="-":Path(more).write_text("".join(json.dumps(x)+"\n" for x in records))
        if "RFSign.java" in args:Path(args[args.index("RFSign.java")+1]).write_text(json.dumps({"format":"bsim","template":"medium_nosize"})+"\n"+"".join(json.dumps({"offset":f"{int(a,16):x}","v":[]})+"\n" for a in new if a!=PLACES[6]))
        return {"status":"ok"}
    def go(self,out,most=3,**kw):
        with patch.object(ghidra,"run_tool",side_effect=self.run_tool):return ghidra.decompile(self.target,self.root/out,self.home,authorized=True,max_functions=most,max_types=0,**kw)
    def rows(self,out):return [json.loads(l) for l in (self.root/out/"functions.jsonl").read_text().splitlines()]
    def test_the_new_run_holds_the_old_functions_too(self):
        project=self.root/"kept";r=self.go("one",project=project);self.assertTrue(r["limit_reached"]);self.assertNotIn("-deleteProject",self.calls[0]);self.assertIn("-import",self.calls[0]);self.assertEqual(self.calls[0][1],str(project.resolve()))
        self.correct=(PLACES[1],);r=self.go("two",project=project,after=self.root/"one");self.assertEqual((r["functions_exported"],r["functions_added"],r["functions_read_again"],r["limit_reached"]),(6,3,1,True))
        args=self.calls[1];self.assertIn("-process",args);self.assertIn("-noanalysis",args);self.assertNotIn("-import",args);self.assertNotIn("-deleteProject",args)
        self.assertEqual([x["address"] for x in self.rows("two")],PLACES[:6]);self.assertEqual([x["pseudo_c"][:3] for x in self.rows("two")],["voi","int","voi","voi","voi","voi"]);self.assertEqual(r["signatures_exported"],6)
        d=detail.Detail(self.root/"two");self.assertEqual(sorted(d.index["functions"]),PLACES[:6]);self.assertEqual([(x["address"],len(x["users"])) for x in d.all_data()],[("00103000",3),("00103010",3)]);self.assertTrue(r["detail_complete"])
        r=self.go("three",project=project,after=self.root/"two");self.assertEqual((r["functions_exported"],r["functions_added"],r["limit_reached"]),(7,1,False));self.assertEqual((r["signatures_exported"],r.get("signatures_error")),(6,None))  # the last function has no signature;self.assertEqual(len(self.rows("one")),3)
        with self.assertRaisesRegex(ValueError,"every function already"):self.go("four",project=project,after=self.root/"three")
        # The index takes the larger run like any other.
        p=self.root/"p";init(p,"kitchen","Kitchen",authorized=True);run=p/"runs/native";run.parent.mkdir(exist_ok=True);(self.root/"three").rename(run);self.assertEqual(knowledge.add(p,run,authorized=True)["functions"],7)
    def test_what_does_not_fit_together_is_refused(self):
        project=self.root/"kept";self.go("one",project=project)
        with self.assertRaisesRegex(ValueError,"needs the folder"):self.go("two",after=self.root/"one")
        with self.assertRaisesRegex(ValueError,"does not hold"):self.go("two",project=self.root/"other",after=self.root/"one")
        with self.assertRaisesRegex(ValueError,"empty folder"):self.go("two",project=project)
        with self.assertRaisesRegex(ValueError,"go on with them"):self.go("two",project=project,after=self.root/"one",detail=False)
        with patch.object(ghidra,"MAX_FUNCTIONS",5),self.assertRaisesRegex(ValueError,"at most 5"):self.go("two",project=project,after=self.root/"one")
        rows=(self.root/"one/functions.jsonl").read_bytes();(self.root/"one/functions.jsonl").write_bytes(rows+b"\n")
        with self.assertRaisesRegex(ValueError,"integrity"):self.go("two",project=project,after=self.root/"one")
        (self.root/"one/functions.jsonl").write_bytes(rows);(self.home/"Ghidra/application.properties").write_text("application.version=12.3\n")
        with self.assertRaisesRegex(ValueError,"does not hold"):self.go("two",project=project,after=self.root/"one")
        self.target.write_bytes(b"\x7fELF"+bytes(61))
        with self.assertRaisesRegex(ValueError,"another program"):self.go("two",project=project,after=self.root/"one")
        self.assertEqual(len(self.calls),1);self.assertGreaterEqual(MAX_FUNCTIONS,5000)
    def test_without_a_project_nothing_stays(self):
        self.go("one");self.assertIn("-deleteProject",self.calls[0]);self.assertFalse(any(a.endswith("known.txt") for a in self.calls[0]))
    def test_the_command(self):
        def cli(*a):
            out=io.StringIO()
            with contextlib.redirect_stdout(out),patch.object(ghidra,"run_tool",side_effect=self.run_tool):return main(["decompile",str(self.target),"--authorized","--ghidra-home",str(self.home),"--max-functions","4","--project",str(self.root/"kept"),*map(str,a)]),json.loads(out.getvalue())
        self.assertEqual(cli("--out",self.root/"one")[1]["functions_exported"],4);code,r=cli("--out",self.root/"two","--after",self.root/"one");self.assertEqual((code,r["functions_exported"],r["functions_added"]),(0,7,3))
    def job(self,most,seconds=600,checkpoint=None,run=None):
        """The job as the worker starts it, with steps of 3 functions."""
        work=self.root/"work";(work/"out").mkdir(parents=True,exist_ok=True);saved=[]
        ctx=SimpleNamespace(work=work,out=work/"out",params=worker.Decompile.check({"max_functions":most,"max_types":0},[{}]),seconds=seconds,checkpoint=checkpoint,inputs=[(self.target,{})],save=lambda *a:saved.append(a))
        with patch.object(ghidra,"run_tool",side_effect=run or self.run_tool),patch.object(worker.Decompile,"FIRST",3),patch.object(worker.Decompile,"STEP",3),patch.object(worker.capabilities,"ghidra_home",return_value=self.home),contextlib.redirect_stdout(io.StringIO()) as said:worker.Decompile.run(ctx)
        return [x["address"] for x in map(json.loads,(work/"out/functions.jsonl").read_text().splitlines())],saved,said.getvalue()
    def test_a_job_reads_a_large_program_in_steps(self):
        rows,saved,_=self.job(6);self.assertEqual(rows,PLACES[:6]);self.assertEqual([(x[0]["steps"],*x[1:]) for x in saved],[(1,3,6),(2,6,6)]);self.assertEqual([x.name for x in (self.root/"work").iterdir()],["out"])
        self.assertEqual(self.job(6,checkpoint=saved[-1][0])[0],PLACES[:6]);self.assertEqual(len(self.calls),2)  # interrupted after the last step
    def after(self,job,most,run=None,seconds=600):
        """A whole job in a project, with its result where the worker puts it."""
        root=self.root/"p"
        if not root.exists():init(root,"kitchen","Kitchen",authorized=True)
        base=root/"runs/jobs"/job;work=base/"out";work.mkdir(parents=True);data={"sha256":digest_bytes(self.target.read_bytes())}
        ctx=SimpleNamespace(root=root,job=job,work=base,out=work,params=worker.Decompile.check({"max_functions":most,"max_types":0},[{}]),seconds=seconds,checkpoint=None,inputs=[(self.target,data)],save=lambda *a:None);self.calls.clear()
        with patch.object(ghidra,"run_tool",side_effect=run or self.run_tool),patch.object(worker.Decompile,"FIRST",3),patch.object(worker.Decompile,"STEP",3),patch.object(worker.capabilities,"ghidra_home",return_value=self.home),contextlib.redirect_stdout(io.StringIO()):worker.Decompile.run(ctx)
        self.assertEqual([x.name for x in base.iterdir()],["out"]);return [x["address"] for x in map(json.loads,(work/"functions.jsonl").read_text().splitlines())],["-process" in a for a in self.calls]
    def test_the_next_job_goes_on_from_the_project_of_the_last(self):
        self.assertEqual(self.after("J-1",4),(PLACES[:4],[False,True]));place=self.root/"p/private/ghidra";self.assertEqual(len(list(place.iterdir())),1)
        self.assertEqual(self.after("J-2",20),(PLACES,[True,True]));self.assertEqual(list(place.iterdir()),[])  # everything is read: nothing to keep
        self.assertEqual(self.after("J-3",4)[1],[False,True])
    def test_a_project_that_does_not_fit_is_not_used(self):
        self.after("J-1",4);self.assertEqual(self.after("J-2",20,run=lambda args,timeout:{"status":"error","stderr":"locked"} if not self.calls and not self.calls.append(args) else self.run_tool(args,timeout)),(PLACES,[True,False,True,True]))
        self.after("J-3",4);(self.root/"p/runs/jobs/J-3/out/functions.jsonl").write_text("{}\n");self.assertEqual(self.after("J-4",20)[1],[False,True,True])
        self.after("J-5",4);self.target.write_bytes(b"\x7fELF"+bytes(70));self.assertEqual(self.after("J-6",20)[1][0],False)
    def test_only_a_few_projects_are_kept(self):
        for n in range(5):self.target.write_bytes(b"\x7fELF"+bytes(60+n));self.after(f"J-{n}",4)
        self.assertEqual(len(list((self.root/"p/private/ghidra").iterdir())),worker.MOST_PROJECTS)
    def test_the_usual_number_is_more_than_one_step(self):
        most=lambda size:worker.Decompile.check({},[{"size":size}])["max_functions"];self.assertGreater(most(8*1024*1024),worker.Decompile.FIRST);self.assertLessEqual(most(8*1024*1024),MAX_FUNCTIONS)
        self.assertEqual(most(worker.Decompile.SMALL+1),worker.Decompile.FIRST);self.assertEqual(worker.Decompile.check({"max_functions":7},[{"size":1}])["max_functions"],7)
    def test_a_small_job_keeps_no_project(self):
        self.assertEqual(self.job(3)[0],PLACES[:3]);self.assertIn("-deleteProject",self.calls[0])
    def test_an_interrupted_job_goes_on(self):
        def stops(args,timeout):
            if len(self.calls)==1:(Path(args[1])/"RFProject.lock").touch();raise KeyboardInterrupt
            return self.run_tool(args,timeout)
        with self.assertRaises(KeyboardInterrupt):self.job(20,run=stops)
        rows,saved,_=self.job(20,checkpoint={"steps":1,"functions":3,"more":True,"engine":worker.__version__});self.assertEqual(rows,PLACES);self.assertEqual(len(self.calls),3);self.assertIn("-process",self.calls[1]);self.assertEqual(saved[-1][1:],(20,20))
    def test_the_steps_of_an_older_engine_are_not_continued(self):
        for n,mark in enumerate(({},{"engine":"5.1.0"})):
            self.calls.clear()
            with self.subTest(mark):
                with self.assertRaises(KeyboardInterrupt):self.job(20,run=lambda args,timeout:self.run_tool(args,timeout) if not self.calls else (_ for _ in ()).throw(KeyboardInterrupt()))
                self.calls.clear();rows,saved,_=self.job(20,checkpoint={"steps":1,"functions":3,"more":True,**mark});self.assertEqual(rows,PLACES);self.assertEqual([x[0]["steps"] for x in saved],[1,2,3]);self.assertEqual({x[0]["engine"] for x in saved},{worker.__version__})
    def test_a_step_that_fails_leaves_the_finished_ones(self):
        rows,saved,said=self.job(20,run=lambda args,timeout:self.run_tool(args,timeout) if not self.calls else {"status":"timeout"});self.assertEqual(rows,PLACES[:3]);self.assertIn("Step 2 did not finish",said);self.assertTrue(json.loads((self.root/"work/out/ghidra-run.json").read_text())["limit_reached"])
        with self.assertRaisesRegex(ValueError,"Ghidra ended"):self.job(20,run=lambda args,timeout:{"status":"timeout"})
    def test_the_time_of_a_job_ends(self):
        rows,_,said=self.job(20,seconds=50);self.assertEqual(rows,PLACES[:3]);self.assertIn("time of the job ends",said)

if __name__=="__main__":unittest.main()
