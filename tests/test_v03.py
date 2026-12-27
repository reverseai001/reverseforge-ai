import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from reverseforge.evidence import prepare,load_packet
from reverseforge.proposals import validate

class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.run=self.root/"run";self.run.mkdir()
        rows=[{"name":"original_demo","address":"001000","status":"ok","pseudo_c":"int demo(int x) { return x + 1; }","truncated":False},
              {"name":"unknown","address":"002000","status":"error","pseudo_c":""}]
        raw="".join(json.dumps(r)+"\n" for r in rows).encode()
        (self.run/"functions.jsonl").write_bytes(raw)
        (self.run/"ghidra-run.json").write_text(json.dumps({"input":{"sha256":"0"*64,"format":"ELF","architecture":"x86_64"},
            "functions_sha256":hashlib.sha256(raw).hexdigest(),"status":"ok","limit_reached":False}))
        self.out=self.root/"packet"
    def tearDown(self):self.tmp.cleanup()
    def make(self):
        return prepare(self.run,self.out,authorized=True)
    def proposal(self,packet,**kw):
        obj={"schema_version":1,"agent":"fixture-review","packet_id":packet["packet_id"],
          "files":[{"path":"demo.c","content":"int demo(int x) { return x + 1; }"}],
          "claims":[{"id":"c1","classification":"inferred","statement":"Addition by one.","evidence_ids":["F0001"]}]}
        obj.update(kw);p=self.root/"proposal.json";p.write_text(json.dumps(obj));return p
    def test_packet(self):
        packet=self.make();self.assertTrue(packet["partial"]);self.assertEqual(len(packet["selected_functions"]),1)
        self.assertEqual(load_packet(self.out/"packet.json"),packet)
        self.assertTrue((self.out/"TASK.md").is_file())
    def test_missing_permission(self):
        with self.assertRaises(ValueError):prepare(self.run,self.out,authorized=False)
    def test_tampered_export(self):
        with (self.run/"functions.jsonl").open("ab") as f:f.write(b"\n")
        with self.assertRaisesRegex(ValueError,"hash"):self.make()
    def test_tampered_packet(self):
        self.make();p=self.out/"packet.json";obj=json.loads(p.read_text());obj["partial"]=False;p.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError,"integrity"):load_packet(p)
    def test_valid_proposal(self):
        packet=self.make();r=validate(self.out/"packet.json",self.proposal(packet))
        self.assertEqual(r["status"],"ready_for_human_review");self.assertEqual(r["evidence_referenced"],1)
    def test_invalid_proposal(self):
        packet=self.make();p=self.proposal(packet,files=[{"path":"../unsafe.c","content":"int x;"}],
            claims=[{"id":"c2","classification":"observed","statement":"unknown","evidence_ids":["F9999"]}])
        r=validate(self.out/"packet.json",p);self.assertEqual(r["status"],"invalid");self.assertEqual(len(r["issues"]),2)
    def test_empty_proposal_is_not_valid(self):
        packet=self.make();r=validate(self.out/"packet.json",self.proposal(packet,files=[],claims=[]))
        self.assertEqual(r["status"],"invalid")
