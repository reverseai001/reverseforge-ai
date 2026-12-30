"""Evidence on request: machine code, blocks, data flow, calls and data of one function. The export here is written by hand in the form of RFExport.java; Ghidra itself is checked by scripts/verify-ghidra.sh."""
import contextlib
import copy
import io
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from reverseforge import classes,detail,knowledge,match,structures
from reverseforge.cli import main
from reverseforge.evidence import digest_bytes
from reverseforge.projects import init

HEAD={"record":"program","pointer_size":8,"big_endian":False,"processor":"x86","image_base":"00100000"}
def function(address,**more):return {"record":"function","address":address,"asm":[],"asm_cut":False,"blocks":[],"blocks_cut":False,"data":[],"data_cut":False,"flow":[],"flow_cut":False,"flow_blocks":[],"vars":[],"of":{},**more}
# int total(node *n) { int s = 0; while (n) { s += n->value; n = n->next; } counter++; return report(s, "sum %d"); }
TOTAL=function("00101000",asm=[["00101000","TEST RDI,RDI"],["00101003","JZ 0x00101010"],["00101005","ADD EAX,dword ptr [RDI + 0x8]"],["00101008","MOV RDI,qword ptr [RDI]"],["0010100b","TEST RDI,RDI"],["0010100e","JNZ 0x00101005"],["00101010","INC dword ptr [0x00104010]"],["00101016","CALL 0x00101100"],["0010101b","RET"]],
    blocks=[["00101000","00101004",[["00101010","if"],["00101005","next"]]],["00101005","0010100f",[["00101005","if"],["00101010","next"]]],["00101010","0010101b",[]]],data=[["00104010",1,1,0],["00103000",0,0,1]],
    flow=[[0,"00101000","INT_EQUAL","10:1",["1:8i","#0:8"]],[0,"00101003","CBRANCH",None,["9:1@00101010","10:1"]],[1,"00101005","MULTIEQUAL","20:8",["1:8i","24:8"]],[1,"00101005","MULTIEQUAL","21:4",["#0:4","23:4"]],[1,"00101005","PTRADD","22:8",["20:8","#1:8","#8:8"]],[1,"00101005","LOAD","25:4",["#1a:8","22:8"]],[1,"00101005","INT_ADD","23:4",["21:4","25:4"]],[1,"00101008","LOAD","24:8",["#1a:8","20:8"]],
          [2,"00101010","INT_ADD","31:4",["30:4@00104010i","#1:4"]],[2,"00101010","COPY","32:4@00104010",["31:4"]],[2,"00101016","CALL","33:4",["34:8@00101100","23:4","#103000:8"]],[2,"0010101b","RETURN",None,["#0:8","33:4"]]],
    flow_blocks=[[0,"00101000",[2,1]],[1,"00101005",[1,2]],[2,"00101010",[]]],vars=[["param_1","undefined8 *","p0"],["iVar1","int","local"],["DAT_00104010","int","global"],["UNNAMED","bool","local"]],of={"1":0,"20":0,"24":0,"21":1,"23":1,"30":2,"32":2,"10":3})
REPORT=function("00101100",asm=[["00101100","MOV dword ptr [0x00104010],0xffffffff"],["0010110a","RET"]],blocks=[["00101100","0010110a",[]]],data=[["00104010",0,1,0]],flow=[[0,"00101100","COPY","2:4@00104010",["#ffffffff:4"]],[0,"0010110a","RETURN",None,["#0:8"]]],flow_blocks=[[0,"00101100",[]]],vars=[["DAT_00104010","int","global"]],of={"2":0})
DATA=[{"record":"data","address":"00104010","name":"DAT_00104010","given":False,"section":".bss","writable":True,"size":4,"type":"int","bytes":"","text":None},{"record":"data","address":"00103000","name":"s_sum_%d_00103000","given":False,"section":".rodata","writable":False,"size":7,"type":"string","bytes":"73756d20256400","text":"sum %d"}]
TABLE={"record":"table","address":"00103d00","section":".data.rel.ro","of":None,"functions":["00101000","00101100"]}
def export(*rows):return "".join(json.dumps(r)+"\n" for r in rows).encode()
ALL=(HEAD,TOTAL,REPORT,*DATA,TABLE,{"record":"end"})

