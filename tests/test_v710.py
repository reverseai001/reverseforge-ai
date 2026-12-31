"""Issue 76, the seven findings of the first group: what a file is, what an import proves, a job that was stopped, a plan that keeps what the
person ruled out, a structure that exists already, and a package that is not ready. Every file here is made up; no tool and no game runs."""
import contextlib
import json
import sqlite3
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v450
import test_v468
import test_v660
from test_v30 import Studio
from test_v400 import Work
from reverseforge import artifacts,choice,explore,guide,jobs,modding,modplan,packages,workshop
from reverseforge.identify import identify

MSI=bytes.fromhex("d0cf11e0a1b11ae1")+bytes(16)+struct.pack("<HHHHH",0x3e,3,0xfffe,9,6)+bytes(4096)  # the head of a compound file, as an installer of Windows has
CUT=b"MZ"+bytes(58)+struct.pack("<I",0x80)+bytes(20)  # says where its PE header is, and ends before it

def theme(library,name):
    return [t for t,v in explore.THEMES.items() if v[1] and v[1].search(library) or v[2] and v[2].search(name)]

class WhatAnImportIs(test_v660.Guided):
    """BUG-003"""
    def test_memory_is_not_graphics(self):
        for n in ("GlobalMemoryStatusEx","GlobalMemoryStatus","globalmemorystatusex","GetPhysicallyInstalledSystemMemory","GetSystemInfo","K32GetProcessMemoryInfo"):
            with self.subTest(n):self.assertEqual(theme("KERNEL32.dll",n),["system"])
    def test_what_draws_is_still_found(self):
        for lib,n in (("d3d11.dll","D3D11CreateDevice"),("dxgi.dll","CreateDXGIFactory1"),("vulkan-1.dll","vkCreateInstance"),("opengl32.dll","glClear"),("OPENGL32.dll","wglCreateContext"),("libGL.so.1","glXSwapBuffers"),("libGLESv2.so","glDrawArrays"),("libEGL.so","eglSwapBuffers"),("","vkQueueSubmit"),("","UnityEngine.Graphics")):
            with self.subTest(n):self.assertIn("graphics",theme(lib,n))
    def test_names_that_only_look_alike(self):
        for lib,n in (("KERNEL32.dll","GlobalAlloc"),("KERNEL32.dll","GlobalLock"),("libglib-2.0.so.0","g_free"),("","glob"),("","globals"),("","vkontakte_login"),("","Glue"),("own.dll","ThisIsNoKnownName"),("","UnityEngine.GraphicsSettingsX")):
            with self.subTest(n):self.assertNotIn("graphics",theme(lib,n))
        self.assertEqual(theme("own.dll","ThisIsNoKnownName"),[])
    def test_an_import_is_a_hypothesis_and_a_call_is_more(self):
        self.map();r=self.look("understand");g=next(x for x in r["means"] if x.get("theme")=="graphics");self.assertEqual(g["certainty"],"hypothesis");self.assertIn("importações sugerem",g["text"]);self.assertIn("importa ",self.said(r,"found"));self.assertNotIn("desenha com a placa",json.dumps(r,ensure_ascii=False))
        self.code();r=self.look("understand");self.assertEqual({x["certainty"] for x in r["means"] if x.get("theme")=="files"},{"inferred"})

