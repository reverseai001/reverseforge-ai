"""v3.6.0: what agents can read about a project itself. The agents are stand-ins; the server, the queue and the results are real."""
import hashlib
import importlib.util
import io
import json
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v311
from reverseforge import artifacts,cli,filecare,flow,jobs,mcp_server as m,projects,projectview as view

PICTURES=all(importlib.util.find_spec(x) for x in ("PIL","numpy"))
def png(w,h,seed=0):
    import zlib
    part=lambda k,d:struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d));return b"\x89PNG\r\n\x1a\n"+part(b"IHDR",struct.pack(">IIBBBBB",w,h,8,6,0,0,0))+part(b"IDAT",zlib.compress(b"".join(b"\0"+bytes([seed,x%256,y%256,255][i] for x in range(w) for i in range(4)) for y in range(h))))+part(b"IEND",b"")

class Data(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.root=self.base/"lab";self.id=projects.init(self.root,"lab","Lab",authorized=True)["project_id"]
        self.g=m.Grants(self.base/"home");self.s=m.Session(self.g);self.wall=self.bring("parede.png",png(16,8));self.tool_=self.bring("tool.bin",b"MZ"+bytes(300))
    def bring(self,name,raw):p=self.base/name;p.write_bytes(raw);return artifacts.bring(self.root,p,authorized=True)["id"]
    def only(self):self.s=m.Session(m.Grants(self.base/"home",self.id))
    def rpc(self,method,**p):return self.s.answer(json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":{**p,"_meta":{m.VERSION_KEY:m.MODERN}}}).encode())["result"]
    def names(self):return [t["name"] for t in self.rpc("tools/list")["tools"]]
    def ask(self,name,**a):
        r=self.rpc("tools/call",name=name,arguments=a);t=r["content"][0]["text"];return t if r["isError"] else json.loads(t)
    def queue(self,kind,ids,**params):return jobs.Queue(self.root).submit(jobs.describe(self.root,kind,ids,params=params or None,mode="local"))["job_id"]
    def work(self):return flow.here(self.root,authorized=True,keep_free=0,log=lambda _:None)
    def tree(self):return {str(p.relative_to(self.base)):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.base.rglob("*") if p.is_file()}

    # -- permission
    def test_each_permission_is_its_own(self):
        self.g.allow(self.root,authorized=True)
        for t,a in (("state",{}),("files",{"file":self.wall}),("jobs",{}),("results",{}),("log",{"job":"J-"+"0"*24}),("workers",{})):self.assertIn("has not allowed",self.ask(t,project="lab",**a) if t!="jobs" else self.ask(t,project="lab"),t)
        self.assertFalse({"state","files","jobs","results","log","workers"}&set(self.names()))
        self.g.allow(self.root,index=False,data=True,authorized=True);self.assertEqual(self.ask("state",project="lab")["files"]["count"],2);self.assertIn("has not allowed the index",self.ask("search",project="lab",text="a"));self.assertIn("has not allowed jobs",self.ask("job_submit",project="lab",type="inspect",files=[self.tool_]))
        self.g.allow(self.root,types=["inspect"],authorized=True);self.assertEqual({k for f in self.ask("files",project="lab")["files"] for k in f},{"id","name","size","origin"});self.assertIn("only the list",self.ask("files",project="lab",file=self.wall));self.assertIn("has not allowed the data",self.ask("results",project="lab"))
        self.g.deny(self.id);self.assertIn("has not allowed it",self.ask("state",project="lab"))
        with self.assertRaisesRegex(ValueError,"or both"):self.g.allow(self.root,index=False,authorized=True)
        with self.assertRaisesRegex(ValueError,"files list, jobs"):self.g.allow(self.root,data=True,authorized=False)
    def test_a_project_never_sees_another_one(self):
        other=self.base/"other";oid=projects.init(other,"other","Other",authorized=True)["project_id"];p=self.base/"secret.png";p.write_bytes(png(4,4,9));sid=artifacts.bring(other,p,authorized=True)["id"];oj=jobs.Queue(other).submit(jobs.describe(other,"inspect",[sid],mode="local"))["job_id"]
        self.g.allow(self.root,data=True,authorized=True);self.assertIn("No such project",self.ask("state",project="other"));self.g.allow(other,data=True,authorized=True);self.only()
        for t,a in (("state",{}),("files",{}),("jobs",{}),("jobs",{"job":oj}),("log",{"job":oj}),("results",{"job":oj}),("files",{"file":sid})):self.assertNotIn("secret",json.dumps(self.ask(t,**a)))
        for name in ("other",oid,str(other)):self.assertIn("No such project",self.ask("files",project=name))
        (self.root/"private/queue.db").write_bytes((other/"private/queue.db").read_bytes());self.assertIn("different project",self.ask("jobs"))
    def test_paths_are_never_taken(self):
        self.g.allow(self.root,data=True,authorized=True);self.only()
        for a in ({"file":"../x"},{"file":"A-"+"0"*16},{"job":"J-1/../.."},{"path":"/etc"},{"limit":101}):self.assertTrue(str(self.ask("files" if "job" not in a else "log",**a)).startswith("Error"),a)

    # -- the server of one conversation
    def test_the_list_holds_only_what_can_answer(self):
        self.g.allow(self.root,data=True,authorized=True);self.only();self.assertEqual(self.names(),["state","files","jobs","results","log","workers"])
        for t in self.rpc("tools/list")["tools"]:self.assertNotIn("project",json.dumps(t["inputSchema"]));self.assertTrue(t["annotations"]["readOnlyHint"])
        self.assertLess(len(json.dumps(self.rpc("tools/list"))),4600);self.assertEqual(self.ask("state")["title"],"Lab");self.assertEqual(self.ask("state",project=self.id)["title"],"Lab")
        e=self.ask("search",text="wall");self.assertIn("ask state, files",e);self.assertNotIn("knowledge-import",e)  # what the owner got from the real program
        with patch.object(m.knowledge,"overview",return_value={"runs":[{"binary":"a"*64,"run":"b","kind":"decompile","entries":{}}]}):self.assertIn("search",self.names());self.assertEqual(self.ask("state")["index_of_programs"]["runs"],1)
    def test_a_general_server_still_needs_the_name(self):
        self.g.allow(self.root,data=True,authorized=True);self.assertIn("Missing argument: project",self.ask("state"));self.assertEqual(self.ask("projects")["projects"][0]["may_read"],["queries","data"]);self.assertIn("search",self.names())

    # -- answers
    def test_files(self):
        self.g.allow(self.root,data=True,authorized=True);self.only();r=self.ask("files");self.assertEqual([(x["name"],x["kind"]) for x in r["rows"]],[("tool.bin","program"),("parede.png","picture")]);self.assertEqual(r["rows"][1],{"id":self.wall,"name":"parede.png","kind":"picture","bytes":(self.root/"inputs/parede.png").stat().st_size,"pixels":"16x8","format":"PNG"})
        self.assertEqual([x["id"] for x in self.ask("files",text="PARE")["rows"]],[self.wall]);self.assertEqual(self.ask("files",kind="picture")["total"],1);self.assertEqual(self.ask("files",limit=1)["next_offset"],1)
        j=self.queue("inspect",[self.tool_]);d=self.ask("files",file=self.tool_);self.assertEqual(d["jobs"],[{"job":j,"type":"inspect","state":"queued"}]);d=self.ask("files",file=self.wall);self.assertEqual((d["channels"],d["bits_per_channel"],d["jobs"],d["private"]),("RGBA",8,[],True))
        (self.root/"inputs/parede.png").unlink();self.assertTrue(self.ask("files",text="parede")["rows"][0]["missing"])
    def test_jobs_results_and_logs(self):
        self.g.allow(self.root,data=True,authorized=True);self.only();self.assertEqual((self.ask("jobs"),self.ask("results"),self.ask("state")["jobs"]),({"total":0,"rows":[]},{"total":0,"rows":[]},{}));self.assertIn("No worker has run",self.ask("workers")["note"]);self.assertFalse((self.root/"private/queue.db").exists())
        j=self.queue("inspect",[self.tool_]);self.assertEqual(self.ask("jobs")["rows"][0]["state"],"queued");self.work();r=self.ask("jobs",state="done");self.assertEqual([(x["job"],x["type"],x["files"]) for x in r["rows"]],[(j,"inspect",1)]);self.assertEqual(self.ask("jobs",state="failed")["total"],0)
        d=self.ask("jobs",job=j);self.assertEqual((d["inputs"],d["output_files"]),([{"id":self.tool_,"name":"tool.bin"}],1));r=self.ask("results");self.assertEqual([(x["from"],x["name"],x["type"]) for x in r["rows"]],[("tool.bin","report.json","inspect")])
        w=self.ask("workers");self.assertEqual((w["worker_running_here"],w["workers"][0]["place"]),(False,"local"));self.assertTrue(w["workers"][0]["ram_bytes"]);self.assertEqual(self.ask("log",job=j)["job"],j);self.assertEqual(self.ask("state")["jobs"],{"done":1})
        self.assertIn("No such job",self.ask("jobs",job="J-"+"0"*24));self.assertIn("no log",self.ask("log",job="J-"+"0"*24));self.assertIn("no result",self.ask("results",job="J-"+"0"*24))
    @unittest.skipUnless(PICTURES,"needs Pillow and NumPy")
    def test_a_texture_result_says_what_really_happened(self):
        self.g.allow(self.root,data=True,authorized=True);self.only();p={"class":"color","scale":2,"backend":"lanczos"};j=self.queue("texture-upscale",[self.wall],format="png",**p);k=self.queue("texture-upscale",[self.wall],format="bc7",**p) if importlib.util.find_spec("etcpak") else None;self.work()
        r=self.ask("results",job=j)["rows"];self.assertEqual(len(r),1);self.assertEqual({k:r[0][k] for k in ("from","from_pixels","pixels","format","method","device")},{"from":"parede.png","from_pixels":"16x8","pixels":"32x16","format":"PNG","method":"lanczos","device":"cpu"})
        self.assertEqual(self.ask("jobs",job=j)["really_used"][0]["device"],"cpu");self.assertEqual(self.ask("jobs",job=j)["asked"]["scale"],2);self.assertEqual(self.ask("results",file=self.wall)["total"],2 if k else 1);self.assertTrue(self.ask("log",job=j)["lines"])
        if k:self.assertEqual(self.ask("results",job=k)["rows"][0]["format"],"DDS BC7")
        next(self.root.glob(f"runs/jobs/{j}/out/*/image.png")).unlink();self.assertTrue(self.ask("results",job=j)["rows"][0]["missing"])
    def test_no_folder_and_no_name_of_a_person(self):
        self.g.allow(self.root,data=True,authorized=True);self.only();j=self.queue("inspect",[self.tool_]);self.work();f=jobs.folder(self.root,j)/"log.txt"
        f.write_text("\n".join([f"open {self.root/'inputs/tool.bin'}",f"{Path.home()}/x","C:\\Users\\Maria Silva\\AppData\\x.dll","'C:\\\\Users\\\\maria\\\\y'","/home/maria/z","/Users/maria/z","mesh users/count: 3"]),encoding="utf-8");t="\n".join(self.ask("log",job=j)["lines"])
        self.assertNotIn(str(self.base),t);self.assertNotIn("maria",t.lower());self.assertIn("mesh users/count: 3",t);self.assertIn("PROJECT",t)
        text=json.dumps([self.ask(x) for x in ("state","files","jobs","results","workers")]+[self.ask("files",file=self.tool_),self.ask("jobs",job=j)]);self.assertNotIn(str(self.base),text);self.assertNotIn(self.base.name,text)
    def test_nothing_is_written(self):
        self.g.allow(self.root,data=True,authorized=True);self.only();j=self.queue("inspect",[self.tool_]);self.work();k=self.queue("inspect",[self.wall]);q=jobs.Queue(self.root);q.claim("w","local",__import__("reverseforge.capabilities",fromlist=["x"]).discover(self.root));import sqlite3
        with patch.object(view.time,"time",return_value=time.time()+10**6):self.assertEqual(self.ask("jobs")["rows"][0]["state"],"worker stopped answering")
        before=self.tree()
        for x in ("state","files","jobs","results","workers"):self.ask(x)
        self.ask("log",job=j);self.ask("jobs",job=k);self.ask("files",file=self.wall);self.assertEqual(self.tree(),before)
    def test_a_big_project_gives_short_answers(self):
        d=artifacts._load(self.root);d["items"]+=[{"id":"A-"+(h:=hashlib.sha256(str(i).encode()).hexdigest())[:16],"path":f"inputs/textures/a_rather_long_name_of_a_texture_{i:04d}_diffuse.png","size":1000+i,"sha256":h,"kind":"original","origin":"x","sensitivity":"private","added":"2026-12-28","keep_until":None,"stored":[]} for i in range(3000)];artifacts._write(self.root,self.root/artifacts.REGISTER,d)
        self.g.allow(self.root,data=True,authorized=True);self.only();self.assertLess(len(json.dumps(self.ask("state"))),900);r=self.ask("files",limit=100);self.assertEqual(r["total"],3002);self.assertLess(len(json.dumps(r)),view.MOST*1.3);n=0;seen=set()
        while n is not None and n<400:r=self.ask("files",limit=100,offset=n);ids={x["id"] for x in r["rows"]};self.assertFalse(ids&seen);seen|=ids;n=r.get("next_offset")
        self.assertGreaterEqual(len(seen),400)
    def test_headers_of_pictures(self):
        p=self.base/"x.jpg";p.write_bytes(b"\xff\xd8\xff\xe0\x00\x10"+bytes(14)+b"\xff\xc0\x00\x11\x08"+struct.pack(">HH",21,37)+b"\x03"+bytes(9));self.assertEqual({k:filecare.picture_facts(p)[k] for k in ("format","width","height")},{"format":"JPEG","width":37,"height":21})
        for raw in (b"",b"\xff\xd8",b"\xff\xd8\xff",b"\xff\xd8\xff\xe0\x00\x00",b"\xff\xd8"+b"\xff"*5000,b"BM"+bytes(3),b"RIFF1234WEBPVP8X",b"RIFF1234WEBPVP8 "+bytes(20),b"\x89PNG\r\n\x1a\n",b"DDS "+bytes(200),b"GIF89a"):p.write_bytes(raw);filecare.picture_facts(p)
        t=self.base/"a.tga";t.write_bytes(bytes([0,0,2])+bytes(9)+struct.pack("<HH",5,6)+bytes([32,0]));self.assertEqual(filecare.picture_facts(t)["width"],5);t.write_bytes(b"text that is no picture at all");self.assertIsNone(filecare.picture_facts(t))
    def test_the_command(self):
        with patch.dict("os.environ",{"REVERSEFORGE_HOME":str(self.base/"h2")}),patch("sys.stdout",new_callable=io.StringIO) as o:self.assertEqual(cli.main(["mcp-allow",str(self.root),"--data","--authorized"]),0);self.assertEqual(json.loads(o.getvalue())["projects"][0]["allow"],["queries","data"])

class Agents(test_v311.Case):
    """The whole way: conversation, permission, the program of the provider, our server started by it, and the answer."""
    def bring(self,name="parede.png"):p=self.base/name;p.write_bytes(png(16,8));return artifacts.bring(self.root,p,authorized=True)["id"]
    def seen(self,p):return [x for x in self.log(p) if "answers" in x]
    def test_both_agents_find_files_and_jobs(self):
        ident=self.bring();j=jobs.Queue(self.root).submit(jobs.describe(self.root,"inspect",[ident],mode="local"))["job_id"];ask="DATA "+json.dumps({"state":{},"files":{},"jobs":{},"search":{"text":"parede"}})
        for p in ("claude","codex"):
            with self.subTest(p):
                c=self.chat(p);self.say(c,ask);e,_,s=self.follow(c);self.assertEqual(s["state"],"done");self.assertNotIn("ask",self.kinds(e));r=self.seen(p)[0];a={k:v if v.startswith("Error") else json.loads(v) for k,v in r["answers"].items()}
                self.assertEqual((a["state"]["files"]["count"],a["files"]["rows"][0]["pixels"],a["jobs"]["rows"][0]["job"]),(1,"16x8",j));self.assertIn("ask state, files",a["search"]);self.assertEqual(r["tools"],["state","files","jobs","results","log","workers","research"])
        self.assertIn("start with state",self.log("claude")[-2]["text"]);self.assertFalse((self.base/"home/mcp.json").exists())
        allowed=self.log("claude")[-2]["args"];allowed=allowed[allowed.index("--allowedTools")+1].split(",");self.assertIn("mcp__reverseforge__results",allowed);self.assertNotIn("mcp__reverseforge__job_submit",allowed)
    def test_without_the_permission_nothing_is_told(self):
        self.bring()
        for p in ("claude","codex"):
            c=self.chat(p,data=False);self.say(c,'DATA {"state":{},"files":{}}');self.follow(c);r=self.seen(p)[0];self.assertNotIn("parede",json.dumps(r));self.assertIn("has not allowed",r["answers"]["state"]);self.assertNotIn("state",r["tools"])
            c=self.chat(p,data=False,engine=False);self.say(c,"oi");self.follow(c)
        self.assertNotIn("The tools named reverseforge",self.log("claude")[-1]["text"])
    def test_an_older_permission_does_not_cover_it(self):
        p=self.root/"private/agents/consent.json";c=self.chat("claude");d=json.loads(p.read_text());self.assertEqual(d["data"],["claude"]);d.pop("data");p.write_text(json.dumps(d))
        self.assertEqual(self.say(c,"oi"),{"status":"needs_consent","provider":"claude","what":"data"});self.assertEqual(self.log("claude"),[])
        self.call("chats.update",project=self.p,chat=c,settings={**self.call("chats.show",project=self.p,chat=c)["chat"]["settings"],"data":False});self.assertEqual(self.say(c,"oi")["status"],"started");self.follow(c)
        self.call("chats.consent",project=self.p,provider="claude",allow=True);self.assertEqual(json.loads(p.read_text())["data"],["claude"]);self.call("chats.consent",project=self.p,provider="claude",allow=False);self.assertEqual(json.loads(p.read_text())["data"],[])

if __name__=="__main__":unittest.main()
