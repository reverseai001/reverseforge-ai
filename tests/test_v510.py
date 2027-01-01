"""A whole folder of textures: classes with their certainty, groups, the plan, and a scan that goes on. All pictures are made here."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import projects,studio,texture_sets as m
try:
    import numpy as np
    from PIL import Image
except ImportError:np=None

def flat(p,color,size=(16,16)):p.parent.mkdir(parents=True,exist_ok=True);Image.new("RGBA" if len(color)==4 else "RGB",size,color).save(p);return p
def noise(p,seed=1,size=(16,16)):p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(np.random.default_rng(seed).integers(0,255,(size[1],size[0],3),np.uint8)).save(p);return p

@unittest.skipIf(np is None,"needs Pillow and numpy")
class FolderTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);base=Path(t.name).resolve();self.root=base/"p";projects.init(self.root,"alvo","Alvo",authorized=True);f=self.folder=base/"texturas"
        noise(f/"rock_albedo.png",1);flat(f/"rock_n.png",(128,128,255));noise(f/"rock.png",2)  # the last one has no word: its neighbours say color
        noise(f/"muro/wall_basecolor.png",3);noise(f/"muro/copy_basecolor.png",3);flat(f/"muro/wall_orm.png",(10,200,30))
        for i in range(3):noise(f/f"fx/spark{i}_glow.png",10+i)
        (f/"broken_d.png").write_bytes(b"\x89PNG no picture");(f/"leia.txt").write_text("x");self.before=self.state()
    def state(self):return {p.relative_to(self.folder).as_posix():p.read_bytes() for p in self.folder.rglob("*") if p.is_file()}
    def ready(self):i=m.add(self.root,self.folder,authorized=True)["id"];self.assertEqual("done",m.scan(self.root,i,authorized=True)["status"]);return i
    def row(self,i,path):return m.files(self.root,i,paths=[path])["files"][0]
    def test_every_texture_gets_a_class_or_stays_unknown(self):
        i=self.ready();got={r["path"]:(r["kind"],r["trust"],r["why"]) for r in m.files(self.root,i)["files"]}
        self.assertEqual(("normal","sure","agrees"),got["rock_n.png"]);self.assertEqual(("color","likely","name"),got["rock_albedo.png"]);self.assertEqual(("data","likely","name"),got["muro/wall_orm.png"]);self.assertEqual("unreadable",got["broken_d.png"][1]);self.assertEqual((None,"unknown"),got["fx/spark0_glow.png"][:2]);self.assertNotIn("leia.txt",got)
        self.assertEqual((None,"unknown"),got["rock.png"][:2],"two colors of one material: the neighbours do not decide");(self.folder/"rock_albedo.png").unlink();m.scan(self.root,i,authorized=True);r=self.row(i,"rock.png");self.assertEqual(("color","likely","siblings"),(r["kind"],r["trust"],r["why"]))
        s=m.show(self.root,i);self.assertEqual([("word","glow",3)],[(x["by"],x["value"],x["files"]) for x in s["unknown"]]);self.assertEqual(s["files"]-1,s["different"]+1)
    def test_unknown_ones_are_decided_together_and_stay_decided(self):
        i=self.ready();self.assertEqual(3,m.decide(self.root,i,"color",trust="unknown",by="word",value="glow")["changed"]);self.assertEqual("person",self.row(i,"fx/spark1_glow.png")["why"]);m.scan(self.root,i,authorized=True);self.assertEqual("sure",self.row(i,"fx/spark1_glow.png")["trust"])
        m.decide(self.root,i,"skip",paths=["fx/spark1_glow.png"]);m.settle(self.root,i,method="classic");self.assertEqual({"left_out":1,"unknown":1,"unreadable":1},{x["why"]:x["files"] for x in m.plan(self.root,i)["left_out"]});m.decide(self.root,i,"auto",by="word",value="glow");self.assertEqual("unknown",self.row(i,"fx/spark1_glow.png")["trust"])
        for bad in (dict(what="color"),dict(what="photo",kind="color"),dict(what="color",by="x",value="y")):
            with self.assertRaises(ValueError):m.decide(self.root,i,**bad)
    def test_the_plan_never_gives_data_to_a_model_and_says_when_the_model_is_missing(self):
        i=self.ready();m.settle(self.root,i,model="x4plus",maps="exact");g=m.plan(self.root,i,ai=True)["groups"];self.assertEqual({"color":"realesrgan","normal":"lanczos","data":"lanczos"},{x["class"]:x["backend"] for x in g});color=next(x for x in g if x["class"]=="color");self.assertEqual((3,2),(color["files"],color["different"]))
        p=m.plan(self.root,i);self.assertFalse(p["ai"]);self.assertEqual({"normal","data"},{x["class"] for x in p["groups"]});self.assertEqual(3,next(x["files"] for x in p["left_out"] if x["why"]=="no_ai"),"colors keep their original, and nothing takes the place of the model");self.assertGreater(p["disk_bytes_at_most"],0)
        m.settle(self.root,i,scale=1);self.assertEqual({"nothing_to_do"},{x["why"] for x in m.plan(self.root,i)["left_out"]}-{"unknown","unreadable"});m.settle(self.root,i,scale=4,format="dds",off=["data"]);p=m.plan(self.root,i,ai=True);self.assertEqual({"color":"bc7","normal":"bc5"},{x["class"]:x["format"] for x in p["groups"]});self.assertIn("group_off",{x["why"] for x in p["left_out"]})
        for bad in (dict(scale=3),dict(scale=True),dict(format="tga"),dict(off=["x"])):
            with self.assertRaises(ValueError):m.settle(self.root,i,**bad)
    def test_dds_keeps_a_compression_that_fits(self):
        for case,want in ((("color","DDS BC1",0,0,"same"),"bc1"),(("color","DDS BC1",1,0,"same"),"bc7"),(("normal","DDS BC5",0,0,"same"),"bc5"),(("normal","DDS BC1",0,0,"same"),"bc7"),(("data","DDS BC4",0,0,"same"),"bc4"),(("color","DDS BC7",0,2,"same"),"rgba8"),(("ui","PNG",1,0,"same"),"png"),(("ui","PNG",1,0,"dds"),"bc7"),(("color","DDS BC7",0,0,"png"),"png"),(("color","DDS",0,0,"same"),"bc7")):
            with self.subTest(case):self.assertEqual(want,m._target(*case))
    def test_a_stopped_scan_goes_on_and_looks_only_at_what_changed(self):
        i=m.add(self.root,self.folder,authorized=True)["id"];looked=[];real=m._look;asked=[]
        def look(folder,rel):looked.append(rel);return real(folder,rel)
        with patch.object(m,"_look",look):
            self.assertEqual("stopped",m.scan(self.root,i,authorized=True,stop=lambda:asked.append(1) or len(asked)>4)["status"]);self.assertEqual([],looked);self.assertEqual(0,m.show(self.root,i)["seen"])
            m.scan(self.root,i,authorized=True);self.assertEqual(10,len(looked));looked.clear();m.scan(self.root,i,authorized=True);self.assertEqual([],looked);p=noise(self.folder/"rock_albedo.png",9);os.utime(p,ns=(1,1));m.scan(self.root,i,authorized=True);self.assertEqual(["rock_albedo.png"],looked)
        self.assertEqual({k:v for k,v in self.before.items() if k!="rock_albedo.png"},{k:v for k,v in self.state().items() if k!="rock_albedo.png"})
    def test_folders_that_are_refused_and_forgotten(self):
        for bad in (self.root,self.root/"inputs",self.root.parent,self.folder/"none"):
            with self.subTest(bad.name),self.assertRaises(ValueError):m.add(self.root,bad,authorized=True)
        with self.assertRaises(ValueError):m.add(self.root,self.folder,authorized=False)
        i=self.ready();self.assertEqual(("unchanged",i),tuple(m.add(self.root,self.folder,authorized=True)[k] for k in ("status","id")));m.forget(self.root,i);self.assertEqual([],m.listing(self.root)["sets"]);self.assertEqual(self.before,self.state())
        for x in ("T-"+"0"*16,"../x",None):
            with self.assertRaises(ValueError):m.show(self.root,x)
    def test_a_wish_becomes_a_plan_that_can_be_looked_at_first(self):
        for n in ("npc/guard_face_d.png","npc/guard_body_d.png","weapons/sword_d.png"):noise(self.folder/n,len(n))
        i=self.ready();w=m.wish(self.root,i,"Só os personagens, o dobro do tamanho, com a mesma aparência");self.assertEqual({"scale":2,"tones":"source"},w["plan"]);self.assertEqual((["characters"],2,"likely",False),(w["subjects"]["only"],w["take"],w["certainty"],w["applied"]));self.assertIn("npc/guard_face_d.png",w["examples"]["take"]);self.assertEqual(0,sum(f["skip"] for f in m.files(self.root,i)["files"]))
        w=m.wish(self.root,i,"4x em DDS, tudo menos as armas",apply=True);self.assertEqual({"scale":4,"format":"dds"},w["plan"]);self.assertEqual((1,["weapons"]),(w["leave"],w["subjects"]["not"]));self.assertEqual(["weapons/sword_d.png"],[f["path"] for f in m.files(self.root,i)["files"] if f["skip"]]);self.assertEqual((4,"dds"),tuple(m.load(self.root,i)["plan"][k] for k in ("scale","format")))
        self.assertEqual(3,m.wish(self.root,i,"só a pasta muro")["take"]);self.assertEqual({"scale":1,"method":"classic"},m.wish(self.root,i,"sem ampliar, sem IA")["plan"])
        for bad in ("bonitas","só os carros",""," ","x"*501,"a\nb"):
            with self.subTest(bad[:9]),self.assertRaises(ValueError):m.wish(self.root,i,bad)
    def test_no_thread_waits_for_the_input_that_libraries_look_at(self):
        # On Windows, NumPy does not load while a thread reads standard input. The scan of the window waited for ever.
        import re
        for p in sorted(Path(m.__file__).parent.glob("*.py")):
            with self.subTest(p.name):self.assertIsNone(re.search(r"Thread\([^\n]*sys\.stdin",p.read_text(encoding="utf-8")))
    def test_the_window_scans_in_the_python_of_the_jobs(self):
        s=studio.Service(studio.Register(self.root.parent/"home"));self.addCleanup(s.close);pid=s.projects.add(self.root)
        with patch("reverseforge.needs.worker_python",return_value=sys.executable):
            r=s.texture_set_add(pid,str(self.folder));self.assertEqual(("added","started"),(r["status"],r["scan"]));end=time.monotonic()+60
            while s.texture_set(pid,r["id"])["work"] and time.monotonic()<end:time.sleep(.05)
            x=s.texture_set(pid,r["id"]);self.assertIsNone(x["work"]);self.assertEqual((10,10),(x["files"],x["seen"]));self.assertIsInstance(s.texture_set_plan(pid,r["id"])["ai"],bool)
            (self.root/m.PLACE/r["id"]/"files.db").write_bytes(b"no list"*200);s.texture_set_scan(pid,r["id"]);end=time.monotonic()+60
            while (w:=s.sets.work(self.root,r["id"])) and w["phase"]!="failed" and time.monotonic()<end:time.sleep(.05)
            self.assertIn("damaged",w["problem"]);self.assertEqual("failed",s.texture_sets(pid)["sets"][0]["work"]["phase"])
            with self.assertRaisesRegex(ValueError,"damaged"):m.show(self.root,r["id"])
    def test_command_line(self):
        run=lambda *a:json.loads(subprocess.run([sys.executable,"-m","reverseforge.cli","texture-set",*map(str,a)],cwd=Path(__file__).parents[1],capture_output=True,text=True,check=True,timeout=60).stdout)
        i=run("add",self.root,self.folder,"--authorized")["id"];self.assertEqual("done",run("scan",self.root,i,"--authorized")["status"]);self.assertEqual(10,run("show",self.root,i)["files"]);self.assertEqual("remaster",run("settle",self.root,i,"--maps","exact")["profile"]["id"]);self.assertTrue(run("plan",self.root,i)["groups"]);self.assertEqual(i,run("list",self.root)["sets"][0]["id"])

if __name__=="__main__":unittest.main()
