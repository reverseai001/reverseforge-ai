import json
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
from reverseforge import bepinex,oracle,vm_runner
from reverseforge.behavior import load_cases
from reverseforge.dotnet_metadata import Assembly,NotManaged
from reverseforge.evidence import digest_bytes,digest_object,prepare
from reverseforge.layout_evidence import assertions,type_entry
from reverseforge.pdb_reader import codeview_identity
from reverseforge.pdb_symbols import info,symbols
from reverseforge.template_draft import draft,inventory as templates
from reverseforge.type_header import header
from reverseforge.dwarf_reader import Entry
from reverseforge.type_layout import Session,inventory,layout
from reverseforge.ue4ss import review as ue4ss_review

FIXTURES=Path(__file__).parent/"fixtures"
CHECK=["-std=c++17","-fsyntax-only","-fno-access-control","-Wno-invalid-offsetof"]
COMPILERS=[c for c in ("g++","clang++") if shutil.which(c) and sys.platform!="win32"]  # ELF objects are expected
WINDOWS=shutil.which("clang++") and shutil.which("lld-link")
TARGETS=("x86_64","i686","aarch64")

def sh(*command,**kw):return subprocess.run([str(c) for c in command],capture_output=True,text=True,timeout=120,**kw)

@unittest.skipUnless(COMPILERS,"C++ compiler")
class TemplateTests(v19.Base):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup);cls.objects={}
        for c in COMPILERS:
            out=cls.objects[c]=Path(cls.temp.name)/(c+".o");subprocess.run([c,"-std=c++17","-g",*(["-fstandalone-debug"] if c=="clang++" else []),"-c",str(FIXTURES/"templates.cpp"),"-o",str(out)],check=True,capture_output=True)
    def compiles(self,r):
        (self.root/"types.hpp").write_text(r["header"]);(self.root/"check.cpp").write_text(r["checks"])
        for c in COMPILERS:
            p=sh(c,*CHECK,"-I",self.root,self.root/"check.cpp");self.assertEqual(p.returncode,0,(r.get("template") or r.get("type"),c,p.stderr[:800]))
    def test_every_template_is_drafted_and_checked(self):
        for path in self.objects.values():
            found=[t["template"] for t in templates(path,authorized=True,contains="rf::")["templates"] if t["instances"]>1];self.assertEqual(found,["rf::"+n for n in ("Box","Cond","Fn","Odd","Special","Table","Wrap")])
            for name in found:
                r=draft(path,name,"types.hpp",authorized=True);self.assertEqual((r["status"],r["classification"]),("drafted","inferred"),(name,r));self.compiles(r)
    def test_number_patterns_and_specialization(self):
        path=self.objects[COMPILERS[0]];r=draft(path,"rf::Odd","types.hpp",authorized=True);n=r["parameters"][1]["name"]
        self.assertEqual([p["kind"] for p in r["parameters"]],["type","value"]);self.assertIn(f"[{n} + 1]",r["header"].replace("(","").replace(")",""))
        r=draft(path,"rf::Special","types.hpp",authorized=True);self.assertEqual(r["specializations"],["rf::Special<char>"])
        self.assertEqual(draft(path,"rf::None","types.hpp",authorized=True)["status"],"not_found")
        with self.assertRaises(ValueError):draft(path,"rf::Odd<char, 3>","types.hpp",authorized=True)
        with self.assertRaises(ValueError):draft(path,"rf::Odd","types.hpp",authorized=False)
    def test_instance_as_base_in_a_header(self):
        for path in self.objects.values():
            r=header(path,"rf::Wrap<float>","types.hpp",authorized=True);self.assertEqual(r["notes"],[]);self.assertIn("template <> struct Wrap<float>",r["header"]);self.assertTrue(r["templates"]);self.compiles(r)
    def test_compiler_made_static_member_is_not_reported(self):
        # Clang 21 adds this entry to every polymorphic class. Added by hand here, so older compilers cover it too.
        src=self.root/"s.cpp";src.write_text("struct S { virtual void f(); static int count; int x; };\nvoid S::f() {}\nint S::count;\nS s;\n")
        for c in COMPILERS:
            out=self.root/(c+".o");subprocess.run([c,"-std=c++17","-g","-c",str(src),"-o",str(out)],check=True,capture_output=True)
            self.assertEqual([m["name"] for m in layout(out,"S",authorized=True)["matches"][0]["static_members"]],["count"]);r=header(out,"S","types.hpp",authorized=True);self.assertEqual(r["notes"],[]);self.assertIn("static int count",r["header"])
            with Session(out) as session:
                e=next(e for e in session.types.d.entries.values() if e.tag in ("structure","class") and e.name=="S" and not e.get("declaration"));before=session.types.read(e)["static_members"]
                for tag in ("variable","member"):e.children.append(Entry(e.offset,tag,{"name":"_vtable$","external":True,"declaration":True,"artificial":True},e,e.unit))
                self.assertEqual(session.types.read(e)["static_members"],before)
    def test_simple_template_names(self):
        if "clang++" not in COMPILERS:self.skipTest("clang++")
        out=self.root/"s.o";subprocess.run(["clang++","-std=c++17","-g","-gsimple-template-names","-c",str(FIXTURES/"templates.cpp"),"-o",str(out)],check=True,capture_output=True)
        self.assertEqual(layout(out,"rf::Box<short, 5>",authorized=True)["status"],"found");self.compiles(header(out,"rf::Wrap<float>","types.hpp",authorized=True))
    def test_wrong_header_is_caught(self):
        r=draft(self.objects[COMPILERS[0]],"rf::Box","types.hpp",authorized=True);(self.root/"check.cpp").write_text(r["checks"]);(self.root/"types.hpp").write_text(r["header"].replace("used;","used; long long extra;"))
        self.assertNotEqual(sh(COMPILERS[0],*CHECK,"-I",self.root,self.root/"check.cpp").returncode,0)
    def test_cli(self):
        path=self.objects[COMPILERS[0]];self.assertEqual(v19.cli("template-list",path,"--contains","rf::Odd","--authorized")[0],0);out=self.root/"d"
        self.assertEqual(v19.cli("template-draft",path,"rf::Odd","--out",out,"--authorized")[0],0);self.assertEqual(sorted(p.name for p in out.iterdir()),["layout_check.cpp","report.json","types.hpp"])
        self.assertEqual(v19.cli("template-draft",path,"rf::None","--out",self.root/"e","--authorized")[0],1);self.assertFalse((self.root/"e").exists())