def run_of(folder,raw=None):
    """A Ghidra run with two functions and their detail."""
    folder.mkdir(parents=True);call={"kind":"call","site":"00101016","target":"00101100","target_name":"FUN_00101100"}
    rows=[{"name":"FUN_00101000","address":"00101000","status":"ok","pseudo_c":"int FUN_00101000(undefined8 *param_1) { return FUN_00101100(iVar1); }","xrefs":[call],"xref_partial":False,"strings":[{"text":"sum %d","how":"direct"}],"code_refs":[]},{"name":"FUN_00101100","address":"00101100","status":"ok","pseudo_c":"void FUN_00101100(void) { DAT_00104010 = -1; }","xrefs":[],"xref_partial":False}]
    body="".join(json.dumps(x)+"\n" for x in rows).encode();(folder/"functions.jsonl").write_bytes(body);meta={"status":"ok","limit_reached":False,"tool_version":"12.2","functions_sha256":digest_bytes(body),"input":{"sha256":"a"*64,"format":"ELF"}}
    if raw is not False:
        with tempfile.TemporaryDirectory() as t:p=Path(t)/"d";p.write_bytes(raw or export(*ALL));meta.update(detail.pack(p,folder,meta["functions_sha256"]))
    (folder/"ghidra-run.json").write_text(json.dumps(meta));return folder

class Base(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)

class Packed(Base):
    def test_parts_say_what_the_function_does(self):
        d=detail.Detail(run_of(self.root/"r"));names={"00101000":"total","00101100":"report"};part=lambda p,a="00101000",**k:detail.show(d,a,p,names,**k)
        self.assertEqual((d.index["counts"]["functions"],d.index["counts"]["operations"],d.index["complete"]),(2,14,True))
        t=part("asm")["text"];self.assertIn("B1:\n00101005 ADD EAX",t);self.assertIn("CALL 0x00101100  ; report",t);self.assertIn("JNZ 0x00101005  ; B1",t)
        t=part("cfg");self.assertEqual(t["certainty"],"observed");self.assertIn("loop at B1: B1\n",t["text"]);self.assertIn("B0 00101000-00101004 2 instructions -> B2 if, B1 next",t["text"]);self.assertTrue(t["text"].endswith("-> end"))
        t=part("flow");self.assertEqual(t["certainty"],"inferred");self.assertIn("0. parameter param_1: undefined8 *",t["text"]);self.assertIn("if (param_1#1 == 0)",t["text"]);self.assertIn("t#25 = *(param_1#20 + 8):4",t["text"]);self.assertIn('report(iVar1#23, "sum %d")',t["text"]);self.assertIn("DAT_00104010#32 = (DAT_00104010#30 + 1)",t["text"])
        self.assertEqual(part("calls")["text"],'00101016 report(iVar1, "sum %d")');self.assertEqual(part("callers","00101100",callers=["00101000"])["text"],'total: 00101016 report(iVar1, "sum %d")')
        t=part("data")["text"];self.assertIn("read 1x, written 1x, int; also used by report (writes)",t);self.assertIn('address taken 1x, string, text "sum %d"',t)
    def test_only_what_is_asked_and_in_pages(self):
        d=detail.Detail(run_of(self.root/"r"));part=lambda p,**k:detail.show(d,"00101000",p,{},**k)
        self.assertEqual(part("asm",find="jnz")["lines"],1);self.assertTrue(part("asm",at="0x101010")["text"].startswith("B2:\n00101010 INC"));whole=part("flow",max_chars=100000)["text"];text="";at=0
        while at is not None:r=part("flow",max_chars=100,offset=at);text+=r["text"];at=r.get("next_offset")
        self.assertEqual(text,whole)
        with self.assertRaisesRegex(ValueError,"at or after"):part("asm",at="ffffff")
    def test_a_variable_and_a_table_say_who_uses_them(self):
        d=detail.Detail(run_of(self.root/"r"));v=detail.thing(d,"DAT_00104010",{"00101000":"total"});self.assertEqual(([u["function"] for u in v["users"]],v["writable"],v["section"]),(["total","00101100"],True,".bss"))
        self.assertEqual(detail.thing(d,"0x103000",{})["text"],"sum %d");self.assertEqual(detail.thing(d,"00103d00",{})["functions"],["00101000","00101100"]);self.assertIsNone(detail.thing(d,"nothing",{}))
    def test_damage_and_wrong_shapes_are_refused(self):
        run=run_of(self.root/"r");raw=bytearray((run/detail.PACKED).read_bytes());raw[12]^=1;(run/detail.PACKED).write_bytes(raw)
        with self.assertRaisesRegex(ValueError,"hash mismatch"):detail.Detail(run).function("00101000")
        (run/detail.INDEX).write_bytes((run/detail.INDEX).read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):detail.Detail(run)
        def bad(change):r=copy.deepcopy(TOTAL);change(r);return export(HEAD,r,{"record":"end"})
        for n,x in enumerate((export(TOTAL),export(HEAD,TOTAL,TOTAL),export(HEAD,{"record":"other"}),bad(lambda r:r.pop("asm")),bad(lambda r:r["of"].update({"1":99})),bad(lambda r:r["flow"][0][4].append("x")),bad(lambda r:r["data"][0].__setitem__(1,-1)),bad(lambda r:r["blocks"][0][2].append(["1","other"])),bad(lambda r:r.update(address="a\"b")))):
            with self.assertRaises(ValueError,msg=n):run_of(self.root/f"bad{n}",x)
    def test_loops(self):
        def shape(ways):return {"address":"0","blocks":[[a,a,[[t,"jump"] for t in to]] for a,to in ways.items()]}
        self.assertEqual(detail.loops(shape({"0":["1"],"1":["2","4"],"2":["3"],"3":["2","1"],"4":[]})),[("1",["1","2","3"]),("2",["2","3"])]);self.assertEqual(detail.loops(shape({"0":["1","2"],"1":["2"],"2":["1"]})),[])  # two ways in: no natural loop
        self.assertEqual(detail.loops({"address":"0","blocks":[]}),[])

