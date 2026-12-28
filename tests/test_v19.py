import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from reverseforge import maven_versions as maven
from reverseforge.analysis import run_tool,tool_version
from reverseforge.buildcheck import syntax_check
from reverseforge.cli import main
from reverseforge.evidence import digest_bytes,load_packet,prepare
from reverseforge.ghidra import ghidra_version
from reverseforge.layout_evidence import assertions
from reverseforge.mod_loaders import _quilt_versions,catalog
from reverseforge.mod_stack import plan
from reverseforge.proposals import validate
from reverseforge.roadmap import load,markdown,prompt,status
from reverseforge.session import compare,import_proposal,init_session,session_agents
from reverseforge.source_compare import compare_sources,functions,tokens

ROOT=Path(__file__).resolve().parents[1]
SHA="a"*64

def cli(*args):
    out=io.StringIO()
    with contextlib.redirect_stdout(out):code=main([str(a) for a in args])
    return code,out.getvalue()

def zipped(entries):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        for k,v in entries.items():z.writestr(k,v if isinstance(v,bytes) else v if isinstance(v,str) else json.dumps(v))
    return b.getvalue()

def fabric(mid,version="1.0.0",files=None,**extra):
    return zipped({"fabric.mod.json":{"schemaVersion":1,"id":mid,"version":version,**extra},**(files or {})})

def quilt(mid,version="1.0.0",minecraft=None,**extra):
    return zipped({"quilt.mod.json":{"schema_version":1,"quilt_loader":{"group":"org.example","id":mid,"version":version,**extra},**({"minecraft":minecraft} if minecraft else {})}})

def toml(mid,version="1.0.0",deps="",name="neoforge.mods.toml",files=None,extra=""):
    return zipped({"META-INF/"+name:f'modLoader="javafml"\nloaderVersion="[1,)"\nlicense="MIT"\n{extra}\n[[mods]]\nmodId="{mid}"\nversion="{version}"\n{deps}',**(files or {})})

def need(owner,mid,rng="",**kw):
    rows="".join(f'{k}={json.dumps(v)}\n' for k,v in kw.items())
    return f'[[dependencies.{owner}]]\nmodId="{mid}"\nversionRange="{rng}"\n{rows}'

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)

