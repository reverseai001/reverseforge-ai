"""Projects off the list, in the trash, back again, and deleted for good. Nothing outside of their folder changes."""
import os
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import backup,projects,studio,trash
from test_v330 import OK
from test_v400 import Work

def photo(root):return {p.relative_to(root).as_posix():p.read_bytes() for p in sorted(Path(root).rglob("*")) if p.is_file() and not p.is_symlink() and p.name!=".rf.lock"}
class ProjectTests(Work):
    def put(self,**kw):p=self.call("projects.trash-plan",project=self.p);return p,self.call("projects.trash",project=self.p,approve=p["approve"])["item"]
    def ids(self):return [x["id"] for x in self.call("projects.list")["projects"]]
    def test_there_and_back_whole(self):
        self.allow();self.script("codex",OK);t=self.make();self.go(t);link=self.call("games.link",project=self.p,path=str(self.game));game=photo(self.game);before=photo(self.root);other=self.call("projects.create",parent=str(self.base),slug="vizinho",title="Vizinho")["id"]
        p,item=self.put();self.assertEqual((p["blocks"],p["files"]>=len(before),p["whole"],[g["folder"] for g in p["games"]],p["copies"],p["backup"]),([],True,True,[str(self.game)],{"files":0,"bytes":0},None));self.assertGreater(p["bytes"],0)
        self.assertFalse(self.root.exists());self.assertEqual(self.ids(),[other]);v=self.call("projects.trashed");self.assertEqual([(x["title"],x["here"],x["taken"],x["from"]) for x in v["items"]],[(p["title"],True,False,str(self.root))]);self.assertRaises(ValueError,self.call,"files.list",project=self.p)
        again=studio.Service(studio.Register(self.s.projects.path.parent));self.addCleanup(again.close);self.assertEqual([x["id"] for x in again.project_trashed()["items"]],[item])  # after a restart
        r=self.call("projects.untrash",item=item);self.assertEqual((r["project"],r["same"]),(self.p,True));self.assertEqual(photo(self.root),before);self.assertEqual(self.call("projects.trashed")["items"],[]);self.assertFalse((self.base/trash.FOLDER).exists());self.assertEqual(self.see(t)["state"],"ready");self.assertEqual(photo(self.game),game)
    def test_for_good_only_with_the_title(self):
        self.call("games.link",project=self.p,path=str(self.game));game=photo(self.game);out=self.base/"fora";out.mkdir();(out/"meu.txt").write_text("meu");made=False
        if os.name=="nt":made=subprocess.run(["cmd","/c","mklink","/J",str(self.root/"atalho"),str(out)],capture_output=True).returncode==0
        else:os.symlink(out,self.root/"atalho");made=True
        self.assertTrue(made);f=self.root/"so-leitura.txt";f.write_text("x");os.chmod(f,stat.S_IREAD);p,item=self.put();self.assertEqual(p["links"],1);place=Path(self.call("projects.trashed")["items"][0]["place"])
        self.assertRaisesRegex(ValueError,"title is not",self.call,"projects.erase",item=item,title="outro");self.assertTrue(place.is_dir());self.assertEqual(self.call("projects.erase",item=item,title=p["title"]),{"status":"deleted","left":False})
        self.assertFalse(place.exists());self.assertFalse((self.base/trash.FOLDER).exists());self.assertEqual((out/"meu.txt").read_text(),"meu");self.assertEqual(photo(self.game),game);self.assertEqual(self.call("projects.trashed")["items"],[]);self.assertRaisesRegex(ValueError,"not in the trash",self.call,"projects.untrash",item=item)
    def test_a_backup_stays_and_brings_it_back(self):
        place=self.base/"copias";place.mkdir();r=backup.save(self.root,str(place),authorized=True);kept=photo(place);p,item=self.put();self.call("projects.erase",item=item,title=p["title"]);self.assertEqual(photo(place),kept);self.assertIsNotNone(r)
        self.call("backup.restore",place=str(place),source=self.p,folder=str(self.base),name_="de-volta");end=time.monotonic()+30
        while self.s.backups.state()["state"] in ("running","stopping"):self.assertLess(time.monotonic(),end);time.sleep(.02)
        self.assertEqual(self.s.backups.state()["state"],"done",self.s.backups.state());self.assertEqual(self.ids(),[self.p])
    def test_what_works_blocks(self):
        self.allow();t=self.make(goal="SLOW");self.do("start",t);self.addCleanup(lambda:self.wait(t));self.addCleanup(lambda:self.do("stop",t));p=self.call("projects.trash-plan",project=self.p);self.assertIn("team",[b["what"] for b in p["blocks"]]);self.assertIsNone(p["approve"])
        self.assertRaisesRegex(ValueError,"still works",self.call,"projects.trash",project=self.p,approve="0"*12);self.assertRaisesRegex(ValueError,"still works",self.call,"projects.forget",project=self.p);self.assertEqual(self.ids(),[self.p]);self.assertTrue(self.root.is_dir())
    def test_other_things_inside_the_folder_block(self):
        inner=self.call("projects.create",parent=str(self.root),slug="dentro",title="Dentro")["id"];self.assertEqual([b["what"] for b in self.call("projects.trash-plan",project=self.p)["blocks"]],["project"]);self.call("projects.forget",project=inner)
        g=self.root/"jogo";g.mkdir();self.assertRaisesRegex(ValueError,"different folders",self.call,"games.link",project=self.p,path=str(g))
        with patch.object(trash.games,"_all",return_value=([{"title":"Jogo","folder":str(g)}],0)):self.assertEqual([b["what"] for b in self.call("projects.trash-plan",project=self.p)["blocks"]],["game"])  # the game was moved later
    def test_an_open_file_and_a_stop_in_between(self):
        self.ids();before=photo(self.root);p=self.call("projects.trash-plan",project=self.p)
        with patch.object(trash.os,"rename",side_effect=PermissionError(13,"open")):self.assertRaisesRegex(ValueError,"open in another program",self.call,"projects.trash",project=self.p,approve=p["approve"])
        self.assertEqual((self.ids(),self.call("projects.trashed")["items"],photo(self.root)),([self.p],[],before));self.assertFalse((self.base/trash.FOLDER).exists())
        class Killed(BaseException):pass
        with patch.object(trash.os,"rename",side_effect=Killed):self.assertRaises(Killed,self.s.trash.put,self.p,p["approve"])
        self.assertEqual(self.ids(),[]);self.assertEqual(self.call("projects.trashed")["items"],[]);self.assertEqual((self.ids(),photo(self.root)),([self.p],before))
        p,item=self.put()
        with patch.object(trash,"_erase",side_effect=lambda f:False):self.assertEqual(self.call("projects.erase",item=item,title=p["title"])["left"],True)
        self.assertEqual(self.call("projects.trashed")["items"][0]["state"],"erasing");self.assertRaisesRegex(ValueError,"already deleted",self.call,"projects.untrash",item=item);self.assertFalse(self.call("projects.erase",item=item,title=p["title"])["left"]);self.assertEqual(self.call("projects.trashed")["items"],[])
    def test_the_old_place_is_taken_and_entries_are_not_believed(self):
        self.allow();self.script("codex",OK);t=self.make();self.go(t);p,item=self.put();self.root.mkdir();(self.root/"novo.txt").write_text("novo");self.assertTrue(self.call("projects.trashed")["items"][0]["taken"]);self.assertRaisesRegex(ValueError,"already something",self.call,"projects.untrash",item=item)
        r=self.call("projects.untrash",item=item,folder=str(self.base),name_="outro-lugar");self.assertFalse(r["same"]);self.assertEqual((self.root/"novo.txt").read_text(),"novo");self.assertEqual(self.see(t)["state"],"ready")
        self.root=self.base/"outro-lugar";p,item=self.put();f=self.s.trash.path;raw=f.read_text();mine=self.base/"minha-pasta";mine.mkdir();(mine/"a.txt").write_text("a");import json;d=json.loads(raw);d["items"][0]["place"]=str(mine);f.write_text(json.dumps(d));self.assertRaisesRegex(ValueError,"not what was put",self.call,"projects.erase",item=item,title=p["title"]);self.assertTrue((mine/"a.txt").exists());f.write_text(raw)
if __name__=="__main__":unittest.main()