@unittest.skipUnless(WINDOWS,"clang++ and lld-link")
class PdbTests(v19.Base):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.addClassCleanup(cls.temp.cleanup);cls.dlls={t:cls.build(t,Path(cls.temp.name)/t) for t in TARGETS}
    @staticmethod
    def compiler(target):return ["clang++",f"--target={target}-pc-windows-msvc","-std=c++17","-ffreestanding","-fno-access-control","-Wno-invalid-offsetof","-I",str(FIXTURES/"windows")]
    @classmethod
    def build(cls,target,where):
        where.mkdir();dll=where/"game.dll";obj=where/"game.obj"
        subprocess.run([*cls.compiler(target),"-g","-gcodeview","-fstandalone-debug","-c",str(FIXTURES/"windows/game.cpp"),"-o",str(obj)],check=True,capture_output=True)
        subprocess.run(["lld-link","/dll","/noentry","/nodefaultlib","/force","/debug",f"/out:{dll}",str(obj)],capture_output=True)
        if not dll.with_suffix(".pdb").exists():raise AssertionError("lld-link wrote no PDB")
        return dll
    def names(self,dll):return [t["name"] for t in inventory(dll,authorized=True,pdb=dll.with_suffix(".pdb"),contains="rf::")["types"]]
    def test_original_header_passes_the_generated_checks(self):
        for target,dll in self.dlls.items():
            rows=[type_entry(layout(dll,n,authorized=True,pdb=dll.with_suffix(".pdb")),i+1) for i,n in enumerate(self.names(dll))];self.assertGreater(len(rows),25)
            a=assertions({"layouts":rows},"game.hpp","cpp");self.assertGreater(a["assertions"],250);(self.root/"c.cpp").write_text(a["source"])
            p=sh(*self.compiler(target),"-fsyntax-only",self.root/"c.cpp");self.assertEqual(p.returncode,0,(target,p.stderr[:800]))
    def test_changed_original_is_caught(self):
        dll=self.dlls["x86_64"];rows=[type_entry(layout(dll,"rf::Four",authorized=True,pdb=dll.with_suffix(".pdb")),1)];(self.root/"cstdint").write_text((FIXTURES/"windows/cstdint").read_text())
        (self.root/"game.hpp").write_text((FIXTURES/"windows/game.hpp").read_text().replace("push, 4","push, 8"));(self.root/"c.cpp").write_text(assertions({"layouts":rows},"game.hpp","cpp")["source"])
        self.assertNotEqual(sh(*self.compiler("x86_64")[:-2],"-I",self.root,"-fsyntax-only",self.root/"c.cpp").returncode,0)
    def test_drafted_headers_compile(self):
        for target,dll in self.dlls.items():
            pdb=dll.with_suffix(".pdb")
            drafts=[header(dll,"rf::"+n,"types.hpp",authorized=True,pdb=pdb) for n in ("Player","Mixed","Bits","Four","Tight","HoldsWide","Both","Virtual","Pointers","Uses")]+[draft(dll,"rf::"+n,"types.hpp",authorized=True,pdb=pdb) for n in ("Box","Wrap")]
            for r in drafts:
                self.assertEqual(r["status"],"drafted");(self.root/"types.hpp").write_text(r["header"]);(self.root/"check.cpp").write_text(r["checks"])
                p=sh(*self.compiler(target),"-I",self.root,"-fsyntax-only",self.root/"check.cpp");self.assertEqual(p.returncode,0,(target,r.get("template") or r.get("type"),p.stderr[:800]))
    def test_identity(self):
        dll=self.dlls["x86_64"];pdb=dll.with_suffix(".pdb");wanted=codeview_identity(dll);r=info(dll,authorized=True);self.assertEqual((r["status"],r["separate_pdb"]),("needs_pdb",wanted))
        r=info(dll,authorized=True,pdb=pdb);self.assertEqual((r["status"],r["pdb"]["guid"]),("matched",wanted["guid"]));self.assertEqual(info(pdb,authorized=True)["status"],"read")
        for f in (info,symbols):
            with self.assertRaises(ValueError):f(dll,authorized=True,pdb=self.dlls["i686"].with_suffix(".pdb"))
        with self.assertRaises(ValueError):layout(dll,"rf::Vec",authorized=True,pdb=self.dlls["i686"].with_suffix(".pdb"))
        self.assertEqual(layout(dll,"rf::Vec",authorized=True)["status"],"no_debug_info")
    def test_symbols(self):
        dll=self.dlls["x86_64"];pdb=dll.with_suffix(".pdb");r=symbols(dll,authorized=True,pdb=pdb,contains="rf::Player::tick",kind="function");self.assertEqual((r["status"],r["total"]),("listed",1));self.assertTrue(r["symbols"][0]["rva"]>0 and r["symbols"][0]["size_bytes"]>0)
        rows={x["name"]:x for x in symbols(dll,authorized=True,pdb=pdb,kind="data")["symbols"]};self.assertEqual(rows["rf::player"]["type"],"rf::Player")
        self.assertEqual(symbols(pdb,authorized=True,limit=1)["status"],"partial")
        with self.assertRaises(ValueError):symbols(pdb,authorized=False)
        if shutil.which("llvm-pdbutil"):self.assertIn(symbols(dll,authorized=True,pdb=pdb,contains="rf_add",kind="function")["symbols"][0]["name"],sh("llvm-pdbutil","dump","-symbols",pdb).stdout)
    def test_damaged_files_fail_cleanly(self):
        raw=self.dlls["x86_64"].with_suffix(".pdb").read_bytes();rng=random.Random(22);bad=self.root/"bad.pdb";good=0
        for i in range(120):
            if i%4==0:data=raw[:rng.randrange(len(raw))]
            else:
                data=bytearray(raw)
                for _ in range(rng.choice((1,8,200))):data[rng.randrange(len(raw))]=rng.randrange(256)
            bad.write_bytes(data)
            for act in (lambda:symbols(bad,authorized=True),lambda:layout(bad,"rf::Player",authorized=True),lambda:header(bad,"rf::Uses","types.hpp",authorized=True)):
                try:act();good+=1
                except ValueError:pass
        self.assertGreater(good,0)
    def test_cli(self):
        dll=self.dlls["x86_64"];pdb=dll.with_suffix(".pdb")
        for a in (("type-layout",dll,"rf::Player"),("type-list",dll),("template-list",dll),("pdb-info",dll),("pdb-symbols",dll,"--kind","function")):self.assertEqual(v19.cli(*a,"--pdb",pdb,"--authorized")[0],0,a)
        self.assertEqual(v19.cli("type-header",dll,"rf::Player","--pdb",pdb,"--out",self.root/"h","--authorized")[0],0);self.assertEqual(v19.cli("pdb-info",dll,"--authorized")[0],1)

