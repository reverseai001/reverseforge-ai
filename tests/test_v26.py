import json
import os
import shutil
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
import test_v25 as v25
from reverseforge import artifacts as a,behavior,desktop_route as dr,desktop_spec as ds,desktop_verify as dv
from reverseforge.evidence import digest_bytes,digest_object,load_packet
from reverseforge.oracle import import_result,request
from reverseforge.projects import init,status

call,function,SHA=v25.call,v25.function,v25.SHA

class ContextTests(v25.Knowledge):
    ROWS=[function("FUN_10","10","int FUN_10(void){ return FUN_20() ? FUN_30() : 0; }",[call("20"),call("30")]),
          {**function("FUN_20","20","void *FUN_20(int a){ return (&PTR_a)[a]; }",[{"kind":"data","site":"1","target":"90","target_name":""}]),"strings":[{"text":"monthly total","how":"table"}],"code_refs":[{"target":"40","target_name":"FUN_40","how":"table"}]},
          function("FUN_30","30","int FUN_30(void){ return 0x21c; }"),function("FUN_40","40","int FUN_40(void){ return 7; }"),function("FUN_50","50","int FUN_50(void){ atexit(FUN_30); }",[{"kind":"data","site":"1","target":"30","target_name":""}])]
    def setUp(self):super().setUp();self.add(rows=self.ROWS)
    def ids(self,text,**kw):return [x["id"] for x in v25.k.search(self.p,text,**kw)["results"]]
    def test_strings_and_code_in_tables(self):
        self.assertEqual(self.ids("monthly total"),["F0002"]);self.assertEqual([x["id"] for x in v25.k.neighbors(self.p,"F0002",depth=1)["functions"]],["F0002","F0004"])
        p=self.packet(self.pack(ids=["F0002"],depth=1,direction="callees"));x=p["selected_functions"][0];self.assertEqual((x["strings"],x["code_refs"]),(["monthly total"],[{"target":"40","target_name":"FUN_40"}]));self.assertNotIn("strings",p["selected_functions"][1])
        self.assertEqual(v25.k.neighbors(self.p,"F0003",depth=1,direction="callers")["functions"][-1]["id"],"F0005")
    def test_numbers_in_both_notations(self):
        self.assertEqual(self.ids("540"),["F0003"]);self.assertEqual(self.ids("0x21C"),["F0003"]);self.assertEqual(self.ids("7"),["F0004"])
    def test_around(self):
        got=lambda **kw:[x["id"] for x in self.pack(ids=["F0002"],**kw)["functions"]]
        self.assertEqual(got(),["F0002","F0004","F0001","F0003"]);self.assertEqual(got(direction="callees"),["F0002","F0004"]);self.assertEqual(got(depth=0),["F0002"])
        with self.assertRaises(ValueError):v25.k.neighbors(self.p,"F0002",direction="around")
        # A helper with many callers does not pull all of them in.
        self.add("wide",[function("h","1","int h(void){return 1;}"),*(function(f"c{i}",str(i),f"int c{i}(void){{return h();}}",[call("1")]) for i in range(2,9))],sha="ef"*32);self.assertEqual(len(self.pack(ids=["F0001"],binary="efef")["functions"]),1)
    def test_bad_constants(self):
        for i,x in enumerate(({"strings":[{"text":"a","how":"x"}]},{"strings":[{"text":1,"how":"table"}]},{"strings":"a"},{"code_refs":[{"target":None,"how":"table"}]},{"strings":[{"text":"a","how":"table"}]*33})):
            with self.subTest(i),self.assertRaises(ValueError):self.add(f"bad{i}",[{**self.ROWS[0],**x}],sha="aa"*32)

def elf(*names,wide=True):
    """A 64-bit ELF file with empty sections of these names."""
    table=b"\0"+b"".join(n.encode()+b"\0" for n in (*names,".shstrtab"));at=64;off=at+len(table);rows=[bytes(64)]
    for n in names:rows.append(struct.pack("<IIQQQQIIQQ",table.index(n.encode()+b"\0"),1,0,0,at,0,0,0,1,0))
    rows.append(struct.pack("<IIQQQQIIQQ",table.index(b".shstrtab"),3,0,0,at,len(table),0,0,1,0))
    return b"\x7fELF\x02\x01\x01"+bytes(9)+struct.pack("<HHIQQQIHHHHHH",3,62,1,0,0,off,0,64,56,0,64,len(rows),len(rows)-1)+table+b"".join(rows)

