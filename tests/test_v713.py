"""The quick map: functions, calls and used texts of a native program from its own tables. The programs are made here, byte by byte."""
import json
import random
import re
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v450
from reverseforge import evidence,integrations,jobs,knowledge,mcp_server,needs,quickmap,registry,toolbox,worker
from reverseforge.quickmap import RUN
try:import capstone
except ImportError:capstone=None
MISSING="the map extra (capstone) is not installed"

def windows():
    """A 64-bit PE with four functions. Its exception table names two; a call and an address in a register lead to the others."""
    b=bytearray(0xa00);base=0x140000000;b[:2]=b"MZ";struct.pack_into("<I",b,60,128);b[128:132]=b"PE\0\0";struct.pack_into("<HH",b,132,0x8664,2);struct.pack_into("<H",b,148,240);struct.pack_into("<H",b,152,0x20b)
    struct.pack_into("<I",b,152+16,0x1000);struct.pack_into("<Q",b,152+24,base);struct.pack_into("<I",b,152+108,16);struct.pack_into("<II",b,152+120,0x2000,40);struct.pack_into("<II",b,152+136,0x2100,24)
    struct.pack_into("<8sIIII",b,392,b".text",0x200,0x1000,0x200,0x400);struct.pack_into("<I",b,392+36,0x60000020);struct.pack_into("<8sIIII",b,432,b".rdata",0x400,0x2000,0x400,0x600);struct.pack_into("<I",b,432+36,0x40000040)
    def text(at,raw):b[0x400+at-0x1000:0x400+at-0x1000+len(raw)]=raw
    def data(at,raw):b[0x600+at-0x2000:0x600+at-0x2000+len(raw)]=raw
    rel=lambda site,size,to:struct.pack("<i",to-site-size);text(0x1000,b"\xcc"*0x100)
    # 1000: sub rsp,28h; lea rcx,[text]; call 1040; lea rax,[1060]; call [import]; add rsp,28h; ret
    text(0x1000,b"\x48\x83\xec\x28"+b"\x48\x8d\x0d"+rel(0x1004,7,0x2200)+b"\xe8"+rel(0x100b,5,0x1040)+b"\x48\x8d\x05"+rel(0x1010,7,0x1060)+b"\xff\x15"+rel(0x1017,6,0x2050)+b"\x48\x83\xc4\x28\xc3")
    text(0x1040,b"\x8d\x41\x01\xc3");text(0x1060,b"\x31\xc0\xc3")                                          # lea eax,[rcx+1]; ret / xor eax,eax; ret
    text(0x1080,b"\x48\x83\xec\x28\xe8"+rel(0x1084,5,0x1040)+b"\x48\x83\xc4\x28\xc3")                       # sub rsp,28h; call 1040; add rsp,28h; ret
    data(0x2000,struct.pack("<5I",0x2040,0,0,0x2070,0x2050));data(0x2040,struct.pack("<QQQQ",0x2080,0,0x2080,0));data(0x2070,b"d3d11.dll\0");data(0x2080,b"\0\0D3D11CreateDevice\0")
    data(0x2100,struct.pack("<6I",0x1000,0x1022,0x2180,0x1080,0x108e,0x2180));data(0x2180,b"\x01\0\0\0");data(0x2200,b"Shadow quality is low\0");return bytes(b)

