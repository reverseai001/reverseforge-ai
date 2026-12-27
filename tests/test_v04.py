import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge.evidence import digest_object
from reverseforge.session import init_session,import_proposal,compare,run_provider
from reverseforge.providers import request_spec,extract_text,generate,parse_proposal
from reverseforge.buildcheck import docker_command,syntax_check

class V04Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        packet={"schema_version":1,"selected_functions":[{"evidence_id":"F0001","pseudo_c":"int f(){return 1;}"}]}
        packet["packet_id"]=digest_object(packet);self.packet=packet
        p=self.root/"packet.json";p.write_text(json.dumps(packet))
        self.session=self.root/"session";init_session(p,self.session,("gpt","claude","gemini"))
    def tearDown(self):self.tmp.cleanup()
    def proposal(self,text="int f(void){return 1;}"):
        return {"schema_version":1,"packet_id":self.packet["packet_id"],"agent":"original-fixture",
          "files":[{"path":"demo.c","content":text}],
          "claims":[{"id":"c1","classification":"inferred","statement":"Return constant.","evidence_ids":["F0001"]}]}
    def put(self,provider,text="int f(void){return 1;}"):
        p=self.root/(provider+".json");p.write_text(json.dumps(self.proposal(text)))
        return import_proposal(self.session,provider,p)
    def test_session_pending(self):
        self.assertEqual([r["status"] for r in compare(self.session)["agents"]],["pending"]*3)
    def test_compare_imports(self):
        self.put("gpt");self.put("claude");self.put("gemini","int f(void){return 2;}")
        obj=compare(self.session)
        self.assertEqual(obj["source_comparisons"][0]["status"],"different_text")
        self.assertEqual(obj["agents"][0]["receipt"]["origin"],"manual")
        with self.assertRaises(ValueError):self.put("gpt")
    def test_identical(self):
        self.put("gpt");self.put("claude");self.assertEqual(compare(self.session)["source_comparisons"][0]["status"],"identical_text")
    def test_network_opt_in(self):
        with self.assertRaisesRegex(ValueError,"charges"):generate("gpt","fixture",self.packet,256,allow_network=False,authorized=True)
    def test_api_request_specs(self):
        for provider,host in (("gpt","api.openai.com"),("claude","api.anthropic.com"),("gemini","generativelanguage.googleapis.com")):
            u,h,b=request_spec(provider,"fixture","test-key",self.packet,1024)
            self.assertIn(host,u);self.assertNotIn("test-key",json.dumps(b));self.assertNotIn("test-key",u)
            self.assertNotIn("tools",b)
    def test_api_parsers(self):
        raw=json.dumps(self.proposal())
        for provider,response in (("gpt",{"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":raw}]}]}),
            ("claude",{"content":[{"type":"text","text":raw}]}),("gemini",{"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":raw}]}}]})):
            self.assertEqual(parse_proposal(extract_text(provider,response)),self.proposal())
    def test_incomplete_response(self):
        with self.assertRaises(ValueError):extract_text("claude",{"stop_reason":"max_tokens","content":[]})
    def test_mock_provider(self):
        with patch("reverseforge.session.generate",return_value=self.proposal()) as mock:
            run_provider(self.session,"gpt","mock-model",1024,authorized=True,allow_network=True)
            mock.assert_called_once()
        self.assertEqual(compare(self.session)["agents"][0]["receipt"]["origin"],"api")
    def test_docker_command(self):
        cmd=docker_command("gcc:14",self.root,"demo.c","test-container")
        for flag in ("--network=none","--read-only","--cap-drop=ALL","--pull=never","-fsyntax-only"):
            self.assertIn(flag,cmd)
        self.assertNotIn("--privileged",cmd)
    def test_no_docker_no_host_fallback(self):
        self.put("gpt")
        with patch("reverseforge.buildcheck.shutil.which",return_value=None):
            with self.assertRaisesRegex(ValueError,"no unsafe host"):syntax_check(self.session,"gpt","gcc:14",authorized=True)