class WhatAFileIs(Studio):
    """BUG-002"""
    def look(self,name,data):
        f=self.file(self.pid,name,data);r=self.ok("guide.look",project=self.pid,file=f,goal="understand");return f,r,json.dumps(r,ensure_ascii=False)
    def setUp(self):super().setUp();self.pid=self.project()
    def test_a_file_of_an_unknown_type_is_not_a_program(self):
        for name,data in (("setup.msi",MSI),("noise.bin",bytes(range(7,256))*9),("noise.exe",bytes(range(7,256))*9),("tiny.bin",b"\0"),("two.exe",b"MZ")):
            with self.subTest(name):
                f,r,text=self.look(name,data);self.assertNotIn("programa de unknown",text);self.assertNotIn("nativo",text);self.assertIn("não reconhece o formato",r["found"][0]["text"])
                self.assertEqual((r["steps"],r["next"]["do"]),([],"unknown"));root=self.s.projects.root(self.pid);item=next(x for x in artifacts._load(root)["items"] if x["id"]==f)
                self.assertEqual((item["size"],len(item["sha256"])),(len(data),64));self.assertIn("não reconhecido",guide.text(root,f))
    def test_a_program_that_is_cut(self):
        for data in (CUT,b"MZ"+bytes(200),b"\x7fELF\x09\x09"+bytes(80)):
            with self.subTest(data[:6]):
                self.assertEqual(identify_bytes(self.root,data)["format"],"unknown");_,r,text=self.look(f"cut{len(data)}{data[0]}.exe",data);self.assertIn("incompleto",r["found"][0]["text"]);self.assertNotIn("nativo",text);self.assertEqual(r["steps"],[])
    def test_the_name_proves_nothing(self):
        _,r,text=self.look("fake.apk",MSI);self.assertIn("não reconhece o formato",r["found"][0]["text"]);self.assertNotIn("Android",r["found"][0]["text"]);self.assertEqual(r["steps"],[])
        _,r,text=self.look("photo.png",test_v450.native(["Gold"]));self.assertIn("programa de Windows",r["found"][0]["text"]);self.assertEqual(r["next"]["do"],"unknown");self.assertIn("nome do arquivo",r["next"]["text"])
    def test_a_whole_program_is_as_before(self):
        _,r,_=self.look("shop.exe",test_v450.native(["Gold"]));self.assertIn("programa de Windows (PE), 64 bits, nativo",r["found"][0]["text"]);self.assertTrue(r["steps"])

def identify_bytes(root,data):p=root/"one";p.write_bytes(data);return identify(p)

class AJobThatWasStopped(Studio):
    """BUG-004"""
    def setUp(self):
        super().setUp();self.pid=self.project();self.f=self.file(self.pid,"shop.exe",test_v450.native(["Gold"]));self.root_=self.s.projects.root(self.pid);self.q=jobs.Queue(self.root_)
    def row(self,job="outline"):return next(t for t in self.ok("guide.look",project=self.pid,file=self.f,goal="understand")["steps"] if t["job"]==job)
    def start(self,**params):return self.ok("jobs.start",True,project=self.pid,type="outline",files=[self.f],params=params)
    def count(self):return len([x for x in self.q.list() if x["type"]=="outline"])
    def test_stop_and_go_on_is_one_job_all_the_way(self):
        self.assertEqual(self.row()["status"],"ready");j=self.start()["job_id"];self.assertEqual((self.row()["status"],self.row()["task_id"]),("queued",j))
        self.q.cancel(j);r=self.row();self.assertEqual((r["status"],r["last"],r["task_id"]),("ready","cancelled",j))
        r=self.start();self.assertEqual((r["job_id"],r["status"],r.get("again")),(j,"queued",True));self.assertEqual((self.row()["status"],self.count()),("queued",1))
        self.q.cancel(j);self.ok("jobs.retry",True,project=self.pid,job=j);self.assertEqual((self.row()["status"],self.row()["task_id"]),("queued",j))  # repeated in the queue page, not here
    def test_the_same_reading_with_other_limits_is_not_offered_twice(self):
        ids=[f["job_id"] for f in (self.start(),)];spec=jobs.describe(self.root_,"outline",[self.f],mode="local",limits={"seconds":777});self.q.submit(spec);self.assertNotIn(spec["job_id"],ids);self.assertEqual(self.count(),2)
        self.q.cancel(ids[0]);r=self.row();self.assertEqual((r["status"],r["task_id"]),("queued",spec["job_id"]))  # one of two was stopped, the other still waits
        self.q.cancel(spec["job_id"]);self.assertEqual(self.row()["status"],"ready")
    def test_every_state_on_the_way(self):
        j=self.start()["job_id"];caps={"engine":jobs.__version__,"tools":[],"packages":[],"ram_bytes":8<<30,"disk_free_bytes":1<<40,"gpus":[],"gpu_check":None}
        self.assertEqual(self.q.claim("w","local",caps)["spec"]["job_id"],j);self.assertEqual((self.row()["status"],self.row()["task_id"]),("running",j));self.assertEqual((self.start()["status"],self.count()),("unchanged",1))
        self.q.cancel(j);self.assertEqual(self.row()["status"],"cancelling");self.assertEqual(self.count(),1)
        for state,want in (("failed",("ready","failed",j)),("done",("done",None,j))):
            with contextlib.closing(sqlite3.connect(self.root_/jobs.QUEUE)) as c:c.execute("UPDATE jobs SET state=?,cancel=0 WHERE id=?",(state,j));c.commit()
            with self.subTest(state):r=self.row();self.assertEqual((r["status"],r["last"],r["task_id"]),want)
    def test_a_new_start_of_the_engine_tells_the_same(self):
        j=self.start()["job_id"];self.s=type(self.s)();self.assertEqual((self.row()["status"],self.row()["task_id"]),("queued",j))
    def test_the_sentence_about_safety_says_nothing_about_the_work(self):
        self.start();r=self.ok("guide.look",project=self.pid,file=self.f,goal="understand");self.assertNotIn("Nada foi iniciado",r["scope"]);self.assertIn("nunca é executado",r["scope"])  # BUG-001