class LoaderTests(Base):
    LOADERS={"fabric":{"fabricloader":"0.16.0","java":"21"},"quilt":{"quilt_loader":"0.26.0","fabricloader":"0.16.0"},"forge":{"forge":"52.0.3"},"neoforge":{"neoforge":"21.1.77"},"thunderstore":{"BepInEx-BepInExPack":"5.4.2305"}}
    def go(self,loader,files,wanted,side="client",**extra):
        d=self.root/"files";d.mkdir(exist_ok=True)
        for k,v in files.items():(d/k).write_bytes(v)
        self.intake=self.root/"intake.json"
        self.intake.write_text(json.dumps({"schema_version":1,"target":{"game":"Original fixture","edition":"Java","version":"1.21.1","side":side,"loaders":self.LOADERS[loader]},
            "jars":list(files),"requested":[{"id":w} for w in wanted],**extra}))
        return catalog(self.intake,d,loader=loader,authorized=True)
    def planned(self,r):
        p=self.root/"stack.json";p.write_text(json.dumps(r["stack_spec"]));return plan(p,authorized=True)
    def row(self,r,mid):return next(x for x in r["stack_spec"]["catalog"] if x["id"]==mid)
    def reasons(self,r):return [x for e in r["excluded"] for x in e["reasons"]]

    def test_fabric_bundled_dependency_travels_with_parent(self):
        lib=fabric("lib","2.1.0");r=self.go("fabric",{"a.jar":fabric("addon",files={"META-INF/jars/lib.jar":lib},jars=[{"file":"META-INF/jars/lib.jar"}],depends={"lib":"^2.0"})},["addon"])
        self.assertEqual(r["status"],"catalog_ready");self.assertEqual(self.row(r,"addon")["requires"],[])
        self.assertEqual([(b["id"],b["version"],b["usable"]) for b in r["evidence"][0]["bundled"]],[("lib","2.1.0",True)]);self.assertEqual(r["evidence"][0]["bundled"][0]["sha256"],digest_bytes(lib))
    def test_fabric_dependency_through_another_bundle(self):
        inner=fabric("deep","1.0.0");lib=fabric("lib","2.0.0",files={"d.jar":inner},jars=[{"file":"d.jar"}])
        r=self.go("fabric",{"api.jar":fabric("api",files={"l.jar":lib},jars=[{"file":"l.jar"}]),"a.jar":fabric("addon",depends={"deep":"*"})},["addon"])
        self.assertEqual(self.row(r,"addon")["requires"],[{"id":"api","versions":["1.0.0"]}]);self.assertEqual(self.planned(r)["install_order"],["api","addon"])
        self.assertIn("resolved_through_bundled:deep",r["evidence"][1]["notes"])
    def test_fabric_unusable_bundle_is_not_a_provider(self):
        r=self.go("fabric",{"a.jar":fabric("addon",files={"l.jar":fabric("lib",depends={"minecraft":">=1.22"})},jars=[{"file":"l.jar"}],depends={"lib":"*"})},["addon"])
        self.assertEqual(r["status"],"blocked");self.assertIn("missing_dependency:lib",self.reasons(r))
    def test_different_bundled_versions_are_reported(self):
        f={n+".jar":fabric(n,files={"l.jar":fabric("lib",v)},jars=[{"file":"l.jar"}]) for n,v in (("aa","1.0.0"),("bb","2.0.0"))}
        r=self.go("fabric",f,["aa","bb"]);self.assertEqual(r["status"],"catalog_partial");self.assertIn("bundled_version_choice:lib",r["evidence"][0]["notes"])
    def test_alias_conflicts_with_real_mod_and_ambiguity(self):
        r=self.go("fabric",{"o.jar":fabric("old"),"n.jar":fabric("new",provides=["old"])},["old","new"]);self.assertEqual(self.planned(r)["status"],"blocked")
        r=self.go("fabric",{"n.jar":fabric("new",provides=["api"]),"m.jar":fabric("newer",provides=["api"]),"a.jar":fabric("addon",depends={"api":"*"})},["addon"])
        self.assertIn("ambiguous_provider:api",self.reasons(r))
    def test_nested_limits_and_corruption(self):
        loop=fabric("x0")
        for i in range(1,6):loop=fabric(f"x{i}",files={"n.jar":loop},jars=[{"file":"n.jar"}])
        r=self.go("fabric",{"a.jar":loop,"b.jar":fabric("bad",files={"n.jar":b"junk"},jars=[{"file":"n.jar"}])},["x5"])
        self.assertEqual(len(r["evidence"][0]["bundled"]),3);self.assertEqual([e["bundled_jars_not_inspected"] for e in r["evidence"]],[1,1]);self.assertEqual(r["status"],"catalog_partial")

    def test_quilt_versions(self):
        for spec,v,ok in (("1.0.0","1.9.0",True),("1.0.0","2.0.0",False),("=1.0.0","1.0.1",False),("1.0.x","1.0.9",True),("*","9",True),([">=3","=1.0"],"1.0",True),
                          ({"all":[">=1.0","<2.0"]},"1.5",True),({"all":[">=1.0","<2.0"]},"2.0",False),({"any":["=1.0",{"all":[">=3","<4"]}]},"3.5",True)):
            self.assertIs(bool(_quilt_versions(spec)(v)),ok,(spec,v))
        for bad in ({"any":[]},{"any":["1"],"all":["1"]},7,">=1 <2"):
            with self.assertRaises(ValueError):_quilt_versions(bad)
    def test_quilt_catalog(self):
        r=self.go("quilt",{"l.jar":quilt("lib","1.4.0",provides=[{"id":"g:old_lib","version":"9.0.0"}]),"s.jar":quilt("side",depends=[{"id":"absent","environment":"dedicated_server"}]),
            "a.jar":quilt("addon",depends=["g:lib",{"id":"old_lib","versions":"=9.0.0"},{"id":"absent","optional":True},{"id":"quilt_loader","versions":">=0.20"}]),"f.jar":fabric("fabmod",depends={"lib":">=1.0"})},["addon","fabmod","side"])
        self.assertEqual(r["excluded"],[]);self.assertEqual(self.row(r,"addon")["requires"],[{"id":"lib","versions":["1.4.0"]}]);self.assertEqual(self.planned(r)["status"],"plan_ready")
    def test_quilt_unsupported_is_excluded(self):
        r=self.go("quilt",{"a.jar":quilt("aa",depends=[{"id":"bb","unless":"cc"}]),"b.jar":quilt("dd",breaks=[["x1","x2"]]),"c.jar":quilt("ee",minecraft={"environment":"dedicated_server"})},["aa"])
        self.assertEqual(sorted(self.reasons(r)),["alternative_group_not_supported:breaks","conditional_dependency_not_supported:bb","wrong_side:server"])
    def test_optional_mismatch_becomes_conflict(self):
        r=self.go("quilt",{"l.jar":quilt("lib","1.0.0"),"a.jar":quilt("addon",depends=[{"id":"lib","versions":">=2","optional":True}])},["lib","addon"])
        self.assertEqual(self.row(r,"addon")["conflicts"],[{"id":"lib","versions":["1.0.0"]}]);self.assertEqual(self.planned(r)["status"],"blocked")

    @unittest.skipUnless(sys.version_info>=(3,11),"tomllib")
    def test_neoforge_catalog(self):
        deps=need("addon","lib","[2.0,3.0)",type="required")+need("addon","neoforge","[21.1,)")+need("addon","minecraft","[1.21,1.22)")+need("addon","foe","",type="incompatible")+need("addon","opt","[5,)",type="optional")+need("addon","meh","",type="discouraged")+need("addon","srv","",side="SERVER")
        r=self.go("neoforge",{"l1.jar":toml("lib","1.0"),"l2.jar":toml("lib","2.5",files={"META-INF/jarjar/x.jar":b"x"}),"f.jar":toml("foe"),"o.jar":toml("opt","4.0"),"a.jar":toml("addon","${file.jarVersion}",deps,files={"META-INF/MANIFEST.MF":"Manifest-Version: 1.0\r\nImplementation-Version: 1.2\r\n .3\r\n\r\n"})},["addon"])
        a=self.row(r,"addon");self.assertEqual((a["version"],a["requires"]),("1.2.3",[{"id":"lib","versions":["2.5"]}]));self.assertEqual({c["id"] for c in a["conflicts"]},{"foe","opt"})
        self.assertEqual(self.planned(r)["status"],"plan_ready");self.assertEqual(r["evidence"][1]["bundled_jars_not_inspected"],1);self.assertIn("discouraged:meh",r["evidence"][4]["advisory_not_enforced"])
    @unittest.skipUnless(sys.version_info>=(3,11),"tomllib")
    def test_forge_catalog(self):
        r=self.go("forge",{"a.jar":toml("addon",deps=need("addon","forge","[53,)",mandatory=True),name="mods.toml"),"b.jar":toml("other",deps=need("other","forge","[52,)"),name="mods.toml"),
            "c.jar":toml("cli",name="mods.toml",extra="clientSideOnly=true"),"d.jar":toml("neo")},["cli"],side="server")
        text=" ".join(self.reasons(r));self.assertEqual(r["status"],"blocked")
        for x in ("environment_mismatch:forge","needs mandatory","wrong_side:client","mods.toml"):self.assertIn(x,text)

    def package(self,name,version="1.0.0",deps=()):
        return zipped({"manifest.json":{"name":name,"version_number":version,"website_url":"","description":"Original","dependencies":list(deps)}})
    def test_thunderstore_exact_then_newer(self):
        f={"core.zip":self.package("Core","1.2.0"),"mod.zip":self.package("Mod",deps=["Team-Core-1.1.0","BepInEx-BepInExPack-5.4.2100"])};teams={"core.zip":"Team","mod.zip":"Team"}
        r=self.go("thunderstore",f,["Team-Mod"],teams=teams);self.assertEqual(sorted(self.reasons(r)),["environment_mismatch:BepInEx-BepInExPack","no_matching_version:Team-Core"])
        r=self.go("thunderstore",f,["Team-Mod"],teams=teams,accept_newer=True);self.assertEqual(self.planned(r)["install_order"],["Team-Core","Team-Mod"])
        self.assertIn("team name",self.reasons(self.go("thunderstore",f,["Team-Mod"]))[0])

    def test_cli_and_gates(self):
        self.go("fabric",{"a.jar":fabric("addon")},["addon"]);out=self.root/"out.json"
        self.assertEqual(cli("mod-loader-catalog",self.intake,self.root/"files","--loader","fabric","--authorized","--out",out)[0],0);self.assertEqual(plan(out,authorized=True)["status"],"plan_ready")
        with self.assertRaises(ValueError):catalog(self.intake,self.root/"files",loader="fabric",authorized=False)
        with self.assertRaises(ValueError):catalog(self.intake,self.root/"files",loader="other",authorized=True)
        with self.assertRaises(ValueError):self.go("fabric",{"m.jar":fabric("minecraft")},["minecraft"])

