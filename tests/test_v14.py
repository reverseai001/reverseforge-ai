import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from reverseforge.mod_scout import discover,review,intake

class ModScoutTests(unittest.TestCase):
    def test_offline_plan_network_gate(self):
        with patch("reverseforge.mod_scout._get") as get:
            r=discover("Original Game","hud",version="2.0")
            self.assertEqual(len(r["searches"]),8)
            self.assertFalse(r["latest_version_verified"])
            self.assertEqual(r["results"],[])
            with self.assertRaises(ValueError):discover("Original Game","hud",providers=["github"])
            get.assert_not_called()
    def test_github_mock_metadata(self):
        with patch("reverseforge.mod_scout._get",return_value={"items":[{"full_name":"original/hud-helper","name":"hud-helper","license":{"spdx_id":"MIT"},"updated_at":"2026-01-01"}]}):
            r=discover("Original Game","hud",providers=["github"],allow_network=True)
            self.assertEqual(r["results"][0]["license_hint"],"MIT")
            self.assertEqual(r["results"][0]["reuse"],"review_required")
            self.assertEqual(r["results"][0]["compatibility"],"unverified")
    def test_gamebanana_mock(self):
        with patch("reverseforge.mod_scout._get",return_value={"_aRecords":[{"_idRow":123,"_sName":"Original helper","_sModelName":"Mod","_aGame":{"_idRow":55}},{"_idRow":124,"_sName":"Other game","_aGame":{"_idRow":56}}]}) as get:
            r=discover("Original Game","hud",providers=["gamebanana"],gamebanana_id=55,allow_network=True)
            self.assertEqual(len(r["results"]),1)
            self.assertEqual(get.call_args.args[2]["_idGameRow"],55)
    def test_modrinth_mock_version(self):
        with patch("reverseforge.mod_scout._get",return_value={"hits":[{"slug":"sample","title":"Sample","versions":["1.21.1"],"license":"MIT"}]}) as get:
            r=discover("Minecraft","hud",version="1.21.1",providers=["modrinth"],allow_network=True)
            self.assertEqual(r["results"][0]["declared_game_versions"],["1.21.1"])
            self.assertIn(["versions:1.21.1"],json.loads(get.call_args.args[2]["facets"]))
    def test_nexus_mock_recent_only(self):
        with patch.dict("os.environ",{"NEXUS_API_KEY":"dummy-test-key"}),patch("reverseforge.mod_scout._get",return_value=[{"mod_id":44,"name":"HUD helper","version":"3.0"}]):
            r=discover("Original Game","hud",providers=["nexus"],nexus_domain="original",allow_network=True)
            self.assertEqual(r["results"][0]["mod_version"],"3.0")
            self.assertEqual(r["results"][0]["declared_game_versions"],[])
            self.assertIn("NOT full",r["provider_status"][0]["coverage"])
            self.assertNotIn("dummy-test-key",json.dumps(r))
    def test_provider_fail_not_absence(self):
        with patch("reverseforge.mod_scout._get",side_effect=ValueError("HTTP 429; no automatic retries or access bypass")):
            r=discover("Original Game","hud",providers=["github"],allow_network=True)
            self.assertEqual(r["provider_status"][0]["status"],"unavailable")
            self.assertIn("never prove",r["scope"])
    def test_review_permissions_and_game_version_distinct(self):
        d={"game":"Original Game","edition":"PC","target_game_version":"2.0","target_version_source":"https://example.test/game",
           "feature":"HUD","mod_title":"Helper","mod_version":"2.0","mod_url":"https://github.com/original/helper",
           "compatibility_source":"https://github.com/original/helper/releases","license_source":"https://github.com/original/helper/blob/main/LICENSE","license_id":"MIT",
           "permission_note":"Manual review required","permission_status":"unknown","requested_action":"adapt","declared_game_versions":["1.0"]}
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"review.json";p.write_text(json.dumps(d))
            r=review(p,authorized=True)
            self.assertFalse(r["declared_exact_version_match"]);self.assertEqual(r["decision"],"do_not_copy")
            d.update(permission_status="confirmed_by_reviewer",declared_game_versions=["2.0"])
            p.write_text(json.dumps(d));r=review(p,authorized=True)
            self.assertEqual(r["decision"],"adaptation_candidate")
            self.assertEqual(r["compatibility"],"declared_match_needs_test")
    def test_intake_local_metadata_no_extract(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"mod.zip"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("src/demo.cs","// original code")
                z.writestr("LICENSE","Original fixture")
                z.writestr("plugin.dll",b"synthetic")
            r=intake(p,"https://github.com/original/helper",authorized=True)
            self.assertEqual(len(r["members"]),3)
            self.assertEqual(r["members"][2]["kind"],"executable_or_script")
            self.assertEqual(list(Path(t).iterdir()),[p])
            with self.assertRaises(ValueError):intake(p,"https://github.com/original/helper",authorized=False)
    def test_intake_traversal(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"mod.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../unsafe","original")
            with self.assertRaises(ValueError):intake(p,"https://github.com/original/helper",authorized=True)
    def test_source_fetch_gate_and_pinned_file(self):
        import hashlib,base64,os
        from reverseforge.mod_scout import fetch_source
        d={"game":"Original Game","edition":"PC","target_game_version":"2.0","target_version_source":"https://example.test/game",
           "feature":"HUD","mod_title":"Helper","mod_version":"2.0","mod_url":"https://github.com/original/helper",
           "compatibility_source":"https://github.com/original/helper/releases","license_source":"https://github.com/original/helper/blob/main/LICENSE","license_id":"MIT",
           "permission_note":"Original synthetic fixture permission","permission_status":"unknown","requested_action":"adapt","declared_game_versions":["2.0"]}
        data=b"// original fixture\n";blob=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as t:
            # Fresh local runs path for offline test, independent of existing user outputs.
            root=Path(t);(root/"runs").mkdir();p=root/"review.json";p.write_text(json.dumps(d))
            with patch("reverseforge.mod_scout.Path.cwd",return_value=root),patch("reverseforge.mod_scout._get",return_value={"type":"file","path":"src/helper.cs","encoding":"base64","size":len(data),"sha":blob,"content":base64.b64encode(data).decode()}) as get:
                dest=root/"runs"/"mod"
                with self.assertRaises(ValueError):fetch_source(p,"a"*40,["src/helper.cs"],dest,authorized=True,allow_network=True)
                get.assert_not_called()
                d["permission_status"]="confirmed_by_reviewer";p.write_text(json.dumps(d))
                with self.assertRaises(ValueError):fetch_source(p,"a"*40,["src/helper.dll"],dest,authorized=True,allow_network=True)
                r=fetch_source(p,"a"*40,["src/helper.cs"],dest,authorized=True,allow_network=True)
                self.assertEqual((dest/"src/helper.cs").read_bytes(),data)
                self.assertEqual(get.call_args.args[2]["ref"],"a"*40)
                self.assertEqual(r["files"][0]["git_blob"],blob)
