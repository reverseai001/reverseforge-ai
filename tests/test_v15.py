import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge.evidence import prepare,digest_object
from reverseforge.session import init_session,import_proposal,write_new
from reverseforge.validation import build,build_command,proposal,seal,semantic_review,revision
from reverseforge.mod_scout import discover

class NexusDetails(unittest.TestCase):
    def test_detail(self):
        with patch.dict("os.environ",{"NEXUS_API_KEY":"fake"}),patch("reverseforge.mod_scout._get",side_effect=[[{"mod_id":44}],{"mod_id":44,"name":"HUD Helper","version":"1.0"}]) as get:
            r=discover("Original","hud",providers=["nexus"],nexus_domain="original",allow_network=True)
            self.assertEqual(r["results"][0]["title"],"HUD Helper")
            self.assertEqual(r["provider_status"][0]["detail_requests"],1)
            self.assertEqual(get.call_args.args[1],"/v1/games/original/mods/44.json")
            self.assertNotIn("fake",json.dumps(r))
    def test_detail_cap(self):
        with patch.dict("os.environ",{"NEXUS_API_KEY":"fake"}),patch("reverseforge.mod_scout._get",side_effect=[[{"mod_id":i} for i in range(1,11)]]+[{"mod_id":i,"name":"Other"} for i in range(1,6)]) as get:
            r=discover("Original","hud",providers=["nexus"],nexus_domain="original",allow_network=True)
            self.assertEqual(get.call_count,6);self.assertEqual(r["provider_status"][0]["scanned"],5)
    def test_partial(self):
        with patch.dict("os.environ",{"NEXUS_API_KEY":"fake"}),patch("reverseforge.mod_scout._get",side_effect=[[{"mod_id":1,"name":"HUD"},{"mod_id":2}],ValueError("HTTP 429")]):
            r=discover("Original","hud",providers=["nexus"],nexus_domain="original",allow_network=True)
            self.assertEqual(r["provider_status"][0]["status"],"partial");self.assertEqual(len(r["results"]),1)

def make_session(base,source="int main(void){return 0;}"):
    run=base/"evidence";run.mkdir()
    raw=(json.dumps({"name":"main","address":"001000","status":"ok","pseudo_c":"int main(void){return 0;}","truncated":False})+"\n").encode()
    (run/"functions.jsonl").write_bytes(raw)
    write_new(run/"ghidra-run.json",{"input":{"sha256":"0"*64,"format":"ELF","architecture":"x86_64"},"functions_sha256":hashlib.sha256(raw).hexdigest(),"status":"ok","limit_reached":False})
    packet=prepare(run,base/"packet",authorized=True);root=base/"session"
    init_session(base/"packet"/"packet.json",root)
    write_new(base/"candidate.json",{"schema_version":1,"agent":"original fixture","packet_id":packet["packet_id"],
        "files":[{"path":"main.c","content":source}],"claims":[{"id":"1","classification":"inferred","statement":"Original fixture","evidence_ids":["F0001"]}]})
    assert import_proposal(root,"gpt",base/"candidate.json")["status"]=="ready_for_human_review"
    return root

class ValidationTest(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.base=Path(self.t.name);self.root=make_session(self.base);_,self.binding=proposal(self.root,"gpt")
    def tearDown(self):self.t.cleanup()
    def test_build_isolated(self):
        c=build_command("sha256:"+"a"*64,Path("/tmp/example"),["main.c"],"gcc","rf-test")
        for arg in ("--network=none","--read-only","--cap-drop=ALL","--pull=never","--entrypoint","gcc","/tmp/candidate"):self.assertIn(arg,c)
        self.assertNotIn("/var/run/docker.sock"," ".join(c))
        with self.assertRaises(ValueError):build(self.root,"gpt","gcc:14",self.base/"report.json",authorized=False)
    def test_receipt_tamper(self):
        p=self.root/"proposals/gpt.json";d=json.loads(p.read_text());d["files"][0]["content"]="int main(void){return 1;}";p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,"integrity"):proposal(self.root,"gpt")
    def semantic(self,observed_exit=0,missing=False):
        b=seal({"kind":"build","status":"linked",**self.binding});write_new(self.base/"build.json",b)
        c={"schema_version":1,"packet_id":self.binding["packet_id"],"cases":[{"id":"one","expected":{"exit":0,"stdout":"","stderr":""}}]}
        write_new(self.base/"contract.json",c)
        o={"schema_version":1,**self.binding,"contract_id":digest_object(c),"build_report_id":b["report_id"],"cases":[{"id":"other" if missing else "one","observed":{"exit":observed_exit,"stdout":"","stderr":""}}]}
        write_new(self.base/"obs.json",o)
        return semantic_review(self.root,"gpt",self.base/"build.json",self.base/"contract.json",self.base/"obs.json",self.base/"review.json",authorized=True)
    def test_pass(self):
        self.assertEqual(self.semantic()["status"],"candidate_matches_imported_tests")
    def test_revision(self):
        r=self.semantic(1);self.assertEqual(r["status"],"needs_revision")
        d=revision(self.root,"gpt",self.base/"review.json",self.base/"next",authorized=True)
        self.assertEqual(d["round"],1);self.assertEqual(json.loads((self.base/"next/feedback.json").read_text()),r)
        self.assertFalse((self.base/"next/proposals/gpt.json").exists())
    def test_coverage(self):
        with self.assertRaisesRegex(ValueError,"coverage"):self.semantic(missing=True)
    def test_tampered_report(self):
        b=seal({"kind":"build","status":"build_failed",**self.binding});b["status"]="linked";write_new(self.base/"build.json",b)
        with self.assertRaisesRegex(ValueError,"integrity"):revision(self.root,"gpt",self.base/"build.json",self.base/"next",authorized=True)