class MavenTests(unittest.TestCase):
    # Expected values were produced with maven-artifact 3.9.11, see scripts/verify-maven-ranges.py.
    def test_order(self):
        ordered=["1.0-alpha-1","1.0-beta.2","1.0-m3","1.0-rc1","1.0-SNAPSHOT","1.0","1.0-sp","1.0-xyz","1.0-1","1.0.1","1.20.1","1.20.2"]
        for i,a in enumerate(ordered):
            for j,b in enumerate(ordered):self.assertEqual(maven.compare(a,b),(i>j)-(i<j),(a,b))
        for a,b in (("1","1.0.0"),("1.0-ga","1.0"),("1.0-cr1","1.0-rc1"),("1.0a1","1.0-alpha-1")):self.assertEqual(maven.compare(a,b),0)
    def test_ranges(self):
        for r,v,ok in (("[1.0,2.0)","1.5",True),("[1.0,2.0)","2.0",False),("[1.0]","1.0.0",True),("(,1.0],[1.2,)","1.1",False),("[52,)","52.0.3",True),("1.0","0.1",True),("","5",True),("*","5",True),("[1,1]","1",True)):
            self.assertIs(maven.contains(maven.parse_range(r),v),ok,(r,v))
        for bad in ("[2,1]","(1,1)","[1,3],[2,4]","[1.0,2.0","[1,2],","[1,2]3","(1.0)",7):
            with self.assertRaises(ValueError):maven.parse_range(bad)

