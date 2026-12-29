"""The limits of a subscription: asked without a model, each number with its source, its time and what it is worth now."""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import agents,quota,teams
from test_v330 import OK,Team

class Tests(Team):
    def says(self,report):(self.states["claude"]/"usage.json").write_text(json.dumps(report),encoding="utf-8")
    def asked(self):return [x for x in self.log("claude") if x.get("usage")]
    def answers(self):return [x for x in self.log("claude") if "text" in x]
    def u(self,ask=True,p="claude"):return self.call("agents.usage",profile=p,ask=ask)
    def test_claude_tells_its_limits_without_an_answer(self):
        v=self.u();self.assertEqual([(w["minutes"],w["name"],w["used_percent"],w["resets_at"],w["state"],w["source"]) for w in v["windows"]],[(300,None,42,1900000000,"now","/usage"),(10080,None,12.5,1900500000,"now","/usage")]);self.assertEqual((v["source"],v["missing"],v["problem"] if "problem" in v else None,v["credits"]),("/usage",[],None,None));self.assertEqual((len(self.asked()),self.answers()),(1,[]))
        self.assertNotIn(str(self.root),self.asked()[0]["cwd"]);self.assertFalse(Path(self.asked()[0]["cwd"]).exists());self.assertNotIn("who",v);self.assertNotIn("@",json.dumps(v))
        self.u();self.u();self.assertEqual(len(self.asked()),1)  # at most once a minute
        self.assertEqual([w["used_percent"] for w in self.u(False)["windows"]],[42,12.5])
    def test_every_kind_keeps_its_name(self):
        r=agents.claude_report({"rate_limits":{"limits":[{"kind":"weekly_scoped","percent":100,"resets_at":None,"scope":{"model":{"display_name":"Opus"}}},{"kind":"new_thing","percent":3,"resets_at":"no date"},{"kind":"session","percent":None},"x"],"extra_usage":{"is_enabled":True,"monthly_limit":None,"used_credits":250,"utilization":None,"currency":"USD"}}})
        self.assertEqual(r["windows"],[{"name":"Opus","used_percent":100,"minutes":10080,"resets_at":None,"reached":True},{"name":"new_thing","used_percent":3,"minutes":None,"resets_at":None}]);self.assertEqual((r["reached"],r["credits"]),(True,{"enabled":True,"used":250,"limit":None,"currency":"USD"}))
        self.assertRaisesRegex(ValueError,"could not get",agents.claude_report,{"rate_limits":None});self.assertEqual(agents.claude_report({"rate_limits":{"limits":[]}})["windows"],[])
    def test_what_cannot_be_known_is_said(self):
        for report,problem in ((None,"failed"),("nothing","failed")):
            self.says(report);self.s.usage_no.clear();v=self.u();self.assertEqual((v["windows"],v["problem"],v["missing"],v["source"]),([],problem,[300,10080],"none"))
        n=len(self.asked());self.u();self.assertEqual(len(self.asked()),n)  # not again at once
        real=agents.program
        with patch.object(agents,"program",lambda p:{**real(p),"version":"2.1.272"}):self.s.usage_no.clear();v=self.u();self.assertEqual((v["problem"],v["windows"]),("old",[]));self.assertEqual(len(self.asked()),n)
        self.says("model");self.s.usage_no.clear();self.assertEqual(self.u()["problem"],"failed");n=len(self.asked());self.s.usage_no={k:v for k,v in self.s.usage_no.items() if v==float("inf")};self.assertEqual(list(self.s.usage_no),["claude"]);self.u();self.assertEqual(len(self.asked()),n)  # it called a model: never again
    def test_time_and_worth_of_a_number(self):
        now=2_000_000_000;w=lambda **k:{"name":None,"minutes":300,"used_percent":50,"resets_at":None,**k};t=lambda *r,**k:[x["state"] for x in quota.told({"windows":list(r),"observed_at":now-60,"source":"last_turn","provider":"claude",**k},now)["windows"]]
        self.assertEqual(t(w(),w(observed_at=now-4000),w(observed_at=now-19000),w(resets_at=now-1),w(used_percent=None),w(used_percent=None,reached=True)),["now","old","over","over","unknown","now"])
        v=quota.told({"windows":[w()],"observed_at":now,"source":"last_turn","provider":"claude"},now);self.assertEqual(v["missing"],[10080]);self.assertEqual(quota.told({"windows":[w()],"observed_at":now,"source":"account/rateLimits/read","provider":"codex"},now)["missing"],[])
    def test_an_answer_does_not_make_old_numbers_new(self):
        self.u();p=self.s.chats.usage.path;d=json.loads(p.read_text())
        for x in (d["claude"],*d["claude"]["windows"]):x["observed_at"]-=7200
        p.write_text(json.dumps(d));c=self.chat("claude");self.say(c,"oi");self.follow(c);v=self.u(False);self.assertEqual({w["minutes"]:(w["state"],w["source"]) for w in v["windows"]},{300:("now","last_turn"),10080:("old","/usage")})
    def test_a_team_asks_before_it_works_and_stops_in_time(self):
        self.allow();self.call("agents.alert_set",warn=50,stop=60);self.says({"limits":[{"kind":"weekly_all","percent":61,"resets_at":"2030-03-23T12:40:00Z"}]});self.script("codex",OK);t=self.make();v=self.go(t);self.assertEqual((v["state"],v["reason"],v["quota"]["used_percent"],v["quota"]["minutes"]),("paused","quota",61,10080));self.assertEqual((self.answers(),len(self.asked())),([],1))
        v=self.go(t,anyway=True);self.assertEqual(v["state"],"ready");self.assertEqual(len(self.asked()),1)
    def test_a_computer_that_was_just_turned_on_asks_too(self):
        from types import SimpleNamespace
        t=self.make();d=self.s.teams._load(self.root,t);got=[];self.s.teams.fresh=got.append;clock=SimpleNamespace(monotonic=lambda:12.0,time=time.time)
        with patch.object(teams,"time",clock):self.s.teams._refresh(d);self.s.teams._refresh(d)
        self.assertEqual(got,["claude"])
    def test_a_team_works_when_the_question_fails(self):
        self.allow();self.says(None);self.script("codex",OK);self.assertEqual(self.go(self.make())["state"],"ready")
        def bad(p):raise RuntimeError("x")
        self.s.teams.fresh=bad;self.s.teams.asked.clear();self.s.chats.usage.drop("claude");self.script("codex",OK);self.assertEqual(self.go(self.make())["state"],"ready")
if __name__=="__main__":unittest.main()
