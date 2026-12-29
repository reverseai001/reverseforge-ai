"""What changed between two programs. The runs are written by hand; scripts/bench-changes.py measures real programs against what the linker knows."""
import json
import unittest
from reverseforge import changes,detail,knowledge,mcp_server
from reverseforge.evidence import digest_bytes
from reverseforge.projects import init
from tests.test_v560 import Base,run_of

def code(at,*lines):return {"asm":[[f"{int(at,16)+4*i:08x}",l] for i,l in enumerate(lines)],"blocks":[[at,f"{int(at,16)+4*len(lines)-4:08x}",[]]]}
def moved(folder,sha):
    """Another program than the first one: another hash."""
    p=folder/"ghidra-run.json";m=json.loads(p.read_text());m["input"]["sha256"]=sha*64;p.write_text(json.dumps(m));return folder
TEXT="\nint SELF(int param_1)\n\n{\n  return %s;\n}\n"
class Changes(Base):
    def two(self,old,new):
        self.p=self.root/"p";init(self.p,"demo","Changes",authorized=True);(self.p/"runs").mkdir(exist_ok=True);a,b=moved(run_of(self.p/"runs/a",**old),"a"),moved(run_of(self.p/"runs/b",**new),"b")
        for x in (a,b):knowledge.add(self.p,x,authorized=True)
        return changes.compared(a,b,[detail.Detail(a),detail.Detail(b)],authorized=True)
    def states(self,r):return {r["b"][j]["name"]:s for j,s in r["state"].items()}
    BODY=("PUSH RBX","MOV EAX,0x7","ADD EAX,EDI","POP RBX","RET")
    def test_a_function_that_only_moved_is_the_same(self):
        r=self.two({"one":(TEXT%"param_1 + 7",code("00101000",*self.BODY)),"two":(TEXT%"one(param_1)",code("00101100","MOV EDI,0x1","CALL 0x00101000","NOP","RET"))},
            {"zero":(TEXT%"0",code("00101000","XOR EAX,EAX","NOP","NOP","NOP","RET")),"one":(TEXT%"param_1 + 7",code("00101100",*self.BODY)),"two":(TEXT%"one(param_1)",code("00101200","MOV EDI,0x1","CALL 0x00101100","NOP","RET"))})
        self.assertEqual(self.states(r),{"zero":("new",None),"one":("same",None),"two":("same",None)})
    def test_a_changed_number_a_changed_callee_and_changed_data_are_told(self):
        load=lambda at,data,callee:code(at,"MOV EDI,0x1",f"LEA RSI,[{data}]",f"CALL 0x{callee}","NOP","RET");body=lambda at,n:code(at,"PUSH RBX",f"MOV EAX,{n}","ADD EAX,EDI","POP RBX","RET");other=lambda at:code(at,"PUSH RBP","XOR EAX,EAX","SUB EAX,EDI","POP RBP","RET")
        r=self.two({"one":(TEXT%"1",body("00101000","0x7")),"two":(TEXT%"2",other("00101100")),"three":(TEXT%"3",load("00101200","0x103000","00101100")),"four":(TEXT%"4",load("00101300","0x104010","00101100")),"five":(TEXT%"5",load("00101400","0x103000","00101100"))},
            {"one":(TEXT%"1",body("00101000","0x8")),"two":(TEXT%"2",other("00101100")),"three":(TEXT%"3",load("00101200","0x103000","00101000")),"four":(TEXT%"4",load("00101300","0x103000","00101100")),"five":(TEXT%"5",load("00101400","0x103000","00101100"))})
        s=self.states(r);self.assertEqual(s["one"],("changed","other instructions"));self.assertEqual(s["two"],("same",None));self.assertEqual(s["three"],("changed","calls or names another function"));self.assertEqual(s["four"],("changed","uses other data"));self.assertEqual(s["five"],("same",None))
    def test_other_cases_of_a_switch_are_told(self):
        def switch(first):x=code("00101000","CMP EDI,0x1","JMP RAX","MOV EAX,0x1","RET","MOV EAX,0x2","RET");x["blocks"]=[["00101000","00101004",[[a,"switch"] for a in first]],["00101008","0010100c",[]],["00101010","00101014",[]]];return x
        r=self.two({"one":(TEXT%"1",switch(["00101008","00101010"]))},{"one":(TEXT%"1",switch(["00101008"]))});self.assertEqual(self.states(r)["one"],("changed","other ways through the code"))
    def test_agents_read_only_what_changed(self):
        self.two({"one":(TEXT%"param_1 + 7",code("00101000",*self.BODY)),"two":(TEXT%"one(param_1)",code("00101100","MOV EDI,0x1","CALL 0x00101000","NOP","RET")),"gone":(TEXT%"9",code("00101200","MOV EAX,0x9","NOP","NOP","NOP","RET"))},
            {"one":(TEXT%"param_1 + 8",code("00101000",*(l.replace("0x7","0x8") for l in self.BODY))),"two":(TEXT%"one(param_1)",code("00101100","MOV EDI,0x1","CALL 0x00101000","NOP","RET"))})
        r=knowledge.show(self.p,"changes",binary="bbbb",since="aaaa");self.assertEqual((r["counts"],r["certainty"]),({"changed":1,"new":0,"removed":1,"same":1},"inferred"));self.assertEqual([(x["id"],x["state"]) for x in r["rows"]],[("F0001","changed"),("F0003","removed")])
        one=knowledge.show(self.p,"F0001",binary="bbbb",since="aaaa");self.assertIn("-  return param_1 + 7;",one["text"]);self.assertIn("+  return param_1 + 8;",one["text"]);two=knowledge.show(self.p,"F0002",binary="bbbb",since="aaaa");self.assertEqual((two["state"],two["was"]),("same","F0002"));self.assertNotIn("text",two)
        kept=next((self.p/"private/knowledge").glob("*.changes"));d=json.loads(kept.read_text());d["counts"]["same"]=77;kept.write_text(json.dumps(d));self.assertEqual(knowledge.show(self.p,"changes",binary="bbbb",since="aaaa")["counts"]["same"],77);d["key"]["new"][0]="0"*64;kept.write_text(json.dumps(d));self.assertEqual(knowledge.show(self.p,"changes",binary="bbbb",since="aaaa")["counts"]["same"],1)
        self.assertEqual(knowledge.overview(self.p,verify=True)["status"],"ok")
        for bad in ({"since":"bbbb"},{"since":"../x"},{"since":"cccc"},{},{"since":"aaaa","part":"asm"}):
            with self.assertRaises(ValueError,msg=bad):knowledge.show(self.p,"changes",binary="bbbb",**bad)
        code_,out,_=self.cli("knowledge-show",self.p,"changes","--binary","bbbb","--since","aaaa");self.assertEqual((code_,json.loads(out)["counts"]["changed"]),(0,1));self.assertIn("since",mcp_server.TOOLS["show"]["inputSchema"]["properties"])
    def test_no_machine_code_is_never_the_same(self):
        r=self.two({"one":(TEXT%"1",{**code("00101000",*self.BODY),"asm_cut":True})},{"one":(TEXT%"1",code("00101000",*self.BODY))});self.assertEqual(self.states(r)["one"][0],"changed")
if __name__=="__main__":unittest.main()
