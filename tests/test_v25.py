import json
import os
import shutil
import sqlite3
import sys
import unittest
import unittest.mock
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
import test_v24 as v24
from reverseforge import knowledge as k
from reverseforge.evidence import digest_bytes,load_packet,prepare
from reverseforge.projects import change,init,verify_artifacts
from reverseforge.proposals import validate
from reverseforge.session import init_session

SHA="ab"*32
def call(target,name="",kind="call"):return {"kind":kind,"site":"1","target":target,"target_name":name}
def function(name,address,code,calls=(),partial=False,status="ok"):return {"name":name,"address":address,"status":status,"pseudo_c":code,"xrefs":list(calls),"xref_partial":partial}
ROWS=[function("main","10","int main(void){ return parseHeader(1); }",[call("20","parseHeader"),call("99","puts"),{"kind":"unresolved_call","site":"2","target":None,"target_name":""}]),
      function("parseHeader","20",'int parseHeader(int param_1){ /* x */ return check_sum(param_1) ^ -0x12477ce0; }',[call("30","check_sum"),call("Stack[-0x8]",kind="data")]),
      function("check_sum","30",'int check_sum(int a){ puts("bad frame"); return step(a); }',[call("40","step"),call("40","step")]),
      function("step","40","int step(int a){ return a ? check_sum(a-1) : 7; }",[call("30","check_sum")]),
      function("broken","50","",status="error"),
      function("puts","60","int puts(char *s){ int i; i = (*(code *)PTR_puts_00104f98)(); return i; }",partial=True),
      function("unrelated","70","int unrelated(void){ return 0x1234; }")]

class Knowledge(v24.Android):
    def setUp(self):
        super().setUp();self.p=self.root/"project";init(self.p,"demo","Demo",authorized=True)
    def run_dir(self,name="one",rows=ROWS,project=None,sha=SHA,**meta):
        d=(project or self.p)/"runs"/name;d.mkdir(parents=True,exist_ok=True);raw="".join(json.dumps(r)+"\n" for r in rows).encode();(d/"functions.jsonl").write_bytes(raw)
        (d/"ghidra-run.json").write_text(json.dumps({"status":"ok","tool":"/home/someone/ghidra/analyzeHeadless","tool_version":"12.2","input":{"sha256":sha,"format":"ELF"},"functions_sha256":digest_bytes(raw),"limit_reached":False,**meta}));return d
    def add(self,*a,**kw):return k.add(self.p,self.run_dir(*a,**kw),authorized=True)
    def db(self,sha=SHA):return self.p/f"private/knowledge/{sha}.sqlite"
    def pack(self,**kw):return k.pack(self.p,authorized=True,**kw)
    def packet(self,r):return load_packet(self.p/r["packet"])

