"""4.8, issue 66: what a cloud worker needs is known before a plan, and nothing is changed or created for it."""
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import fake_gcloud,test_v320
from reverseforge import __version__,artifacts,cloud,credentials,jobs

class Ready(test_v320.Cloud):
    def look(self,*a,**kw):return {c["id"]:c["state"] for c in cloud.ready(self.p,*a,**kw)["checks"]}
    def gc(self,**kw):d=fake_gcloud.load();d.update(kw);fake_gcloud.save(d)
    def test_without_a_click_nobody_is_asked(self):
        with patch.object(cloud,"newest",side_effect=AssertionError),patch.object(credentials,"get",lambda n:None):r=cloud.ready(self.p)
        self.assertEqual({c["id"]:c["state"] for c in r["checks"]},{"mode":"ok","drive":"missing","gcloud":"ok","login":"ok"});self.assertEqual([c[:3] for c in fake_gcloud.load()["calls"]],[["auth","list","--filter=status:ACTIVE"],["config","get-value","project"]]);self.assertIsNone(r["project"]);self.assertEqual(self.changed(),[])
    def test_what_google_says(self):
        self.gc(project="example-project")
        with patch.object(cloud,"newest",lambda:"c"*40),patch.object(credentials,"get",lambda n:"x"):
            r=cloud.ready(self.p,"example-project",ask=True);self.assertEqual((r["project"],{c["state"] for c in r["checks"]},[c["id"] for c in r["checks"]][-4:]),("example-project",{"ok"},["version","project","billing","rights"]));self.assertNotIn("someone@example.com",json.dumps(r))
            self.gc(billing=False,role="roles/editor");s=self.look("example-project",ask=True);self.assertEqual((s["billing"],s["rights"]),("missing","unknown"))
            d=fake_gcloud.load();d["faults"].append(["projects describe","The caller does not have permission for someone@example.com"]);fake_gcloud.save(d);r=cloud.ready(self.p,"example-project",ask=True);self.assertEqual([(c["id"],c["state"]) for c in r["checks"]][-1],("project","missing"));self.assertNotIn("someone@",json.dumps(r))
        self.assertEqual((self.changed(),cloud.ledger()["runs"]),([],[]))
    def test_missing_things(self):
        self.mode("local");self.gc(signed_in=False)
        with patch.object(cloud,"newest",side_effect=ValueError(f"The main branch has version 3.1.2 and this engine {__version__}")):s=self.look("example-project",ask=True)
        self.assertEqual((s["mode"],s["login"],s["version"]),("missing","missing","missing"));self.assertNotIn("project",s)
        with patch.object(cloud,"newest",side_effect=OSError("no network")):self.assertEqual(self.look(ask=True)["version"],"unknown")
        with patch.dict(os.environ,PATH=""):s=self.look();self.assertEqual(s["gcloud"],"missing");self.assertNotIn("login",s)
        for bad in ("x; rm -rf /","A",5):
            with self.assertRaises(ValueError):cloud.ready(self.p,bad)
    def test_which_tasks_fit(self):
        from PIL import Image
        (self.p/"inputs/a.png").parent.mkdir(exist_ok=True);Image.new("RGB",(8,8)).save(self.p/"inputs/a.png");i=artifacts.add(self.p,"inputs/a.png",authorized=True,origin="x",sensitivity="shareable")["id"];q=jobs.Queue(self.p);self.assertEqual(cloud.fitting(self.p)["waiting"],0)
        for kw in ({"class":"color"},{"class":"color","backend":"realesrgan","device":"gpu"}):q.submit(jobs.describe(self.p,"texture-upscale",[i],params=kw,mode="local"))
        r=cloud.fitting(self.p);self.assertEqual((r["waiting"],r["fit"],r["local"]),(2,1,1));self.assertIn("missing Python package torch",r["rows"][0]["why"])
        with self.assertRaises(ValueError):cloud.fitting(self.p,"a2-highgpu-1g")
    def test_prices_are_those_of_the_plan(self):
        r=cloud.ready(self.p);self.assertEqual(len(r["prices"]),24)
        for x in r["prices"]:self.assertEqual(x["usd"],self.plan(machine=x["machine"],hours=x["hours"])["estimate_usd"])
    def test_the_tools_are_those_of_the_setup(self):
        text=(HERE.parents[0]/"scripts/setup-worker.py").read_text(encoding="utf-8");self.assertIn("[textures,bc7,map]",text);self.assertIn("GHIDRA=",text);extras=(HERE.parents[0]/"pyproject.toml").read_text(encoding="utf-8")
        named={n.lower() for k in ("textures","bc7","map") for n in re.findall(r'"([A-Za-z]+)==',re.search(rf"^{k} = \[(.*)\]$",extras,re.M)[1])};self.assertEqual(named,set(cloud.CAN["packages"]));self.assertNotIn("--upscale",(HERE.parents[0]/"scripts/gcp-startup.sh").read_text(encoding="utf-8"))

if __name__=="__main__":unittest.main()