class OracleTests(v19.Base):
    PROGRAM="#!/bin/sh\necho \"got $1\"\ncat\nexit 3\n"
    def kit(self,program=PROGRAM,cases=None,**kw):
        self.program=self.root/"original";self.program.write_text(program);self.program.chmod(0o755);run=self.root/"run";run.mkdir()
        raw=json.dumps({"name":"f","address":"1000","status":"ok","pseudo_c":"int f(void);"}).encode()+b"\n";(run/"functions.jsonl").write_bytes(raw)
        (run/"ghidra-run.json").write_text(json.dumps({"status":"ok","functions_sha256":digest_bytes(raw),"input":{"sha256":digest_bytes(self.program.read_bytes())}}));self.packet=prepare(run,self.root/"packet",authorized=True)
        self.cases=self.root/"cases.json";self.cases.write_text(json.dumps({"schema_version":1,"cases":cases or [{"id":"a","args":["x"],"stdin":"in\n"},{"id":"b"}]}));return oracle.request(self.root/"packet/packet.json",self.cases,self.root/"kit",authorized=True,**kw)
    def observe(self,change=None):
        r=json.loads((self.root/"kit/request.json").read_text());rows=[{"id":c["id"],"runs":[vm_runner.run_once(str(self.program),c["args"],c["stdin"].encode(),5) for _ in range(r["repeats"])]} for c in r["cases"]]
        o={"schema_version":1,"kind":"oracle-observations","request_id":r["request_id"],"target_sha256":r["target_sha256"],"environment":{"label":"test","system":"Linux","release":"1","machine":"x"},"cases":rows}
        if change:change(o)
        p=self.root/"obs.json";p.write_text(json.dumps(o));return p
    def load(self,name="imported.json",**kw):return oracle.import_result(self.root/"kit/request.json",self.root/"obs.json",self.root/name,authorized=True,**kw)
    @unittest.skipUnless(shutil.which("sh") and sys.platform!="win32","POSIX shell")
    def test_round_trip(self):
        self.assertEqual(self.kit()["status"],"written");self.observe();r=self.load();self.assertEqual((r["status"],r["cases"]),("imported",2))
        d=load_cases(self.root/"imported.json");self.assertEqual(d["cases"][0]["expected"],{"exit":3,"stdout":"got x\nin\n","stderr":""});self.assertEqual(d["oracle"]["packet_id"],self.packet["packet_id"])
        with self.assertRaises(ValueError):self.load()
    @unittest.skipUnless(shutil.which("sh") and sys.platform!="win32","POSIX shell")
    def test_kit_runner(self):
        self.kit(repeats=2);kit=self.root/"kit";run=lambda *a:sh(sys.executable,kit/"vm_runner.py","--program",self.program,"--label","test",*a)
        p=run();self.assertEqual(p.returncode,2);self.assertFalse((kit/"observations.json").exists());self.assertEqual(run("--confirm-isolated-vm").returncode,0)
        self.assertEqual(v19.cli("oracle-import",kit/"request.json",kit/"observations.json","--out",self.root/"i.json","--authorized")[0],0)
        self.program.write_text(self.PROGRAM+"#");self.assertEqual(run("--confirm-isolated-vm","--out",self.root/"o2").returncode,2)
    def test_what_cannot_be_an_expectation(self):
        self.kit(cases=[{"id":n} for n in ("ok","moves","slow","binary","crlf")])
        good={"state":"ok","exit":0,"stdout":b"a\n".hex(),"stderr":""}
        def change(o):
            for row,first in zip(o["cases"],(good,good,{"state":"timeout","exit":None,"stdout":"","stderr":""},{**good,"stdout":"ff"},{**good,"stdout":b"a\r\n".hex()})):row["runs"]=[dict(first) for _ in range(3)]
            o["cases"][1]["runs"][2]["stdout"]=b"b\n".hex()
        self.program.chmod(0o644);self.observe(change);r=self.load(newlines="lf");self.assertEqual((r["status"],r["cases"],{x["id"]:x["reason"] for x in r["excluded"]}),("imported_partial",2,{"moves":"unstable","slow":"timeout","binary":"not_utf8_text"}))
        rows={c["id"]:c for c in load_cases(self.root/"imported.json")["cases"]};self.assertEqual(rows["crlf"]["expected"]["stdout"],"a\n")
    def test_mismatches_are_refused(self):
        self.kit();run=lambda:{"state":"ok","exit":0,"stdout":"","stderr":""}
        def fill(o):
            for row in o["cases"]:row["runs"]=[run() for _ in range(3)]
        changes=(lambda o:o.update(target_sha256="b"*64),lambda o:o.update(request_id="b"*64),lambda o:o["cases"].pop(),lambda o:o["cases"][0]["runs"].pop(),lambda o:o["cases"][0]["runs"][0].update(stdout="zz"),lambda o:o["cases"][0]["runs"][0].update(exit=True),lambda o:o["environment"].update(label=" "))
        self.program.chmod(0o644)
        for c in changes:
            self.observe(lambda o:(fill(o),c(o)))
            with self.assertRaises(ValueError):self.load()
        self.assertFalse((self.root/"imported.json").exists());self.observe(fill);p=self.root/"kit/request.json";p.write_text(p.read_text().replace('"timeout_seconds": 10','"timeout_seconds": 11'))
        with self.assertRaises(ValueError):self.load()
    def test_request_validation_before_execution(self):
        self.kit()
        original=json.loads((self.root/"kit/request.json").read_text())
        for changed in ({**original,"repeats":1000},{**original,"timeout_seconds":0},{**original,"cases":[]},{**original,"request_id":"a"*64}):
            with self.assertRaises(ValueError):vm_runner.validate_request(changed)
        self.assertEqual(vm_runner.validate_request(original),original)
    def test_request_gates(self):
        self.kit()
        with self.assertRaises(ValueError):oracle.request(self.root/"packet/packet.json",self.cases,self.root/"k2",authorized=False)
        self.cases.write_text(json.dumps({"schema_version":1,"cases":[{"id":"a","expected":{"exit":0,"stdout":"","stderr":""}}]}))
        with self.assertRaises(ValueError):oracle.request(self.root/"packet/packet.json",self.cases,self.root/"k2",authorized=True)
        self.assertFalse((self.root/"k2").exists())
    def test_verdict(self):
        spec={"oracle":dict.fromkeys(("request_id","target_sha256","observations_sha256","environment","newlines","excluded"))};row=lambda a,b:{"id":"c","observations":{"gpt":{"meets_expected":a} if a is not None else {},"claude":{"meets_expected":b} if b is not None else {}}}
        for a,b,want in ((True,True,"all_meet"),(True,False,"some_meet"),(False,False,"none_meet"),(None,None,"inconclusive")):self.assertEqual(oracle.verdict(spec,[row(a,b)],["gpt","claude"])["status"],want)
        self.assertEqual(oracle.verdict(spec,[],["gpt","claude"])["status"],"not_run")