def kind(address,name,*bases,**k):return {"record":"class","abi":"itanium","address":address,"mangled":"x"+name,"name":name,"kind":"","bases":[list(b) for b in bases],**k}
def row(address,of,*functions,offset=0):return {"record":"table","address":address,"section":".rdata","of":{"class":of,"offset":offset},"functions":list(functions)}
F=[f"0010{n:04x}" for n in range(0x2000,0x2100,16)]
CLASSES=(kind("00103100","a::Base"),kind("00103110","a::Side"),kind("00103120","a::Both",("00103100",0,False,True),("00103110",24,False,True)),kind("00103130","b::Base"),kind("00103140","a::Alone",("00103150",0,False,False)),kind("00103150","std::exception",kind="other library"),
    row("00103200","00103100",F[0],F[1],None),row("00103240","00103110",F[2]),row("00103280","00103120",F[0],F[3],F[4],F[5]),row("001032c0","00103120",F[6],offset=24),row("00103300","00103140",F[7]))
class Classes(Base):
    def made(self,*extra):return detail.Detail(run_of(self.root/"r",export(HEAD,TOTAL,*CLASSES,TABLE,*extra,{"record":"end"})))
    def test_bases_and_virtual_functions(self):
        d=self.made({"record":"data","address":"00103280","name":"PTR_00103280","given":False,"section":".rdata","writable":False,"size":8,"type":"pointer","bytes":"","text":None});r=classes.show(d,"Both",{F[3]:"turn"})
        self.assertEqual((r["name"],[(b["class"],b["offset"],b["public"]) for b in r["bases"]]),("a::Both",[("a::Base",0,True),("a::Side",24,True)]))
        self.assertEqual([(s["function"],s["kind"]) for s in r["tables"][0]["slots"]],[(F[0],"inherited"),("turn","replaced"),(F[4],"replaced"),(F[5],"new")]);self.assertEqual([(t["object_offset"],t["compared_with"],t["slots"][0]["kind"]) for t in r["tables"]],[(0,"a::Base","inherited"),(24,"a::Side","replaced")])
        self.assertEqual(classes.show(d,"a::Base",{})["derived"],["a::Both"]);self.assertIsNone(classes.show(d,"00103200",{})["tables"][0]["slots"][2]["function"])  # an empty place stays visible
    def test_what_cannot_be_told_is_not_told(self):
        d=self.made();r=classes.show(d,"a::Alone",{});self.assertEqual([(s["kind"]) for s in r["tables"][0]["slots"]],[None]);self.assertNotIn("compared_with",r["tables"][0]);self.assertEqual(r["bases"][0]["class"],"std::exception")
        with self.assertRaisesRegex(ValueError,"More than one class"):classes.show(d,"Base",{})
        self.assertIsNone(classes.show(d,"Nobody",{}));r=classes.listing(d,limit=2);self.assertEqual((r["total"],[c["name"] for c in r["classes"]],r["next_offset"],r["tables_without_class"]),(6,["a::Alone","a::Base"],2,1))
        self.assertEqual(classes.owners(classes.model(d))[F[3]],[("a::Both",0,1)]);self.assertNotIn(("a::Both",0,0),classes.owners(classes.model(d))[F[0]])
    def test_a_ring_of_classes_ends(self):
        d=detail.Detail(run_of(self.root/"ring",export(HEAD,TOTAL,kind("00103100","A",("00103110",0,False,True)),kind("00103110","B",("00103100",0,False,True)),row("00103200","00103100",F[0]),{"record":"end"})));self.assertEqual(classes.show(d,"A",{})["derived"],["B"])
    def test_wrong_records_are_refused(self):
        for n,x in enumerate((kind("00103100","A",("00103110","0",False,True)),kind("z\"z","A"),{**kind("00103100","A"),"name":7},row("00103200","z\"z",F[0]),{**row("00103200","00103100",F[0]),"functions":["z\"z"]},{**row("00103200","00103100"),"functions":None})):
            with self.assertRaises(ValueError,msg=n):run_of(self.root/f"bad{n}",export(HEAD,TOTAL,x,{"record":"end"}))