def pe(dll="Qt6Core.dll",pdb=rb"C:\Users\someone\build\tool.pdb"):
    """A 64-bit PE file with one section that holds one import and one PDB reference."""
    va,raw=0x1000,0x400;body=bytearray(0x200);struct.pack_into("<IIIII",body,0,1,0,0,va+0x80,1);body[0x80:0x80+len(dll)]=dll.encode();cv=b"RSDS"+bytes(20)+pdb+b"\0";struct.pack_into("<IIHHIIII",body,0x40,0,0,0,0,2,len(cv),va+0x100,raw+0x100);body[0x100:0x100+len(cv)]=cv
    opt=bytearray(240);struct.pack_into("<H",opt,0,0x20b);struct.pack_into("<I",opt,108,16);struct.pack_into("<II",opt,112+8,va,40);struct.pack_into("<II",opt,112+48,va+0x40,28)
    h=bytearray(raw);h[:2]=b"MZ";struct.pack_into("<I",h,60,0x80);h[0x80:0x84]=b"PE\0\0";struct.pack_into("<HHIIIHH",h,0x84,0x8664,1,0,0,0,240,0x22);h[0x98:0x98+240]=opt;struct.pack_into("<8sIIII",h,0x188,b".rdata",0x200,va,0x200,raw)
    return bytes(h+body)

class RouteTests(v25.Knowledge):
    def route(self,data,name="tool"):p=self.root/name;p.write_bytes(data);return dr.route(p,authorized=True)
    def clues(self,r):return {c["clue"] for c in r["clues"]}
    def test_elf(self):
        r=self.route(elf(".text",".symtab",".debug_info"));self.assertEqual((r["status"],r["symbols"]["function_names"],r["symbols"]["debug_info"],[s["adapter"] for s in r["steps"]]),("supported",True,True,["Ghidra","Knowledge index","Type layouts"]));self.assertFalse(r["steps"][0]["tool_found"])
        r=self.route(elf(".text",".go.buildinfo")+b"\xff Go buildinf:");self.assertEqual((self.clues(r),r["symbols"]["function_names"]),({"go"},False))
        for cut in (20,60,70,200):self.route(elf(".text",".symtab")[:cut])
    def test_pe(self):
        r=self.route(pe(),"tool.exe");self.assertEqual((self.clues(r),r["symbols"]["pdb"],r["symbols"]["pdb_beside_program"]),({"qt"},"tool.pdb",False));self.assertNotIn("someone",json.dumps(r))
        (self.root/"tool.pdb").write_bytes(b"x");r=self.route(pe(),"tool.exe");self.assertTrue(r["symbols"]["function_names"] and any("PDB" in x for x in r["limits"]))
        for cut in (100,0x90,0x190,0x410):self.route(pe()[:cut],"cut.exe")
    def test_markers(self):
        for data,name,state in ((b"UPX!","upx","not_useful_as_is"),(b"Inno Setup Setup Data (6.2)","inno-setup","not_useful_as_is"),(b"MEI\x0c\x0b\x0a\x0b\x0e","pyinstaller","partly_supported"),(b"/rustc/abc","rust","supported"),(struct.pack("<q",99)+dr.BUNDLE,"dotnet-bundle","partly_supported")):
            r=self.route(elf(".text")+data)
            with self.subTest(name):self.assertEqual((self.clues(r),r["status"]),({name},state));self.assertTrue(r["limits"])
        self.assertEqual(self.clues(self.route(elf(".text")+bytes(8)+dr.BUNDLE)),set());self.assertEqual(self.clues(self.route(elf(".text")+b"x"*((1<<20)-300)+b"/rustc/"*60)),{"rust"})
        self.assertEqual(self.route(b"plain text")["status"],"unsupported")
        with self.assertRaises(ValueError):dr.route(self.root/"tool",authorized=False)
    def test_asar(self):
        def pack(tree):raw=json.dumps(tree).encode();n=len(raw)+(-len(raw))%4;return struct.pack("<IIII",4,n+8,n+4,len(raw))+raw+bytes(n-len(raw))+b"console.log(1)"
        r=self.route(pack({"files":{"main.js":{"size":14,"offset":"0"},"lib":{"files":{"a.node":{"size":5,"unpacked":True}}}}}),"app.asar");self.assertEqual([x["path"] for x in r["asar"]["listed"]],["lib/a.node","main.js"]);self.assertEqual(r["status"],"partly_supported")
        for bad in (b"",pack([]),pack({"files":{"../x":{"size":1}}}),pack({"files":{"a":1}}),struct.pack("<IIII",4,9,9,1<<30)):
            with self.assertRaises(ValueError):self.route(bad,"bad.asar")