def managed(classes,*,name="Plugin",references=(("BepInEx",(5,4,22,0)),)):
    """Small .NET assembly with only metadata. classes: (name, flags, base type, [(attribute type, signature, value)])."""
    strings=bytearray(b"\0");blobs=bytearray(b"\0")
    def s(text):
        if not text:return 0
        at=len(strings);strings.extend(text.encode()+b"\0");return at
    def b(raw):at=len(blobs);blobs.extend(bytes([len(raw)])+raw);return at
    refs=[];members=[];attributes=[]
    def ref(full):
        if full not in refs:refs.append(full)
        return refs.index(full)+1
    defs=[struct.pack("<IHHHHH",0,s("<Module>"),0,0,1,1)]
    for i,(cls,flags,base,marks) in enumerate(classes,2):
        defs.append(struct.pack("<IHHHHH",flags,s(cls),0,ref(base)<<2|1 if base else 0,1,1))
        for kind,signature,value in marks:members.append(struct.pack("<HHH",ref(kind)<<3|1,s(".ctor"),b(signature)));attributes.append(struct.pack("<HHH",i<<5|3,len(members)<<3|3,b(value)))
    names=[struct.pack("<HHH",1<<2|2,s(r.rpartition(".")[2]),s(r.rpartition(".")[0])) for r in refs]
    tables={0:[struct.pack("<HHHHH",0,s(name+".dll"),0,0,0)],1:names,2:defs,10:members,12:attributes,32:[struct.pack("<IHHHHIHHH",0,1,0,0,0,0,0,s(name),0)],35:[struct.pack("<HHHHIHHHH",*v,0,0,s(n),0,0) for n,v in references]}
    tables={k:v for k,v in tables.items() if v}
    table=struct.pack("<IBBBBQQ",0,2,0,0,1,sum(1<<k for k in tables),0)+b"".join(struct.pack("<I",len(v)) for _,v in sorted(tables.items()))+b"".join(x for _,v in sorted(tables.items()) for x in v)
    pad=lambda d:bytes(d)+b"\0"*(-len(d)%4);streams=[("#~",pad(table)),("#Strings",pad(strings)),("#Blob",pad(blobs))]
    title=lambda n:pad(n.encode()+b"\0");head=b"BSJB"+struct.pack("<HHII",1,1,0,4)+b"v4\0\0"+struct.pack("<HH",0,len(streams));at=len(head)+sum(8+len(title(n)) for n,_ in streams);body=b""
    for n,d in streams:head+=struct.pack("<II",at+len(body),len(d))+title(n);body+=d
    metadata=head+body;section=struct.pack("<IHHII",72,2,5,0x1000+72,len(metadata))+bytes(72-16)+metadata
    optional=struct.pack("<H",0x10b)+bytes(90)+struct.pack("<I",16)+bytes(8*14)+struct.pack("<II",0x1000,72)+bytes(8)
    return b"MZ"+bytes(58)+struct.pack("<I",64)+b"PE\0\0"+struct.pack("<HHIIIHH",0x14c,1,0,0,0,len(optional),0x2102)+optional+(pe:=struct.pack("<8sIIII",b".text",len(section),0x1000,len(section),0x200)+bytes(16))+bytes(0x200-64-24-len(optional)-len(pe))+section