def code(address,flow,params=1,**more):
    """A function with this data flow. The parameters are the values 1, 2, …"""
    return function(address,flow=[[0,"0"+address[1:],*o] for o in flow],flow_blocks=[[0,address,[]]],vars=[[f"param_{i+1}","long",f"p{i}"] for i in range(params)],of={str(i+1):i for i in range(params)},**more)
def read(out,at,size=8,base="1:8i",tmp=[1000]):tmp[0]+=1;return [["INT_ADD",f"{tmp[0]}:8",[base,f"#{at:x}:8"]],["LOAD",f"{out}:{size}",["#1a:8",f"{tmp[0]}:8"]]]
def write(at,value,base="1:8i",tmp=[5000]):tmp[0]+=1;return [["PTRSUB",f"{tmp[0]}:8",[base,f"#{at:x}:8"]],["STORE",None,["#1a:8",f"{tmp[0]}:8",value]]]
def call(out,to,*args):return ["CALL",out,[f"9:8@{to}",*args]]
def shape(s):return {f["offset"]:(f["size"],f["kind"]) for f in s["fields"]}
class Structures(Base):
    A,B,C,D=("00101000","00102000","00103000","00104000")
    def test_one_kind_through_calls_and_its_own_pointer(self):
        rows=[code(self.A,[*read(20,16,4),["INT_SLESS","21:1",["20:4","#0:4"]],*read(22,8),*write(8,"#0:8","22:8"),*write(24,"1:8i","22:8"),call(None,self.B,"1:8i")]),code(self.B,[*read(20,16,4),*read(21,32),["FLOAT_ADD","22:8",["21:8","21:8"]]])]
        r=structures.recover(rows);first=r[0];self.assertEqual(first["parameters"],[[self.A,0],[self.B,0]]);self.assertEqual(shape(first)[16],(4,"signed"));self.assertEqual(shape(first)[32],(8,"float"));self.assertEqual(shape(first)[8],(8,"pointer"))
        alone=structures.recover(rows,across=False);self.assertEqual(len([s for s in alone if s["parameters"]]),2)
    def test_a_common_beginning_joins_nobody(self):
        # C is called with two kinds that share only what C reads. Both keep their own fields, and C stays apart.
        base=[*read(20,8,4)];x=[*read(21,8,4),*read(22,40),*read(23,48),call(None,self.C,"1:8i")];y=[*read(21,8,4),*read(22,16),*read(23,24),call(None,self.C,"1:8i")]
        r=structures.recover([code(self.A,x),code(self.B,y),code(self.C,base)]);self.assertEqual(sorted(s["parameters"] for s in r),[[[self.A,0]],[[self.B,0]],[[self.C,0]]]);c=next(s for s in r if s["parameters"]==[[self.C,0]]);self.assertEqual({tuple(s["begins_with"]) for s in r if s is not c},{(c["id"],)})
    def test_fields_that_cannot_both_be_true_stay_apart(self):
        r=structures.recover([code(self.A,[*read(20,8,8),*read(22,16,4),call(None,self.B,"1:8i")]),code(self.B,[*read(20,12,4),*read(21,16,4)])]);self.assertEqual(len(r),2)
    def test_free_and_allocation(self):
        # B only passes the pointer on, so it joins nothing. A constant size of the allocation is the size of the structure.
        rows=[code(self.A,[call("30:8",self.D,"#30:8"),*write(8,"#0:4","30:8"),*write(40,"#0:8","30:8"),call(None,self.B,"30:8")],0),code(self.C,[*read(20,16),*read(21,24),call(None,self.B,"1:8i")]),code(self.B,[["CALL",None,["9:8@00109000","1:8i"]]])]
        r=structures.recover(rows,{self.D:"malloc"});self.assertEqual(len(r),2);s=next(s for s in r if s["size"]);self.assertEqual((s["size"],s["size_at_least"]),(48,48))
    def test_elements_and_doubtful_places(self):
        r=structures.recover([code(self.A,[["INT_MULT","40:8",["2:8i","#18:8"]],["INT_ADD","41:8",["1:8i","40:8"]],["LOAD","42:4",["#1a:8","41:8"]],*read(43,8,4,"41:8"),*read(44,32,4)],2)]);self.assertEqual((shape(r[0]),r[0]["size"]),({0:(4,None),8:(4,None)},24))  # +32 of elements of 24 is +8
        r=structures.recover([code(self.A,[*read(20,8,8),*read(21,8,4),*read(22,32,4),*write(16,"#0:16"),*write(48,"#0:16"),*read(23,56,8)])]);f={x["offset"]:x.get("ambiguous") for x in r[0]["fields"]};self.assertIn("several sizes",f[8]);self.assertIn("wide move",f[16]);self.assertIsNone(f[32]);self.assertEqual((f[48],shape(r[0])[48][0]),("seen only in a wider move",8));self.assertIn(56,f)
        self.assertEqual(structures.recover([code(self.A,[["PTRADD","41:8",["1:8i","2:8i","#1:8"]],["LOAD","42:1",["#1a:8","41:8"]],["LOAD","43:1",["#1a:8","1:8i"]]],2)]),[])  # text is no structure
    def test_a_hint_is_no_join(self):
        big=[*read(20,8,4),*read(21,16),*read(22,24,4),*read(23,40)];r=structures.recover([code(self.A,big),code(self.B,big[:6])]);self.assertEqual((len(r),r[1].get("could_be"),r[1]["could_be_total"]),(2,["S0001"],1))
    def test_a_ring_of_values_ends(self):
        r=structures.recover([code(self.A,[["MULTIEQUAL","20:8",["1:8i","21:8"]],*read(22,16,4,"20:8"),["LOAD","21:8",["#1a:8","20:8"]]])]);self.assertEqual(shape(r[0]),{0:(8,"pointer"),16:(4,None)});self.assertEqual(r[0]["fields"][0]["to"],r[0]["id"])