def layout_report(path,sha=SHA,size=12,name="ForgeStats",**extra):
    fields=[{"name":n,"offset_bytes":o,"type":t,"size_bytes":s,"bit_size":None,"die_offset":"0x1"} for n,o,t,s in (("rank",0,"uint8_t",1),("score",4,"uint32_t",4),("flags",8,"uint16_t",2))]
    path.write_text(json.dumps({"schema_version":1,"input":{"sha256":sha,"size":1},"tool":"pyelftools","version":"0.32","structure":name,"status":"found","abi":{"machine":"EM_X86_64","class":64,"little_endian":True},
        "matches":[{"die_offset":"0x1","size_bytes":size,"fields":fields}],**extra}));return path

GOOD="#include <stdint.h>\nstruct ForgeStats { uint8_t rank; uint32_t score; uint16_t flags; };\n"
WRONG="#include <stdint.h>\nstruct ForgeStats { uint32_t score; uint8_t rank; uint16_t flags; };\n"

class PacketTests(Base):
    def packet(self,layouts=True,name="packet"):
        run=self.root/"run"
        if not run.exists():
            run.mkdir();raw=(json.dumps({"name":"f","address":"0x1","status":"ok","pseudo_c":"int f(void){return 1;}"})+"\n").encode()
            (run/"functions.jsonl").write_bytes(raw);(run/"ghidra-run.json").write_text(json.dumps({"status":"ok","functions_sha256":digest_bytes(raw),"input":{"sha256":SHA}}))
        prepare(run,self.root/name,authorized=True,layouts=[layout_report(self.root/"l.json")] if layouts else ());return self.root/name/"packet.json"
    def proposal(self,packet,header=GOOD,evidence="L0001",source='#include "types.h"\nint f(void){return 1;}\n'):
        p=self.root/"proposal.json";p.write_text(json.dumps({"schema_version":1,"packet_id":load_packet(packet)["packet_id"],"agent":"x","files":[{"path":"types.h","content":header},{"path":"f.c","content":source}],
            "claims":[{"id":"c1","classification":"observed","statement":"size","evidence_ids":[evidence]}]}));return p
    def test_layout_evidence_is_citable(self):
        p=self.packet();self.assertEqual(validate(p,self.proposal(p))["status"],"ready_for_human_review");self.assertEqual(validate(p,self.proposal(p,evidence="L0002"))["status"],"invalid")
        self.assertIn("L-numbered",(p.parent/"TASK.md").read_text());plain=self.packet(False,"plain")
        self.assertNotIn("layouts",load_packet(plain));self.assertNotIn("L-numbered",(plain.parent/"TASK.md").read_text())
    def test_layout_gates(self):
        self.packet()
        for kw in ({"sha":"b"*64},{"status":"ambiguous"},{"size":-1},{"name":"bad name"},{"abi":{}}):
            with self.assertRaises(ValueError):prepare(self.root/"run",self.root/"no",authorized=True,layouts=[layout_report(self.root/"x.json",**kw)])
        with self.assertRaises(ValueError):prepare(self.root/"run",self.root/"no",authorized=True,layouts=[self.root/"l.json"]*2)
    @unittest.skipUnless(shutil.which("gcc"),"gcc")
    def test_assertions_compile_only_for_matching_layout(self):
        packet=load_packet(self.packet());r=assertions(packet,"types.h");self.assertEqual((r["assertions"],r["skipped"]),(7,[]))
        (self.root/"check.c").write_text(r["source"])
        for header,ok in ((GOOD,True),(WRONG,False)):
            (self.root/"types.h").write_text(header);p=subprocess.run(["gcc","-std=c11","-fsyntax-only",str(self.root/"check.c")],capture_output=True,text=True)
            self.assertEqual(p.returncode==0,ok,p.stderr)
        self.assertIn("L0001 ForgeStats.score offset",p.stderr)
        for header in ("../types.h","/etc/x.h","types.c",'a".h'):
            with self.assertRaises(ValueError):assertions(packet,header)
        out=self.root/"generated.cpp";self.assertEqual(cli("layout-assertions",self.root/"packet/packet.json","--header","types.h","--language","cpp","--out",out)[0],0);self.assertIn("static_assert(",out.read_text())
    def test_syntax_check_adds_contract(self):
        p=self.packet();s=self.root/"session";init_session(p,s);import_proposal(s,"claude",self.proposal(p))
        with patch("reverseforge.buildcheck.shutil.which",return_value="/usr/bin/docker"),patch("reverseforge.buildcheck.subprocess.run",return_value=subprocess.CompletedProcess([],0,b"",b"")) as run:
            r=syntax_check(s,"claude","gcc:14",authorized=True,layout_header="types.h");self.assertEqual([c["source"] for c in r["checks"]],["f.c","rf_layout_check.c"]);self.assertEqual(r["layout_contract"]["assertions"],7)
            self.assertNotIn("layout_contract",syntax_check(s,"claude","gcc:14",authorized=True))
            with self.assertRaises(ValueError):syntax_check(s,"claude","gcc:14",authorized=True,layout_header="missing.h")
        self.assertEqual(run.call_count,3)
    def test_two_agent_session(self):
        p=self.packet();s=self.root/"s";init_session(p,s);self.assertEqual(session_agents(s),["gpt","claude"])
        import_proposal(s,"gpt",self.proposal(p));import_proposal(s,"claude",self.proposal(p,source='#include "types.h"\n/* same */ int f(void)\n{ return 1; }\n'))
        with self.assertRaises(ValueError):import_proposal(s,"gemini",self.proposal(p))
        r=compare(s);self.assertEqual(len(r["agents"]),2);self.assertEqual({c["path"]:c["pairs"][0]["form"] for c in r["source_comparisons"]},{"types.h":"identical_text","f.c":"identical_tokens"})
        self.assertEqual(cli("session-init",p,"--out",self.root/"three","--agent","gemini","--agent","gpt")[0],0);self.assertEqual(session_agents(self.root/"three"),["gpt","gemini"])
        for bad in ((),("gpt","gpt"),("other",)):
            with self.assertRaises(ValueError):init_session(p,self.root/"bad",bad)

