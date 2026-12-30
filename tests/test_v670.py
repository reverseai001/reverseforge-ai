"""Version 6.7: what a person sees of the copies outside: names and checks of versions that stay, one version that goes, the folder in the browser, and files by what they are."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import test_v28
import test_v480
from reverseforge import artifacts,backup,policy,stores,studio

class Versions(test_v480.Base):
    def store(self):return backup._open(self.root,str(self.place))
    def objects(self):return {p.name for p in (self.store().path/"objects").rglob("*") if p.is_file()}
    def online(self):return self.call("backup.overview",project=self.pid,online=True)["versions"]
    def change(self,text):(self.root/"docs/plan.md").write_text(text)
    def run_(self,method,**p):r=self.call(method,project=self.pid,**p);self.assertEqual(r.get("status"),"started",r);return self.end()
    def test_a_check_stays_after_the_window_is_closed(self):
        v=self.save();self.call("backup.settings",project=self.pid,place=str(self.place));self.assertIsNone(self.online()[0]["check"]);self.run_("backup.check",place=str(self.place));c=self.online()[0]["check"]
        self.assertEqual((c["files"],c["bad_count"],c["missing"],c["damaged"],c["unread"],c["asked"]),(v["files"],0,0,0,0,"folder"));self.assertEqual(c["bytes"],v["bytes"]);self.assertGreater(c["contents"],0);self.assertGreater(c["done_at"],0);self.assertIn("seconds",c)
        # Missing, damaged and not readable now are three things.
        big=next(r for r in backup._list(self.store(),v,self.tmp("l"),[None]) if r[4] is None);p=stores._object(self.store().path,big[2]);data=p.read_bytes();os.chmod(p,0o600);p.write_bytes(data[:-1]+b"?");self.run_("backup.check",place=str(self.place),version=v["id"]);c=self.online()[0]["check"];self.assertEqual((c["damaged"],c["missing"],c["bad"]),(1,0,[big[0]]))
        p.unlink();self.run_("backup.check",place=str(self.place));c=self.online()[0]["check"];self.assertEqual((c["damaged"],c["missing"]),(0,1))
        with patch.object(stores.FolderStore,"verify",side_effect=PermissionError(13,"busy")):self.run_("backup.check",place=str(self.place))
        c=self.online()[0]["check"];self.assertEqual((c["unread"],c["missing"]),(v["files"]-1,1));p.write_bytes(data);self.run_("backup.check",place=str(self.place));self.assertEqual(self.online()[0]["check"]["bad_count"],0)
        # One that does not get to its end hides nothing.
        with patch.object(backup,"_list",side_effect=OSError("the disk went away")):self.assertEqual(self.run_("backup.check",place=str(self.place))["state"],"failed")
        c=self.online()[0]["check"];self.assertEqual((c["bad_count"],c["tried"]["error"]),(0,"the disk went away"));self.run_("backup.check",place=str(self.place));self.assertNotIn("tried",self.online()[0]["check"])
    def tmp(self,name):p=self.base/name;p.mkdir();return p
    def test_a_version_has_a_name(self):
        self.call("backup.settings",project=self.pid,place=str(self.place));s=self.run_("backup.save",place=str(self.place),called="Antes do patch");v=self.online()[0];self.assertEqual((v["id"],v["name"]),(s["id"],"Antes do patch"))
        self.assertEqual(self.call("backup.versions",place=str(self.place),source=self.pid)["versions"][0]["name"],"Antes do patch")  # it travels with the version
        self.call("backup.name",project=self.pid,version=v["id"],called="  Tudo   pronto ");self.assertEqual(self.online()[0]["name"],"Tudo pronto");self.call("backup.name",project=self.pid,version=v["id"],called="");self.assertEqual(self.online()[0]["name"],"")
        self.assertEqual(self.call("backup.name",project=self.pid,version=v["id"],called="x"*81)["code"],"invalid");self.assertEqual(self.call("backup.name",project=self.pid,version=v["id"],called="a\nb")["code"],"invalid")
    def test_one_version_goes_and_the_others_stay_whole(self):
        a=self.save();self.change("second");(self.root/"docs/only.bin").write_bytes(os.urandom(backup.SMALL+5));b=self.save();(self.root/"docs/only.bin").unlink();self.change("third");c=self.save();self.call("backup.settings",project=self.pid,place=str(self.place));self.call("backup.name",project=self.pid,version=b["id"],called="b");before=self.objects()
        p=self.run_("backup.drop-plan",place=str(self.place),version=b["id"])["drop"];self.assertEqual((p["left"],p["own"],p["trash"]),(2,True,False));self.assertGreater(p["free_bytes"],backup.SMALL);self.assertGreater(p["shared"],0);self.assertEqual(self.objects(),before)  # looking removes nothing
        self.assertEqual(self.run_("backup.drop",place=str(self.place),version=b["id"],approve="0"*16)["state"],"failed");self.assertEqual(self.objects(),before)
        r=self.run_("backup.drop",place=str(self.place),version=b["id"],approve=p["approve"])["dropped"];self.assertEqual((r["left"],r["contents"]),(2,p["contents"]));self.assertEqual(len(before-self.objects()),p["contents"]);self.assertEqual([v["id"] for v in self.online()],[c["id"],a["id"]]);self.assertNotIn(b["id"],backup.names(self.root))
        for v,text in ((a,None),(c,"third")):
            self.assertEqual(backup.check(self.store(),v["id"],folder=backup._partial(self.root))["bad_count"],0);self.back("r"+v["id"][2:6],ident=v["id"])
            if text:self.assertEqual((self.base/("r"+v["id"][2:6])/"docs/plan.md").read_text(),text)
        self.change("fourth");d=self.save();self.assertEqual(d["after"],c["id"]);self.assertEqual(backup.check(self.store(),folder=backup._partial(self.root))["bad_count"],0)
    def test_the_last_version_can_go_and_the_card_knows(self):
        s=self.run_("backup.save",place=str(self.place));self.call("backup.settings",project=self.pid,place=str(self.place));p=self.run_("backup.drop-plan",place=str(self.place),version=s["id"])["drop"];self.assertEqual(p["left"],0);self.run_("backup.drop",place=str(self.place),version=s["id"],approve=p["approve"])
        self.assertEqual(self.objects(),set());self.assertNotIn("stored_at",backup.last(self.root));self.assertEqual(self.online(),[]);self.assertFalse(self.run_("backup.save",place=str(self.place))["same"]);self.assertEqual(len(self.online()),1)
    def test_nothing_goes_when_another_version_cannot_be_read(self):
        a=self.save();self.change("2");self.save();before=self.objects();p=self.store()._backups()[0];good=p.read_bytes();p.write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"is damaged"):backup.drop_plan(self.root,self.store(),a["id"],folder=backup._partial(self.root))
        p.write_bytes(good);b=backup.versions(self.store())["versions"][0];o=stores._object(self.store().path,b["list"]["sha256"]);os.chmod(o,0o600);o.write_bytes(b"x")
        with self.assertRaises((ValueError,OSError)):backup.drop_plan(self.root,self.store(),a["id"],folder=backup._partial(self.root))
        self.assertEqual(self.objects(),before)
    def test_a_stop_in_the_middle_leaves_the_rest_for_the_next_one(self):
        a=self.save();self.change("2");b=self.save();self.change("3");self.save();plan,go=backup.drop_plan(self.root,self.store(),a["id"],folder=backup._partial(self.root));self.assertTrue(go)
        with patch.object(stores.FolderStore,"take",side_effect=OSError("gone")),self.assertRaises(OSError):backup.drop(self.root,self.store(),a["id"],plan["approve"],authorized=True,folder=backup._partial(self.root))
        left={x[0] for x in go};self.assertTrue(left<=self.objects());plan,go=backup.drop_plan(self.root,self.store(),b["id"],folder=backup._partial(self.root));self.assertTrue(left<={x[0] for x in go});backup.drop(self.root,self.store(),b["id"],plan["approve"],authorized=True,folder=backup._partial(self.root));self.assertFalse(left&self.objects())
        self.assertEqual(backup.check(self.store(),folder=backup._partial(self.root))["bad_count"],0)
    def test_the_folder_opens(self):
        self.assertIn("Choose where",self.call("backup.open",project=self.pid)["message"]);self.save();self.call("backup.settings",project=self.pid,place=str(self.place))
        with patch.object(studio.filecare,"show") as show:r=self.call("backup.open",project=self.pid);self.assertEqual(show.call_count,1);self.assertEqual(self.call("backup.open",project=self.pid,show=False),r);self.assertEqual(show.call_count,1)
        self.assertEqual((r["kind"],Path(r["path"]).parent),("folder",self.place))

class InDrive(unittest.TestCase,test_v28.Fake):
    """Against the stand-in for Google. This proves nothing about the real one."""
    def setUp(self):self.google();self.connect();test_v480.Base.setUp(self);policy.configure(self.root,storage="manual")
    fill=test_v480.Base.fill;call=test_v480.Base.call;end=test_v480.Base.end;save=test_v480.Base.save;back=test_v480.Base.back
    def test_the_place_in_the_browser(self):
        r=self.call("drive.place");self.assertEqual((r["kind"],r["url"]),("folder","https://drive.google.com/drive/folders/"+self.folder));self.assertEqual(self.call("drive.place",project=self.pid)["kind"],"folder")  # nothing of this project is there yet
        self.save(place="gdrive:");r=self.call("drive.place",project=self.pid);self.assertEqual(r["kind"],"project");self.assertNotEqual(r["id"],self.folder);self.assertEqual(self.g.files[r["id"]]["parents"],[self.folder]);self.assertNotIn("token",json.dumps(r))
        self.call("backup.settings",project=self.pid,place="gdrive:");self.assertEqual(self.call("backup.open",project=self.pid)["url"],r["url"])
        self.g.files[self.folder]["trashed"]=True;self.assertIn("trash",self.call("drive.place")["message"])
    def test_a_version_goes_to_the_trash(self):
        a=self.save(place="gdrive:");(self.root/"docs/plan.md").write_text("2");b=self.save(place="gdrive:");st=lambda:backup._open(self.root,"gdrive:");f=backup._partial(self.root);p,go=backup.drop_plan(self.root,st(),a["id"],folder=f);self.assertTrue(p["trash"]);n=len(self.g.files)
        backup.drop(self.root,st(),a["id"],p["approve"],authorized=True,folder=f);self.assertEqual(len(self.g.files),n);self.assertEqual(len([x for x in self.g.files.values() if x["trashed"]]),len(go)+1)
        self.assertEqual([v["id"] for v in backup.versions(st())["versions"]],[b["id"]]);self.assertEqual(backup.check(st(),folder=f)["bad_count"],0);self.assertFalse([x for x in self.g.log if x[0].startswith("DELETE") and "files/"+a["id"] in x[0]])
    def test_a_file_that_was_sent_by_itself_stays(self):
        i=artifacts._load(self.root)["items"][0];a=self.save(place="gdrive:");(self.root/i["path"]).unlink();b=self.save(place="gdrive:");look=lambda:[g[0] for g in backup.drop_plan(self.root,backup._open(self.root,"gdrive:"),a["id"],folder=backup._partial(self.root))[1]];self.assertIn(i["sha256"],look())
        self.back(place="gdrive:",ident=a["id"]);(self.root/i["path"]).write_bytes((self.base/"copy"/i["path"]).read_bytes());p=self.call("drive.plan",project=self.pid,files=[i["id"]]);self.call("drive.send",project=self.pid,plan=p["plan"]);self.s.moves.thread.join(30);self.assertNotIn(i["sha256"],look())
        # Also when only the list in the Drive still knows it, as on another computer.
        d=artifacts._load(self.root);d["items"]=[];artifacts._write(self.root,self.root/artifacts.REGISTER,d);self.assertNotIn(i["sha256"],look())
    def test_files_by_what_they_are(self):
        r=self.call("drive.files",project=self.pid);self.assertIsNone(r["last_check"]);self.assertTrue(all(x["group"]=="original" and x["unsent"]==x["ids"] for x in r["files"]))
        x=self.root/"inputs/new.bin";x.parent.mkdir(exist_ok=True);x.write_bytes(b"12345");i=artifacts.add(self.root,"inputs/new.bin",authorized=True,origin="test")["id"];row=lambda **k:next(f for f in self.call("drive.files",project=self.pid,**k)["files"] if f["key"]==i);self.assertFalse(row()["changed"]);x.write_bytes(b"123456");self.assertTrue(row()["changed"])
        y=self.root/"inputs/wall.png";y.write_bytes(b"not read here");j=artifacts.add(self.root,"inputs/wall.png",authorized=True,origin="test")["id"];look=lambda k:next(f for f in self.call("drive.files",project=self.pid)["files"] if f["key"]==k)["picture"];self.assertEqual((None,j),(look(i),look(j)));y.unlink();self.assertIsNone(look(j),"a picture that is not here is not fetched to be shown")
        r=self.call("drive.files",project=self.pid,online=True);self.assertEqual((r["last_check"]["stored"],r["last_check"]["of"]),(0,len(r["files"])));self.assertEqual(self.call("drive.files",project=self.pid)["last_check"],r["last_check"])

if __name__=="__main__":unittest.main()