class WhatIsRuledOut(unittest.TestCase):
    """UX-015"""
    WISH="Validar o fluxo; sem alterar jogos reais"
    def test_every_way_to_say_no(self):
        for goal,no in ((self.WISH,"sem alterar jogos reais"),("Mostrar a hora, mas não mude o save.","não mude o save."),("Melhore o HUD (não quero que toque nos saves)","não quero que toque nos saves)"),("Faça X: nunca use a rede","nunca use a rede"),("Add a clock, do not touch saves","do not touch saves"),("Uma hora no HUD — evite mexer no save","evite mexer no save"),("Não altere nada","Não altere nada")):
            with self.subTest(goal):self.assertEqual(modplan.restrictions(goal),{"sure":[no],"maybe":[]})
    def test_a_defect_is_asked_about(self):
        r=modplan.restrictions("O jogo não abre depois do patch");self.assertEqual((r["sure"],r["maybe"]),([],["não abre depois do patch"]));self.assertTrue([x for x in modplan.draft("O jogo não abre depois do patch",game="X")["open"] if "proíbe algo" in x])
    def test_a_place_is_no_prohibition(self):
        for goal in ("No menu principal, mostre a hora","Mostre a semana no canto","Aumente o texto do menu"):self.assertEqual(modplan.restrictions(goal),{"sure":[],"maybe":[]},goal)
    def test_the_whole_text_is_there(self):
        words=[f"palavra{i}" for i in range(200)];d=modplan.draft(" ".join(words)+"; sem tocar nos saves",game="X");self.assertEqual(" ".join(d["behaviour"]).split()[:200],[*words[:199],"palavra199;"]);self.assertIn("sem tocar nos saves",d["limits"]);modplan.check(d)
        d=modplan.draft("\n".join(f"Sem mudar a parte {i}" for i in range(40)),game="X");self.assertIn("Vale o texto inteiro",str(d["limits"]));modplan.check(d)
    def test_tests_in_a_game_need_a_game(self):
        game=lambda d:[x for x in d["tests"] if "menu" in x or "salvo" in x]
        self.assertTrue(game(modplan.draft("Um HUD melhor",game="X")));self.assertTrue(game(modplan.draft("Um HUD melhor",template="bepinex")));self.assertFalse(game(modplan.draft("Um HUD melhor")));self.assertFalse(game(modplan.draft(self.WISH,game="X",version="1")))
        d=modplan.draft(self.WISH,template="rules-demo");self.assertFalse(game(d));self.assertIn("jogo de teste do ReverseForge",str(d["tests"]));self.assertFalse(d["open"])
        for t in (None,*modding.SCAFFOLDS):modplan.check(modplan.draft(self.WISH,template=t))
    def test_a_name_is_cut_between_words(self):
        t=workshop._title("Validar o fluxo inteiro do trabalho com a demonstração; sem alterar jogos reais");self.assertTrue(t.endswith("…") and len(t)<=60,t);self.assertNotIn("alt…",t);self.assertEqual(workshop._title("Curto"),"Curto")