class CompareTests(unittest.TestCase):
    def form(self,a,b,path="a.c"):return compare_sources(path,a,b)["form"]
    def test_forms(self):
        a="int add(int a,int b){return a+b;}"
        self.assertEqual(self.form(a,"int add(int a, int b)\n{\n  // sum\n  return a + b;\n}"),"identical_tokens")
        r=compare_sources("a.c",a,"int add(int x,int y){return x+y;}");self.assertEqual((r["form"],r["renames"]),("consistent_renaming",{"a":"x","b":"y"}))
        for b in ("int add(int a,int b){return a-b;}","int add(int a,int b){return a+a;}","long add(int a,int b){return a+b;}","int add(int a,int b){return a+1;}"):self.assertEqual(self.form(a,b),"different_structure",b)
        self.assertEqual(self.form("char*s=\"a b\";","char*s=\"a  b\";"),"different_structure");self.assertEqual(self.form("int a=1;","int a=2;","a.rs"),"not_compared")
        self.assertEqual(self.form('auto s=R"(x)";','auto s=R"(y)";',"a.cpp"),"not_compared")
    def test_directive_boundaries(self):
        self.assertEqual(self.form("#define A 1\nint x;","#define A 1 int x;\n"),"different_structure");self.assertEqual(tokens("a//x\n+b"),tokens("a + b"))
        self.assertNotEqual(tokens("a+ +b"),tokens("a++b"))
    def test_functions(self):
        a="static int f(int a){if(a){return 1;}return 0;}\nint g(void){return f(2);}\nint x=h(1);";b="static int f(int a){if(a){return 1;}return 0;}\nint g(void){return f(3);}\nint k(void){return 0;}"
        self.assertEqual({r["name"]:r["form"] for r in compare_sources("a.c",a,b)["functions"]},{"f":"identical_tokens","g":"different_structure","k":"only_right"})
        self.assertIsNone(functions(tokens("int f(int a){return a;} int f(long a){return 1;}"))["f"])