SOURCE='#include <stdio.h>\nint main(int c, char **v) { return puts(c > 1 ? v[1] : "none") < 0; }\n'
class SpecTests(v25.Knowledge):
    def setUp(self):
        super().setUp();self.add();self.packs=[self.p/self.pack(ids=[i],depth=0)["packet"] for i in ("F0002","F0003")];self.d=self.root/"d";self.d.mkdir()
        cases=self.d/"in.json";cases.write_text(json.dumps({"schema_version":1,"cases":[{"id":f"c{i}","args":[f"w{i}"]} for i in range(10)]}));request(self.packs[0],cases,self.d/"kit",authorized=True,repeats=2);r=json.loads((self.d/"kit/request.json").read_text())
        seen={"schema_version":1,"kind":"oracle-observations","request_id":r["request_id"],"target_sha256":SHA,"environment":{"label":"t","system":"s","release":"r","machine":"m"},"cases":[{"id":c["id"],"runs":[{"state":"ok","exit":0,"stdout":(c["args"][0]+"\n").encode().hex(),"stderr":""}]*2} for c in r["cases"]]}
        (self.d/"seen.json").write_text(json.dumps(seen));import_result(self.d/"kit/request.json",self.d/"seen.json",self.d/"all.json",authorized=True);self.cases=(self.d/"ex.json",self.d/"held.json");self.parts=ds.split(self.d/"all.json",*self.cases,authorized=True)
        ds.template(self.packs,*self.cases,self.d/"empty.json",authorized=True);self.good=json.loads((self.d/"empty.json").read_text());self.good.update(program={"name":"echo-one","summary":"Prints its argument.","language":"c"},requirements=[{"id":"R1","statement":"Prints the first argument.","classification":"observed","evidence_ids":["F0002","F0003"]},{"id":"R2","statement":"Without arguments it prints none.","classification":"original","evidence_ids":[]}],
            original_cases=[{"id":"new","args":[],"stdin":"","expected":{"exit":0,"stdout":"none\n","stderr":""},"requirements":["R2"]}]);self.spec=self.write(self.good)
    def write(self,d,name="spec.json"):p=self.d/name;p.write_text(json.dumps(d));return p
    def test_split(self):
        ex,held=(json.loads(p.read_text())["cases"] for p in self.cases);self.assertEqual((len(ex),len(held),{c["id"] for c in ex}&{c["id"] for c in held}),(6,4,set()))
        again=ds.split(self.d/"all.json",self.d/"e2.json",self.d/"h2.json",authorized=True);self.assertEqual({k:again[k] for k in ("examples_sha256","held_out_sha256")},{k:self.parts[k] for k in ("examples_sha256","held_out_sha256")})
        for bad in ((self.d/"in.json",self.d/"x",self.d/"y"),(self.d/"all.json",self.cases[0],self.d/"y"),(self.d/"all.json",self.d/"x",self.d/"x")):
            with self.assertRaises(ValueError):ds.split(*bad,authorized=True)
    def test_check(self):
        self.assertEqual(ds.check(self.spec,self.packs,*self.cases)["status"],"ready")
        def bad(text,change):
            d=json.loads(json.dumps(self.good));change(d);r=ds.check(self.write(d,"bad.json"),self.packs,*self.cases)
            with self.subTest(text):self.assertEqual(r["status"],"invalid");self.assertIn(text,"; ".join(r["problems"]))
        bad("unknown evidence",lambda d:d["requirements"][0].update(evidence_ids=["F0004"]));bad("needs evidence",lambda d:d["requirements"][0].update(evidence_ids=[]));bad("without decompiled",lambda d:d["requirements"][0].update(statement="Calls FUN_00101 with param_1"));bad("needs a case",lambda d:d.update(original_cases=[]))
        bad("only test original",lambda d:d["original_cases"][0].update(requirements=["R1"]));bad("invalid",lambda d:d["original_cases"][0].update(expected=None));bad("different program",lambda d:d.update(functions_sha256="0"*64));bad("changed after",lambda d:d.update(held_out_sha256="0"*64));bad("Unsupported",lambda d:d.update(extra=1));bad("language",lambda d:d["program"].update(language="rust"))
        with self.assertRaisesRegex(ValueError,"two parts"):ds.check(self.spec,self.packs,self.cases[0],self.cases[0])
        self.add("other",sha="cd"*32);other=self.p/self.pack(ids=["F0002"],binary="cdcd")["packet"]
        with self.assertRaisesRegex(ValueError,"different programs"):ds.check(self.spec,[*self.packs,other])
    def test_brief_hides_evidence_and_held_out(self):
        ds.brief(self.spec,self.packs,*self.cases,self.d/"brief",authorized=True);text="".join(p.read_text() for p in (self.d/"brief").iterdir());self.assertNotRegex(text,"F000|parseHeader|check_sum")
        held=[c["id"] for c in json.loads(self.cases[1].read_text())["cases"]];self.assertFalse([i for i in held if f'"{i}"' in text]);self.assertEqual(len(json.loads((self.d/"brief/brief.json").read_text())["examples"]),6)
    def verify(self,result,source=SOURCE,name="r.json",**kw):
        """The container is replaced. result(args) gives (state, exit, stdout, stderr) of one run."""
        src=self.d/("src-"+name);src.mkdir();(src/"main.c").write_text(source);self.commands=[]
        def fake(command,box,stdin,timeout,cap):
            self.commands.append(command)
            if box.startswith("rf-compile"):return ("ok",0,b"\x7fELFx",b"") if "broken" not in source else ("ok",1,b"",b"error")
            return result(command[command.index("img")+1:])
        with patch.object(dv,"pin_image",return_value="img"),patch.object(behavior,"_environment",return_value={}),patch.object(behavior,"execute",fake):return dv.verify(self.spec,self.packs,*self.cases,src,"gcc:14",self.d/name,authorized=True,allow_execution=kw.get("allow",True))
    def test_verify(self):
        good=lambda x:("ok",0,((x or ["none"])[0]+"\n").encode(),b"");held=json.loads(self.cases[1].read_text())["cases"][0]["args"][0]
        r=self.verify(good);self.assertEqual((r["status"],{k:v["met"] for k,v in r["counts"].items()}),("all_met",{"examples":6,"held_out":4,"new_features":1}));self.assertTrue(all("--network=none" in c and "--read-only" in c for c in self.commands));self.assertEqual(r["report_id"],digest_object({k:v for k,v in r.items() if k!="report_id"}))
        r=self.verify(lambda x:("ok",0,b"a\n",b"") if x==[held] else good(x),name="h.json");self.assertEqual(r["status"],"held_out_missed");self.assertEqual(next(x for x in r["cases"]["held_out"] if x["result"]=="missed")["difference"],{"where":"stdout","line":1,"expected":held,"got":"a"})
        self.assertEqual(self.verify(lambda x:good(x) if x else ("ok",1,b"none\n",b""),name="n.json")["status"],"missed");self.assertEqual(self.verify(lambda x:("timeout",None,b"",b""),name="t.json")["status"],"inconclusive");self.assertEqual(self.verify(good,"broken",name="b.json")["status"],"build_failed")
        count=iter(range(99));self.assertEqual(self.verify(lambda x:("ok",0,str(next(count)).encode(),b""),name="u.json")["counts"]["examples"]["inconclusive"],[c["id"] for c in json.loads(self.cases[0].read_text())["cases"]])
        with self.assertRaisesRegex(ValueError,"allow-execution"):self.verify(good,name="x.json",allow=False)
    def test_shared_code_and_sources(self):
        body="int f(int a,int b){int c=a*3+b;while(c>10){c=c-7;if(c==4){c=c+a;}else{c=c-b;}}return c*2+a-b;}"
        known={"F0001":{"pseudo_c":body}};renamed=[{"path":"a.c","content":body.replace("c","total").replace(" f("," g(")}];self.assertEqual(dv.shared_code(renamed,known)["evidence_ids"],["F0001"]);self.assertEqual(dv.shared_code([{"path":"a.c","content":SOURCE}],known)["status"],"none_found")
        d=self.d/"s";d.mkdir()
        with self.assertRaises(ValueError):dv.read_sources(d,"c")
        (d/"a.cpp").write_text("int x;")
        with self.assertRaises(ValueError):dv.read_sources(d,"c")
        self.assertEqual(dv.read_sources(d,"cpp")[1],("g++",["a.cpp"]));(d/"b.h").symlink_to(d/"a.cpp")
        with self.assertRaisesRegex(ValueError,"Symlinks"):dv.read_sources(d,"cpp")
    def test_cli(self):
        c=v19.cli;self.assertEqual(c("desktop-spec-check",self.spec,"--packet",self.packs[0],"--packet",self.packs[1])[0],0);self.assertEqual(c("desktop-tasks",self.p,"--authorized")[0],0);self.assertEqual(len(status(self.p)["tasks"]),6);self.assertEqual(c("desktop-route",self.d/"in.json","--authorized")[0],1)