class IndexTests(Knowledge):
    def test_import_is_persistent_and_cached(self):
        r=self.add();self.assertEqual((r["status"],r["functions"],r["binary"]),("imported",7,SHA));before=self.db().read_bytes()
        self.assertEqual(k.add(self.p,self.p/"runs/one",authorized=True)["status"],"unchanged");self.assertEqual(len(k.overview(self.p)["runs"]),1);self.assertEqual(self.db().stat().st_mode&0o77,0)
        self.assertNotIn(b"/home/someone",before);shutil.rmtree(self.p/"private/knowledge");k.add(self.p,self.p/"runs/one",authorized=True)
        with k.closing(sqlite3.connect(self.db())) as a:first=list(a.iterdump())
        shutil.rmtree(self.p/"private/knowledge");k.add(self.p,self.p/"runs/one",authorized=True)
        with k.closing(sqlite3.connect(self.db())) as a:self.assertEqual(first,list(a.iterdump()))
    def test_other_settings_are_another_run(self):
        a=self.add();b=self.add("two",tool_version="12.3");self.assertNotEqual(a["run"],b["run"]);self.assertEqual(k.search(self.p,"step")["run"],b["run"]);self.assertEqual(k.search(self.p,"step",run=a["run"])["run"],a["run"])
        self.add("other",sha="cd"*32)
        with self.assertRaisesRegex(ValueError,"Several binaries"):k.search(self.p,"step")
        self.assertEqual(k.search(self.p,"step",binary="abab")["status"],"found")
    def test_projects_do_not_mix(self):
        self.add();other=self.root/"other";init(other,"other","Other",authorized=True);shutil.copytree(self.p/"private/knowledge",other/"private/knowledge")
        with self.assertRaisesRegex(ValueError,"different project"):k.search(other,"step")
        with self.assertRaisesRegex(ValueError,"different project"):k.add(other,self.run_dir(project=other),authorized=True)
        with self.assertRaisesRegex(ValueError,"inside this project"):k.add(self.p,other/"runs/one",authorized=True)
        with self.assertRaisesRegex(ValueError,"inside this project"):k.add(self.p,self.p/"runs/../../other/runs/one",authorized=True)
        (self.p/"runs/link").symlink_to(other/"runs/one")
        with self.assertRaisesRegex(ValueError,"Symlinks"):k.add(self.p,self.p/"runs/link",authorized=True)
        os.rename(self.db(),self.db("cd"*32))
        with self.assertRaisesRegex(ValueError,"different binary"):k.search(self.p,"step")
        with self.assertRaises(ValueError):k.add(self.p,self.p/"runs/one",authorized=False)
    def test_bad_runs_change_nothing(self):
        self.add();before=self.db().read_bytes()
        for i,(rows,meta) in enumerate((([ROWS[0],ROWS[0]],{}),([{"name":1}],{}),([function("a","1","x",[{"kind":"call"}])],{}),(ROWS,{"functions_sha256":"0"*64}),(ROWS,{"input":{}}),([],{}),(ROWS,{"types_sha256":"0"*64}))):
            d=self.run_dir(f"bad{i}",rows,**meta)
            with self.subTest(i),self.assertRaises((ValueError,OSError)):k.add(self.p,d,authorized=True)
        with unittest.mock.patch.object(k,"MAX_FUNCTIONS",3),self.assertRaisesRegex(ValueError,"cap"):self.add("many",tool_version="x")
        self.assertEqual(len(k.overview(self.p,verify=True)["runs"]),1);self.assertEqual(self.db().read_bytes(),before)
    def test_interrupted_import_is_rolled_back(self):
        self.add();real=k.words
        def fail(text):
            if "unrelated" in text:raise KeyboardInterrupt
            return real(text)
        with unittest.mock.patch.object(k,"words",fail),self.assertRaises(KeyboardInterrupt):self.add("two",tool_version="9")
        self.assertEqual(len(k.overview(self.p)["runs"]),1);self.assertEqual(self.add("two",tool_version="9")["status"],"imported")
    def test_damage_and_rebuild(self):
        self.add("z");b=self.add("a",tool_version="9");raw=self.db().read_bytes();self.assertEqual(k.search(self.p,"step")["run"],b["run"])
        r=k.rebuild(self.p,authorized=True);self.assertEqual((r["status"],len(r["runs"])),("rebuilt",2));self.assertEqual(k.search(self.p,"step")["run"],b["run"])
        for damaged in (b"not a database"*100,raw[:3000],b""):
            self.db().write_bytes(damaged)
            with self.assertRaisesRegex(ValueError,"knowledge-rebuild|Malformed|different"):k.search(self.p,"step")
            k.rebuild(self.p,authorized=True);self.assertEqual(k.search(self.p,"step")["status"],"found")
        with k.closing(sqlite3.connect(self.db())) as db:db.execute("UPDATE entries SET text='changed' WHERE id='F0004'");db.commit()
        with self.assertRaisesRegex(ValueError,"damaged"):k.show(self.p,"F0004")
        self.assertEqual(k.overview(self.p,verify=True)["status"],"stale")
        (self.p/"runs/a/functions.jsonl").write_text("{}");self.assertEqual(k.rebuild(self.p,authorized=True)["status"],"partial");shutil.rmtree(self.p/"runs/z")
        with self.assertRaisesRegex(ValueError,"kept"):k.rebuild(self.p,authorized=True)
        self.assertEqual(k.search(self.p,"step")["status"],"found");self.assertEqual([x.name for x in (self.p/"private").iterdir()],["knowledge"])

