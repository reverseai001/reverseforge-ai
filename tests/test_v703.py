"""v7.0.3: the results of a project in groups, with what each file is and where it came from."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v360
from reverseforge import filecare,packages as pk
from reverseforge.studio import METHODS,Service,answer

class Groups(test_v360.Data):
    def setUp(self):
        super().setUp();up=lambda n:self.queue("texture-upscale",[self.wall],**{"class":"color"},scale=n,backend="lanczos",format="png")
        self.two=up(2);self.four=up(4);self.look=self.queue("inspect",[self.tool_]);self.work()
        for n,j in enumerate((self.two,self.four,self.look)):p=self.root/f"runs/jobs/{j}/job.json";os.utime(p,(1000+n,1000+n))
    def test_one_group_for_each_job(self):
        r=pk.groups(self.root);self.assertEqual([g["key"] for g in r["groups"]],[self.look,self.four,self.two]);self.assertEqual((r["total"],r["files"],r["all"],r["types"],r["uses"]),(3,3,3,{"texture-upscale":2,"inspect":1},{"ready":2,"report":1}))
        g=r["groups"][1];self.assertEqual((g["type"],g["params"]["backend"],g["params"]["scale"],g["count"],g["uses"],g["jobs"],g["sources"]),("texture-upscale","lanczos",4,1,{"ready":1},[self.four],1));self.assertEqual(g["bytes"],g["files"][0]["size"])
        self.assertEqual([(g["files"][0]["use"],g["files"][0]["what"]) for g in r["groups"][:2]],[("report","report"),("ready",None)]);self.assertEqual({f["path"] for g in r["groups"] for f in g["files"]},{f["path"] for f in pk.results(self.root)["files"]})
    def test_all_results_of_one_file_together(self):
        r=pk.groups(self.root,by="source");self.assertEqual([(g["key"],g["count"],set(g["jobs"])) for g in r["groups"]],[(self.tool_,1,{self.look}),(self.wall,2,{self.two,self.four})]);g=r["groups"][1];self.assertIsNone(g["type"]);self.assertEqual(g["name"],next(x["path"] for x in self.items() if x["id"]==self.wall).rsplit("/",1)[-1])
        one=pk.groups(self.root,by="source",few=1)["groups"][1];self.assertEqual((one["count"],len(one["files"])),(2,1));self.assertEqual(len(pk.groups(self.root,by="source",few=1,group=self.wall)["groups"][0]["files"]),2)
    def test_filters_order_and_pages(self):
        keys=lambda **k:[g["key"] for g in pk.groups(self.root,**k)["groups"]];r=pk.groups(self.root,type="inspect");self.assertEqual((r["total"],r["types"]["texture-upscale"]),(1,2));self.assertEqual(keys(use="ready"),[self.four,self.two]);self.assertEqual(keys(sort="old"),[self.two,self.four,self.look]);self.assertEqual(keys(limit=1,offset=1),[self.four])
        self.assertEqual(keys(text=self.two[2:9]),[self.two]);self.assertEqual(keys(text="no such thing"),[]);name=pk.groups(self.root,by="source")["groups"][1]["name"];self.assertEqual(keys(text=name.upper()),[self.four,self.two]);self.assertEqual(pk.groups(self.root,group="J-"+"0"*24)["groups"],[]);self.assertRaises(ValueError,pk.groups,self.root,by="x")
    def items(self):return filecare._load(self.root)["items"]
    def test_what_a_file_is(self):
        for t,p,w in (("decompile","functions.jsonl",("report","functions")),("decompile","types.jsonl",("report","types")),("decompile","ghidra-run.json",("record","run")),("source","src/A.cs",("report",None)),("texture-set","files/a/b.dds",("ready",None)),("texture-set","summary.json",("record","summary")),("compile","Mod.dll",("ready",None)),("compile","build.json",("record","build")),("android-build","notes.json",("record",None))):
            with self.subTest(p):self.assertEqual(filecare.what(t,p),w)
        self.assertIsNone(filecare.origin(self.root,"inputs/a.png"));self.assertIsNone(filecare.origin(self.root,"runs/jobs/J-"+"0"*24+"/job.json"));o=filecare.origin(self.root,f"runs/jobs/{self.look}/job.json");self.assertEqual((o["job"],o["type"],o["use"],o["what"],o["inputs"]),(self.look,"inspect","record","job",1));self.assertTrue(o["of"])
        (self.root/f"runs/jobs/{self.look}/job.json").write_text("{",encoding="utf-8",newline="\n");self.assertIsNone(filecare.origin(self.root,f"runs/jobs/{self.look}/job.json"));self.assertEqual(pk.groups(self.root)["damaged"],[self.look])
    def test_through_the_window(self):
        with patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"h")}):
            s=Service();self.addCleanup(s.close);pid=s.project_open(str(self.root))["id"];call=lambda m,**p:answer(s,json.dumps({"id":1,"method":m,"params":{"project":pid,**p}}))
            self.assertFalse(METHODS["results.groups"].changes);self.assertEqual(call("results.groups",by="source",sort="name",text="a")["result"]["all"],3);self.assertEqual(call("results.groups",group="../x")["error"]["code"],"invalid");self.assertEqual({f["made"]["use"] for f in call("files.list")["result"]["files"] if f["made"]}|{"ready"},{"ready","report","record"})
for name in [n for n in dir(test_v360.Data) if n.startswith("test_")]:setattr(Groups,name,None)  # they ran in test_v360
del name

if __name__=="__main__":unittest.main()
