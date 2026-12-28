import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import behavior,ghidra
from reverseforge.dwarf_reader import Dwarf
from reverseforge.evidence import digest_bytes,load_packet,prepare
from reverseforge.ghidra_types import inventory as ghidra_inventory,layout as ghidra_layout,parse
from reverseforge.layout_evidence import assertions,check_entries,collect,type_entry
from reverseforge.proposals import validate
from reverseforge.session import import_proposal,init_session
from reverseforge.skse_plugin import inspect
from reverseforge.type_compare import compare as compare_types
from reverseforge.type_header import header
from reverseforge.type_layout import inventory,layout,valid_name
from reverseforge.ue4ss import review as ue4ss_review
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19

FIXTURES=Path(__file__).parent/"fixtures"
CHECK=["-std=c++17","-fsyntax-only","-fno-access-control","-Wno-invalid-offsetof"]
TYPES=("Entity","Player","Payload","Diamond","UsesTail","Ambiguous","Packed","Wide","Bits","Pointers","HasBox","Player::Inner")
COMPILERS=[c for c in ("g++","clang++") if shutil.which(c) and sys.platform!="win32"]  # ELF objects are expected

def compile_object(compiler,out,*flags,source=FIXTURES/"classes.cpp"):
    subprocess.run([compiler,"-std=c++17","-O0",*(["-fstandalone-debug"] if compiler=="clang++" else []),*flags,"-c",str(source),"-o",str(out)],check=True,capture_output=True,timeout=60);return out

