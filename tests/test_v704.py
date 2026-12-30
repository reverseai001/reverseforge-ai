"""5.2: which model and effort fit a wish, among those that an account has. RF-25. Stand-ins only: no account and no model."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import reverseforge.agents as agents
from reverseforge import modeladvice,studio,teams

E=["low","medium","high","xhigh","max"]
def listed(*rows,default=None,efforts=E):return {"source":"program","models":[{"id":x,"name":x.upper(),"default":x==default,"efforts":list(efforts)} for x in rows]}
CLAUDE=agents.options({"provider":"claude"});CODEX=listed("gpt-6.3-astra","gpt-6.2-astra","gpt-6.2-sol","gpt-6.1-terra","gpt-6.1-sol","gpt-6-luna","gpt-5.6-luna",default="gpt-6.3-astra",efforts=[*E,"ultra","persistent"])

class Advice(unittest.TestCase):
    def one(self,provider,options,goal,role,files=0):
        _,size,_,asks=teams.measure(goal,files);return modeladvice.advise(provider,options,[role],size,asks)["roles"][role]
    def test_the_smallest_that_fits_and_the_newest_of_its_family(self):
        big="Fazer:\n1. a\n2. b\n3. c\n4. d"
        for provider,options,rows in (("claude",CLAUDE,{"Como esta função calcula o dano?":("sonnet","low"),"Criar uma nota curta":("sonnet","medium"),big:("opus","medium")}),("codex",CODEX,{"Como esta função calcula o dano?":("gpt-6-luna","high"),"Criar uma nota curta":("gpt-6.2-sol","medium"),big:("gpt-6.2-sol","medium")})):
            for goal,want in rows.items():
                x=self.one(provider,options,goal,"build");self.assertEqual((x["model"]["id"],x["effort"]),want,goal)
        self.assertEqual([self.one("codex",CODEX,big,r)["effort"] for r in ("plan","build","review")],["high","medium","high"])  # the most capable one is only named
        x=self.one("codex",CODEX,big,"plan");self.assertEqual((x["stronger"]["id"],x["lighter"]["id"]),("gpt-6.3-astra","gpt-6-luna"))
    def test_what_is_not_known_is_said_and_never_filled_in(self):
        self.assertFalse(modeladvice.advise("claude",CLAUDE,["build"],"small",False)["listed"])  # Claude Code does not list the models of an account
        x=self.one("codex",listed("gpt-6.3-astra","gpt-6-luna",default="gpt-6-luna"),"Criar uma nota curta","build");self.assertEqual((x["model"],x["effort"],x["why"]),(None,"medium","absent"))
        for provider in ("codex","agy"):x=self.one(provider,listed("odd-1",default="odd-1",efforts=["low","high"]),"Criar uma nota curta","build");self.assertEqual((x["model"],x["effort"],x["why"]),(None,"low","unknown"))  # the lower level, because a higher one spends more
        self.assertEqual(self.one("agy",listed("odd-1"),"Criar uma nota curta","build")["effort"],None);self.assertIsNone(modeladvice.advise("agy",listed("odd-1"),["build"],"small",False)["source"])
    def test_the_pages_have_a_date_and_every_need_has_a_family(self):
        self.assertRegex(modeladvice.CHECKED,r"^20\d\d-\d\d-\d\d$")
        for families,effort in modeladvice.NEEDS.values():
            self.assertIn(effort,modeladvice.EFFORTS)
            for p,f in families.items():self.assertIn(f,modeladvice.FAMILIES[p]);self.assertTrue(modeladvice.SOURCES[p]["url"].startswith("https://"))
        self.assertLessEqual(set(agents.CLAUDE_MODELS),set(modeladvice.FAMILIES["claude"]))
        ui=(Path(studio.__file__).parent.parent/"studio/ui/teams.js").read_text(encoding="utf-8");line=next(x for x in ui.splitlines() if x.startswith("const FAMILY = "))
        for f in (x for v in modeladvice.FAMILIES.values() for x in v):self.assertIn(f+": ",line)

class Window(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name);p=patch.dict("os.environ",{"REVERSEFORGE_HOME":str(self.base/"home")});p.start();self.addCleanup(p.stop)
        self.s=studio.Service();self.addCleanup(self.s.close);self.pid=self.s.project_create(str(self.base),"p","P")["id"];self.root=self.s.projects.root(self.pid);self.asked=0;self.now=CODEX
        def options(profile):
            if profile["provider"]=="claude":return CLAUDE
            self.asked+=1
            if self.now is None:raise agents.Unavailable("missing","Codex is not installed")
            return self.now
        p=patch.object(agents,"options",options);p.start();self.addCleanup(p.stop)
    def call(self,m,**a):r=studio.answer(self.s,json.dumps({"id":1,"method":m,"params":a}));return r["result"] if "error" not in r else r["error"]["message"]
    def test_the_list_is_asked_once_and_again_for_another_person(self):
        for _ in range(3):r=self.call("agents.advise",profile="codex",goal="Criar uma nota curta",roles=["build","review"])
        self.assertEqual((self.asked,r["roles"]["build"]["model"]["id"],r["default"]["id"],r["size"],r["checked"]),(1,"gpt-6.2-sol","gpt-6.3-astra","small",modeladvice.CHECKED));self.s._another("codex");self.call("agents.options",profile="codex");self.assertEqual(self.asked,2)
        self.assertIn("Expected roles",self.call("agents.advise",profile="codex",goal="x",roles=["boss"]))
    def test_a_model_that_the_account_does_not_have_is_refused_before_anything_is_sent(self):
        make=lambda **m:self.call("teams.create",project=self.pid,goal="Criar uma nota",members={"build":"codex"},models={"build":m},confirmed=True)
        self.assertIn("does not offer this model",make(model="gpt-9"));self.assertIn("does not have this effort",make(model="gpt-6-luna",effort="minimal"));self.assertEqual(self.call("teams.list",project=self.pid)["teams"],[])
        t=make(model="gpt-6-luna",effort="high");self.assertIn("does not offer",self.call("teams.model",project=self.pid,team=t["id"],role="build",model="gpt-9",confirmed=True))
        c=self.s.chats.create(self.root,"codex",{"model":"gpt-6-luna"})["id"];self.now=listed("gpt-6.2-sol",default="gpt-6.2-sol");self.s._another("codex")
        self.assertIn("gpt-6-luna",self.call("chats.send",project=self.pid,chat=c,text="Oi",confirmed=True));self.assertEqual(self.s.chats.show(self.root,c)["events"],[])
        self.now=None;self.s._another("codex");self.s.offered("codex","gpt-9",None)  # without a list nothing is guessed: the program itself answers
        self.s.offered("claude","sonnet","max");self.s.offered("codex",None,None)
if __name__=="__main__":unittest.main()
