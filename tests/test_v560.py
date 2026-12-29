"""Pseudo-C that a compiler accepts, and known libraries in a program without names. The runs here are written by hand in the form of the exports; Ghidra itself is checked by scripts/verify-ghidra.sh, and behavior by scripts/bench-engine.py."""
import contextlib
import io
import json
import tempfile
import unittest
import zlib
from pathlib import Path
from reverseforge import detail,knowledge,libraries,mcp_server,pseudo
from reverseforge.cli import main
from reverseforge.evidence import canonical,digest_bytes
from reverseforge.projects import init
from tests.test_v540 import NAMES,program
from tests.test_v550 import HEAD,function

CELLS=[{"record":"data","address":"00103000","name":"DAT_00103000","given":False,"section":".rodata","writable":False,"size":8,"type":"undefined8","bytes":"0000000000804f40","text":None},
    {"record":"data","address":"00104010","name":"DAT_00104010","given":False,"section":".bss","writable":True,"size":4,"type":"int","bytes":"","text":None}]
def run_of(folder,**functions):
    """name=(pseudo-C, more for the detail record). Addresses follow the order of the names."""
    folder.mkdir(parents=True);rows=[];records=[HEAD]
    for i,(name,(text,more)) in enumerate(functions.items()):
        more=dict(more)
        at=f"{0x101000+i*0x100:08x}";rows.append({"name":more.pop("name",name),"address":at,"status":"ok","pseudo_c":text.replace("SELF",name),"xrefs":[],"xref_partial":False,"strings":[],"code_refs":[],"found_by":"analysis","truncated":False})
        records.append(function(at,**{"asm":[[at,"RET"]],"blocks":[[at,at,[]]],**more}))
    body="".join(json.dumps(x)+"\n" for x in rows).encode();(folder/"functions.jsonl").write_bytes(body);meta={"status":"ok","limit_reached":False,"tool_version":"12.2","functions_sha256":digest_bytes(body),"input":{"sha256":"a"*64,"format":"ELF"}}
    with tempfile.TemporaryDirectory() as t:p=Path(t)/"d";p.write_text("".join(json.dumps(x)+"\n" for x in (*records,*CELLS,{"record":"end"})));meta.update(detail.pack(p,folder,meta["functions_sha256"]))
    (folder/"ghidra-run.json").write_text(json.dumps(meta));return folder