@unittest.skipUnless(COMPILERS,"C++ compiler")
class ClassLayoutTests(v19.Base):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup);cls.objects={c:compile_object(c,Path(cls.temp.name)/(c+".o"),"-gdwarf-5") for c in COMPILERS}
    def read(self,name,path=None):return layout(path or next(iter(self.objects.values())),name,authorized=True)
    def fields(self,r):return {f["path"]:f for f in r["matches"][0]["fields"]}
    def check(self,rows,include,where):
        a=assertions({"layouts":rows},include,"cpp");(where/"check.cpp").write_text(a["source"]);out=[]
        for c in COMPILERS:out.append(subprocess.run([c,*CHECK,"-I",str(where),str(where/"check.cpp")],capture_output=True,text=True,timeout=60))
        return a,out
    def test_inheritance_and_nesting(self):
        for path in self.objects.values():
            r=self.read("rf::Player",path);self.assertEqual(r["status"],"found");m=r["matches"][0];f=self.fields(r)
            self.assertEqual([(b["type"],b["offset_bytes"],b["access"]) for b in m["bases"]],[("rf::Entity",0,"public"),("rf::Tag",25,"public")]);self.assertTrue(m["polymorphic"]);self.assertEqual(m["record"],"class")
            self.assertEqual((f["id"]["offset_bytes"],f["id"]["inherited_from"],f["pos.y"]["offset_bytes"]),(8,"rf::Entity",16));self.assertEqual((f["a"]["offset_bytes"],f["b"]["offset_bytes"]),(28,28));self.assertEqual(f["inner.v.z"]["offset_bytes"],44)
            self.assertEqual((f["flags"]["bit_size"],f["flags"]["bit_offset"],f["mode"]["bit_offset"]),(3,192,195));self.assertEqual((f["payload"]["size_bytes"],f["payload"]["type"]),(16,"rf::Payload[2]"))
            self.assertIn(("tick",True),[(x["name"],x["virtual"]) for x in m["methods"]])
    def test_virtual_bases_and_ambiguous_names(self):
        m=self.read("rf::Diamond")["matches"][0];self.assertFalse(m["polymorphic"]);self.assertIn((None,True),[(b["offset_bytes"],b["virtual"]) for b in m["bases"]]);self.assertTrue(any("virtual base" in n["reason"] for n in m["notes"]))
        self.assertEqual([f["hidden"] for f in self.read("rf::Ambiguous")["matches"][0]["fields"]],[True,True,False]);self.assertEqual([(f["path"],f["hidden"]) for f in self.read("rf::UsesTail")["matches"][0]["fields"]],[("i",False),("c",True),("c",False),("s",False)])
    def test_original_source_passes_generated_checks(self):
        variants=[["-gdwarf-2"],["-gdwarf-4"],["-gdwarf-5","-fdebug-types-section"],["-gdwarf-5","-gz"]]
        paths=list(self.objects.values())+[compile_object(COMPILERS[0],self.root/f"v{i}.o",*v) for i,v in enumerate(variants)]
        shutil.copy(FIXTURES/"classes.hpp",self.root/"classes.hpp")
        for path in paths:
            rows=[type_entry(self.read("rf::"+n,path),i+1) for i,n in enumerate(TYPES)];check_entries(rows);a,runs=self.check(rows,"classes.hpp",self.root)
            self.assertGreater(a["assertions"],100);self.assertEqual([p.returncode for p in runs],[0]*len(runs),(path,[p.stderr[:800] for p in runs]))
        text=(self.root/"classes.hpp").read_text();(self.root/"classes.hpp").write_text(text.replace("short s; Vec v;","Vec v; short s;"))
        _,runs=self.check(rows,"classes.hpp",self.root);self.assertTrue(all(p.returncode and "inner.v" in p.stderr for p in runs))
    def test_drafted_header_round_trip(self):
        flat=lambda r:(r["matches"][0]["size_bytes"],[(b["type"],b["offset_bytes"],b["virtual"]) for b in r["matches"][0]["bases"]],[(f["path"],f["offset_bytes"],f["size_bytes"],f["bit_size"],f["bit_offset"],f["access"]) for f in r["matches"][0]["fields"]])
        path=next(iter(self.objects.values()))
        for n in ("Player","Diamond","UsesTail","Packed","Wide","Bits","Pointers"):
            r=header(path,"rf::"+n,"types.hpp",authorized=True);self.assertEqual(r["status"],"drafted");(self.root/"types.hpp").write_text(r["header"]);(self.root/"check.cpp").write_text(r["checks"]+f"unsigned long keep(rf::{n}* p) {{ return sizeof(*p); }}\n")
            for c in COMPILERS:
                extra=["-femit-class-debug-always"] if c=="g++" else [];again=compile_object(c,self.root/"again.o","-gdwarf-5","-fno-access-control","-Wno-invalid-offsetof",*extra,source=self.root/"check.cpp")
                self.assertEqual(flat(self.read("rf::"+n,again)),flat(self.read("rf::"+n)),(n,c))
        r=header(path,"rf::HasBox","types.hpp",authorized=True);self.assertEqual(r["notes"],[]);self.assertIn("template <> struct Box<short, 5>",r["header"])  # raw bytes until v2.2
    def test_nested_class_defined_outside(self):
        src=self.root/"o.cpp";src.write_text("struct Out { struct In; In* p; int v; };\nstruct Out::In { int x; Out o; };\nstruct Holder { Out::In in; char c; } h;\n")
        for c in COMPILERS:
            obj=compile_object(c,self.root/"o.o","-gdwarf-5",source=src);self.assertEqual(self.fields(self.read("Holder",obj))["in.o.v"]["offset_bytes"],16)
            r=header(obj,"Holder","types.hpp",authorized=True)
            (self.root/"types.hpp").write_text(r["header"]);(self.root/"check.cpp").write_text(r["checks"]);self.assertEqual([n["reason"] for n in r["notes"]],["raw bytes: a nested class holds its outer class"])
            subprocess.run([c,*CHECK,str(self.root/"check.cpp")],check=True,capture_output=True,timeout=60)
    def test_statuses_names_and_gates(self):
        path=next(iter(self.objects.values()));self.assertEqual(self.read("rf::Missing")["status"],"not_found");c=self.read("CStyle")["matches"][0];self.assertEqual((c["spelling"],[f["path"] for f in c["fields"]]),("typedef",["first","nested","nested.second"]))
        with self.assertRaises(ValueError):header(path,"CStyle","types.hpp",authorized=True)
        for bad in ("","a;b","x/*y","a\"b","1x","a:::b","a\nb",None,"x"*300):self.assertFalse(valid_name(bad));self.assertRaises(ValueError,layout,path,bad,authorized=True)
        for call in (lambda:layout(path,"rf::Vec",authorized=False),lambda:inventory(path,authorized=False),lambda:header(path,"rf::Vec","t.hpp",authorized=False)):self.assertRaises(ValueError,call)
        r=inventory(path,authorized=True,contains="rf::pl");self.assertEqual([(t["name"],t["polymorphic"]) for t in r["types"]],[("rf::Player",True),("rf::Player::Inner",False)])
        plain=self.root/"plain.o";subprocess.run([COMPILERS[0],"-c",str(FIXTURES/"classes.cpp"),"-o",str(plain)],check=True,capture_output=True,timeout=60);self.assertEqual(self.read("rf::Vec",plain)["status"],"no_debug_info")
    def test_damaged_files_fail_cleanly(self):
        good=next(iter(self.objects.values())).read_bytes();p=self.root/"bad.o"
        for i in range(0,len(good),max(1,len(good)//150)):
            bad=bytearray(good);bad[i]^=0xff;p.write_bytes(bytes(bad))
            try:self.read("rf::Player",p)
            except ValueError:pass
        for raw in (b"\x7fELF",b"MZ",good[:200],good[:len(good)//2],b"x"*100):
            p.write_bytes(raw);self.assertRaises(ValueError,Dwarf,p)
        link=self.root/"link";link.symlink_to(next(iter(self.objects.values())));self.assertRaises(ValueError,Dwarf,link)
    @unittest.skipUnless("clang++" in COMPILERS,"clang++")
    def test_other_machines(self):
        src=self.root/"m.cpp";src.write_text("struct M { char c; void* p; long long n; unsigned b:3; } m;\n")
        for target,machine,size,at in (("i386-linux-gnu","EM_386",20,4),("aarch64-linux-gnu","EM_AARCH64",32,8)):
            obj=self.root/"m.o";subprocess.run(["clang++","--target="+target,"-g","-c",str(src),"-o",str(obj)],check=True,capture_output=True,timeout=60)
            r=self.read("M",obj);self.assertEqual((r["abi"]["machine"],r["matches"][0]["size_bytes"],self.fields(r)["p"]["offset_bytes"]),(machine,size,at))
    def test_cli(self):
        path=next(iter(self.objects.values()));code,out=v19.cli("type-layout",path,"rf::Player","--authorized");self.assertEqual((code,json.loads(out)["classification"]),(0,"observed"))
        self.assertEqual(v19.cli("type-list",path,"--authorized")[0],0);self.assertEqual(v19.cli("type-header",path,"rf::Player","--out",self.root/"draft","--authorized")[0],0);self.assertEqual({p.name for p in (self.root/"draft").iterdir()},{"types.hpp","layout_check.cpp","report.json"})
        self.assertEqual(v19.cli("type-layout",path,"rf::Missing","--authorized")[0],1)

PROGRAM={"record":"program","pointer_size":8,"big_endian":False,"processor":"x86"}
def field(name,offset,size,type_="int",**kw):return {"name":name,"default_name":False,"offset":offset,"size":size,"type":type_,"composite":None,**kw}
def record(path,size,*fields,kind="struct",**kw):return {"record":kind,"name":path.rsplit("/",1)[1],"path":path,"archive":None,"size":size,"undefined":False,"fields":list(fields),"fields_total":len(fields),**kw}
def export(*rows,complete=True):return b"".join(json.dumps(r).encode()+b"\n" for r in (PROGRAM,*rows,{"record":"end","types":len(rows),"complete":complete}))

class GhidraTypeTests(v19.Base):
    ROWS=(record("/game/Payload",8,field("whole",0,4),field("raw",0,8,"byte[8]"),kind="union"),
          record("/auto_structs/astruct",24,field("field0_0x0",0,4,default_name=True),field("payload",4,8,"PAYLOAD",composite="/game/Payload"),{**field("bits",12,4,"uint:3"),"bit_size":3,"bit_offset":2},field("next",16,8,"astruct *")),
          record("/DWARF/a/Same",4,field("x",0,4)),record("/other/Same",4,field("x",0,4)))
    def run_dir(self,raw=None):
        raw=export(*GhidraTypeTests.ROWS) if raw is None else raw;d=self.root/"run";d.mkdir(exist_ok=True);functions=json.dumps({"name":"main","address":"1000","status":"ok","pseudo_c":"int main(void);"}).encode()+b"\n"
        (d/"functions.jsonl").write_bytes(functions);(d/"types.jsonl").write_bytes(raw)
        (d/"ghidra-run.json").write_text(json.dumps({"status":"ok","functions_sha256":digest_bytes(functions),"types_sha256":digest_bytes(raw),"tool_version":"12.2","input":{"sha256":v19.SHA}}));return d
    def test_report_is_inferred(self):
        d=self.run_dir();r=ghidra_layout(d,"astruct",authorized=True);self.assertEqual((r["status"],r["classification"],r["abi"]["machine"],r["matches"][0]["origin"]),("found","inferred","EM_X86_64","automatic_structure"))
        self.assertEqual([(f["path"],f["offset_bytes"],f["bit_offset"]) for f in r["matches"][0]["fields"]],[("field0_0x0",0,None),("payload",4,None),("payload.whole",4,None),("payload.raw",4,None),("bits",None,98),("next",16,None)])
        self.assertEqual(ghidra_layout(d,"Same",authorized=True)["status"],"ambiguous");self.assertEqual(ghidra_layout(d,"/DWARF/a/Same",authorized=True)["matches"][0]["origin"],"debug_information");self.assertEqual(ghidra_inventory(d,authorized=True)["total"],4)
        self.assertRaises(ValueError,ghidra_layout,d,"Same",authorized=False);(d/"types.jsonl").write_bytes(export());self.assertRaises(ValueError,ghidra_layout,d,"astruct",authorized=True)
    def test_malformed_exports(self):
        for raw in (b"",b"{}\n",b"[]\n",export(record("/x/A",4,field("a",-1,4))),export(record("/x/A",4),record("/x/A",4)),export({**record("/x/A",4),"record":"class"}),export(record("/x/A",4,field("a",0,4,bit_size=9999)))):self.assertRaises(ValueError,parse,raw)
        self.assertFalse(parse(export(*self.ROWS,complete=False))[2]);self.assertFalse(parse(export(*self.ROWS).rsplit(b"\n",2)[0]+b"\n")[2])
        loop=(record("/x/A",8,field("b",0,8,"B",composite="/x/B")),record("/x/B",8,field("a",0,8,"A",composite="/x/A")));self.assertEqual(len(ghidra_layout(self.run_dir(export(*loop)),"A",authorized=True)["matches"][0]["fields"]),2)
    def test_packet_keeps_observed_and_inferred_apart(self):
        d=self.run_dir();r=ghidra_layout(d,"astruct",authorized=True);(self.root/"g.json").write_text(json.dumps(r));packet=prepare(d,self.root/"packet",authorized=True,layouts=[self.root/"g.json"])
        self.assertEqual(packet["layouts"][0]["evidence_id"],"G0001");load_packet(self.root/"packet/packet.json");self.assertIn("G-numbered",(self.root/"packet/TASK.md").read_text())
        with self.assertRaises(ValueError):assertions(packet,"t.h")
        self.assertEqual(assertions(packet,"t.h",include_inferred=True)["inferred_checked"],1)
        for kind,refs,status in (("inferred",["G0001"],"ready_for_human_review"),("observed",["G0001"],"invalid"),("observed",["G0001","F0001"],"ready_for_human_review")):
            p=self.root/"p.json";p.write_text(json.dumps({"schema_version":1,"packet_id":packet["packet_id"],"agent":"x","files":[{"path":"t.h","content":"struct astruct;"}],"claims":[{"id":"a","classification":kind,"statement":"s","evidence_ids":refs}]}));self.assertEqual(validate(self.root/"packet/packet.json",p)["status"],status)
        bad=json.loads(json.dumps(packet["layouts"]));bad[0]["classification"]="observed";self.assertRaises(ValueError,check_entries,bad)
        for change in ({"type_name":"a;b"},{"extra":1},{"size_bytes":-1},{"bases":[{}]}):self.assertRaises(ValueError,check_entries,[{**packet["layouts"][0],**change}])
        with self.assertRaises(ValueError):collect([self.root/"g.json",self.root/"g.json"],v19.SHA)
        with self.assertRaises(ValueError):collect([self.root/"g.json"],"b"*64)
    def test_compare_by_position(self):
        d=self.run_dir();a=ghidra_layout(d,"astruct",authorized=True);b=json.loads(json.dumps(a));b["classification"]="observed";b["matches"][0]["fields"][0]["path"]="rank"
        r=compare_types(b,a);self.assertEqual((r["status"],r["names"]),("inferred_agreement",[{"item":"offset 0","target":"rank","candidate":"field0_0x0"}]))
        b["matches"][0]["fields"][-1]["offset_bytes"]=20;r=compare_types(b,a);self.assertEqual((r["status"],len(r["differences"])),("inferred_difference",2));self.assertEqual(compare_types({**b,"status":"not_found","matches":[]},a)["status"],"inconclusive")
    def test_adapter_exports_types(self):
        home=self.root/"home";(home/"support").mkdir(parents=True);(home/"support/analyzeHeadless").write_text("");(home/"support/analyzeHeadless.bat").write_text("");target=self.root/"t.bin";target.write_bytes(b"\x7fELF"+bytes(60));calls=[]
        def fake(raw):
            def go(args,timeout):
                calls.append(args);Path(args[args.index("RFExport.java")+1]).write_text(json.dumps({"name":"f","status":"ok","pseudo_c":"x"})+"\n")
                if "RFTypes.java" in args:Path(args[args.index("RFTypes.java")+1]).write_bytes(raw)
                return {"status":"ok"}
            return go
        for i,(raw,kw,key) in enumerate(((export(*self.ROWS),{},"types_sha256"),(b"broken",{},"types_error"),(b"",{"max_types":0},None))):
            with patch.object(ghidra,"run_tool",side_effect=fake(raw)):r=ghidra.decompile(target,self.root/f"o{i}",home,authorized=True,**kw)
            self.assertEqual(r["status"],"ok");self.assertTrue(key in r if key else not any(k.startswith("types") for k in r))
        self.assertNotIn("RFTypes.java",calls[-1])
    @unittest.skipUnless(shutil.which("javac") and shutil.which("java"),"JDK")
    def test_export_script_with_stand_ins(self):
        stubs=FIXTURES/"ghidra_stubs";script=Path(ghidra.__file__).parent/"ghidra_scripts/RFTypes.java";out=self.root/"types.jsonl"
        p=subprocess.run(["javac","-d",str(self.root/"classes"),"-sourcepath",str(stubs),str(stubs/"Main.java"),str(script)],capture_output=True,text=True,timeout=120)
        if p.returncode and "record" in p.stderr:self.skipTest("Java 16 or later")
        self.assertEqual(p.returncode,0,p.stderr);subprocess.run(["java","-cp",str(self.root/"classes"),"Main",str(out),"100"],check=True,capture_output=True,timeout=60)
        d=self.run_dir(out.read_bytes());r=ghidra_layout(d,"astruct",authorized=True);self.assertEqual([f["path"] for f in r["matches"][0]["fields"]],["field0_0x0","payload","payload.whole","payload.raw","bits"]);self.assertEqual(len(r["matches"][0]["notes"]),1)
        subprocess.run(["java","-cp",str(self.root/"classes"),"Main",str(out),"1"],check=True,capture_output=True,timeout=60);self.assertFalse(parse(out.read_bytes())[2])

class BehaviorTests(v19.Base):
    PIN="sha256:"+"c"*64
    def session(self,**code):
        d=GhidraTypeTests.run_dir(self);packet=prepare(d,self.root/"packet",authorized=True);root=self.root/"session";init_session(self.root/"packet/packet.json",root)
        for agent,text in code.items():
            p=self.root/(agent+".json");p.write_text(json.dumps({"schema_version":1,"packet_id":packet["packet_id"],"agent":agent,"files":[{"path":"main.c","content":text}],"claims":[{"id":"a","classification":"observed","statement":"s","evidence_ids":["F0001"]}]}));self.assertEqual(import_proposal(root,agent,p)["status"],"ready_for_human_review")
        return root
    def cases(self,*rows,**kw):p=self.root/"cases.json";p.write_text(json.dumps({"schema_version":1,"cases":list(rows),**kw}));return p
    def go(self,outcomes,cases=None,**kw):
        """Runs the comparison with a fake container runner. Nothing is executed."""
        root=self.session(gpt="int main(void){return 0;}",claude="int main(void){return 1-1;}");seen=[]
        def fake(command,name,stdin,timeout,cap):
            seen.append(command);agent="gpt" if "/gpt/" in " ".join(command).replace("\\","/") else "claude"
            if name.startswith("rf-compile-"):return ("ok",0,b"\x7fELF"+agent.encode(),b"") if outcomes[agent] else ("ok",1,b"",b"error: x")
            rows=outcomes[agent];return rows.pop(0) if len(rows)>1 else rows[0]
        with patch.object(behavior,"pin_image",return_value=self.PIN),patch.object(behavior,"_environment",return_value={"docker":"0","security_options":"seccomp"}),patch.object(behavior,"execute",side_effect=fake):
            r=behavior.compare(root,"gpt","claude",cases or self.cases({"id":"one","args":["--x","; rm"],"stdin":"in"}),"img",self.root/"r.json",authorized=True,allow_execution=True,**kw)
        return r,seen
    def test_results(self):
        ok=("ok",0,b"5\n",b"")
        for a,b,status,case in (([ok],[ok],"observed_match","match"),([ok],[("ok",0,b"6\n",b"")],"observed_difference","difference"),([ok],[("ok",1,b"5\n",b"")],"observed_difference","difference"),
                                ([ok],[ok,("ok",0,b"7\n",b"")],"inconclusive","unstable"),([ok],[("timeout",None,b"",b"")],"inconclusive","inconclusive"),([ok],[],"build_failed",None)):
            with self.subTest(status=status,case=case):
                r,seen=self.go({"gpt":a,"claude":b});self.assertEqual((r["status"],r["cases"][0]["status"] if r["cases"] else None),(status,case));self.assertEqual(json.loads((self.root/"r.json").read_text())["report_id"],r["report_id"])
                for c in seen:
                    for flag in ("--network=none","--read-only","--cap-drop=ALL","--pull=never","--user=65534:65534","--ipc=none","--security-opt=no-new-privileges"):self.assertIn(flag,c)
                    self.assertIn(self.PIN,c);self.assertTrue(all(x.endswith(",readonly") for x in c if x.startswith("type=bind")));self.assertNotIn("--privileged",c)
            for p in ("run","packet","session"):shutil.rmtree(self.root/p)
            (self.root/"r.json").unlink()
    def test_expected_results(self):
        r,_=self.go({"gpt":[("ok",0,b"5\n",b"")],"claude":[("ok",0,b"6\n",b"")]},self.cases({"id":"a","expected":{"exit":0,"stdout":"5\n","stderr":""}}));self.assertEqual([v["meets_expected"] for v in r["cases"][0]["observations"].values()],[True,False])
    def test_gates_and_inputs(self):
        root=self.session(gpt="int main(void){return 0;}",claude="int main(void){return 0;}");good=self.cases({"id":"a"});base=dict(authorized=True,allow_execution=True)
        with patch.object(subprocess,"Popen") as popen,patch.object(subprocess,"run") as run:
            for kw,args in (({"authorized":False},{}),({"allow_execution":False},{}),({},{"second":"gpt"}),({"repeats":1},{}),({"timeout":0},{}),({},{"image":"--privileged"}),({},{"out":good})):
                a={"second":"claude","image":"img","out":self.root/"r.json",**args};self.assertRaises(ValueError,behavior.compare,root,"gpt",a["second"],good,a["image"],a["out"],**{**base,**kw})
            popen.assert_not_called();run.assert_not_called()
        for rows,extra in (([],{}),([{"id":"a"},{"id":"a"}],{}),([{"id":"a","args":["x"*300]}],{}),([{"id":"a","args":["a\0b"]}],{}),([{"id":"a","env":{}}],{}),([{"id":"a","expected":{"exit":0}}],{}),([{"id":"a"}]*51,{}),([{"id":"a"}],{"harness":{"path":"../x.c","content":"x"}}),([{"id":"a"}],{"image":"x"})):self.assertRaises(ValueError,behavior.load_cases,self.cases(*rows,**extra))
        with patch.object(behavior.subprocess,"run",side_effect=OSError):self.assertRaises(ValueError,behavior._environment)
    def test_null_and_invalid_unicode_inputs(self):
        for row,extra in (({"id":"a","expected":None},{}),({"id":"a"},{"harness":None}),({"id":"a","stdin":"\ud800"},{})):
            with self.assertRaises(ValueError):behavior.load_cases(self.cases(row,**extra))
    def test_runner_limits(self):
        # The bounded runner itself, on this interpreter with original one-liners instead of a container.
        go=lambda code,timeout=20,cap=1000,stdin=b"":behavior.execute([sys.executable,"-c",code],"rf-none",stdin,timeout,cap)
        with patch.object(behavior,"_remove") as remove:
            self.assertEqual(go("import os,sys;os.write(1,sys.stdin.read().encode()+b'\\n');sys.stderr.write('e');sys.exit(3)",stdin=b"hi"),("ok",3,b"hi\n",b"e"));remove.assert_not_called()
            state,code,out,_=go("while True:print('x'*1000)");self.assertEqual((state,code,len(out)),("output_limit",None,1000));self.assertEqual(go("import time;time.sleep(30)",timeout=1)[0],"timeout");self.assertEqual(remove.call_count,2)
            self.assertEqual(go("import sys;sys.exit(125)")[0],"runner_error")

class StarterTests(v19.Base):
    def test_ue4ss_starter_passes_the_reader(self):
        self.assertEqual(v19.cli("mod-scaffold","--kind","ue4ss-lua","--slug","my_mod","--out",self.root/"s","--authorized")[0],0);self.assertEqual(v19.cli("mod-sdk-review",self.root/"s","--rehearse","--authorized")[0],0)
        (self.root/"s/Mods/mods.txt").write_text("my_mod : 1\n");r=ue4ss_review(self.root/"s/Mods",authorized=True);self.assertEqual((r["status"],r["ordered"]),("consistent",["my_mod"]))
    def test_skse_starter_is_complete_source(self):
        self.assertEqual(v19.cli("mod-scaffold","--kind","skse","--slug","my_plugin","--out",self.root/"s","--authorized")[0],0);self.assertEqual(v19.cli("mod-sdk-review",self.root/"s","--rehearse","--authorized")[0],0)
        (self.root/"s/src/plugin.cpp").write_text("int x;");
        with self.assertRaises(SystemExit):v19.cli("mod-sdk-review",self.root/"s","--authorized")
    @unittest.skipUnless(shutil.which("clang++") and shutil.which("lld-link"),"clang++ and lld-link")
    def test_built_starter_and_pe_debug_information(self):
        v19.cli("mod-scaffold","--kind","skse","--slug","my_plugin","--out",self.root/"s","--authorized");obj=self.root/"p.obj";dll=self.root/"p.dll";build=["clang++","--target=x86_64-pc-windows-msvc","-std=c++17","-ffreestanding","-gdwarf-5","-c",str(self.root/"s/src/plugin.cpp"),"-o",str(obj)]
        self.assertNotEqual(subprocess.run(build,capture_output=True,timeout=60).returncode,0)
        subprocess.run([*build,"-DRF_RUNTIME=1,6,1170"],check=True,capture_output=True,timeout=60);subprocess.run(["lld-link","/dll","/noentry","/nodefaultlib","/debug:dwarf",f"/out:{dll}",str(obj)],check=True,capture_output=True,timeout=60)
        self.assertEqual([inspect(dll,authorized=True,runtime=v)["status"] for v in ("1.6.1170","1.6.640")],["declared_compatible","declared_incompatible"])
        r=layout(dll,"VersionData",authorized=True);self.assertEqual((r["format"],r["status"],r["matches"][0]["size_bytes"]),("PE","found",848))

if __name__=="__main__":unittest.main()
