"""Mods of Godot games. The packages are written by hand; scripts/verify-godot-mod.py uses the real Godot and the real Godot Mod Loader."""
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from reverseforge import godot,modding,modinstall,modinventory,sdk_review,workshop
from tests import test_v420

def pck(form,files,*,flags=0,after=False):
    names=[n.encode() for n in files];rows=b"".join(struct.pack("<I",(len(n)+3)//4*4)+n.ljust((len(n)+3)//4*4,b"\0")+struct.pack("<QQ16s",0,5,b"")+(struct.pack("<I",0) if form>1 else b"") for n in names)
    head=b"GDPC"+struct.pack("<4I",form,4,5,1)+(struct.pack("<IQ",flags,0) if form>1 else b"")
    if form==3:raw=head+struct.pack("<Q",len(head)+8+64+7)+bytes(64)+b"content"+struct.pack("<I",len(names))+rows
    else:raw=head+bytes(64)+struct.pack("<I",len(names))+rows
    return b"MZ program "+raw+struct.pack("<Q4s",len(raw),b"GDPC") if after else raw
def said(name,**more):
    g={"authors":["x"],"compatible_mod_loader_version":["7.0.1"],"compatible_game_version":["1.0.0"],**{k:more.pop(k) for k in list(more) if k in ("optional_dependencies","incompatibilities","load_before","compatible_mod_loader_version")}}
    return {"name":name,"namespace":"tests","version_number":"1.0.0","website_url":"","description":"","dependencies":[],**more,"extra":{"godot":g}}
def pack(path,m,folder=None,main="mod_main.gd"):
    with zipfile.ZipFile(path,"w") as z:
        at="mods-unpacked/"+(folder or f"tests-{m['name']}")
        z.writestr(at+"/manifest.json",json.dumps(m));z.writestr(f"{at}/{main}","extends Node\n")
    return path
HAS=["res://project.binary","addons/mod_loader/mod_loader.gdc","mods-unpacked/tests-inside/mod_main.gd"]
class Godot(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def test_packages_of_each_format_beside_and_inside_the_program(self):
        for form in (1,2,3):
            for after in (False,True):
                p=self.root/"g.bin";p.write_bytes(pck(form,HAS,after=after));d=godot.directory(p);self.assertEqual((d["godot"],list(d["files"])[0],set(d["files"].values())),("4.5.1","project.binary",{5}),(form,after))
        p.write_bytes(pck(2,HAS,flags=1));self.assertEqual((godot.directory(p)["encrypted"],godot.directory(p)["files"]),(True,{}))
        for bad in (b"",b"GDPC",b"MZ nothing here at all",pck(3,HAS)[:-9],pck(9,HAS),b"x"*20+struct.pack("<Q4s",2**60,b"GDPC")):
            p.write_bytes(bad)
            with self.assertRaises(ValueError,msg=bad[:20]):godot.directory(p)
    def game(self,*mods):
        g=self.root/"game";(g/"mods").mkdir(parents=True);(g/"game.exe").write_bytes(b"MZ");(g/"game.pck").write_bytes(pck(3,HAS))
        for i,(m,*more) in enumerate(mods):pack(g/f"mods/{i}.zip",m,*more)
        return godot.loader(g,"game.exe")
    def test_what_would_start_and_why_not(self):
        r=self.game((said("lib_one"),),(said("main_one",dependencies=["tests-lib_one"]),),(said("alone",dependencies=["tests-gone"]),),(said("wrong"),"tests-other"),(said("old",version_number="1.0"),),(said("no_main"),None,"main.gd"),(said("both",dependencies=["tests-lib_one"],incompatibilities=["tests-lib_one"]),),(said("first",load_before=["tests-lib_one"]),))
        self.assertEqual([x["name"] for x in r["starts"]],["tests-first","tests-lib_one","tests-main_one"])
        self.assertEqual({x["name"]:x["why"] for x in r["stopped"]},{"tests-alone":"missing_dependency","tests-wrong":"folder_is_not_the_id","tests-old":"bad_version_data","tests-no_main":"wrong_folders","tests-both":"contradicts_itself"});self.assertEqual(next(x for x in r["stopped"] if x["name"]=="tests-alone")["needs"],["tests-gone"]);self.assertEqual(r["open"],[{"name":"tests-inside","why":"part_of_the_game"}])
    def test_a_circle_is_told_and_a_game_without_the_loader_has_none(self):
        r=self.game((said("one_a",dependencies=["tests-one_b"]),),(said("one_b",dependencies=["tests-one_a"]),));self.assertIn("dependency_cycle",{i["kind"] for i in r["issues"]});self.assertEqual(len(r["starts"]),2)
        (self.root/"game/game.pck").write_bytes(pck(3,["project.binary"]));self.assertIsNone(godot.loader(self.root/"game","game.exe"));self.assertIsNone(godot.loader(self.root,"none.exe"))
    def test_damaged_mods_stay_out(self):
        (self.root/"a.zip").write_bytes(b"no zip");self.assertEqual(godot.mod(self.root/"a.zip")[2],"unread")
        for raw,why in ((b"{",'bad_manifest'),(b"[]","manifest_fields_missing"),(json.dumps({**said("abc"),"dependencies":"x"}).encode(),"bad_manifest"),(json.dumps(said("ab")).encode(),"bad_name"),(json.dumps(said("abc",dependencies=["a-b"])).encode(),"bad_mod_id"),(json.dumps(said("abc",compatible_mod_loader_version="7.0.1")).encode(),None)):self.assertEqual(godot.manifest(raw)[1],why,raw[:40])
    def test_the_template_is_a_mod_that_the_loader_takes(self):
        modding.godot_mod_scaffold(self.root/"t","my_mod",authorized=True);r=sdk_review.review(self.root/"t",authorized=True);self.assertEqual(r["kind"],"godot-mod-loader-mod")
        with zipfile.ZipFile(self.root/"m.zip","w") as z:
            for f in (self.root/"t/mods-unpacked").rglob("*.*"):z.write(f,f.relative_to(self.root/"t").as_posix())
        folder,m,why=godot.mod(self.root/"m.zip");self.assertEqual((folder,m["id"],why),("local_author-my_mod",)*2+(None,));self.assertEqual(workshop.suggest({"loaders":[{"name":"Godot Mod Loader"}],"engines":[{"engine":"godot","variant":"exported"}]}),"godot-mod")
        with self.assertRaises(ValueError):modding.godot_mod_scaffold(self.root/"u","ab",authorized=True)
    def test_the_zip_goes_in_whole(self):
        p=pack(self.root/"Double Score 1.2.zip",said("double"));names=modinstall._names(p)
        for exe,to in ((None,"mods/Double_Score.zip"),("bin/game.exe","bin/mods/Double_Score.zip")):
            w=modinstall.ways(p,names,{"loaders":[],"exe":exe},lambda v:False);self.assertEqual((w[0]["id"],w[0]["map"],w[0]["why"]),("godot",{"":to},"whole_zip"))
if __name__=="__main__":unittest.main()
