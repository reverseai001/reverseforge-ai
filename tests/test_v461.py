"""Version 4.6: a mod goes into a linked game and out again. The game is a folder made by gamesfake.py; the files, hashes, backups and the way back are real."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import gamesfake
from reverseforge import artifacts,games,modinstall as m,projects,studio

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name).resolve();self.root=self.dir/"p";projects.init(self.root,"demo","Demo",authorized=True);self.folder=self.dir/"Lab";gamesfake.unity(self.folder)
        with patch.dict("os.environ",{"REVERSEFORGE_HOME":str(self.dir/"home")}):self.s=studio.Service(studio.Register(self.dir/"home"/"home"));self.pid=self.s.projects.add(self.root)
        self.addCleanup(self.s.close);self.game=self.link(self.folder)
    def link(self,folder):g=games.Games().link(self.root,folder,authorized=True)["id"];games.index(self.root,g);return g
    def call(self,method,**p):r=studio.answer(self.s,json.dumps({"id":1,"method":method,"params":{"project":self.pid,**p,**({"confirmed":True} if studio.METHODS[method].changes else {})}}));return r["result"] if "result" in r else r["error"]
    def mod(self,name,files):
        p=self.dir/name
        with zipfile.ZipFile(p,"w") as z:
            for n,b in files.items():z.writestr(n,b)
        return artifacts.bring(self.root,p,authorized=True,origin="test")["id"]
    def tree(self,base=None):base=base or self.folder;return {p.relative_to(base).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None for p in base.rglob("*")}
    def wait(self):
        self.s.downloads.thread.join(30);self.assertFalse(self.s.downloads.busy())
        with self.s.games.lock:jobs=[w["thread"] for w in self.s.games.active.values() if "thread" in w] if self.s.games.active and all(isinstance(w,dict) for w in self.s.games.active.values()) else []
        for t in jobs:t.join(30)
        return self.s.downloads.state()
    def put(self,file,**k):
        p=self.call("installs.plan",game=self.game,file=file,**k);self.assertIn("code",p,p);r=self.call("installs.apply",game=self.game,file=file,code=p["code"],**k);self.assertEqual(r,{"status":"started"});return p,self.wait()
    def out(self,ident,**k):r=self.call("installs.undo",install=ident,**k);return self.wait() if r.get("status")=="started" else r

class Install(Base):
    def test_in_and_out_leaves_the_game_as_it_was(self):
        before=self.tree();exe=(self.folder/"Lab.exe").read_bytes();(self.folder/"keep").mkdir();before=self.tree();f=self.mod("Look-1.2.zip",{"look/Lab.exe":b"new exe","look/lab_data/Look/a.txt":b"a","look/readme.md":b"r"})
        p,r=self.put(f);self.assertEqual((p["add"],p["replace"],p["left_out"],p["programs"],p["backup_bytes"]),(1,1,1,1,len(exe)));self.assertEqual({x["path"]:x["action"] for x in p["rows"]},{"Lab.exe":"replace","Lab_Data/Look/a.txt":"add"});self.assertEqual((r["state"],r["files"],r["backup"]),("done",2,1))
        self.assertEqual((self.folder/"Lab.exe").read_bytes(),b"new exe");ident=r["install"];now=self.tree();self.assertEqual(len(now),len(before)+2);d=self.call("installs.list")["installs"][0];self.assertEqual((d["state"],d["files"],d["replaced"]),("installed",2,1));self.assertEqual(self.call("installs.check",install=ident)["counts"],{"new":2,"old":0,"gone":0,"other":0})
        self.assertIn("still needed",self.call("installs.forget",install=ident)["message"]);self.assertIn("Take them out first",self.call("games.unlink",game=self.game)["message"])
        self.assertEqual(self.out(ident)["left"],0);self.assertEqual(self.tree(),before);self.assertEqual(self.call("installs.list")["installs"][0]["state"],"removed");self.assertIn("already",self.call("installs.undo",install=ident).get("message") or self.wait()["error"])
        self.assertEqual(self.call("installs.forget",install=ident),{});self.assertEqual(self.call("installs.list")["installs"],[]);self.assertFalse([p for p in self.folder.rglob(".*")])
    def test_where_a_mod_goes(self):
        plug=lambda **v:self.mod("Ana-Hud-1.2.0.zip",v);dll=gamesfake.program(managed=True,seed=3)
        rows=lambda f,**k:sorted(x["path"] for x in self.call("installs.plan",game=self.game,file=f,**k)["rows"])
        f=self.mod("Ana-Hud-1.2.0.zip",{"manifest.json":json.dumps({"dependencies":["BepInEx-BepInExPack-5.4.21"]}),"icon.png":b"i","Hud.dll":dll,"plugins/x.dll":dll,"config/hud.cfg":b"c"});self.assertEqual(rows(f),["BepInEx/config/hud.cfg","BepInEx/plugins/Ana-Hud/Hud.dll","BepInEx/plugins/Ana-Hud/x.dll"])
        f=self.mod("Pack.zip",{"manifest.json":b"{}","BepInExPack/winhttp.dll":dll,"BepInExPack/BepInEx/core/a.dll":dll});self.assertEqual(rows(f),["BepInEx/core/a.dll","winhttp.dll"]);p=self.call("installs.plan",game=self.game,file=f);self.assertIn("plain",[w["id"] for w in p["ways"]]);self.assertEqual(len({w["id"] for w in p["ways"]}),len(p["ways"]));self.assertEqual(rows(f,way="plain"),["BepInExPack/BepInEx/core/a.dll","BepInExPack/winhttp.dll","manifest.json"])
        f=self.mod("loose.zip",{"wrap/skin.png":b"p"});self.assertEqual(rows(f,into="Lab_Data/Skins"),["Lab_Data/Skins/wrap/skin.png"]);self.assertEqual(rows(f,way="unwrapped",into="lab_data"),["Lab_Data/skin.png"]);self.assertIn("not allowed",self.call("installs.plan",game=self.game,file=f,into="../x")["message"]);self.assertIn("not allowed",self.call("installs.plan",game=self.game,file=f,into="C:/x")["message"])
        other=self.dir/"Shooter";gamesfake.write(other,{"Shooter.exe":gamesfake.program(),"Shooter/Content/Paks/a.pak":b"pak"});g=self.link(other);f=self.mod("Sky.zip",{"Sky/sky_P.pak":b"1","Sky/readme.txt":b"2"});self.assertEqual([x["path"] for x in self.call("installs.plan",game=g,file=f)["rows"]],["Shooter/Content/Paks/~mods/sky_P.pak"])
    def test_what_is_refused(self):
        f=self.mod("a.zip",{"Lab_Data/a.txt":b"a"});say=lambda **k:self.call("installs.plan",game=self.game,file=k.pop("file",f),**k).get("message","")
        d=games.load(self.root,self.game)
        for change,words in (({"profile":{**d["profile"],"anticheat":["EasyAntiCheat"]}},"anti-cheat"),({"profile":None},"Index the files"),({"updating":True},"updating")):
            games._save(self.root,{**d,**change});self.assertIn(words,say())
        games._save(self.root,d);self.assertEqual(say(),"");self.assertIn("folder where this mod has a file",say(file=self.mod("b.zip",{"Lab_Data":b"x","Lab.exe":b"y"})));self.assertIn("file where this mod needs a folder",say(file=self.mod("c.zip",{"Lab.exe/x":b"x","Lab_Data/z":b"x"})));self.assertIn("same place",say(file=self.mod("d.zip",{"plugins/a.dll":b"1","manifest.json":json.dumps({"dependencies":["BepInEx-BepInExPack-5"]}),"a.dll":b"2"})))
        code=self.call("installs.plan",game=self.game,file=f)["code"];self.assertIn("changed since it was approved",self.call("installs.apply",game=self.game,file=f,code="0"*64)["message"]);(self.folder/"Lab_Data/a.txt").write_bytes(b"mine");self.assertIn("changed since it was approved",self.call("installs.apply",game=self.game,file=f,code=code)["message"]);self.assertEqual((self.folder/"Lab_Data/a.txt").read_bytes(),b"mine")
        with patch.object(m.shutil,"disk_usage",lambda p:SimpleNamespace(free=10**6)):
            _,r=self.put(f);self.assertIn("free disk",r["error"])
        self.assertEqual(self.call("installs.list")["installs"],[])
    @unittest.skipIf(os.name=="nt","needs links without a right of Windows")
    def test_a_link_in_the_game_is_never_followed(self):
        out=self.dir/"outside";out.mkdir();(self.folder/"Lab_Data/L").symlink_to(out);self.assertIn("link",self.call("installs.plan",game=self.game,file=self.mod("a.zip",{"Lab_Data/L/a.txt":b"a"}))["message"]);(self.folder/"Lab_Data/L").unlink()
        f=self.mod("a2.zip",{"Lab_Data/M/a.txt":b"a"});p=m.plan(self.root,self.game,f);real=m._trial
        def swap(*a):real(*a);(self.folder/"Lab_Data/M").symlink_to(out)
        with patch.object(m,"_trial",swap),self.assertRaisesRegex(ValueError,"not everything could be taken back"):m.apply(self.root,self.game,f,p["code"],authorized=True)
        self.assertEqual(list(out.iterdir()),[]);(self.folder/"Lab_Data/M").unlink();mine=out/"mine.txt";mine.write_bytes(b"mine");p=m.plan(self.root,self.game,f)
        def file(*a):real(*a);(self.folder/"Lab_Data/M").mkdir();(self.folder/"Lab_Data/M/a.txt").symlink_to(mine)
        with patch.object(m,"_trial",file),self.assertRaises(ValueError):m.apply(self.root,self.game,f,p["code"],authorized=True)
        self.assertEqual(mine.read_bytes(),b"mine");self.assertTrue((self.folder/"Lab_Data/M/a.txt").is_symlink())
    def test_a_running_game_waits(self):
        f=self.mod("a.zip",{"Lab_Data/a.txt":b"a"});before=self.tree();real=Path.open
        def busy(p,mode="r",*a,**k):
            if mode=="r+b":raise PermissionError(13,"used by another process")
            return real(p,mode,*a,**k)
        with patch.object(Path,"open",busy):_,r=self.put(f)
        self.assertIn("running",r["error"]);self.assertEqual(self.tree(),before)
    def test_an_error_or_a_stop_takes_everything_back(self):
        f=self.mod("a.zip",{"Lab.exe":b"x"*3000000,"Lab_Data/New/a.txt":b"a","UnityPlayer.dll":b"y"});before=self.tree();real=m._put
        for how in ("error","stop"):
            def broken(d,base,new,tell=None,stop=None):
                if base!=self.folder:return real(d,base,new,tell,stop)
                n=[0]
                def told(k):
                    n[0]+=1
                    if n[0]==4:
                        if how=="error":raise OSError(28,"No space left on device")
                        self.s.downloads.end.set()
                real(d,base,new,told,stop)
            with patch.object(m,"_put",broken):_,r=self.put(f)
            self.assertEqual(r["state"],"failed" if how=="error" else "stopped",r);self.assertEqual(self.tree(),before);d=self.call("installs.list")["installs"][0];self.assertEqual(d["state"],"undone");self.assertEqual(m.blocks(self.root,self.game),[])
        with patch.object(m,"_trial",side_effect=ValueError("The trial in a copy could not be taken back. The game was not touched")):_,r=self.put(f)
        self.assertIn("trial",r["error"]);self.assertEqual(self.tree(),before)
    def test_a_crash_in_the_middle_can_be_taken_back(self):
        f=self.mod("a.zip",{"Lab.exe":b"new","Lab_Data/New/a.txt":b"a","UnityPlayer.dll":b"y"});before=self.tree();p=m.plan(self.root,self.game,f);real=m._put;taken=m._take
        class Dead(BaseException):pass
        def half(d,base,new,*a):
            if base!=self.folder:return real(d,base,new,*a)
            real({**d,"rows":d["rows"][:2]},base,new);(self.folder/f".{d['id']}.part").write_bytes(b"half");raise Dead()
        # The process ends: nothing after this point runs, also not the way back.
        with patch.object(m,"_put",half),patch.object(m,"_take",lambda d,base,*a:taken(d,base,*a) if base!=self.folder else (_ for _ in ()).throw(Dead())),self.assertRaises(Dead):m.apply(self.root,self.game,f,p["code"],authorized=True)
        self.assertNotEqual(self.tree(),before);d=self.call("installs.list")["installs"][0];self.assertEqual(d["state"],"running");self.assertEqual(self.out(d["id"])["state"],"done");self.assertEqual(self.tree(),before)
    def test_changed_files_are_kept_or_saved(self):
        f=self.mod("a.zip",{"Lab_Data/new.cfg":b"a=1","UnityPlayer.dll":b"y"});old=(self.folder/"UnityPlayer.dll").read_bytes();before=self.tree();_,r=self.put(f);i=r["install"];(self.folder/"Lab_Data/new.cfg").write_bytes(b"a=2 mine");(self.folder/"UnityPlayer.dll").write_bytes(b"update of the store")
        c=self.call("installs.check",install=i);self.assertEqual((c["counts"]["other"],len(c["changed"])),(2,2));self.assertEqual(self.out(i)["left"],2);self.assertEqual((self.folder/"Lab_Data/new.cfg").read_bytes(),b"a=2 mine");self.assertEqual(self.call("installs.list")["installs"][0]["state"],"partly")
        self.assertEqual(self.out(i,changed="restore")["left"],0);self.assertEqual(self.tree(),before);self.assertEqual((self.folder/"UnityPlayer.dll").read_bytes(),old);kept=self.root/m.FOLDER/i/"kept";self.assertEqual((kept/"Lab_Data/new.cfg").read_bytes(),b"a=2 mine");self.assertEqual((kept/"UnityPlayer.dll").read_bytes(),b"update of the store")
    def test_a_damaged_backup_changes_nothing(self):
        f=self.mod("a.zip",{"UnityPlayer.dll":b"y","Lab_Data/n.txt":b"n"});_,r=self.put(f);now=self.tree();b=next((self.root/m.FOLDER/r["install"]/"backup").iterdir());b.write_bytes(b"damaged");r=self.out(r["install"]);self.assertIn("backup",r["error"]);self.assertEqual(self.tree(),now)
    def test_two_mods_go_out_in_order(self):
        before=self.tree();_,a=self.put(self.mod("a.zip",{"UnityPlayer.dll":b"a","Lab_Data/a":b"a"}));p,b=self.put(self.mod("b.zip",{"UnityPlayer.dll":b"b","Lab_Data/b":b"b"}));self.assertEqual([x["title"] for x in p["over"]],["a.zip"])
        r=self.out(a["install"]);self.assertIn("b.zip",r["error"]);self.assertEqual((self.folder/"UnityPlayer.dll").read_bytes(),b"b");self.assertEqual(self.out(b["install"])["left"],0);self.assertEqual((self.folder/"UnityPlayer.dll").read_bytes(),b"a");self.out(a["install"]);self.assertEqual(self.tree(),before)

if __name__=="__main__":unittest.main()