class AStructureThatExists(Work):
    """BUG-006"""
    def make(self,kind,slug="meu_teste"):r=self.call("mods.template",project=self.p,template=kind,slug=slug);return [{"id":f["id"],"name":f["path"]} for f in r["files"]],r["folder"]
    def planned(self,files,**kw):
        w=self.new(files=files,name="Meu teste",way="direct",game="",goal=WhatIsRuledOut.WISH);self.look(w,network=False);p=self.w("plan",work=w,choice="original",**kw);return w,p,self.shown(w)
    def test_the_demonstration_needs_nothing_more(self):
        files,folder=self.make("rules-demo");w,p,v=self.planned(files);self.assertEqual((p["base"]["template"],p["base"]["folder"],p["base"]["slug"]),("rules-demo",folder,"meu_teste"));self.assertEqual([s for s in p["steps"] if s["kind"] in ("template","build","team")],[])
        self.assertEqual(v["outline"]["template"],"rules-demo");self.assertIn("já existe em "+folder,v["outline"]["sections"]["files"][0]);self.assertEqual(v["restrictions"]["sure"],["sem alterar jogos reais"]);self.assertEqual(v["name"],"Meu teste")
        road={s["name"]:s for s in v["road"]["steps"]}
        for n in ("file","install","test"):self.assertEqual((road[n]["state"],road[n]["why"]),("skipped","demo") if not p["steps"] else (road[n]["state"],"demo"))
    def test_it_is_known_after_a_restart_and_again(self):
        files,_=self.make("rules-demo");w,p,_=self.planned(files);again=self.w("plan",work=w,choice="original");self.assertEqual(again["plan_id"],p["plan_id"]);root=self.s.projects.root(self.p);self.assertEqual(workshop._base(root,files)[0]["template"],"rules-demo")
        made=self.call("workshop.templates",project=self.p)["made"];self.assertEqual([m["template"] for m in made],["rules-demo"])
    def test_code_to_compile_keeps_only_that_step(self):
        files,_=self.make("bepinex");_,p,_=self.planned(files);kinds=[s["kind"] for s in p["steps"]];self.assertNotIn("template",kinds);self.assertIn("build",kinds)
    def test_a_part_is_only_an_attachment(self):
        files,_=self.make("bepinex");part=[f for f in files if f["name"].endswith(".csproj")];self.assertTrue(part);_,p,v=self.planned(part);self.assertNotIn("base",p);self.assertEqual((v["base"],v["loose"]),(None,[part[0]["name"]]));self.assertIn("não está inteira",str(v["outline"]["sections"]["files"]))
    def test_another_template_is_still_a_choice(self):
        files,_=self.make("rules-demo");_,p,_=self.planned(files,template="reshade");self.assertNotIn("base",p);self.assertEqual([s["template"] for s in p["steps"] if s["kind"]=="template"],["reshade"])
    def test_a_work_without_one_is_as_before(self):
        _,p,v=self.planned([],template="skse");self.assertNotIn("base",p);self.assertEqual((v["base"],v["loose"]),(None,[]))

class HowFarAPackageIs(unittest.TestCase):
    """UX-019"""
    def test_ready_takes_everything(self):
        ok={"status":"candidate_for_review","reviewed":True,"test":"passed","rights":True,"archives":[{"name":"a.zip","size":3}]}
        for change,want in (({},"ready"),({"checked":{"status":"ok"}},"ready"),({"status":"draft","reviewed":False,"test":"not_tested"},"draft"),({"status":"draft","test":"not_tested"},"reviewed"),({"rights":False},"reviewed"),({"test":"failed","status":"draft"},"reviewed"),({"checked":{"status":"damaged"}},"damaged"),({"archives":[{"name":"a.zip","size":None}]},"damaged")):
            with self.subTest(change):self.assertEqual(packages.stage({**ok,**change}),want)
        self.assertEqual(packages.stage({"damaged":True}),"damaged")

if __name__=="__main__":unittest.main()
