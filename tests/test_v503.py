"""The original app inside a project: from notes about an APK to files for a build. The APK is our own; no SDK is needed here."""
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from reverseforge import android_app as m
from reverseforge import android_apk,artifacts,flow,guide,jobs,knowledge,outline,projects,worker
from tests.test_v24 import DEX,EXAMPLE,app,axml

PILOT=json.loads((EXAMPLE/"spec.json").read_text(encoding="utf-8"));LOGIC=(EXAMPLE/"Logic.kt").read_text(encoding="utf-8")
def apk(p,**kw):
    with zipfile.ZipFile(p,"w") as z:z.writestr("AndroidManifest.xml",axml(app(**kw)));z.writestr("classes.dex",DEX)
    return p
class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()/"p";projects.init(self.root,"alvo","Alvo",authorized=True)
    def put(self,name="a.apk",**kw):apk(self.root/"inputs"/name,**kw);return self.add(name)
    def add(self,name):return artifacts.add(self.root,f"inputs/{name}",authorized=True,origin="own test file")["id"]
    def noted(self,kinds=("observed","hypothesis")):
        a=self.put();run=self.root/"runs/map";outline.write(self.root/"inputs/a.apk",run);knowledge.add(self.root,run,authorized=True);e=next(x["id"] for x in knowledge.browse(self.root)["results"] if x["name"]=="org.example.app.a")
        for k in kinds:guide.note(self.root,k,f"It converts a distance, {k}",e)
        return a
    def draft(self,**kw):return m.begin(self.root,self.noted(**kw),"Mochila Fácil","org.reverseforge.pilot.hikedesk",authorized=True)
    def functions(self,text="As pedidas:\n```json\n%s\n```\nFim"):
        f=json.loads(json.dumps(PILOT["functions"]));[x.update(requirements=["R1"]) for x in f[:2]];f[2]["requirements"]=["R3"];return text%json.dumps({"requirements":[PILOT["requirements"][2]],"functions":f})

class SplitTests(Base):
    def test_the_apks_inside_become_files_and_the_base_is_named(self):
        with zipfile.ZipFile(self.root/"inputs/jogo.apks","w") as z:
            z.write(apk(self.root/"x.apk"),"splits/base-master.apk");z.write(apk(self.root/"y.apk",split="config.arm64_v8a"),"splits/base-arm64_v8a.apk");z.writestr("toc.pb",b"x");z.writestr("splits/BASE-master.apk",(self.root/"y.apk").read_bytes())
        r=m.unpack(self.root,self.add("jogo.apks"),authorized=True);self.assertEqual(3,len(r["files"]));self.assertEqual(["read"],[x["status"] for x in r["files"] if x["id"]==r["base"]]);self.assertEqual({"read","split_only"},{x["status"] for x in r["files"]});self.assertEqual((self.root/"x.apk").read_bytes(),next(self.root/r["folder"]/x["name"] for x in r["files"] if x["base"]).read_bytes())
        self.assertEqual(3,len({x["name"].casefold() for x in r["files"]}));self.assertNotEqual(r["folder"],m.unpack(self.root,self.add("jogo.apks"),authorized=True)["folder"])
    def test_a_single_apk_is_not_unpacked_and_a_damaged_one_leaves_nothing(self):
        with self.assertRaises(ValueError):m.unpack(self.root,self.put(),authorized=True)
        p=self.root/"inputs/mau.apks"
        with zipfile.ZipFile(p,"w",zipfile.ZIP_DEFLATED) as z:z.writestr("base.apk",bytes(5000)+b"end")
        raw=bytearray(p.read_bytes());raw[45]^=255;p.write_bytes(raw);a=self.add("mau.apks")
        with self.assertRaises(ValueError):m.unpack(self.root,a,authorized=True)
        self.assertFalse((self.root/"inputs/mau-apks").exists())