class Asked(Base):
    def project(self,**k):
        p=self.root/"p";init(p,"demo","Detail",authorized=True);(p/"runs").mkdir(exist_ok=True);run_of(p/"runs/one",**k);knowledge.add(p,p/"runs/one",authorized=True);return p
    def test_agents_read_one_part_and_nothing_else_grows(self):
        p=self.project();self.assertEqual(set(knowledge.show(p,"F0001")),{"status","basis","binary","run","id","name","address","certainty","kind","partial","text","references","calls","callers"})
        r=knowledge.show(p,"F0001",part="cfg");self.assertEqual((r["name"],r["part"]),("FUN_00101000","cfg"));self.assertIn("FUN_00101000: 00101016 FUN_00101100(iVar1",knowledge.show(p,"F0002",part="callers")["text"])
        r=knowledge.show(p,"DAT_00104010");self.assertEqual((r["kind"],[u["function"] for u in r["users"]]),("data",["FUN_00101000","FUN_00101100"]))
        self.assertEqual(knowledge.show(p,"classes")["total"],0)
        for bad in ({"part":"other"},{"part":"asm","at":"zz"},{"part":"asm","find":""},{"find":"x"}):
            with self.assertRaises(ValueError,msg=bad):knowledge.show(p,"F0001",**bad)
        with self.assertRaisesRegex(ValueError,"No such entry"):knowledge.show(p,"F0099",part="asm")
        with self.assertRaisesRegex(ValueError,"No such entry"):knowledge.show(p,"DAT_00109999")
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(main(["knowledge-show",str(p),"F0001","--part","calls"]),0)
        self.assertIn("sum %d",json.loads(out.getvalue())["text"]);self.assertEqual(knowledge.overview(p,verify=True)["status"],"ok")
    def test_structures_are_asked_by_their_number(self):
        extra=code("00102000",[*read(20,16,4),*read(21,24)]);p=self.root/"p";init(p,"demo","Detail",authorized=True);(p/"runs").mkdir(exist_ok=True);run=run_of(p/"runs/one",export(HEAD,TOTAL,REPORT,extra,*DATA,{"record":"end"}));meta=json.loads((run/"ghidra-run.json").read_text());meta.update(structures.save(run,meta,{}));(run/"ghidra-run.json").write_text(json.dumps(meta));knowledge.add(p,run,authorized=True)
        r=knowledge.show(p,"structures");self.assertEqual((r["kind"],r["certainty"],r["total"]),("structures","inferred",2));r=knowledge.show(p,"F0001");self.assertEqual(r["parameter_structures"]["0"][0],"S");s=knowledge.show(p,r["parameter_structures"]["0"]);self.assertEqual((s["parameters"],s["fields_total"]),(["FUN_00101000 parameter 1"],2));self.assertIn("+8 4 unknown, read 1x",s["fields"][1])
        with self.assertRaisesRegex(ValueError,"No such entry"):knowledge.show(p,"S9999")
        structures._read.cache_clear();(run/structures.FILE).write_bytes((run/structures.FILE).read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):knowledge.show(p,"structures")
        self.assertNotIn("parameter_structures",knowledge.show(p,"F0001"))
    def test_classes_are_found_by_name_and_reach_the_packet(self):
        p=self.project(raw=export(HEAD,TOTAL,REPORT,*DATA,kind("00103100","game::Shot"),row("00103200","00103100","00101000"),{"record":"end"}));r=knowledge.search(p,"Shot")["results"]
        self.assertEqual({(x["id"],x["kind"]) for x in r},{("C0001","fact"),("F0001","function")});r=knowledge.show(p,"F0001");self.assertEqual((r["name"],r["method_of"]),("FUN_00101000",["game::Shot virtual 0"]));self.assertNotIn("method_of",knowledge.show(p,"F0002"))
        r=knowledge.pack(p,authorized=True,text="Shot");d=json.loads((p/r["packet"]).read_text());self.assertEqual([x.get("method_of") for x in d["selected_functions"]][0],["game::Shot virtual 0"]);self.assertNotIn("android",d);self.assertEqual(knowledge.overview(p,verify=True)["status"],"ok");self.assertEqual(knowledge.show(p,"game::Shot")["tables"][0]["slots"][0]["function"],"FUN_00101000")
    def test_an_older_analysis_still_works_and_says_what_is_missing(self):
        p=self.project(raw=False);self.assertIn("param_1",knowledge.show(p,"F0001")["text"])
        with self.assertRaisesRegex(ValueError,"decompile the program again"):knowledge.show(p,"F0001",part="asm")
        with self.assertRaisesRegex(ValueError,"No such entry"):knowledge.show(p,"DAT_00104010")
    def test_names_from_another_program_reach_the_detail(self):
        a,b=self.root/"a",self.root/"b";run_of(a);run_of(b)
        for f in ("functions.jsonl",):(a/f).write_bytes((a/f).read_bytes().replace(b"FUN_00101000",b"total").replace(b"FUN_00101100",b"report"))
        meta=json.loads((a/"ghidra-run.json").read_text());meta["functions_sha256"]=digest_bytes((a/"functions.jsonl").read_bytes());(a/"ghidra-run.json").write_text(json.dumps(meta))
        with unittest.mock.patch("reverseforge.match.pairs",return_value={0:(0,"signature",30.0,1.0),1:(1,"calls",20.0,1.0)}):match.carry(a,b,self.root/"n",authorized=True)
        p=self.root/"p";init(p,"demo","Detail",authorized=True);(p/"runs").mkdir(exist_ok=True);(self.root/"n").rename(p/"runs/n");knowledge.add(p,p/"runs/n",authorized=True);self.assertEqual(knowledge.show(p,"F0001",part="calls")["text"],'00101016 report(iVar1, "sum %d")')
if __name__=="__main__":unittest.main()