def linux():
    """A 64-bit ELF for ARM64 with names for two functions; the third one is only called."""
    b=bytearray(0x600);b[:7]=b"\x7fELF\2\1\1";struct.pack_into("<HHIQQQIHHHHHH",b,16,3,183,1,0x200,64,0x400,0,64,56,1,64,5,4);struct.pack_into("<IIQQQQQQ",b,64,1,5,0,0,0,0x400,0x400,0x1000)
    code=lambda at,*w:struct.pack_into(f"<{len(w)}I",b,at,*w);bl=lambda site,to:0x94000000|(to-site)//4&0x3ffffff
    code(0x200,0xa9bf7bfd,bl(0x204,0x240),bl(0x208,0x220),0xa8c17bfd,0xd65f03c0);code(0x220,0x11000400,0xd65f03c0);code(0x240,0x52800000,0xd65f03c0)  # stp, bl, bl, ldp, ret / add, ret / mov, ret
    words=b"\0main\0helper\0";b[0x280:0x280+len(words)]=words;names=b"\0.text\0.symtab\0.strtab\0.shstrtab\0";b[0x2a0:0x2a0+len(names)]=names
    for i,row in enumerate(((1,0x12,1,0x200,20),(6,0x12,1,0x240,8)),1):struct.pack_into("<IBBHQQ",b,0x300+24*i,row[0],row[1],0,*row[2:])
    for i,row in enumerate(((1,1,6,0x200,0x200,0x60,0,0,4,0),(7,2,0,0,0x300,72,3,1,8,24),(15,3,0,0,0x280,len(words),0,0,1,0),(23,3,0,0,0x2a0,len(names),0,0,1,0)),1):struct.pack_into("<IIQQQQIIQQ",b,0x400+64*i,*row)
    return bytes(b)

