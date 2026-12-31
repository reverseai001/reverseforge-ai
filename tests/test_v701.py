"""Editions of a game that share a name but not their mods (QA RF-08). Plugins, archives, libraries and programs are made here, byte by byte."""
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v20 as v20
from gamesfake import program,write
from reverseforge import artifacts,compat,editions,games,modinventory,modrepair,projects,skse_plugin

def plugin(form=44,header=1.7,masters=("Skyrim.esm",)):
    body=b"HEDR"+struct.pack("<HfII",12,header,0,0x800)+b"".join(b"MAST"+struct.pack("<H",len(m)+1)+m.encode()+b"\0"+b"DATA"+struct.pack("<HQ",8,0) for m in masters);return b"TES4"+struct.pack("<IIIIHH",len(body),0,0,0,form,0)+body
def archive(version):return b"BSA\0"+struct.pack("<I",version)+bytes(28)
LIBRARY=v20.dll(v20.data(name=b"Lib",independence=1|4));LISTED=v20.dll(v20.data(name=b"Listed",versions=[skse_plugin.pack("1.6.1170")]));OLD=v20.dll(names=("SKSEPlugin_Query","SKSEPlugin_Load"))

class Editions(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.root=self.base/"p";projects.init(self.root,"demo","Demo",authorized=True);self.n=0
    def game(self,exe="SkyrimSE.exe",version=(1,6,1170,0),more={}):
        self.n+=1;lab=self.base/f"Jogo{self.n}";write(lab,{exe:program(version),"Data/Skyrim.esm":plugin(masters=()),"Data/Update.esm":plugin(),**more});g=games.Games();i=g.link(self.root,str(lab),authorized=True)["id"];games.index(self.root,i);return i
    def mod(self,files,name="Mod.zip"):
        self.n+=1;p=self.root/"inputs"/f"{self.n}";p.mkdir(parents=True);p/=name
        if isinstance(files,bytes):p.write_bytes(files)
        else:
            with zipfile.ZipFile(p,"w") as z:
                for n,raw in files.items():z.writestr(n,raw)
        return artifacts.add(self.root,p.relative_to(self.root).as_posix(),authorized=True,origin="test")["id"]
    def look(self,game,files,**kw):
        r=compat.check(self.root,game,file=self.mod(files,**kw));self.assertNotEqual(r["fits"],True);return r,[(x["of"],x["says"],x["fits"],x["agrees"]) for x in r["rows"] if x["what"]=="edition"]
    def edition(self,i):return games.view(games.load(self.root,i))["edition"]
    def test_the_edition_of_the_game(self):
        for exe,version,want in (("SkyrimSE.exe",(1,5,97,0),("skyrim","se","1.5.97")),("SkyrimSE.exe",(1,6,1170,0),("skyrim","ae","1.6.1170")),("SkyrimVR.exe",(1,4,15,0),("skyrim","vr","1.4.15")),("TESV.exe",(1,9,32,0),("skyrim","le","1.9.32")),("SkyrimSE.exe",None,("skyrim",None,None)),("Fallout4.exe",(1,10,163,0),("fallout4","og","1.10.163")),("Fallout4.exe",(1,10,984,0),("fallout4","ng","1.10.984"))):
            e=self.edition(self.game(exe,version));self.assertEqual((e["game"],e["edition"],e["version"]),want)
        i=self.game("SkyrimSE.exe",None);games.Games().set(self.root,i,own_version="1.5.97");self.assertEqual(self.edition(i)["edition"],"se");self.assertIsNone(self.edition(self.game("Outro.exe",(1,0,0,0))))
    def test_plugins_and_archives(self):
        ae,se,vr,le=self.game(),self.game(version=(1,5,97,0)),self.game("SkyrimVR.exe",(1,4,15,0)),self.game("TESV.exe",(1,9,32,0));new={"A.esl":plugin(header=1.71),"A.bsa":archive(105)};old={"A.esp":plugin(43,0.94),"A.bsa":archive(104)}
        self.assertEqual(self.look(ae,new)[1],[("plugin","form_44",True,True),("archive","bsa_105",True,True)]);self.assertEqual(self.look(ae,old)[1],[("plugin","form_43",None,False),("archive","bsa_104",None,False)])
        r,rows=self.look(se,new);self.assertIn(("plugin","header_171",False,False),rows);self.assertIs(r["fits"],False);self.assertIn(("plugin","header_171",None,False),self.look(vr,new)[1]);self.assertIn(("archive","bsa_105",False,False),self.look(le,new)[1])
        with_support=self.game(version=(1,5,97,0),more={"Data/SKSE/Plugins/BackportedESLSupport.dll":LIBRARY});r,rows=self.look(with_support,new);self.assertIn(("plugin","header_171",None,None),rows);self.assertIsNone(r["fits"])
        self.assertEqual(self.look(ae,plugin(43),name="Um.esp")[1],[("plugin","form_43",None,False)])
    def test_libraries_of_skse(self):
        here="Data/SKSE/Plugins/versionlib-1-6-1170-0.bin";ae,bare,se,vr,le=self.game(more={here:b"x"}),self.game(),self.game(version=(1,5,97,0)),self.game("SkyrimVR.exe",(1,4,15,0)),self.game("TESV.exe",(1,9,32,0))
        at=lambda raw,sub="":{f"{sub}SKSE/Plugins/Lib.dll":raw};first=lambda i,f:next((x["fits"],x["reasons"],x["says"]) for x in compat.check(self.root,i,file=self.mod(f))["rows"] if x["what"]=="edition")
        self.assertEqual(first(ae,at(LIBRARY)),(True,[],"library"));self.assertEqual(first(bare,at(LIBRARY)),(None,["address_library_file_for_this_runtime"],"library"));self.assertEqual(first(ae,at(OLD)),(False,["no_version_data"],"library"))
        self.assertEqual(first(self.game(version=(1,6,640,0)),at(LISTED)),(False,["runtime_not_listed"],"library"));self.assertEqual(first(se,at(LIBRARY))[::2],(None,"library_new"));self.assertEqual(first(se,at(OLD)),(None,["older_skse_asks_the_plugin_at_run_time"],"library"));self.assertEqual(first(vr,at(OLD))[0],None);self.assertEqual(first(le,at(LIBRARY))[::2],(None,"library_other"))
        # One copy for each edition, or an installer that asks: the wrong copy is not a problem of the mod.
        self.assertEqual(first(ae,{**at(OLD,"SE/"),**at(LIBRARY,"AE/")})[0],True);self.assertEqual(first(ae,{**at(OLD),"fomod/ModuleConfig.xml":b"<x/>"})[0],None)
        # Not listed, but free of the version: the list alone said "does not fit" before.
        free=v20.dll(v20.data(independence=1|4,versions=[skse_plugin.pack("1.6.640")]));r=compat.check(self.root,ae,file=self.mod(at(free)));self.assertFalse(any(x["what"]=="version" for x in r["rows"]));self.assertEqual([x["mod"] for x in r["rows"] if x["what"]=="loader" and x["fits"] is False],["SKSE64"])
        r=compat.check(self.root,vr,file=self.mod(at(LIBRARY)));self.assertEqual([x["mod"] for x in r["rows"] if x["what"]=="loader"],["SKSEVR"])
    def test_plugins_that_it_needs(self):
        i=self.game(more={"Data/USSEP.esp":plugin()});f=self.mod({"A.esp":plugin(masters=("Skyrim.esm","USSEP.esp","B.esm","Falta.esp")),"B.esm":plugin()});needs=lambda:{x["mod"]:x["fits"] for x in compat.check(self.root,i,file=f)["rows"] if x["what"]=="needs"}
        self.assertEqual(needs(),{"Skyrim.esm":True,"USSEP.esp":True,"B.esm":True,"Falta.esp":False})
        modinventory.stores._write(self.root,games._path(self.root,i,"mods.json"),{"schema_version":1,"managers":[{"manager":"mo2","state":"read"}],"mods":[],"order":{"plugins":[]}});self.assertIsNone(needs()["Falta.esp"])  # it can be in a folder of the organizer
    def test_words_alone_never_refuse(self):
        self.assertEqual([editions.named("skyrim",x) for x in ("Better UI VR","Lib AE 1.6.1170","for Skyrim Special Edition","Mod_SE_1-5-97","se você quer le mod","LE GRAND MOD SE","Anniversary Edition only")],[["vr"],["ae"],["se"],["se"],[],[],["ae"]])
        d={"id":"nexus:1","title":"HUD VR","summary":"","game_versions":[],"url":"https://www.nexusmods.com/skyrim/mods/5"};ae,vr=self.game(),self.game("SkyrimVR.exe",(1,4,15,0));get=lambda i:compat.check(self.root,i,found=d)
        r=get(ae);self.assertIsNone(r["fits"]);self.assertEqual([(x["of"],x["agrees"],x["named"]) for x in r["rows"] if x["what"]=="edition"],[("words",False,["vr"]),("site",False,["le"])]);self.assertTrue(next(x for x in get(vr)["rows"] if x.get("of")=="words")["agrees"])
        d.update(title="Hud SE");self.assertIsNone(next(x for x in get(ae)["rows"] if x.get("of")=="words")["agrees"])
    def test_damaged_files_say_nothing(self):
        i=self.game();r,rows=self.look(i,{"A.esp":b"TES4","B.esp":b"TES4"+struct.pack("<IIIIHH",2**31,0,0,0,44,0)+b"HE","C.bsa":b"BS","SKSE/Plugins/x.dll":b"MZ"});self.assertEqual([x for x in rows if x[1]!="form_44"],[]);self.assertRaisesRegex(ValueError,r"\(cut\)",self.look,i,b"PK\3\4broken")  # a file that is no ZIP is refused by name
    def test_the_check_of_a_mod_uses_it(self):
        i=self.game(version=(1,5,97,0));r=modrepair.look(self.root,i,file=self.mod({"A.esp":plugin(header=1.71)}));self.assertEqual([(x["says"],x["level"]) for x in r["rows"] if x["kind"]=="edition"],[("header_171","bad")])

if __name__=="__main__":unittest.main()