def text(*values):return b"".join(b"\xff" if v is None else bytes([len(v)])+v.encode() for v in values)
def attribute(kind,*values):
    if kind=="BepInPlugin":return ("BepInEx.BepInPlugin",b"\x20\3\1\x0e\x0e\x0e",b"\1\0"+text(*values)+b"\0\0")
    if kind=="BepInDependency" and isinstance(values[-1],int):return ("BepInEx.BepInDependency",b"\x20\2\1\x0e\x11\x05",b"\1\0"+text(values[0])+struct.pack("<i",values[1])+b"\0\0")
    if kind=="BepInDependency":return ("BepInEx.BepInDependency",b"\x20\2\1\x0e\x0e",b"\1\0"+text(*values)+b"\0\0")
    return ("BepInEx."+kind,b"\x20\1\1\x0e",b"\1\0"+text(*values)+b"\0\0")

class BepInExTests(v19.Base):
    BASE="BepInEx.BaseUnityPlugin"
    def put(self,file,guid,version="1.0.0",*marks,**kw):
        p=self.root/"plugins"/file;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(managed([("Plugin",1,self.BASE,[attribute("BepInPlugin",guid,guid.title(),version),*marks])],**kw));return p
    def go(self,**kw):return bepinex.review(self.root/"plugins",authorized=True,**kw)
    def test_inspect(self):
        p=self.put("a.dll","rf.a","1.2.3",attribute("BepInDependency","rf.b","1.0"),attribute("BepInDependency","rf.c",2),attribute("BepInProcess","Demo.exe"));r=bepinex.inspect(p,authorized=True);x=r["plugins"][0]
        self.assertEqual((r["status"],r["generation"],r["built_for"],x["guid"],x["version"]),("inspected","5","5.4.22.0","rf.a","1.2.3"));self.assertEqual(x["dependencies"],[{"guid":"rf.b","hard":True,"minimum":"1.0"},{"guid":"rf.c","hard":False,"minimum":None}]);self.assertEqual(x["processes"],["Demo.exe"])
        with self.assertRaises(ValueError):bepinex.inspect(p,authorized=False)
    def test_load_order(self):
        self.put("a.dll","rf.a","1.0.0",attribute("BepInDependency","rf.z",1));self.put("z.dll","rf.z","1.0.0");r=self.go();self.assertEqual((r["status"],r["load_order"]),("consistent",["rf.z","rf.a"]))
    def test_reasons_not_to_load(self):
        self.put("a.dll","rf.a","1.0.0",attribute("BepInDependency","rf.b","2.0.0"));self.put("b.dll","rf.b","1.9.0");self.put("old/b.dll","rf.b","1.0.0");self.put("c.dll","rf.c","1.0.0",attribute("BepInDependency","rf.a",1));self.put("d.dll","rf.d","1.0.0",attribute("BepInIncompatibility","rf.b"));self.put("p.dll","rf.p","1.0.0",attribute("BepInProcess","Other.exe"));self.put("bad.dll","no spaces!")
        r=self.go(process="Demo.exe");self.assertEqual(r["load_order"],["rf.b"]);self.assertEqual({k:v["reason"] for k,v in r["not_loaded"].items()},{"rf.a":"missing_dependency","rf.c":"dependency_not_loaded","rf.d":"incompatible_with_installed","rf.p":"other_process"})
        self.assertEqual({i["kind"] for i in r["issues"]},{"older_copy_ignored","class_skipped"});self.assertEqual(r["not_loaded"]["rf.a"]["needs"][0]["installed"],"1.9.0")
    def test_cycle_and_other_files(self):
        self.put("a.dll","rf.a","1.0.0",attribute("BepInDependency","rf.b",1));self.put("b.dll","rf.b","1.0.0",attribute("BepInDependency","rf.a",1));(self.root/"plugins/native.dll").write_bytes(b"not a dll");r=self.go();self.assertEqual((r["status"],r["load_order"],r["unreadable"]),("issues_found",[],[]));self.assertIn("dependency_cycle",{i["kind"] for i in r["issues"]})
    def test_bepinex_6_is_not_decided(self):
        self.put("a.dll","rf.a",references=(("BepInEx.Core",(6,0,0,0)),));r=self.go();self.assertEqual((r["status"],r["load_order"],[x["guid"] for x in r["bepinex_6_plugins"]]),("unknown",[],["rf.a"]))
    def test_versions_sort_like_dotnet(self):
        v=bepinex.version;self.assertLess(v("1.2"),v("1.2.0"));self.assertLess(v("1.9"),v("1.10"));self.assertEqual([v(x) for x in ("1","1.2.3.4.5","1.a",None,"1.-2")],[None]*5)
    def test_damaged_files_fail_cleanly(self):
        raw=self.put("a.dll","rf.a","1.2.3",attribute("BepInDependency","rf.b","1.0")).read_bytes();rng=random.Random(5);p=self.root/"x.dll";good=0
        for i in range(3000):
            data=bytearray(raw if i%5 else raw[:rng.randrange(len(raw))])
            for _ in range(rng.choice((1,3,20))):
                if data:data[rng.randrange(0x40 if i%2 else 0x200,len(raw))%len(data)]=rng.randrange(256)
            p.write_bytes(data)
            try:bepinex.inspect(p,authorized=True);good+=1
            except ValueError:pass
        self.assertGreater(good,0)
        with self.assertRaises(NotManaged):p.write_bytes(b"MZ"+bytes(200));Assembly(p)
    def test_cli_and_scaffold(self):
        p=self.put("a.dll","rf.a");self.assertEqual(v19.cli("bepinex-inspect",p,"--authorized")[0],0);self.assertEqual(v19.cli("bepinex-review",self.root/"plugins","--authorized")[0],0)
        self.assertEqual(v19.cli("mod-scaffold","--kind","bepinex","--slug","my_mod","--out",self.root/"s","--authorized")[0],0);self.assertEqual(v19.cli("mod-sdk-review",self.root/"s","--rehearse","--authorized")[0],0)
    def test_real_compiler(self):
        csc=sorted(Path("/usr/lib/dotnet/sdk").glob("*/Roslyn/bincore/csc.dll"))+sorted(Path("/usr/share/dotnet/sdk").glob("*/Roslyn/bincore/csc.dll"));refs=sorted(Path("/usr/lib/dotnet/packs/Microsoft.NETCore.App.Ref").glob("*/ref/*"))+sorted(Path("/usr/share/dotnet/packs/Microsoft.NETCore.App.Ref").glob("*/ref/*"))
        if not (csc and refs and shutil.which("dotnet")):self.skipTest(".NET SDK")
        out=self.root/"plugins";out.mkdir();base=["dotnet",csc[-1],"-nologo","-target:library",*[f"-r:{refs[-1]}/System.{n}.dll" for n in ("Runtime","Collections")]]
        (self.root/"v.cs").write_text('[assembly: System.Reflection.AssemblyVersion("5.4.22.0")]\n');self.assertEqual(sh(*base,f"-out:{self.root}/BepInEx.dll",FIXTURES/"bepinex/Stubs.cs",self.root/"v.cs").returncode,0)
        v19.cli("mod-scaffold","--kind","bepinex","--slug","my_mod","--out",self.root/"s","--authorized")
        for define,source in (*((d,FIXTURES/"bepinex/Plugins.cs") for d in ("CORE","OLDCORE","ADDON","OTHER")),("MINE",self.root/"s/Plugin.cs")):
            p=sh(*base,f"-r:{self.root}/BepInEx.dll",f"-define:{define}",f"-out:{out}/{define}.dll",source);self.assertEqual(p.returncode,0,p.stdout)
        r=self.go(process="Demo");self.assertEqual(r["load_order"],["reverseforge.my_mod","rf.core","rf.addon","rf.third"]);self.assertEqual(list(r["not_loaded"]),["rf.other"])
        self.assertEqual([(o["type"],o["method"],o["attention"]) for o in r["overlapping_patches"]],[("Demo.Player","Hit","transpiler_involved")])