class QueryTests(Knowledge):
    def setUp(self):super().setUp();self.add()
    def names(self,text,**kw):return [r["name"] for r in k.search(self.p,text,**kw)["results"]]
    def test_search(self):
        self.assertEqual(self.names("check sum")[0],"check_sum");self.assertEqual(self.names("header"),["parseHeader","main"]);self.assertEqual(self.names("bad frame"),["check_sum"]);self.assertEqual(self.names("0xEDB88320"),["parseHeader"]);self.assertEqual(self.names("unrel"),["unrelated"])
        self.assertEqual(k.search(self.p,"nothing here")["status"],"no_match");self.assertEqual(k.search(self.p,"bad for frame")["total"],1)
        a=k.search(self.p,"sum",limit=1);b=k.search(self.p,"sum",limit=1,offset=a["next_offset"]);self.assertEqual((a["total"],len({a["results"][0]["id"],b["results"][0]["id"]})),(3,2));self.assertEqual(k.search(self.p,"bad frame")["results"][0]["line"][:14],"int check_sum(")
        for bad in ("","  ","param_1","x"*201):
            with self.assertRaises(ValueError):k.search(self.p,bad)
        self.assertEqual(k.search(self.p,"x' OR 1=1 --")["status"],"no_match")
    def test_show(self):
        r=k.show(self.p,"F0003");self.assertEqual(([c["name"] for c in r["calls"]],[c["name"] for c in r["callers"]],r["certainty"]),(["step"],["parseHeader","step"],"observed"))
        a=k.show(self.p,"F0002",max_chars=100) if len(ROWS[1]["pseudo_c"])>100 else k.show(self.p,"F0002");self.assertIn("parseHeader",a["text"]);self.assertEqual(k.show(self.p,"F0005")["certainty"],"unknown")
        with self.assertRaises(ValueError):k.show(self.p,"F9999")
    def test_neighbors_end_in_cycles(self):
        r=k.neighbors(self.p,"F0001",depth=8);self.assertEqual([(x["name"],x["distance"]) for x in r["functions"]],[("main",0),("parseHeader",1),("check_sum",2),("step",3)]);self.assertEqual((r["outside_export"],r["functions_with_unresolved_calls"],r["certainty"]),(["puts"],1,"inferred"))
        self.assertEqual([x["name"] for x in k.neighbors(self.p,"F0003",depth=1,direction="callers")["functions"]],["check_sum","parseHeader","step"]);self.assertTrue(k.neighbors(self.p,"F0001",depth=8,limit=2)["cut"])
        big=[function(f"f{i}",str(i),f"int f{i}(void)"+"{}",[call(str((i*7+j)%3000)) for j in range(5)]) for i in range(3000)];self.add("big",big,sha="ef"*32);self.assertEqual(len(k.neighbors(self.p,"F0001",depth=8,limit=1000,binary="efef")["functions"]),1000)