class Case(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()
    def put(self,raw,name="a.bin"):p=self.root/name;p.write_bytes(raw);return p

@unittest.skipUnless(capstone,MISSING)
class Reading(Case):
    def test_windows(self):
        r=quickmap.read(self.put(windows()));x={f["address"]:f for f in r["rows"]};self.assertEqual({a:f["found_by"] for a,f in x.items()},{"140001000":"entry","140001040":"call","140001060":"pointer","140001080":"unwind"})
        f=x["140001000"];self.assertEqual([(l["kind"],l["target"],l["target_name"]) for l in f["xrefs"]],[("call","140001040","sub_140001040"),("data","140001060","sub_140001060"),("computed_call","140002050","D3D11CreateDevice")]);self.assertEqual([s["text"] for s in f["strings"]],["Shadow quality is low"])
        self.assertEqual((f["size"],x["140001080"]["size"]),(0x22,14));self.assertIn("no code was written",f["pseudo_c"]);self.assertIn("// uses: D3D11CreateDevice",f["pseudo_c"]);self.assertEqual((r["full"],r["left_out"]),(True,0))
    def test_a_jump_over_another_function_is_a_last_call(self):
        # 1090 is known from a table and ends with a jump to 1030 or 1031, over 1040. Only a place that looks like a start counts.
        def go(to):b=bytearray(windows());b[0x490:0x49e]=b"\x48\x83\xec\x28\x48\x83\xc4\x28\xe9"+struct.pack("<i",to-0x1098-5)+b"\xcc";b[0x430:0x433]=b"\x31\xc0\xc3";b[0x700+12:0x700+20]=struct.pack("<II",0x1090,0x109d);return {f["address"]:f["found_by"] for f in quickmap.read(self.put(bytes(b)))["rows"]}
        r=go(0x1030);self.assertEqual((r["140001030"],r["140001090"]),("tail","unwind"));self.assertNotIn("140001031",go(0x1031));self.assertIn("tail",quickmap.SURE)
    def test_arm(self):
        r=quickmap.read(self.put(linux()));x={f["name"]:f for f in r["rows"]};self.assertEqual({n:(f["address"],f["found_by"]) for n,f in x.items()},{"main":("00100200","symbol"),"sub_00100220":("00100220","call"),"helper":("00100240","symbol")})  # as Ghidra places it
        self.assertEqual([l["target_name"] for l in x["main"]["xrefs"]],["helper","sub_00100220"])
    def test_two_readings_are_the_same_and_the_file_stays(self):
        p=self.put(windows());a,b=(quickmap.write(p,self.root/n) for n in "ab");self.assertEqual(a,b);self.assertEqual(*((self.root/n/"functions.jsonl").read_bytes() for n in "ab"));self.assertEqual(p.read_bytes(),windows())
        meta=json.loads((self.root/"a"/RUN).read_text(encoding="utf-8"));self.assertEqual(meta["functions_sha256"],evidence.digest_bytes((self.root/"a/functions.jsonl").read_bytes()));self.assertRegex(meta["decoder"],r"^Capstone \d+\.\d+")
    def test_what_was_not_measured_is_refused(self):
        big=bytearray(linux());big[5]=2;mips=bytearray(linux());struct.pack_into("<H",mips,18,8)
        for raw in (b"hello",b"",bytes(big),bytes(mips)):
            with self.subTest(raw[:20]),self.assertRaises(ValueError):quickmap.read(self.put(raw))
        with self.assertRaisesRegex(ValueError,"NET"):quickmap.read(self.put(test_v450.managed([("P",1,None,[])]),"a.dll"))
    def test_damaged_programs_end_with_a_reason(self):
        # Any other error would be a crash of the job. The seed is fixed, so a failure can be repeated.
        r=random.Random(713);ends=set()
        for n in range(600):
            b=bytearray((windows,linux)[n%2]())
            for _ in range(r.choice((1,2,4,12))):b[r.randrange(len(b))]=r.choice((0,1,127,128,255,r.randrange(256)))
            if r.random()<.2:b=b[:r.randrange(1,len(b))]
            with self.subTest(n):
                try:quickmap.read(self.put(bytes(b)),seconds=20);ends.add("read")
                except ValueError:ends.add("refused")
        self.assertEqual(ends,{"read","refused"})
    def test_a_laid_over_part_is_no_crash(self):
        b=bytearray(windows());struct.pack_into("<I",b,432+12,0x1010);p=self.put(bytes(b))  # the data section lies over the code
        try:quickmap.read(p)
        except ValueError:pass
    def test_a_full_map_says_what_it_left_out(self):
        with patch.object(quickmap,"MOST",2):out=quickmap.write(self.put(windows()),self.root/"o")
        self.assertEqual((out["functions"],out["left_out"]),(2,2));self.assertTrue(json.loads((self.root/"o"/RUN).read_text(encoding="utf-8"))["limit_reached"])

class Without(Case):
    def test_without_the_decoder_it_says_what_is_missing(self):
        with patch.dict(sys.modules,{"capstone":None}),self.assertRaisesRegex(ValueError,"install the map extra"):quickmap.read(self.put(windows()))
        self.assertEqual(needs.for_job("map"),"map");self.assertEqual(worker.TYPES["map"].needs({},[{"size":1}])["packages"],["capstone"])

@unittest.skipUnless(capstone,MISSING)
class Index(test_v450.Index):
    def setUp(self):super().setUp();self.exe=self.file(self.pid,"engine.exe",windows())
    def test_a_job_makes_the_program_searchable_for_agents(self):
        self.job("map",self.exe);self.assertEqual(self.done["status"],"ok",self.done);runs=[r for r in knowledge.overview(self.p)["runs"] if r["kind"]=="map"];self.assertEqual((len(runs),runs[0]["entries"]),(1,{"function":4}));sha=runs[0]["binary"]
        hit=self.search("shadow quality")["results"][0];self.assertEqual((hit["kind"],hit["name"]),("function","entry"));e=knowledge.show(self.p,hit["id"],binary=sha);self.assertIn("no code was written",e["text"])
        n=knowledge.neighbors(self.p,hit["id"],binary=sha);self.assertIn("sub_140001040",json.dumps(n));self.assertEqual(knowledge.coverage(self.p,sha)["counts"]["functions"],4)
        with self.assertRaisesRegex(ValueError,"analyzed with Ghidra"):knowledge.show(self.p,hit["id"],binary=sha,part="asm")
    def test_a_text_that_only_looks_like_a_number_costs_nothing(self):
        # Texts of real programs hold forms such as these. They once kept a whole program out of the index.
        text=b"bad -0x%x or 0xzz -0x";b=bytearray(windows());b[0x800:0x800+len(text)+1]=text+b"\0";self.job("map",self.file(self.pid,"b.exe",bytes(b)));self.assertEqual([r["kind"] for r in knowledge.overview(self.p)["runs"]],["map"]);self.assertEqual(self.search("0xzz")["results"][0]["name"],"entry")
    def test_it_does_not_hide_a_decompilation(self):
        # The names and dependencies of an outline show less than the functions, and code shows more than a map.
        self.job("map",self.exe);self.job("outline",self.exe);sha=next(r["binary"] for r in knowledge.overview(self.p)["runs"] if r["kind"]=="map");self.assertEqual(knowledge.coverage(self.p,sha)["kind"],"map")
        d=self.p/"runs/g";d.mkdir(parents=True);raw=json.dumps({"name":"FUN_1","address":"140001000","status":"ok","pseudo_c":"int FUN_1(void){return 1;}","xrefs":[],"xref_partial":False}).encode()+b"\n";(d/"functions.jsonl").write_bytes(raw)
        (d/"ghidra-run.json").write_text(json.dumps({"status":"ok","tool_version":"12.2","input":{"sha256":sha,"format":"PE"},"functions_sha256":evidence.digest_bytes(raw),"limit_reached":False}));knowledge.add(self.p,d,authorized=True)
        self.job("map",self.jar);self.assertEqual(knowledge.coverage(self.p,sha)["kind"],"ghidra")
    def test_a_file_that_cannot_be_read_does_not_cost_the_others(self):
        self.job("map",self.jar,self.exe);self.assertEqual(self.done["status"],"ok");self.assertEqual(len([r for r in knowledge.overview(self.p)["runs"] if r["kind"]=="map"]),1);self.job("map",self.jar);self.assertEqual(self.done["status"],"failed")
    def test_agents_get_it_without_a_new_tool(self):
        g=mcp_server.Grants(self.root/"grants");g.allow(self.p,index=True,data=True,types=("map",),authorized=True);listed=mcp_server._listed(g);self.assertNotIn("map",[t["name"] for t in listed]);self.assertIn("job_submit",[t["name"] for t in listed])
        r=mcp_server._call(g,{"name":"job_submit","arguments":{"project":"demo","type":"map","files":[self.exe]}});self.assertFalse(r["isError"],r);self.assertEqual([j["type"] for j in jobs.Queue(self.p).list("queued")],["map"])

class Integrations(Case):
    """docs/integrations.json: a claim without its proof is refused, and the page is the one that the file gives."""
    def setUp(self):super().setUp();self.d=json.loads(integrations.FILE.read_text(encoding="utf-8"))
    def bad(self,why,**more):
        row={**self.d["integrations"][0],**more};p=self.root/"i.json";p.write_text(json.dumps({**self.d,"integrations":[{k:v for k,v in row.items() if v is not None}]}),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,why):integrations.load(p)
    def test_the_page_comes_from_the_file(self):
        self.assertEqual(integrations.FILE.with_name("INTEGRACOES.md").read_text(encoding="utf-8"),integrations.markdown())
        for r in self.d["integrations"]:
            for x in re.findall(r"(?:docs|scripts|tests|benchmarks)/[\w./-]*\w",r.get("evidence","")):self.assertTrue((HERE.parent/x).exists(),x)
    def test_what_runs_here_agrees_with_the_registry(self):
        for r in self.d["integrations"]:
            if "tool" in r:
                with self.subTest(r["id"]):self.assertNotEqual(registry.ROWS[r["tool"]]["use"],"none")
            if r["id"] in toolbox.RECIPES and "sha256" in r:self.assertEqual(r["version"],toolbox.RECIPES[r["id"]]["version"])
    def test_a_claim_needs_its_proof(self):
        self.bad("needs evidence",evidence=None);self.bad("row of the registry",tool=None);self.bad("in use is integrated",level="researched");self.bad("without a license",license="Nenhuma licença");self.bad("unknown technology",mode="magic");self.bad("invalid commit",commit="abc");self.bad("Invalid or repeated",surprise=1)
    def test_answers_are_short_pages(self):
        a=integrations.look(limit=5);self.assertEqual((len(a["rows"]),a["next_offset"]),(5,5));self.assertNotIn("risk",a["rows"][0]);one=integrations.look(text="ff16tools");self.assertEqual(one["total"],1);self.assertIn("criterion",one["rows"][0])
        with self.assertRaises(ValueError):integrations.look(technology="gta6")

# Only what is new runs here; the tests of the bases run in their own files.
def load_tests(loader,tests,pattern):
    out=unittest.TestSuite()
    for c in (Reading,Without,Index,Integrations):out.addTests(c(n) for n in loader.getTestCaseNames(c) if n in vars(c))
    return out
if __name__=="__main__":unittest.main()
