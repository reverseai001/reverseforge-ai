import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v301 as v301
from reverseforge import artifacts,flow,jobs,mcp_server as m

class McpJobTests(v301.McpTests):
    def setUp(self):
        super().setUp();src=self.root/"tool.bin";src.write_bytes(b"MZ"+bytes(300));self.file=artifacts.bring(self.p,src,authorized=True)["id"]
    def submit(self,**a):return self.tool("job_submit",**{"project":self.id,"type":"inspect","files":[self.file],**a})
    def names(self):return [t["name"] for t in self.ask("tools/list")["result"]["tools"]]

    def test_reading_does_not_allow_jobs(self):
        self.g.allow(self.p,authorized=True);self.assertNotIn("job_submit",self.names())
        for name,a in (("files",{}),("jobs",{}),("job_submit",{"type":"inspect","files":[self.file]})):self.assertIn("not allowed jobs",self.tool(name,project=self.id,**a))
        self.assertFalse((self.p/jobs.QUEUE).exists())
        with self.assertRaisesRegex(ValueError,"Unknown job type"):self.g.allow(self.p,types=["shell"],authorized=True)
    def test_only_the_allowed_type(self):
        self.g.allow(self.p,types=["texture-upscale"],authorized=True);self.assertEqual(self.tool("projects")["projects"][0]["job_types"],["texture-upscale"]);self.assertIn("allows here only: texture-upscale",self.submit());self.assertIn("allows here only",self.submit(type="shell"));self.assertFalse((self.p/jobs.QUEUE).exists())
        tool=next(t for t in self.ask("tools/list")["result"]["tools"] if t["name"]=="job_submit");self.assertFalse(tool["annotations"]["readOnlyHint"])
        self.g.allow(self.p,types=["inspect"],authorized=True);self.assertEqual(self.submit()["status"],"queued");self.g.allow(self.p,authorized=True);self.assertIn("not allowed jobs",self.submit())
    def test_a_job_from_an_agent_is_finished_by_a_worker(self):
        self.g.allow(self.p,types=["inspect"],authorized=True);f=self.tool("files",project=self.id)["files"];self.assertEqual([(x["id"],"tool.bin" in x["name"]) for x in f],[(self.file,True)]);r=self.submit();self.assertEqual((r["status"],self.submit()["status"]),("queued","unchanged"))
        self.assertEqual(self.tool("jobs",project=self.id)["jobs"],[{"job_id":r["job_id"],"type":"inspect","state":"queued"}]);flow.here(self.p,authorized=True,keep_free=0,log=lambda _:None)
        d=self.tool("jobs",project=self.id,job=r["job_id"]);self.assertEqual((d["job"]["state"],d["files"]),("done",[self.file]));self.assertIn("No such job",self.tool("jobs",project=self.id,job="J-"+"0"*24))
    def test_what_is_refused(self):
        self.g.allow(self.p,types=["inspect","texture-upscale"],authorized=True)
        for a in ({"files":[]},{"files":["../x"]},{"files":["A-"+"0"*16]},{"files":self.file},{"params":{"command":"ls"}},{"params":"x"},{"params":{"a":"b"*5000}},{"limits":{"seconds":1}},{"priority":1},{"mode":"cloud"},{"type":"texture-upscale","params":{"class":"color"}}):
            with self.subTest(a):self.assertTrue(self.submit(**a).startswith("Error: "))
        self.assertEqual(self.tool("jobs",project=self.id)["total"],0)
        with patch.object(m,"MAX_WAITING",0):self.assertIn("waiting already",self.submit())
    def test_never_the_cloud(self):
        self.g.allow(self.p,types=["inspect"],authorized=True)
        with patch.object(flow,"settings",return_value={"mode":"cloud"}):self.assertIn("Only the owner",self.submit())
        with patch.object(flow,"settings",return_value={"mode":"hybrid","share_private":True,"store":"gdrive:"}),patch.object(flow,"save",side_effect=AssertionError("uploaded")):r=self.submit()
        self.assertEqual(jobs.Queue(self.p).show(r["job_id"])["mode"],"local")
    def test_answers_name_no_folder(self):
        self.g.allow(self.p,types=["inspect"],authorized=True);r=self.submit();text=json.dumps([self.tool("files",project=self.id),r,self.tool("jobs",project=self.id),self.tool("jobs",project=self.id,job=r["job_id"])]);self.assertNotIn(self.root.name,text)

for name in [n for n in dir(v301.McpTests) if n.startswith("test_")]:  # they already ran in test_v301
    if name not in McpJobTests.__dict__:setattr(McpJobTests,name,None)
del name

if __name__=="__main__":unittest.main()