class DraftTests(Base):
    def test_notes_become_requirements_and_guesses_do_not(self):
        r=self.draft();q=r["spec"]["requirements"];self.assertEqual(1,len(q));self.assertEqual(("observed",["F0001"]),(q[0]["classification"],q[0]["evidence_ids"]));self.assertEqual("org.example.app.a",r["evidence"][0]["name"]);self.assertEqual("mochila-facil",r["slug"]);self.assertEqual(["Use 1–30 functions"],r["problems"]);self.assertFalse(r["ready"])
        self.assertEqual([("mochila-facil",False)],[(x["slug"],x["ready"]) for x in m.listing(self.root)])
    def test_a_draft_needs_a_note_a_name_and_its_own_package(self):
        a=self.put()
        for title,package,word in (("Um","a.b.c","at least one"),("???","a.b.c","letters")):
            with self.assertRaisesRegex(ValueError,word):m.begin(self.root,a,title,package,authorized=True)
        self.assertEqual([],m.listing(self.root))
    def test_the_package_of_the_analyzed_app_is_refused(self):
        a=self.noted()
        for package in ("org.example.app","semponto","Com.Maiuscula"):
            with self.assertRaises(ValueError):m.begin(self.root,a,"Um",package,authorized=True)
        self.assertEqual([],m.listing(self.root))
    def test_an_answer_of_an_agent_completes_it_and_cannot_change_a_note(self):
        r=self.draft();s=r["slug"];t=m.ask(self.root,s,"functions");self.assertIn("It converts a distance, observed",t);self.assertNotIn("hypothesis",t)
        with self.assertRaisesRegex(ValueError,"Finish"):m.ask(self.root,s,"logic")
        bad=json.dumps({"requirements":[{"id":"R1","statement":"other","classification":"original","evidence_ids":[]}],"functions":[]});self.assertEqual("It converts a distance, observed",m.take(self.root,s,bad)["spec"]["requirements"][0]["statement"])
        with self.assertRaisesRegex(ValueError,"original"):m.take(self.root,s,json.dumps({"requirements":[{"id":"R9","statement":"x","classification":"observed","evidence_ids":["F0001"]}],"functions":[]}))
        r=m.take(self.root,s,self.functions());self.assertTrue(r["ready"],r["problems"]);self.assertFalse(r["complete"]);t=m.ask(self.root,s,"logic");self.assertIn("fun hikeMinutes(distance: Double, climb: Int): Int",t);self.assertNotIn("org.example.app",t);self.assertNotIn("Landroid",t)
        with self.assertRaisesRegex(ValueError,"Logic.kt first"):m.freeze(self.root,s,authorized=True)
        r=m.take(self.root,s,"```kotlin\npackage other\nobject Logic {}\n```");self.assertIn("needs 'package",r["logic_problem"]);r=m.take(self.root,s,"Pronto:\n```kotlin\n"+LOGIC+"```");self.assertTrue(r["complete"])
    def test_strange_answers_leave_the_draft_usable(self):
        s=self.draft()["slug"];before=m.show(self.root,s)
        for t in ("nothing here","```json\n[1]\n```",'{"functions":3}',"```json\n{\n```"):
            with self.assertRaises(ValueError):m.take(self.root,s,t)
        self.assertEqual(before,m.show(self.root,s))
        for part in ({"functions":[None]},{"functions":[{"name":"a"}]},{"functions":[{"name":"a","title":"A","requirements":[{}],"params":[[]],"returns":[],"cases":{}}]},{"requirements":[{"id":[]}]},{"app":{}},{"requirements":[{"id":"R1","statement":"x","classification":[],"evidence_ids":[{}]}]}):
            try:m.save(self.root,s,part)
            except ValueError:pass
            self.assertIn("problems",m.show(self.root,s));m.save(self.root,s,{k:before["spec"][k] for k in ("app","requirements","functions")})
        for part in ({},{"packet_id":"x"},{"functions":{}},{"logic":3}):
            with self.assertRaises(ValueError):m.save(self.root,s,part)
    def test_the_project_and_the_files_for_a_build(self):
        s=self.draft()["slug"];m.take(self.root,s,self.functions());r=m.project(self.root,s,authorized=True);self.assertEqual("written",r["status"]);self.assertIn("TODO",next((self.root/r["folder"]).rglob("Logic.kt")).read_text(encoding="utf-8"))
        m.take(self.root,s,"```kotlin\n"+LOGIC+"```");two=m.project(self.root,s,authorized=True);self.assertNotEqual(r["folder"],two["folder"]);self.assertIn("KM_PER_MILE",next((self.root/two["folder"]).rglob("Logic.kt")).read_text(encoding="utf-8"))
        a=m.freeze(self.root,s,authorized=True);self.assertEqual(a,m.freeze(self.root,s,authorized=True))
        with self.assertRaisesRegex(ValueError,"Confirm this first"):jobs.describe(self.root,"android-build",a["files"],mode="local")
        j=jobs.describe(self.root,"android-build",a["files"],params={"trusted":True},mode="local");self.assertEqual({"jdk17","gradle","android-sdk"},set(j["needs"]["tools"]))
        m.save(self.root,s,{"logic":LOGIC+"\n// more\n"});b=m.freeze(self.root,s,authorized=True);self.assertNotEqual(a["folder"],b["folder"]);self.assertEqual(LOGIC.strip(),(self.root/a["folder"]/"Logic.kt").read_text(encoding="utf-8").strip())
    def test_the_build_job_tells_what_failed(self):
        s=self.draft()["slug"];m.take(self.root,s,self.functions());m.take(self.root,s,"```kotlin\n"+LOGIC+"```");f=m.freeze(self.root,s,authorized=True)["folder"];inputs=[(self.root/f/n,n) for n in ("spec.json","packet.json","Logic.kt")]
        for status,word in (("dependencies_unavailable","libraries"),("tests_failed","toMilesCase0"),("build_failed","reported an error")):
            out=self.root/"runs"/status;out.mkdir()
            with patch("reverseforge.android_build.build",return_value={"status":status,"tests":{"failed":[{"name":"toMilesCase0"}],"passed":[]},"log_tail":"x"}),self.assertRaisesRegex(ValueError,word):m.make(inputs,out,None,sdk=self.root,seconds=100)
            self.assertTrue((out/"project/spec.json").is_file())
    def test_the_job_process_finds_an_sdk_in_another_folder(self):
        """The real queue, worker and job process: only the variables of a fixed list reach a job. The SDK here is an empty one, so the job must get as far as asking for its platform."""
        s=self.draft()["slug"];m.take(self.root,s,self.functions());m.take(self.root,s,"```kotlin\n"+LOGIC+"```");files=m.freeze(self.root,s,authorized=True)["files"];sdk=self.root.parent/"sdk";(sdk/"cmdline-tools").mkdir(parents=True);tools=self.root.parent/"bin";tools.mkdir()
        for n in ("java","gradle"):p=tools/(n+(".cmd" if os.name=="nt" else ""));p.write_text("@exit /b 0\n" if os.name=="nt" else "#!/bin/sh\nexit 0\n",encoding="utf-8");p.chmod(0o755)
        with patch.dict(os.environ,{"ANDROID_HOME":str(sdk),"PATH":str(tools)+os.pathsep+os.environ["PATH"]}):
            j=flow.start(self.root,"android-build",files,params={"trusted":True},authorized=True);worker.work(self.root,location="local",authorized=True,max_jobs=1,keep_free=1)
        row=next(x for x in jobs.Queue(self.root).list() if x["job_id"]==j["job_id"]);self.assertEqual("failed",row["state"],row);self.assertIn("Android platform",json.dumps(row))
        with self.assertRaisesRegex(ValueError,"ANDROID_HOME"):m.make([],None,None,sdk=None,seconds=100)

if __name__=="__main__":unittest.main()
