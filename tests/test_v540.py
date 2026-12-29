"""Function starts, whole reference lists, signatures and the comparison of two runs. The program here is invented; Ghidra itself is checked by scripts/verify-ghidra.sh."""
import json
import random
import tempfile
import unittest
from pathlib import Path
from reverseforge import knowledge,match
from reverseforge.callgraph import MAX_REFERENCES,constants
from reverseforge.cli import main
from reverseforge.evidence import _item,digest_bytes
from reverseforge.projects import init
import contextlib
import io

def call(address,name,kind="call"):return {"kind":kind,"site":"1","target":address,"target_name":name}
def program(folder,names,*,shift=0,named=True,change=(),drop=(),sha="a",seed=1,signatures=True):
    """A run of an invented program: a chain of functions with a signature each."""
    r=random.Random(seed);folder.mkdir(parents=True);rows=[];signed=['{"format":"bsim","template":"medium_nosize","settings":1}'];at={n:f"{0x1000+shift+i*64:08x}" for i,n in enumerate(names)}
    for i,n in enumerate(names):
        vector={r.getrandbits(32):[1,2.0] for _ in range(30)};auto=lambda x:x if named else f"FUN_{at[x]}"
        if n in change:vector=dict(list(vector.items())[:26]) | {5:[3,2.0]}
        if n in drop:continue
        calls=[call(at[x],auto(x)) for x in names[i+1:i+3] if x not in drop]
        rows.append({"name":auto(n),"address":at[n],"status":"ok","pseudo_c":f"int {auto(n)}(int a) {{ return "+"+".join(f"{x['target_name']}(a)" for x in calls)+f"+{i*1000 if n in change else i}; }}","xrefs":calls,"xref_partial":False,"strings":[{"text":f"text of {n}","how":"direct"}] if i%3==0 else [],"code_refs":[],"found_by":"analysis"})
        signed.append(json.dumps({"offset":at[n].lstrip("0"),"v":[[h,*v] for h,v in vector.items()]}))
    rows.append({"name":"puts","address":"EXTERNAL:00000001","status":"error","pseudo_c":"","xrefs":[],"xref_partial":False})
    raw="".join(json.dumps(x)+"\n" for x in rows).encode();(folder/"functions.jsonl").write_bytes(raw);meta={"status":"ok","limit_reached":False,"tool_version":"12.2","functions_sha256":digest_bytes(raw),"input":{"sha256":sha*64,"format":"ELF"}}
    if signatures:raw="".join(x+"\n" for x in signed).encode();(folder/"signatures.jsonl").write_bytes(raw);meta["signatures_sha256"]=digest_bytes(raw)
    (folder/"ghidra-run.json").write_text(json.dumps(meta));return folder
NAMES=[f"part_{chr(97+i)}{chr(97+j)}" for i in range(4) for j in range(10)]