class ToolTests(Base):
    def test_versions_are_reported_not_guessed(self):
        self.assertIsNone(tool_version("not-a-tool"))
        if shutil.which("readelf"):self.assertIn("readelf",run_tool(["readelf","--help"])["tool_version"])
        self.assertIsNone(run_tool([sys.executable,"-c","pass"])["tool_version"])
    def test_ghidra_version(self):
        self.assertIsNone(ghidra_version(self.root));(self.root/"Ghidra").mkdir();(self.root/"Ghidra/application.properties").write_text("application.name=Ghidra\napplication.version=12.2\n")
        self.assertEqual(ghidra_version(self.root),"12.2")

class RoadmapTests(Base):
    FILE=ROOT/"docs/roadmap.json"
    def test_published_roadmap_is_valid_and_page_matches(self):
        load(self.FILE);self.assertEqual(markdown(self.FILE),(ROOT/"docs/ROADMAP.md").read_text(encoding="utf-8"))
    def variant(self,change):
        d=json.loads(self.FILE.read_text());change(d);p=self.root/"r.json";p.write_text(json.dumps(d));return p
    def test_availability(self):
        def change(d):
            tasks={t["id"]:t for t in d["tasks"]};tasks["layout-evidence"].update(status="done");tasks["dwarf-classes"].update(status="todo",owner=None)
            # Reopen only descendants in the synthetic test scenario; otherwise a
            # later roadmap completion makes the scenario itself invalid.
            changed=True
            while changed:
                changed=False
                for task in tasks.values():
                    if task["status"]=="done" and any(tasks[dep]["status"]!="done" for dep in task["depends"]):
                        task["status"]="todo";changed=True
        p=self.variant(change)
        ids=lambda a:[t["id"] for t in status(p,a)["available"]];self.assertIn("dwarf-classes",ids("claude"));self.assertNotIn("jarjar-metadata",ids("claude"))
        self.assertIn("graphics-sdk",[t["id"] for t in status(p)["blocked"]])
    def test_invalid(self):
        T=lambda d,i=0:d["tasks"][i]
        for change in (lambda d:T(d).update(depends=["nothing"]),lambda d:T(d).update(depends=[T(d)["id"]]),lambda d:T(d).update(status="review",owner=None),lambda d:T(d).update(owner="gemini"),lambda d:T(d).update(priority=9),
                       lambda d:T(d).update(extra=1),lambda d:d["tasks"].append(T(d)),lambda d:T(d,5).update(status="done",depends=["cli-split"])):
            with self.assertRaises(ValueError):load(self.variant(change))
    def test_prompts(self):
        text=prompt(self.FILE,"claude");self.assertIn("roadmap --agent claude",text);self.assertLess(len(text),2500)
        from reverseforge.projects import init
        p=self.root/"game";init(p,"game","Original game",authorized=True);self.assertIn("private project game",prompt(self.FILE,"gpt",p))
        with self.assertRaises(ValueError):prompt(self.FILE,"nobody")
        self.assertEqual(cli("roadmap","--file",self.FILE)[0],0)

if __name__=="__main__":unittest.main()
