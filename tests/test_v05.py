import json
import tempfile
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from reverseforge.projects import init, status, change, history

class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.a = Path(self.tmp.name) / "a"
        self.b = Path(self.tmp.name) / "b"
        self.id = init(self.a,"project-a","Original fixture A",authorized=True)["project_id"]
    def do(self, task, action, actor, note="Original fixture metadata", **kw):
        return change(self.a,self.id,status(self.a)["revision"],task,action,actor,note,**kw)
    def add(self, task="demo", **kw):
        return self.do(task,"add","human",**kw)
    def test_isolated(self):
        b=init(self.b,"project-b","Original fixture B",authorized=True)
        self.add()
        self.assertEqual(status(self.b)["tasks"],[])
        self.assertNotEqual(b["project_id"],self.id)
        with self.assertRaises(ValueError):
            change(self.b,self.id,0,"demo","add","human","wrong project")
        self.assertTrue((self.a/"private").is_dir())
        self.assertIn("private/",(self.a/".gitignore").read_text())
    def test_authorization_and_no_overwrite(self):
        with self.assertRaises(ValueError):init(self.b,"b","B",authorized=False)
        self.assertFalse(self.b.exists())
        with self.assertRaises(FileExistsError):init(self.a,"a","A",authorized=True)
    def test_lifecycle(self):
        self.add()
        self.do("demo","claim","gpt")
        self.do("demo","submit","gpt","Fixture tests passed; commit abc")
        self.do("demo","review-changes","claude","Fix fixture edge case")
        self.do("demo","submit","gpt","Revised fixture")
        self.do("demo","review-pass","gemini")
        self.do("demo","approve","human")
        self.assertEqual(status(self.a)["counts"]["done"],1)
        self.assertEqual(len(history(self.a)["events"]),7)
    def test_stale_claim(self):
        self.add()
        rev=status(self.a)["revision"]
        self.do("demo","claim","gpt")
        with self.assertRaises(ValueError):change(self.a,self.id,rev,"demo","claim","claude","late")
        with self.assertRaises(ValueError):self.do("demo","claim","claude")
    def test_parallel_local_claim(self):
        self.add()
        rev=status(self.a)["revision"]
        def claim(actor):
            try:change(self.a,self.id,rev,"demo","claim",actor,"claim");return True
            except ValueError:return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(claim,["gpt","claude"])),1)
    def test_independent_review_and_approval(self):
        self.add();self.do("demo","claim","gpt");self.do("demo","submit","gpt")
        with self.assertRaises(ValueError):self.do("demo","review-pass","gpt")
        with self.assertRaises(ValueError):self.do("demo","approve","human")
        self.do("demo","review-pass","claude")
        with self.assertRaises(ValueError):self.do("demo","approve","gemini")
    def test_revision_cap(self):
        self.add();self.do("demo","claim","gpt")
        for _ in range(3):
            self.do("demo","submit","gpt");self.do("demo","review-changes","claude")
        self.assertEqual(status(self.a)["counts"]["blocked"],1)
        with self.assertRaises(ValueError):self.do("demo","submit","gpt")
    def test_dependencies_priority(self):
        self.add("one",priority=5)
        self.add("two",priority=1,depends=["one"])
        self.add("three",priority=2)
        self.assertEqual(status(self.a)["next_available"],["three","one"])
        with self.assertRaises(ValueError):self.do("two","claim","gpt")
        self.do("one","claim","gpt");self.do("one","submit","gpt")
        self.do("one","review-pass","gemini");self.do("one","approve","human")
        self.assertEqual(status(self.a)["next_available"],["two","three"])
    def test_release(self):
        self.add();self.do("demo","claim","gpt")
        with self.assertRaises(ValueError):self.do("demo","release","claude")
        self.do("demo","release","human");self.do("demo","claim","gemini")
        self.assertEqual(status(self.a)["tasks"][0]["owner"],"gemini")
    def test_invalid_history(self):
        self.add();p=self.a/"project.json";doc=json.loads(p.read_text())
        doc["events"][0]["project_id"]="0"*32;p.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):status(self.a)
    def test_invalid_input(self):
        with self.assertRaises(ValueError):self.add("../escape")
        with self.assertRaises(ValueError):self.add("x",priority=0)
        with self.assertRaises(ValueError):self.add("x",depends=["missing"])
        self.assertEqual(status(self.a)["revision"],0)

    def test_cli_roundtrip(self):
        def cli(*args):
            p=subprocess.run([sys.executable,"-m","reverseforge.cli",*map(str,args)],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr)
            return json.loads(p.stdout)
        created=cli("project-init",self.b,"--slug","b","--title","Original fixture B","--authorized")
        cli("project-task",self.b,"sample","add","--actor","human","--project-id",created["project_id"],"--revision","0","--note","Fixture")
        self.assertEqual(cli("project-status",self.b)["next_available"],["sample"])
        self.assertEqual(len(cli("project-history",self.b)["events"]),1)