class Base(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def cli(self,*a):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            try:code=main([str(x) for x in a])
            except SystemExit as e:code=e.code
        return code,out.getvalue(),err.getvalue()

class Files(Base):
    def unit(self,text,more={},**others):
        p=pseudo.Program(run_of(self.root/f"r{len(list(self.root.iterdir()))}",FUN_a=(text,more),**others));u=pseudo.unit(p,"00101000")
        if pseudo.compiler():self.assertEqual(pseudo.check(u["c"],p,timeout=120),{"compiles":True},u["c"])
        return u
    def test_everything_a_function_names_is_declared(self):
        u=self.unit("\nundefined4 SELF(long param_1)\n\n{\n  int iVar1;\n  \n  iVar1 = FUN_b(*(undefined8 *)(param_1 + 8));\n  DAT_00104010 = DAT_00104010 + iVar1;\n  return iVar1;\n}\n\n",FUN_b=("\nint SELF(undefined8 param_1)\n\n{\n  return (int)param_1;\n}\n",{}))
        self.assertEqual((u["functions"],u["data"],u["doubts"]),({"FUN_b":"00101100"},{"DAT_00104010":"00104010"},[]));self.assertIn("extern int FUN_b(undefined8);",u["c"]);self.assertTrue(u["c"].startswith(pseudo.BASE))
    def test_parts_of_a_variable(self):
        u=self.unit("\nundefined4 SELF(undefined8 param_1)\n\n{\n  undefined8 uVar1;\n  \n  uVar1._0_4_ = (int)param_1;\n  uVar1._4_4_ = 7;\n  return uVar1._4_4_;\n}\n");self.assertNotIn("._4_4_",u["c"]);self.assertIn("RF_PART(undefined4,uVar1,4)",u["c"])
    def test_bits_stay_bits_where_the_registers_say_so(self):
        callee=("\nvoid SELF(double param_1,undefined8 param_2)\n\n{\n  return;\n}\n",{"takes":["ZMM0:8","RDI:8"],"gives":""})
        u=self.unit("\nvoid SELF(undefined8 param_1)\n\n{\n  FUN_b(DAT_00103000,param_1);\n  return;\n}\n",{"takes":["RDI:8"],"gives":"","vars":[["DAT_00103000","undefined8","global"]]},FUN_b=callee);self.assertIn("FUN_b(RF_DOUBLE(DAT_00103000),param_1)",u["c"].replace(" ",""))
        u=self.unit("\nulong SELF(double param_1)\n\n{\n  return (ulong)param_1 & 0xff;\n}\n",{"takes":["RDI:8"],"gives":"RAX:8"});self.assertIn("SELF(undefined8".replace("SELF","FUN_a"),u["head"]);self.assertIn("RF_BITS",u["c"].split("{",1)[1])
    def test_a_result_that_is_only_handed_on(self):
        u=self.unit("\nvoid SELF(long param_1)\n\n{\n  FUN_b(param_1);\n  return;\n}\n",{"asm":[["00101000","CALL 0x00101100"],["00101005","RET"]]},FUN_b=("\nint SELF(long param_1)\n\n{\n  return (int)param_1;\n}\n",{}));self.assertTrue(u["head"].startswith("int "));self.assertIn("return FUN_b(param_1);",u["c"]);self.assertIn("gives back",u["doubts"][0]);self.assertNotRegex(u["c"],r"return\s*;")
    def test_a_return_without_a_value_in_a_function_that_gives_one(self):
        # Seen on the hosted Linux, whose newer GCC refuses it. The older one here accepted it.
        u=self.unit("\nint SELF(long param_1)\n\n{\n  if (param_1 == 0) {\n    FUN_b(\" return;\");\n    return;\n  }\n  return 1;\n}\n",FUN_b=("\nvoid SELF(char *param_1)\n\n{\n  return;\n}\n",{}));self.assertIn("return 0;",u["c"]);self.assertIn('" return;"',u["c"]);self.assertIn("does not know",u["doubts"][0])
    def test_an_array_behind_a_pointer_is_a_place_or_its_bytes(self):
        u=self.unit("\nundefined1 (*) [16] SELF(long param_1)\n\n{\n  undefined1 (*pauVar1) [16];\n  \n  pauVar1 = *(undefined1 (**) [16])(param_1 + 0x10);\n  *pauVar1 = (undefined1  [16])0x0;\n  *(long *)pauVar1[2] = param_1;\n  *(long **)(*pauVar1 + 8) = (long *)param_1;\n  *(undefined1 (**) [16])*pauVar1 = pauVar1;\n  return pauVar1;\n}\n")
        for x in ("*(long *)pauVar1[2] = ","*(long **)(*pauVar1 + 8) = ","pauVar1 = *(undefined1 (**)[16])(param_1","*(RF_LOOSE(rf_wide) *)pauVar1 = ","*(undefined1 (**)[16])*pauVar1 = "):self.assertIn(x,u["c"])
        p=pseudo.Program(next(self.root.iterdir()));self.assertTrue(pseudo.unit(p,"00101000",placed=True)["head"].startswith("rf_to_undefined1_16 "))  # not cut to the size of its first element
    def test_a_table_is_read_by_number_and_never_constant_when_written(self):
        u=self.unit("\nint SELF(int param_1)\n\n{\n  DAT_00104010 = DAT_00104010 + 1;\n  return (int)DAT_00103000[param_1];\n}\n");self.assertIn("extern undefined8 DAT_00103000[]",u["c"])
        u=self.unit("\nvoid SELF(void)\n\n{\n  DAT_00103000 = 5;\n  return;\n}\n");self.assertNotIn("static const",u["c"])
    def test_pointers_to_functions(self):
        # Windows gives the type of a function and the pointer to it one name. The second one is only known as a pointer to something.
        run=run_of(self.root/"w",FUN_a=("\nint SELF(HOOK param_1)\n\n{\n  HOOK pHVar1;\n  \n  pHVar1 = (HOOK)DAT_00104010;\n  if (DAT_00104010 == (undefined *)0x0) {\n    return 0;\n  }\n  (*param_1)(3);\n  return (*DAT_00104010)(pHVar1);\n}\n",{"vars":[["DAT_00104010","undefined *","global"]]}))
        for rows in (("typedef","function_type"),("function_type","typedef")):
            raw="".join(json.dumps({"record":k,"name":n,**({"of":of} if k=="typedef" else {})})+"\n" for k in rows for n,of in (("PHOOK","PHOOK *"),*([("HOOK","PHOOK")] if k=="typedef" else []))).encode();(run/"types.jsonl").write_bytes(raw)
            meta=json.loads((run/"ghidra-run.json").read_text());meta["types_sha256"]=digest_bytes(raw);(run/"ghidra-run.json").write_text(json.dumps(meta));p=pseudo.Program(run);u=pseudo.unit(p,"00101000");self.assertIn("typedef long (*PHOOK)();",u["c"])
            self.assertIn("extern code *DAT_00104010;",u["c"]);self.assertEqual(u["doubts"],[])
            if pseudo.compiler():self.assertEqual(pseudo.check(u["c"],p,timeout=120),{"compiles":True},u["c"])
    def types(self,run,*rows):
        raw="".join(json.dumps(x)+"\n" for x in rows).encode();(run/"types.jsonl").write_bytes(raw);meta=json.loads((run/"ghidra-run.json").read_text());meta["types_sha256"]=digest_bytes(raw);(run/"ghidra-run.json").write_text(json.dumps(meta));return pseudo.Program(run)
    def read(self,program,address="00101000"):
        u=pseudo.unit(program,address)
        if pseudo.compiler():self.assertEqual(pseudo.check(u["c"],program,timeout=120),{"compiles":True},u["c"])
        return u
    def test_other_names_of_numbers_and_members_keep_their_kind(self):
        # Seen in Lua: lua_Number is a double, and a union holds the same bits as a whole number.
        names=({"record":"typedef","name":"num","of":"double"},{"record":"union","name":"Val","size":8,"undefined":False,"fields":[{"name":"n","offset":0,"size":8,"type":"num"},{"name":"i","offset":0,"size":8,"type":"long"},{"name":"f","offset":0,"size":8,"type":"Call"}]},{"record":"struct","name":"Box","size":8,"undefined":False,"fields":[{"name":"v","offset":0,"size":8,"type":"Val"}]},{"record":"function_type","name":"back"},{"record":"typedef","name":"Call","of":"back *"})
        run=run_of(self.root/"n",FUN_a=("\nvoid SELF(Box *param_1,num param_2,Box *param_3)\n\n{\n  (param_1->v).i = (long)(param_3->v).n;\n  if ((param_1->v).f[3] == (back)0xff) {\n    FUN_b(param_2);\n  }\n  return;\n}\n",{"takes":["RDI:8","XMM0:8","RSI:8"],"gives":"","flow":[]}),FUN_b=("\nvoid SELF(num param_1)\n\n{\n  return;\n}\n",{"takes":["XMM0:8"],"gives":""}))
        u=self.read(self.types(run,*names));self.assertIn("(Box *param_1,num param_2,",u["head"]);self.assertIn("FUN_b(param_2)",u["c"]);self.assertIn("RF_BITS((param_3->v).n)",u["c"]);self.assertIn("((undefined1 *)(param_1->v).f)[3] == (undefined1)0xff",u["c"]);self.assertEqual(u["doubts"],[])
    def test_small_structures_are_numbers_in_a_register(self):
        # Seen in zlib: it calls a structure "code", which is also what Ghidra calls machine code, and it moves structures of 4 bytes as numbers.
        f=lambda n,o,z,t:{"name":n,"offset":o,"size":z,"type":t}
        kinds=({"record":"struct","name":"code","size":4,"undefined":False,"fields":[f("op",0,1,"uchar"),f("bits",1,1,"uchar"),f("val",2,2,"ushort")]},{"record":"struct","name":"State","size":24,"undefined":False,"fields":[f("next",0,8,"code *"),f("codes",8,16,"code[4]")]},
            {"record":"union","name":"Tag","size":2,"undefined":False,"fields":[f("freq",0,2,"ushort"),f("code",0,2,"ushort")]})
        run=run_of(self.root/"c",FUN_a=("\nuint SELF(State *param_1,code *param_2,undefined8 param_3,Tag *param_4)\n\n{\n  code cVar1;\n  uchar buf [4];\n  \n  cVar1 = param_1->next\n          [2];\n  if (param_1->codes[1] != (code)0x0) {\n    cVar1 = (code)((uint)cVar1 & 0xffffff00);\n  }\n  param_2->op = '@';\n  param_4->code = 1;\n  buf = SUB84(param_3,0);\n  (*(code *)param_3)(param_1);\n  return ((uint)param_1->next\n         [3] >> 8) + (uint)cVar1 + (uint)buf[0];\n}\n",{}))
        u=self.read(self.types(run,*kinds));c=u["c"];self.assertEqual(u["doubts"],[])
        for x in ("struct_code *param_2","RF_RAW(param_1->codes[1])","!= (RF_BITS(0x0))","RF_MAKE(struct_code,((uint)(RF_RAW(cVar1)) & 0xffffff00)","param_4->code = 1","RF_PART(undefined4,buf,0) = ","(*(code *)param_3)(param_1)"):self.assertIn(x,c)
    def test_types_inside_each_other_and_members_after_a_cast(self):
        f=lambda n,o,z,t:{"name":n,"offset":o,"size":z,"type":t}
        # A document begins with a node, and a node points to its document (tinyxml2). A value is written as the type of one of its members (Lua). Two types of one name get .conflict.
        kinds=({"record":"struct","name":"Node","size":16,"undefined":False,"fields":[f("doc",0,8,"Doc *"),f("n",8,4,"int")]},{"record":"struct","name":"Doc","size":24,"undefined":False,"fields":[f("base",0,16,"Node"),f("m",16,4,"int")]},{"record":"union","name":"Val","size":8,"undefined":False,"fields":[f("p",0,8,"Node *"),f("i",0,8,"long")]},{"record":"union","name":"Val.conflict","size":8,"undefined":False,"fields":[f("x",0,8,"long")]})
        run=run_of(self.root/"d",FUN_a=("\nlong SELF(Node *param_1,long param_2,Val_conflict *param_3)\n\n{\n  Doc d;\n  \n  d.base.n = param_1->doc->m;\n  param_3->x = 2;\n  return ((Node *)(param_2 + 1)).i + d.base.n;\n}\n",{}))
        u=self.read(self.types(run,*kinds));self.assertIn("struct __attribute__((packed)) Doc {Node base;",u["c"]);self.assertIn("(*(long *)&(__typeof__((Node *)(param_2 + 1))[1]){(Node *)(param_2 + 1)})",u["c"])
    def test_numbers_of_a_static_variable_inside_a_function(self):
        u=self.unit("\nvoid SELF(long param_1)\n\n{\n  FUN_b(param_1,&Printer::Push(bool,bool)::bom,3);\n  return;\n}\n",FUN_b=("\nvoid SELF(long param_1,void *param_2,int param_3)\n\n{\n  return;\n}\n",{}));self.assertIn("&Printer__Push_bool_bool___bom,3)",u["c"])
    def test_a_loop_that_ends_where_the_next_variable_begins(self):
        # Seen in zlib: the loop over count ends at offs, which stands behind it on the stack. In C the two can stand anywhere.
        text="\nint SELF(void)\n\n{\n  int count [4];\n  int offs [4];\n  int *piVar1;\n  int iVar2;\n  \n  iVar2 = 0;\n  piVar1 = count;\n  offs[1] = 0;\n  do {\n    *piVar1 = iVar2;\n    iVar2 = iVar2 + 1;\n    piVar1 = piVar1 + 1;\n  } while (piVar1 != END);\n  return offs[1];\n}\n"
        for end,told in (("offs",True),("count + 4",False)):self.assertEqual(any("first place of offs" in d for d in self.unit(text.replace("END",end))["doubts"]),told,end)
    def test_what_only_looks_right_is_told(self):
        def doubts(text,more={},**others):return " ".join(self.unit(text,more,**others)["doubts"])
        turn=[[0,"00101000","TRUNC","1:8",["2:8"]]]
        two="\nlong SELF(double param_1)\n\n{\n  return (long)param_1 + (long)param_1;\n}\n";self.assertIn("may only read the bits",doubts(two,{"flow":turn}));self.assertNotIn("bits",doubts(two,{"flow":turn*2}))
        self.assertIn("iVar1 is used and never gets a value",doubts("\nint SELF(void)\n\n{\n  int iVar1;\n  \n  return iVar1;\n}\n"))
        self.assertIn("writes to DAT_00103000",doubts("\nvoid SELF(void)\n\n{\n  DAT_00103000 = 5;\n  return;\n}\n"));self.assertIn("ends at its first zero",doubts("\nint SELF(long param_1)\n\n{\n  return (int)\"\\b\\n\"[param_1];\n}\n"))
        callee=("\nint SELF(int param_1)\n\n{\n  return param_1;\n}\n",{"takes":["RDI:4"],"gives":"RAX:4","asm":[["00101100","PUSH RBX"],["00101101","AND EDX,0x3f"],["00101104","RET"]]});call="\nint SELF(int param_1)\n\n{\n  return FUN_b(param_1);\n}\n"
        self.assertIn("FUN_b reads a register",doubts(call,FUN_b=callee));callee[1]["asm"][1][1]="XOR EDX,EDX";self.assertEqual(doubts(call,FUN_b=callee),"")
    def test_a_result_that_the_pseudo_c_does_not_tell(self):
        # Seen in Lua without symbols. The check of the stack stands between the call and the end, and takes RDX because RAX holds the result.
        callee=("\nint SELF(int param_1)\n\n{\n  return param_1;\n}\n",{"takes":["RDI:4"],"gives":"RAX:4"});check="  if (local_10 != *(long *)(in_FS_OFFSET + 0x28)) {\n    __stack_chk_fail();\n  }\n  return;\n}\n"
        start="\nvoid SELF(int param_1)\n\n{\n  long in_FS_OFFSET;\n  long local_10;\n  \n  local_10 = *(long *)(in_FS_OFFSET + 0x28);\n";end=[["00101000","CALL 0x00101100"],["00101005","MOV RDX,qword ptr [RSP + 0x8]"],["0010100a","SUB RDX,qword ptr FS:[0x28]"],["00101013","JNZ 0x00101020"],["00101015","ADD RSP,0x18"],["00101019","RET"]]
        u=self.unit(start+"  FUN_b(param_1);\n"+check,{"asm":end,"gives":""},FUN_b=callee);self.assertIn("int FUN_a(int param_1)",u["c"]);self.assertIn("{__auto_type rf_result = FUN_b(param_1);",u["c"]);self.assertIn("return rf_result;}",u["c"]);self.assertIn("gives back what FUN_b gives"," ".join(u["doubts"]))
        def told(*asm):return " ".join(self.unit("\nvoid SELF(double *param_1)\n\n{\n  *param_1 = 1.0;\n  return;\n}\n",{"asm":[[f"{0x101000+i:08x}",x] for i,x in enumerate(asm)],"gives":""})["doubts"])
        self.assertIn("leaves a value in XMM0",told("MOVSD XMM0,qword ptr [RDI]","ADD RSP,0x10","RET"));self.assertEqual(told("MOVSD XMM0,qword ptr [RDI]","MOVSD qword ptr [RSI],XMM0","RET"),"");self.assertEqual(told("MOVSD XMM0,qword ptr [RDI]","CALL 0x00101000","RET"),"")
    def test_bits_of_a_sum_and_after_a_label(self):
        u=self.unit("\ndouble SELF(double param_1,int param_2)\n\n{\n  double dVar1;\n  undefined8 uVar2;\n  \n  dVar1 = (double)((long)param_1 * 0x10 + (long)param_2);\n  if (param_2 == 0) goto LAB_00101010;\n  dVar1 = 0.0;\nLAB_00101010:\n  uVar2 = FUN_b(dVar1);\n  return (double)uVar2;\n}\n",{"flow":[]},FUN_b=("\ndouble SELF(double param_1)\n\n{\n  return param_1;\n}\n",{"takes":["XMM0:8"],"gives":"XMM0:8"}))
        self.assertIn("RF_DOUBLE(((long)((undefined8)RF_BITS(param_1)) * 0x10",u["c"]);self.assertIn("uVar2 = (undefined8)RF_BITS(FUN_b(dVar1))",u["c"]);self.assertIn("RF_DOUBLE(uVar2)",u["c"]);self.assertEqual(u["doubts"],[])
    def test_parts_of_nine_to_fifteen_bytes(self):
        u=self.unit("\nundefined8 SELF(undefined1 (*param_1) [16])\n\n{\n  undefined1 auVar1 [16];\n  undefined1 auVar2 [14];\n  undefined1 auVar3 [11];\n  \n  auVar1 = *param_1;\n  auVar2 = auVar1._2_14_;\n  auVar3 = auVar1._0_11_;\n  auVar1._0_14_ = auVar2;\n  auVar1._0_11_ = auVar3;\n  return auVar1._0_8_;\n}\n")
        self.assertIn("auVar2 = rf_getw((char *)&(auVar1)+2,14)",u["c"]);self.assertIn("rf_putw((char *)&(auVar1)+0,14,(rf_wide)(auVar2))",u["c"]);self.assertEqual(u["doubts"],[])
    def test_names_of_cpp_stand_for_their_functions(self):
        # Seen in tinyxml2: the same name in several classes, an operator, a template with a namespace in it, a constructor.
        f=lambda top,body="return 0;":f"\n{top}\n\n{{\n  {body}\n}}\n"
        run=run_of(self.root/"q",FUN_a=(f("int SELF(Node *param_1)","return ns::Node::get(param_1) + Array<ns::Node*,_10>::operator[](param_1,2) + Node(param_1)->value;"),{"asm":[["00101000","CALL 0x00101200"]]}),
            FUN_b=(f("int __thiscall ns::Other::get(Other *param_1)"),{"name":"get"}),FUN_c=(f("int __thiscall ns::Node::get(Node *param_1)"),{"name":"get"}),FUN_d=(f("int __thiscall ns::Array<ns::Node*,_10>::operator[](Node *param_1,int param_2)","return param_2;"),{"name":"operator[]"}),FUN_e=(f("Node * __thiscall ns::Node::Node(Node *this)","return this;"),{"name":"Node"}))
        program=self.types(run,{"record":"struct","name":"Node","size":4,"undefined":False,"fields":[{"name":"value","offset":0,"size":4,"type":"int"}]},{"record":"struct","name":"Other","size":4,"undefined":False,"fields":[{"name":"v","offset":0,"size":4,"type":"int"}]})
        u=self.read(program);self.assertEqual(u["functions"],{"ns__Node__get":"00101200","Array_ns__Node___10___operator_5b5d":"00101300","Node__Node":"00101400"});self.assertEqual(u["doubts"],[])
        self.assertIn("Node__Node(Node *this)",self.read(program,"00101400")["head"]);self.assertIn("operator_5b5d(Node *param_1,int param_2)",self.read(program,"00101300")["head"])
    def test_a_function_that_the_compiler_cut_in_two(self):
        run=run_of(self.root/"c",FUN_a=("\nint twice(int param_1)\n\n{\n  if (param_1 == 1) {\n    return 0;\n  }\n  return twice(param_1);\n}\n",{"name":"twice","asm":[["00101000","JMP 0x00101100"]]}),FUN_b=("\nint twice(int param_1)\n\n{\n  return param_1;\n}\n",{"name":"twice"}))
        u=self.read(pseudo.Program(run));self.assertIn("return twice_00101100(param_1)",u["c"]);self.assertEqual((u["functions"],u["doubts"]),({"twice_00101100":"00101100"},[]))
    def test_the_cases_of_a_switch_can_be_addresses(self):
        text="\nint SELF(long param_1)\n\n{\n  switch((long)*(int *)(param_1 + 8) + param_1) {\n  case 0x101007:\n    return 1;\n  case 0x101010:\n    return 2;\n  }\n  return 0;\n}\n"
        u=self.unit(text);self.assertIn("addresses of the program",u["doubts"][0]);p=pseudo.Program(next(self.root.iterdir()));self.assertIn("+ param_1)-(long)rf_base)",pseudo.unit(p,"00101000",placed=True)["c"])
        self.assertEqual(self.unit(text.replace("0x101007","0x7").replace("0x101010","0x10"))["doubts"],[])
    def test_arguments_that_the_analysis_lost_are_told(self):
        text="\nvoid SELF(long *param_1)\n\n{\n  if (*param_1 != 0) {\n    (*(code *)param_1[1])();\n  }\n  return;\n}\n"
        asm=lambda first:{"asm":[["00101000","MOV RAX,RDI"],["00101003",first],["00101006","TEST RDI,RDI"],["00101009","CALL qword ptr [RAX + 0x8]"],["0010100c","RET"]],"takes":["RDI:8"],"gives":""}
        self.assertIn("more arguments",self.unit(text,asm("MOV RDI,qword ptr [RDI]"))["doubts"][0]);self.assertEqual(self.unit(text,asm("MOV RBX,qword ptr [RDI]"))["doubts"],[])
    def test_what_cannot_be_explained_is_told(self):
        self.assertIn("could not explain",self.unit("\nint SELF(void)\n\n{\n  undefined8 in_RDX;\n  \n  return (int)in_RDX;\n}\n")["doubts"][0])
        r=run_of(self.root/"cut",FUN_a=("\nint SELF(void)\n\n{\n  return 1;\n",{}))
        with self.assertRaises(ValueError):pseudo.unit(pseudo.Program(r),"00101000")
        with self.assertRaisesRegex(ValueError,"Unknown function"):pseudo.unit(pseudo.Program(r),"00109999")
    def test_a_text_that_would_read_files_never_reaches_the_compiler(self):
        p=pseudo.Program(run_of(self.root/"r",FUN_a=("\nint SELF(void)\n\n{\n  return 1;\n}\n",{})))
        for bad in ('#include "/etc/passwd"\nint a;','int a;\n  # include </etc/passwd>\n','void f(void){__asm__(".incbin \\"/etc/passwd\\"");}','%:include "/etc/passwd"\n','_Pragma("x")\n'):self.assertIsNone(pseudo.check(pseudo.BASE+bad,p)["compiles"],bad)
    def test_the_command_writes_new_files_and_an_index(self):
        r=run_of(self.root/"r",FUN_a=("\nint SELF(void)\n\n{\n  return 1;\n}\n",{}),FUN_b=("\nint SELF(void)\n\n{\n  return 1;\n",{}));code,out,_=self.cli("pseudo-c",r,"--out",self.root/"c","--check","--authorized");d=json.loads(out)
        self.assertEqual((code,d["written"],d["left_out"],d["without_doubts"]),(0,1,1,1));rows=json.loads((self.root/"c/index.json").read_text())["rows"];self.assertEqual([x["status"] for x in rows],["written","left_out"]);self.assertEqual(digest_bytes((self.root/"c/00101000.c").read_bytes()),rows[0]["sha256"])
        for bad in (("--out",self.root/"c","--authorized"),("--out",self.root/"d"),("--out",self.root/"d","--address","../x","--authorized")):self.assertEqual(self.cli("pseudo-c",r,*bad)[0],2,bad)
        self.assertFalse((self.root/"d").exists())
    def test_agents_get_it_on_request_and_without_the_general_part(self):
        p=self.root/"p";init(p,"demo","Pseudo",authorized=True);(p/"runs").mkdir(exist_ok=True);run_of(p/"runs/one",FUN_a=("\nint SELF(void)\n\n{\n  return DAT_00104010;\n}\n",{}));knowledge.add(p,p/"runs/one",authorized=True)
        r=knowledge.show(p,"F0001",part="c");self.assertEqual((r["part"],r["certainty"],r["doubts"]),("c","inferred",[]));self.assertIn("extern int DAT_00104010;",r["text"]);self.assertNotIn("typedef",r["text"]);self.assertLess(len(r["text"]),200)
        a=knowledge.show(p,"F0001",part="c",max_chars=100);self.assertEqual(a["next_offset"],100) if len(r["text"])>100 else self.assertNotIn("next_offset",a)
        with self.assertRaises(ValueError):knowledge.show(p,"F0001",part="c",find="x")
        self.assertIn("c",mcp_server.TOOLS["show"]["inputSchema"]["properties"]["part"]["enum"])

class Libraries(Base):
    def test_a_library_is_found_and_named_in_a_program_without_names(self):
        a=program(self.root/"a",NAMES);b=program(self.root/"b",NAMES,shift=0x5000,named=False,sha="b");code,out,_=self.cli("library-make",a,"--name","demo","--version","1.0","--out",self.root/"demo.rflib","--authorized");self.assertEqual((code,json.loads(out)["functions"]),(0,40))
        self.assertNotIn(b"return",zlib.decompress((self.root/"demo.rflib").read_bytes()))  # names, numbers and strings, and no code
        code,out,_=self.cli("library-find",b,self.root/"demo.rflib","--named",self.root/"n","--report",self.root/"r.json","--authorized");d=json.loads(out);self.assertEqual((code,d["libraries"][0]["present"],d["certainty"],d["named"]),(0,True,"inferred",40))
        rows=[json.loads(x) for x in (self.root/"n/functions.jsonl").read_text().splitlines()];self.assertEqual((rows[0]["name"],rows[0]["name_from"]["library"]),("part_aa","demo 1.0"));self.assertEqual(len(json.loads((self.root/"r.json").read_text())["functions"]),40)
        self.assertEqual(self.cli("library-find",b,self.root/"demo.rflib","--named",self.root/"n","--authorized")[0],2);self.assertEqual(self.cli("library-find",b,self.root/"demo.rflib")[0],2)
    def test_a_program_without_the_library_gets_no_name(self):
        a=program(self.root/"a",NAMES);b=program(self.root/"b",[f"other_{i}" for i in range(40)],named=False,seed=99,sha="b");libraries.make(a,self.root/"l",name="demo",authorized=True);r=libraries.recognize(b,[self.root/"l"],authorized=True);self.assertEqual((r["libraries"][0]["present"],r["functions"]),(False,[]))
    def test_a_few_functions_alone_are_told_and_not_named(self):
        a=program(self.root/"a",NAMES);libraries.make(a,self.root/"l",name="demo",only="part_a[a-b]$",authorized=True);b=program(self.root/"b",NAMES,shift=0x5000,named=False,sha="b");r=libraries.recognize(b,[self.root/"l"],authorized=True);self.assertEqual((r["libraries"][0]["present"],r["functions"]),(False,[]))
    def test_two_libraries_that_disagree_are_ambiguous(self):
        a=program(self.root/"a",NAMES);libraries.make(a,self.root/"l1",name="one",authorized=True);d=libraries.read(self.root/"l1");d.pop("sha256");d["name"]="two"
        for f in d["functions"]:f["name"]="x"+f["name"]
        (self.root/"l2").write_bytes(zlib.compress(canonical(d)));b=program(self.root/"b",NAMES,shift=0x5000,named=False,sha="b");r=libraries.recognize(b,[self.root/"l1",self.root/"l2"],authorized=True);self.assertTrue(r["functions"]);self.assertTrue(all(x["ambiguous"] for x in r["functions"]))
        self.assertEqual(libraries.name(b,[self.root/"l1",self.root/"l2"],self.root/"n",authorized=True)["named"],0)
    def test_damaged_references_are_refused(self):
        a=program(self.root/"a",NAMES);libraries.make(a,self.root/"l",name="demo",authorized=True);good=json.loads(zlib.decompress((self.root/"l").read_bytes()))
        def bad(change):d=json.loads(json.dumps(good));change(d);return zlib.compress(json.dumps(d).encode())
        for n,x in enumerate((b"",b"text",zlib.compress(b"[]"),bad(lambda d:d.update(name="../x")),bad(lambda d:d["functions"][0].pop("v")),bad(lambda d:d["functions"][0]["calls"].append(9999)),bad(lambda d:d["functions"][0]["v"].append(["x",1,1])))):
            (self.root/"x").write_bytes(x)
            with self.assertRaises(ValueError,msg=n):libraries.read(self.root/"x")
        with self.assertRaisesRegex(ValueError,"fresh"):libraries.make(a,self.root/"l",name="demo",authorized=True)
if __name__=="__main__":unittest.main()