class Runs(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def run_cli(self,*a):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            try:code=main([str(x) for x in a])
            except SystemExit as e:code=e.code
        return code,out.getvalue(),err.getvalue()

    def test_same_functions_get_their_partner_and_the_change_is_seen(self):
        a=program(self.root/"a",NAMES);b=program(self.root/"b",NAMES,shift=0x5000,named=False,change=("part_bc",),drop=("part_cc",),sha="b");r=match.compare(a,b,authorized=True)
        by={x["name_a"]:x for x in r["functions"]};self.assertEqual(len(by),39)
        for i,n in enumerate(NAMES):
            if n!="part_cc":self.assertEqual(by[n]["b"],f"{0x6000+i*64:08x}")
        self.assertEqual(([x["name"] for x in r["only_a"]],r["only_b"],r["certainty"]),(["part_cc"],[],"inferred"));self.assertEqual(by["part_bc"]["state"],"changed");self.assertEqual(by["part_aa"]["state"],"same_code")
    def test_unrelated_programs_have_no_pairs(self):
        a=program(self.root/"a",NAMES);b=program(self.root/"b",[f"other_{i}" for i in range(40)],named=False,seed=99,sha="b");self.assertEqual(match.compare(a,b,authorized=True)["matched"],0)
    def test_names_are_carried_into_a_copy_and_marked(self):
        a=program(self.root/"a",NAMES);b=program(self.root/"b",NAMES,shift=0x5000,named=False,sha="b");before=(b/"functions.jsonl").read_bytes()
        code,out,_=self.run_cli("match-runs",a,b,"--named",self.root/"n","--report",self.root/"r.json","--authorized");self.assertEqual((code,json.loads(out)["named"]),(0,40))
        self.assertEqual((b/"functions.jsonl").read_bytes(),before);rows=[json.loads(x) for x in (self.root/"n/functions.jsonl").read_text().splitlines()]
        self.assertEqual(rows[0]["name"],"part_aa");self.assertIn("part_ab(a)+part_ac(a)",rows[0]["pseudo_c"]);self.assertEqual(rows[0]["xrefs"][0]["target_name"],"part_ab");self.assertEqual(rows[0]["name_from"]["program"],"a"*64);self.assertEqual(json.loads((self.root/"r.json").read_text())["matched"],40)
        project=self.root/"p";init(project,"demo","Two versions",authorized=True);(project/"runs").mkdir(exist_ok=True);(self.root/"n").rename(project/"runs/n");knowledge.add(project,project/"runs/n",authorized=True)
        x=knowledge.search(project,"part_ca",kind="function")["results"][0];self.assertEqual((x["name"],x["certainty"]),("part_ca","inferred"))
        self.assertEqual(self.run_cli("match-runs",a,b,"--named",self.root/"r.json","--authorized")[0],2);self.assertEqual(self.run_cli("match-runs",a,b)[0],2)
    def test_runs_without_signatures_use_strings_and_calls(self):
        a=program(self.root/"a",NAMES,signatures=False);b=program(self.root/"b",NAMES,shift=0x5000,named=False,sha="b",signatures=False);r=match.compare(a,b,authorized=True)
        self.assertTrue(all(int(x["b"],16)-int(x["a"],16)==0x5000 for x in r["functions"]));self.assertNotIn("signature",r["by_method"])
    def test_a_changed_export_is_refused(self):
        a=program(self.root/"a",NAMES);b=program(self.root/"b",NAMES,named=False);(b/"signatures.jsonl").write_bytes((b/"signatures.jsonl").read_bytes()+b"\n")
        with self.assertRaisesRegex(ValueError,"Signature export hash"):match.compare(a,b,authorized=True)
        for bad in (b"",b'{"format":"other"}\n',b'{"format":"bsim","template":"medium_nosize"}\n{"offset":"x","v":[]}\n',b'{"format":"bsim","template":"medium_nosize"}\n{"offset":"1","v":[[1,2]]}\n',b'{"format":"bsim","template":"medium_nosize"}\n{"offset":"1","v":[[1,2,NaN]]}\n'):
            with self.assertRaises(ValueError):match.read_signatures(bad)

class Lists(unittest.TestCase):
    def test_long_lists_are_kept_and_packs_stay_small(self):
        row={"name":"f","address":"10","status":"ok","pseudo_c":"void f(void){}","xrefs":[call(f"{i:x}",f"g{i}") for i in range(MAX_REFERENCES)],"xref_partial":False,"code_refs":[{"target":f"{i:x}","target_name":f"g{i}","how":"table"} for i in range(256)],"found_by":"unwind_table"}
        self.assertEqual(len(constants(row)[1]),256);x=_item(row,1,row["pseudo_c"],compact=True);self.assertEqual((len(x["xrefs"]),len(x["code_refs"]),x["code_refs_omitted"],x["found_by"]),(8,24,232,"unwind_table"))
        row["xrefs"].append(call("1","g"))
        with self.assertRaises(ValueError):_item(row,1,"")
if __name__=="__main__":unittest.main()