class PackTests(Knowledge):
    def setUp(self):super().setUp();self.add()
    def test_pack_reuses_evidence(self):
        r=self.pack(text="parse header",depth=1);p=self.packet(r);self.assertEqual([x["name"] for x in p["selected_functions"]],["parseHeader","check_sum"]);self.assertEqual([(x["name"],x["reason"]) for x in r["omitted"]],[("step","depth")]);self.assertTrue(p["partial"]);self.assertEqual(r["bytes"],(self.p/r["packet"]).stat().st_size)
        full=prepare(self.p/"runs/one",self.root/"full",authorized=True);same={x["evidence_id"]:x for x in full["selected_functions"]}
        for x in p["selected_functions"]:self.assertEqual({q:x[q] for q in ("name","address","pseudo_c","function_sha256")},{q:same[x["evidence_id"]][q] for q in ("name","address","pseudo_c","function_sha256")})
        self.assertEqual([x["kind"] for x in p["selected_functions"][0]["xrefs"]],["call"]);self.assertNotIn("selection",full);self.assertEqual(init_session(self.p/r["packet"],self.root/"s")["packet_id"],r["packet_id"])
        q=self.root/"q.json";claim=lambda i:q.write_text(json.dumps({"schema_version":1,"packet_id":p["packet_id"],"agent":"claude","files":[{"path":"a.c","content":"int x;"}],"claims":[{"id":"c","classification":"observed","statement":"s","evidence_ids":[i]}]}))
        claim("F0002");self.assertEqual(validate(self.p/r["packet"],q)["status"],"ready_for_human_review");claim("F0004");self.assertEqual(validate(self.p/r["packet"],q)["status"],"invalid")
    def test_cache(self):
        a=self.pack(ids=["F0002"]);path=self.p/a["packet"];stamp=path.stat().st_mtime_ns;b=self.pack(ids=["F0002"]);self.assertEqual((a["cached"],b["cached"],a["packet_id"],path.stat().st_mtime_ns),(False,True,b["packet_id"],stamp))
        self.assertEqual(self.pack(text="parseheader")["packet"],a["packet"])
        others=[self.pack(ids=["F0002"],**o)["packet"] for o in ({"depth":0},{"direction":"both"},{"max_bytes":5000},{"role":"review"})];self.assertEqual(len({a["packet"],*others}),5)
        path.write_text(path.read_text().replace("check_sum","check_xxx"))
        with self.assertRaisesRegex(ValueError,"damaged"):self.pack(ids=["F0002"])
        shutil.copyfile(self.p/others[0],path)
        with self.assertRaisesRegex(ValueError,"does not match"):self.pack(ids=["F0002"])
        shutil.rmtree(path.parent);self.assertEqual(self.pack(ids=["F0002"])["packet_id"],a["packet_id"]);self.assertFalse(list((self.p/"runs/packs").glob(".rf-*")))
    def test_index_cannot_change_evidence(self):
        with k.closing(sqlite3.connect(self.db())) as db:
            text="int parseHeader(void){ return 666; }";db.execute("UPDATE entries SET text=?,text_sha256=? WHERE id='F0002'",(text,digest_bytes(text.encode())));db.commit()
        self.assertNotIn("666",(self.p/self.pack(ids=["F0002"])["packet"]).read_text())
        f=self.p/"runs/one/functions.jsonl";f.write_text(f.read_text().replace("0x1234","0x9999"))
        with self.assertRaises(ValueError):self.pack(ids=["F0007"])
        self.run_dir("one",ROWS[:3])
        with self.assertRaisesRegex(ValueError,"changed"):self.pack(ids=["F0007"])
    def test_size_limit(self):
        rows=[function(f"f{i}",str(i),f"int f{i}(void)"+"{ é"+"x"*900+"}",[call(str(i+1))]) for i in range(1,40)];self.add("wide",rows,sha="ef"*32);last=None
        for limit in (4000,9000,20000):
            r=self.pack(ids=["F0001"],depth=8,max_bytes=limit,binary="efef");self.assertLessEqual(r["bytes"],limit);p=self.packet(r);got=len(p["selected_functions"]);self.assertGreater(got,last or 0);last=got
            self.assertTrue(p["partial"]);self.assertEqual({x["evidence_id"] for x in p["selected_functions"]}&{x["id"] for x in p["selection"]["omitted"]},set());self.assertEqual(got+r["omitted_total"],10);self.assertFalse(any(x["truncated"] for x in p["selected_functions"]))
        self.add("long",[function("one","1","int one(void){"+"é\n\""*9000+"}")],sha="12"*32);r=self.pack(ids=["F0001"],max_bytes=4000,binary="1212");self.assertLessEqual(r["bytes"],4000);self.assertTrue(r["functions"][0]["truncated"]);self.assertGreater(r["bytes"],3800)
    def test_stubs_failures_and_requests(self):
        self.assertTrue(k.is_stub(ROWS[5]["pseudo_c"]));self.assertFalse(any(k.is_stub(r["pseudo_c"]) for r in ROWS[:4]))
        rows=[function("a","1","int a(){ b(); puts(); }",[call("50"),call("60")]),*ROWS[4:6]];self.add("s",rows,sha="ef"*32);self.assertEqual({(x["name"],x["reason"]) for x in self.pack(ids=["F0001"],binary="efef")["omitted"]},{("broken","no_code"),("puts","library_stub")})
        self.assertEqual(self.pack(text="nothing here",binary="efef")["status"],"no_match")
        for bad in ({},{"ids":["F0001"],"text":"x"},{"ids":["F0005"]},{"ids":["F0999"]},{"ids":["F0001"],"max_bytes":10},{"ids":["F0001"],"depth":99},{"ids":["F0001"],"role":"x"}):
            with self.subTest(bad),self.assertRaises(ValueError):self.pack(**{"binary":SHA,**bad})
    def test_android_run(self):
        v24.Android.packet(self);shutil.copytree(self.root/"run",self.p/"runs/apk");r=k.add(self.p,self.p/"runs/apk",authorized=True);self.assertGreater(r["facts"],2);b=r["binary"][:8]
        self.assertEqual(k.search(self.p,"INTERNET",kind="fact",binary=b)["total"],1);self.assertEqual(k.show(self.p,"F0001",binary=b)["references"],"missing")
        p=load_packet(self.p/self.pack(text="example",binary=b)["packet"]);self.assertEqual(p["android"][0]["fact"],"identity")
    def test_cli_and_ledger(self):
        c=v19.cli;self.assertEqual(c("knowledge-import",self.p,self.p/"runs/one","--authorized")[0],0);self.assertEqual(c("knowledge-search",self.p,"step")[0],0);self.assertEqual(c("knowledge-search",self.p,"zzz")[0],1);self.assertEqual(c("knowledge-show",self.p,"F0001")[0],0);self.assertEqual(c("knowledge-neighbors",self.p,"F0001")[0],0);self.assertEqual(c("knowledge-status",self.p,"--verify")[0],0);self.assertEqual(c("knowledge-rebuild",self.p,"--authorized")[0],0)
        code,out=c("knowledge-pack",self.p,"--search","step","--authorized")[:2];self.assertEqual(code,0);path=(out if isinstance(out,dict) else json.loads(out))["packet"]
        s=change(self.p,k.ledger(self.p)["project_id"],0,"t","add","human","Study");s=change(self.p,s["project_id"],1,"t","claim","claude","Mine");change(self.p,s["project_id"],2,"t","attach","claude","Pack",artifact=path);self.assertEqual(verify_artifacts(self.p)["artifacts"][0]["status"],"match")

if __name__=="__main__":unittest.main()