class ArtifactTests(v25.Knowledge):
    def setUp(self):
        super().setUp();(self.p/"inputs").mkdir(exist_ok=True);self.f=self.p/"inputs/big.bin";self.f.write_bytes(bytes(range(256))*200);self.dest=self.root/"store";self.dest.mkdir();self.patch=patch.object(a.stores,"PART",10000);self.patch.start();self.addCleanup(self.patch.stop)
        self.id=a.add(self.p,"inputs/big.bin",authorized=True,origin="made for this test")["id"]
    def plan(self,**kw):return a.plan(self.p,self.dest,[self.id],authorized=True,**kw)["plan"]
    def run_(self,plan,**kw):return a.run(self.p,plan,authorized=True,**kw)
    def test_register(self):
        self.assertEqual(a.add(self.p,self.f,authorized=True,origin="x")["status"],"unchanged");self.assertEqual(a.overview(self.p,verify=True)["artifacts"][0]["local"],"match")
        (self.p/"inputs/l").symlink_to(self.f)
        for bad in ("inputs/l","../other","private/artifacts.json","project.json"):
            with self.assertRaises((ValueError,OSError)):a.add(self.p,bad,authorized=True,origin="x")
        for kw in ({"origin":""},{"origin":"x","keep_until":"soon"},{"origin":"x","sensitivity":"public"}):
            with self.assertRaises(ValueError):a.add(self.p,self.f,authorized=True,**kw)
        self.f.write_bytes(b"x");self.assertEqual(a.overview(self.p,verify=True)["status"],"changed")
        other=self.root/"other";init(other,"other","Other",authorized=True);(other/"private").mkdir(exist_ok=True);shutil.copyfile(self.p/a.REGISTER,other/a.REGISTER)
        with self.assertRaisesRegex(ValueError,"different project"):a.overview(other)
    def test_plan_limits(self):
        r=a.plan(self.p,self.dest,[self.id],authorized=True);self.assertEqual((r["bytes_to_copy"],r["parts"],r["cost"]["estimate"]),(51200,6,0));self.assertEqual(list(self.dest.iterdir()),[])
        git=self.root/"repo";(git/".git").mkdir(parents=True);(git/"x").mkdir();full=self.root/"full";full.mkdir();(full/"photo").write_text("x");inside=self.p/"runs/s";inside.mkdir(parents=True)
        for dest,text in (("s3://bucket/x","no adapter"),("https://example.com/x","no adapter"),(git/"x","Git repository"),(full,"empty folder"),(inside,"outside"),(self.root/"none","existing")):
            with self.subTest(text),self.assertRaisesRegex(ValueError,text):a.plan(self.p,dest,[self.id],authorized=True)
        with self.assertRaisesRegex(ValueError,"limit"):self.plan(max_bytes=100)
        self.f.write_bytes(b"x")
        with self.assertRaisesRegex(ValueError,"changed"):self.plan()
    def test_resume(self):
        plan=self.plan();r=self.run_(plan,max_parts=2);self.assertEqual((r["status"],r["parts_copied"]),("paused",2));part=next((self.dest/"partial").glob("*.part"));self.assertFalse((self.dest/"objects").exists() and any((self.dest/"objects").rglob("*")) and any(p.is_file() for p in (self.dest/"objects").rglob("*")))
        r=self.run_(plan,max_parts=1);self.assertEqual((r["parts_kept"],r["parts_copied"]),(2,1))
        raw=bytearray(part.read_bytes());raw[15000]^=1;part.write_bytes(raw+b"tail");journal=next((self.dest/"partial").glob("*.json"));journal.write_text(journal.read_text()+'"cut');r=self.run_(plan);self.assertEqual((r["status"],r["parts_kept"],r["parts_copied"]),("complete",1,5))
        stored=self.dest/"objects"/self.sha()[:2]/self.sha();self.assertEqual(stored.read_bytes(),self.f.read_bytes());self.assertEqual(list((self.dest/"partial").iterdir()),[]);self.assertEqual(len(list((self.dest/"receipts").iterdir())),1);self.assertEqual(len(a.overview(self.p)["artifacts"][0]["stored"]),1)
        self.assertEqual(self.run_(plan)["parts_copied"],0);self.assertEqual(a.plan(self.p,self.dest,[self.id],authorized=True)["already_stored"],1)
        stored.write_bytes(b"damaged")
        with self.assertRaisesRegex(ValueError,"damaged"):self.run_(plan)
    def sha(self):return digest_bytes(bytes(range(256))*200)
    def test_killed_process(self):
        plan=self.plan();code=f"import os,sys;sys.path.insert(0,{str(Path(a.__file__).parents[1])!r});from reverseforge import artifacts as a;a.stores.PART=10000;n=[0];real=os.fsync\ndef f(d):\n n[0]+=1;real(d)\n if n[0]==8:os._exit(9)\nos.fsync=f;a.run({str(self.p)!r},{plan!r},authorized=True)"
        self.assertEqual(subprocess.run([sys.executable,"-c",code]).returncode,9);r=self.run_(plan);self.assertEqual(r["status"],"complete");self.assertGreater(r["parts_kept"],0);self.assertEqual(r["parts_kept"]+r["parts_copied"],6)
    def test_source_changes_between_attempts(self):
        plan=self.plan();self.run_(plan,max_parts=2);raw=bytearray(self.f.read_bytes());raw[-1]^=1;self.f.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,"does not match"):self.run_(plan)
        self.assertEqual(list((self.dest/"partial").iterdir()),[]);self.assertFalse(any(p.is_file() for p in (self.dest/"objects").rglob("*")))
    def test_plan_and_store_identity(self):
        plan=self.plan();d=json.loads((self.p/plan).read_text());d["destination"]["path"]="/tmp";(self.p/plan).write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,"plan was changed"):self.run_(plan)
        (self.p/plan).unlink();self.run_(self.plan());other=self.root/"other";init(other,"other","Other",authorized=True);(other/"inputs").mkdir(exist_ok=True);(other/"inputs/x").write_text("x");i=a.add(other,"inputs/x",authorized=True,origin="x")["id"]
        with self.assertRaisesRegex(ValueError,"different project"):a.plan(other,self.dest,[i],authorized=True)
        (self.p/"inputs/y").write_text("y");y=a.add(self.p,"inputs/y",authorized=True,origin="y")["id"];rel=a.plan(self.p,self.dest,[y],authorized=True)["plan"];partial=self.dest/"partial";partial.rmdir();partial.symlink_to(self.root)
        with self.assertRaisesRegex(ValueError,"Symlinks"):self.run_(rel)
    def tree(self,*roots):return {str(p):(p.is_symlink(),p.read_bytes() if p.is_file() else None) for r in roots for p in sorted(r.rglob("*"))}
    def second(self,name="inputs/second.bin",data=b"second"*3000):
        (self.p/name).write_bytes(data);return a.add(self.p,name,authorized=True,origin="made for this test")["id"]
    def reseal(self,rel,change):
        """Edit a plan and store it under its new, valid hash, as anyone who can write to the folder could."""
        d=json.loads((self.p/rel).read_text());change(d);d.pop("plan_id");d["plan_id"]=digest_object(d);out=f"private/transfers/{d['plan_id'][:16]}.json";(self.p/out).write_text(json.dumps(d));return out
    def test_links_in_a_store_are_refused_before_any_write(self):
        plan=self.plan();self.run_(plan,max_parts=1);outside=self.root/"outside";outside.mkdir();(outside/"keep").write_text("x");sha=self.sha();part=self.dest/"partial"/(sha+".part")
        ways={"receipts":outside,"receipts ":self.root/"nowhere","objects":outside,"objects ":self.root/"nowhere","objects/"+sha[:2]:outside,"objects/"+sha[:2]+"/"+sha:outside/"keep","objects/zz":outside,"receipts/x.json":outside/"keep","partial/other.part":outside/"new","extra":outside}
        for name,target in ways.items():
            link=self.dest/name.strip();parent=link.parent
            if parent!=self.dest:parent.mkdir(parents=True,exist_ok=True)
            link.symlink_to(target);before=self.tree(self.dest,outside,self.p/"private")
            for go in (lambda:self.run_(plan),lambda:self.plan(),lambda:a.fetch(self.p,self.dest,self.id,"inputs/new/back.bin",authorized=True)):
                with self.subTest(name),self.assertRaisesRegex(ValueError,"Symlinks|Unexpected"):go()
            self.assertEqual(self.tree(self.dest,outside,self.p/"private"),before);self.assertFalse((self.root/"nowhere").exists() or (self.p/"inputs/new").exists());link.unlink()
            for p in (parent,parent.parent):
                if p!=self.dest and self.dest in p.parents and not any(p.iterdir()):p.rmdir()
        for name in ("receipts","objects"):
            (self.dest/name).write_text("not a folder")
            with self.assertRaisesRegex(ValueError,"Unexpected"):self.run_(plan)
            (self.dest/name).unlink()
        os.link(part,outside/"twin")
        with self.assertRaisesRegex(ValueError,"link"):self.run_(plan)
        (outside/"twin").unlink();self.assertEqual(self.run_(plan)["status"],"complete")
    def test_links_on_the_project_side_are_refused(self):
        self.run_(self.plan());outside=self.root/"outside";outside.mkdir();(self.p/"inputs/sub").mkdir()
        for rel,target in (("private/partial",outside),("private/partial",self.root/"nowhere"),("inputs/sub/deep",outside)):
            link=self.p/rel;link.symlink_to(target)
            with self.subTest(rel),self.assertRaisesRegex(ValueError,"Symlinks"):a.fetch(self.p,self.dest,self.id,"inputs/sub/deep/back.bin",authorized=True)
            link.unlink();self.assertEqual(list(outside.iterdir()),[]);self.assertFalse((self.root/"nowhere").exists())
    def test_a_plan_never_grows(self):
        self.run_(self.plan());small=self.plan(max_bytes=1);self.assertEqual(self.run_(small)["parts_copied"],0);stored=self.dest/"objects"/self.sha()[:2]/self.sha();stored.unlink();before=self.tree(self.dest)
        with self.assertRaisesRegex(ValueError,"new plan"):self.run_(small)
        self.assertEqual(self.tree(self.dest),before)
        # One planned file and one that was already stored when the plan was made.
        self.run_(self.plan());i=self.second();rel=a.plan(self.p,self.dest,[self.id,i],authorized=True)["plan"];stored.unlink()
        with self.assertRaisesRegex(ValueError,"new plan"):self.run_(rel)
        self.assertEqual(self.run_(a.plan(self.p,self.dest,[self.id,i],authorized=True)["plan"])["status"],"complete")
    def test_space_is_checked_again(self):
        plan=self.plan();real=shutil.disk_usage(self.dest)
        def free(n):return patch.object(a.shutil,"disk_usage",return_value=real._replace(free=n))
        with free(64*a.MIB+51199),self.assertRaisesRegex(ValueError,"free space"):self.run_(plan)
        self.assertEqual([p.name for p in self.dest.iterdir() if p.name!=".rf.lock"],[])
        self.run_(plan,max_parts=2)
        # Two parts of 10,000 bytes are there already, so less space is enough.
        with free(64*a.MIB+31199),self.assertRaisesRegex(ValueError,"free space"):self.run_(plan)
        with free(64*a.MIB+31200):self.assertEqual(self.run_(plan)["status"],"complete")
        with free(0):self.assertEqual(self.run_(plan)["parts_copied"],0)
    def test_rehashed_plans_are_checked(self):
        rel=self.plan();i=self.second()
        def cost(d):d["cost"]["estimate"]=False
        changes=(lambda d:d.update(max_bytes=1,bytes_to_copy=0),lambda d:d.update(max_bytes=1),lambda d:d.update(bytes_to_copy=0),lambda d:d.update(to_copy=[]),lambda d:d.update(to_copy=[],bytes_to_copy=0,parts=0,already_stored=1),lambda d:d.update(to_copy=[i]),lambda d:d.update(parts=1),lambda d:d.update(already_stored=1),lambda d:d.update(max_bytes=True),lambda d:d.update(max_bytes=1<<60),lambda d:d.update(extra=1),lambda d:d.pop("cost"),
                 lambda d:d["cost"].update(limit=5),lambda d:d["cost"].update(basis="paid"),cost,lambda d:d.update(files=[]),lambda d:d.update(files=d["files"]*2),lambda d:d["files"][0].update(size=1),lambda d:d["files"][0].update(path="project.json"),lambda d:d["destination"].update(type="s3"),lambda d:d["destination"].update(path="store"),lambda d:d["destination"].update(path=5),lambda d:d["destination"].update(store_id="x"),lambda d:d.update(part_bytes=1),lambda d:d.update(schema_version=2))
        for n,change in enumerate(changes):
            with self.subTest(n),self.assertRaises(ValueError):self.run_(self.reseal(rel,change))
            self.assertEqual([p.name for p in self.dest.iterdir() if p.name!=".rf.lock"],[])
        (self.p/"runs").mkdir(exist_ok=True);shutil.copyfile(self.p/rel,self.p/"runs/plan.json")
        with self.assertRaisesRegex(ValueError,"private/transfers"):self.run_("runs/plan.json")
        self.assertEqual(self.run_(rel)["status"],"complete")
    def test_register_paths_and_missing_files(self):
        reg=self.p/a.REGISTER;good=reg.read_text();(self.p/"private/secret").write_text("x")
        for path in ("private/secret","project.json","../x","inputs/../private/secret","inputs//big.bin","/etc/hostname","inputs"):
            d=json.loads(good);d["items"][0]["path"]=path;reg.write_text(json.dumps(d))
            with self.subTest(path),self.assertRaises(ValueError):a.overview(self.p)
        reg.write_text(good);self.assertEqual((a.overview(self.p)["status"],a.overview(self.p,verify=True)["status"]),("listed","ok"));self.f.unlink()
        for verify in (False,True):
            r=a.overview(self.p,verify=verify);self.assertEqual((r["status"],r["artifacts"][0]["local"],r["counts"]["missing"],r["missing_without_stored_copy"]),("incomplete","missing",1,[self.id]))
        self.assertEqual(v19.cli("artifact-list",self.p,"--verify")[0],1);self.f.write_bytes(bytes(range(256))*200);self.run_(self.plan());self.f.unlink();r=a.overview(self.p,verify=True);self.assertEqual((r["status"],r["missing_without_stored_copy"]),("incomplete",[]))
    def test_fetch(self):
        self.run_(self.plan());self.f.unlink();self.assertEqual(a.overview(self.p)["artifacts"][0]["local"],"missing");r=a.fetch(self.p,self.dest,self.id,"inputs/back.bin",authorized=True);self.assertEqual((r["status"],digest_bytes((self.p/"inputs/back.bin").read_bytes())),("restored",self.sha()))
        for out in ("inputs/back.bin","private/x","../x"):
            with self.assertRaises(ValueError):a.fetch(self.p,self.dest,self.id,out,authorized=True)
    def test_empty_file_and_cli(self):
        (self.p/"inputs/empty").write_bytes(b"");c=v19.cli;self.assertEqual(c("artifact-add",self.p,"inputs/empty","--origin","test","--authorized")[0],0);i="A-"+digest_bytes(b"")[:16]
        self.assertEqual(c("transfer-plan",self.p,self.dest,"--id",i,"--id",self.id,"--authorized")[0],0);plan=next((self.p/"private/transfers").iterdir()).relative_to(self.p);self.assertEqual(c("transfer-run",self.p,plan,"--authorized")[0],0);self.assertEqual(c("transfer-fetch",self.p,self.dest,"--id",i,"--out","runs/e","--authorized")[0],0);self.assertEqual(c("artifact-list",self.p)[0],0)

class PilotFiles(unittest.TestCase):
    def test_pilot_inputs_are_usable(self):
        here=Path(__file__).resolve().parents[1]/"examples/desktop";d=json.loads((here/"spec.json").read_text());source=(here/"timesheet.c").read_text()
        for r in d["requirements"]:self.assertFalse([f for f in r["functions"] if f+"(" not in source])
        self.assertEqual(len(behavior.load_cases(here/"cases.json")["cases"]),32);dv.read_sources(here/"rewrite","cpp")

if __name__=="__main__":unittest.main()