class Ue4ssFoldersTests(v19.Base):
    def mod(self,folder,name):p=self.root/folder/name/"scripts/main.lua";p.parent.mkdir(parents=True);p.write_bytes(b"")
    def test_folders_with_their_own_lists(self):
        self.mod("Mods","One");self.mod("Shared","Two");(self.root/"Mods/mods.txt").write_text("One : 1\n");(self.root/"Shared/mods.txt").write_text("Two : 1\n")
        r=ue4ss_review(self.root/"Mods",authorized=True,extra=[self.root/"Shared"]);self.assertEqual((r["status"],r["ordered"],[f["ordered"] for f in r["folders"]]),("consistent",None,[["One"],["Two"]]))
        (self.root/"Mods/mods.txt").write_text("One : 1\nTwo : 1\n");r=ue4ss_review(self.root/"Mods",authorized=True,extra=[self.root/"Shared"]);self.assertEqual((r["undecided"],r["folders"][0]["issues"][0]["kind"]),(["Two"],"listed_in_another_folder"))
    def test_controlling_list(self):
        self.mod("Mods","One");self.mod("Shared","Two");self.mod("Mods","Off");(self.root/"Mods/mods.txt").write_text("Off : 1\n");control=self.root/"list.txt";control.write_text("Two : 1\nOne : 1\n")
        r=ue4ss_review(self.root/"Mods",authorized=True,extra=[self.root/"Shared"],controlling=control);self.assertEqual((r["status"],r["ordered"],r["folders"][0]["not_started"]),("consistent",["Two","One"],["Off"]))
        control.write_text("Two : 1\nGone : 1\n");r=ue4ss_review(self.root/"Mods",authorized=True,extra=[self.root/"Shared"],controlling=control);self.assertEqual([i["mod"] for i in r["issues"]],["Gone"])
        self.assertEqual(v19.cli("ue4ss-review",self.root/"Mods","--extra-mods",self.root/"Shared","--controlling-list",control,"--authorized")[0],1)
    def test_same_mod_twice(self):
        self.mod("Mods","One");self.mod("Shared","One");control=self.root/"l";control.write_text("One : 1\n");r=ue4ss_review(self.root/"Mods",authorized=True,extra=[self.root/"Shared"],controlling=control);self.assertEqual((r["undecided"],r["ordered"]),(["One"],[]))
        with self.assertRaises(ValueError):ue4ss_review(self.root/"Mods",authorized=True,extra=[self.root/"Mods"])

if __name__=="__main__":unittest.main()
