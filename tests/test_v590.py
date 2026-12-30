"""Settings files of several mods, field by field. All files here are written for the test; no game was run."""
import contextlib
import io
import json
import random
import tempfile
import unittest
import zipfile
from pathlib import Path
from reverseforge import artifacts,mod_merge,modcheck
from reverseforge.cli import main
from reverseforge.projects import init

BASE=b'{\n  "speed": 1.10,\n  "jump": 2,\n  "items": [\n    {"id": "sword", "damage": 5, "tags": ["a", "b"]},\n    {"id": "bow", "damage": 3}\n  ],\n  "old": true\n}\n'
def changed(**k):d=json.loads(BASE);d.update(k);return json.dumps(d).encode()
def items(sword=5,bow=3,*more):return [{"id":"sword","damage":sword,"tags":["a","b"]},{"id":"bow","damage":bow},*more]
INI=b"; settings of the game\r\n[Video]\r\nWidth = 1920 \r\nFov=90\r\n\r\n[Input]\r\n+Bind=Jump\r\n+Bind=Run\r\nSpeed=1\r\n"

class Json(unittest.TestCase):
    def test_changes_of_different_fields_go_together(self):
        r,raw=mod_merge.compare({"fast":changed(speed=1.5),"items":changed(items=items(7,3,{"id":"axe","damage":9}))},BASE,kind="json");d=json.loads(raw)
        self.assertEqual((r["status"],r["conflicts"],d["speed"],[(x["id"],x["damage"]) for x in d["items"]],d["old"]),("merged",[],1.5,[("sword",7),("bow",3),("axe",9)],True));self.assertEqual([x["field"] for x in r["changes"]],["/speed","/items/[id=sword]/damage","/items/[id=axe]"])
        self.assertTrue(raw.startswith(b'{\n  "speed": 1.5,\n  "jump": 2'));self.assertTrue(raw.endswith(b"}\n"))
    def test_two_values_for_one_field_wait_for_a_person(self):
        files={"a":changed(speed=1.5),"b":changed(speed=2,jump=9)};r,raw=mod_merge.compare(files,BASE,kind="json");self.assertIsNone(raw);self.assertEqual((r["status"],r["conflicts"]),("conflicts",[{"field":"/speed","original":"1.10","values":{"a":"1.5","b":"2"}}]))
        for pick,want in (("a",b"1.5"),("b",b"2"),("original",b"1.10")):r,raw=mod_merge.compare(files,BASE,{"/speed":pick},"json");self.assertIn(b'"speed": '+want+b",",raw);self.assertIn(b'"jump": 9',raw);self.assertEqual(r["decided"][0]["chosen"],pick)
        for bad in ({"/speed":"c"},{"/nothing":"a"},{"/jump":"b"}):
            with self.assertRaises(ValueError,msg=bad):mod_merge.compare(files,BASE,bad,"json")
    def test_a_removed_field_against_a_changed_one(self):
        gone=json.loads(BASE);del gone["old"];r,_=mod_merge.compare({"a":json.dumps(gone).encode(),"b":changed(old=False)},BASE,kind="json");self.assertEqual(r["conflicts"],[{"field":"/old","original":"true","values":{"a":None,"b":"false"}}])
        r,raw=mod_merge.compare({"a":json.dumps(gone).encode(),"b":changed(jump=3)},BASE,kind="json");self.assertNotIn("old",json.loads(raw));self.assertEqual(json.loads(raw)["jump"],3)
    def test_without_the_original_what_is_missing_is_unknown(self):
        r,raw=mod_merge.compare({"a":b'{"x":1,"y":2}',"b":b'{"x":1,"z":3}'},kind="json");self.assertEqual((r["with_original"],[x["field"] for x in r["unknown"]],json.loads(raw)),(False,["/y","/z"],{"x":1,"y":2,"z":3}));self.assertIn("nobody can tell",r["scope"]);self.assertNotIn(b"\n",raw)
    def test_lists_without_ids_are_one_value_and_another_order_is_told(self):
        r,_=mod_merge.compare({"a":b'{"l":[1,2]}',"b":b'{"l":[1,3]}'},b'{"l":[1]}',kind="json");self.assertEqual(r["conflicts"][0]["values"],{"a":"[1,2]","b":"[1,3]"})
        r,_=mod_merge.compare({"a":changed(items=items()[::-1]),"b":changed(jump=3)},BASE,kind="json");self.assertIn("another order",r["unknown"][0]["value"])
    def test_numbers_and_types(self):
        r,raw=mod_merge.compare({"a":b'{"n":1.0,"t":1}',"b":b'{"n":1.00,"t":true}'},b'{"n":1.000,"t":"1"}',kind="json");self.assertEqual([x["field"] for x in r["conflicts"]],["/t"]);self.assertIsNone(raw)
    def test_what_is_no_plain_json_is_refused_and_never_guessed(self):
        for bad in (b'{"a":1,"a":2}',b'{"a":1,}',b"// x\n{}",b'{"a":NaN}',b"\xff\xfe{}",b"["*100000,b"["*60+b"]"*60):
            with self.assertRaisesRegex(ValueError,"b cannot be read"):mod_merge.compare({"a":b"{}","b":bad},kind="json")
        for files in ({"a":b"{}"},{str(i):b"{}" for i in range(9)},{"original":b"{}","b":b"{}"},{"a":b"{}","b":b" "*(mod_merge.MOST_BYTES+1)}):
            with self.assertRaises(ValueError):mod_merge.compare(files,kind="json")

class Ini(unittest.TestCase):
    def test_lines_comments_and_endings_stay(self):
        a=INI.replace(b"Fov=90",b"fov=100") ;b=INI.replace(b"Speed=1",b"Speed=2\r\nNew=x").replace(b"[Input]",b"[input]")+b"[Sound]\r\nVolume=3\r\n"
        r,raw=mod_merge.compare({"a":a,"b":b},INI,kind="ini");self.assertEqual(r["status"],"merged",r);self.assertEqual(raw,b"; settings of the game\r\n[Video]\r\nWidth = 1920 \r\nFov=100\r\n\r\n[Input]\r\n+Bind=Jump\r\n+Bind=Run\r\nSpeed=2\r\nNew = x\r\n\r\n[Sound]\r\nVolume = 3\r\n")
        self.assertEqual({x["field"] for x in r["changes"]},{"/Video/Fov","/Input/Speed","/Input/New","/Sound"})
    def test_a_name_that_stands_several_times_is_one_field(self):
        a=INI.replace(b"+Bind=Run\r\n",b"+Bind=Run\r\n+Bind=Fly\r\n");b=INI.replace(b"+Bind=Run\r\n",b"");r,_=mod_merge.compare({"a":a,"b":b},INI,kind="ini");self.assertEqual(r["conflicts"],[{"field":"/Input/+Bind","original":"Jump | Run","values":{"a":"Jump | Run | Fly","b":"Jump"}}])
        r,raw=mod_merge.compare({"a":a,"b":b},INI,{"/input/+bind":"a"},"ini");self.assertIn(b"+Bind=Jump\r\n+Bind=Run\r\n+Bind=Fly\r\nSpeed=1",raw)
    def test_a_section_that_a_mod_takes_out(self):
        r,raw=mod_merge.compare({"a":INI.partition(b"[Input]")[0],"b":INI.replace(b"90",b"80")},INI,kind="ini");self.assertNotIn(b"Bind",raw);self.assertIn(b"Fov=80",raw)
    def test_text_forms(self):
        for code,bom in (("utf-16-le",b"\xff\xfe"),("utf-8",b"\xef\xbb\xbf"),("latin-1",b"")):
            enc=lambda t:bom+t.encode(code);r,raw=mod_merge.compare({"a":enc("[A]\nname=José\n"),"b":enc("[A]\nname=João\nx=1\n")},enc("[A]\nname=João\n"),kind="ini");self.assertEqual(raw,enc("[A]\nname=José\nx = 1\n"),code)
        for bad in (b"[A]\nno field\n",b"[A]\na=1\nA=2\n",b"a\0=1"):
            with self.assertRaises(ValueError,msg=bad):mod_merge.compare({"a":INI,"b":bad},kind="ini")

class Random(unittest.TestCase):
    def test_edits_of_different_fields_give_the_same_as_both_edits_by_hand(self):
        r=random.Random(5)
        for _ in range(150):
            base={f"k{i}":r.choice([i,str(i),{"a":i,"b":[i]},{}]) for i in range(8)};names=list(base);r.shuffle(names);want=json.loads(json.dumps(base));mods=[]
            for mine in (names[:3],names[3:6]):
                m=json.loads(json.dumps(base))
                for k in mine:
                    how=r.randrange(3)
                    for d in (m,want):
                        if how==0:d.pop(k,None)
                        elif how==1:d[k]={"new":k}
                        else:d[k+"x"]=k
                mods.append(m)
            out,raw=mod_merge.compare({"a":json.dumps(mods[0]).encode(),"b":json.dumps(mods[1]).encode()},json.dumps(base).encode(),kind="json");self.assertEqual((out["conflicts"],json.loads(raw)),([],want))
            sections=lambda d:"".join(f"[{k}]\nv = {v}\n" for k,v in d.items()).encode();flat=lambda d:{k:json.dumps(v) for k,v in d.items()}
            out,raw=mod_merge.compare({"a":sections(flat(mods[0])),"b":sections(flat(mods[1]))},sections(flat(base)),kind="ini");self.assertEqual(out["conflicts"],[]);self.assertEqual(mod_merge._ini(raw)[0],mod_merge._ini(sections(flat(want)))[0])

class Use(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def cli(self,*a):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            try:code=main([str(x) for x in a])
            except SystemExit as e:code=e.code
        return code,out.getvalue(),err.getvalue()
    def test_the_command_writes_only_a_new_file_and_only_when_all_is_decided(self):
        for n,x in (("o",BASE),("a",changed(speed=2)),("b",changed(speed=3))):(self.root/f"{n}.json").write_bytes(x)
        a=("mod-merge",f"a={self.root/'a.json'}",f"b={self.root/'b.json'}","--original",self.root/"o.json","--out",self.root/"m.json");self.assertEqual(self.cli(*a)[0],2);code,out,_=self.cli(*a,"--authorized");self.assertEqual((code,json.loads(out)["status"],(self.root/"m.json").exists()),(1,"conflicts",False))
        code,out,_=self.cli(*a,"--choose","/speed=b","--authorized");self.assertEqual((code,json.loads((self.root/"m.json").read_bytes())["speed"]),(0,3));self.assertEqual(self.cli(*a,"--choose","/speed=b","--authorized")[0],2);self.assertEqual((self.root/"a.json").read_bytes(),changed(speed=2))
    def test_the_comparison_of_mods_says_whether_fields_disagree(self):
        p=self.root/"p";init(p,"demo","Mods",authorized=True);ids=[]
        for n,x,y in (("one",b"[A]\na=1\n",b'{"a":1}'),("two",b"[A]\nb=1\n",b'{"a":2}')):
            z=p/"inputs"/f"{n}.zip"
            with zipfile.ZipFile(z,"w") as f:f.writestr("c/x.ini",x);f.writestr("c/y.json",y);f.writestr("c/z.bin",n)
            ids.append(artifacts.add(p,f"inputs/{n}.zip",origin="test",authorized=True)["id"])
        r=modcheck.compare(p,ids,authorized=True);by={x["path"]:x.get("fields") for x in r["open"]};self.assertEqual((by["c/x.ini"]["status"],by["c/x.ini"]["only_in_some"]),("merged",2));self.assertEqual((by["c/y.json"]["status"],by["c/y.json"]["conflicts"]),("conflicts",1));self.assertIsNone(by["c/z.bin"]);self.assertEqual(r["status"],"conflicts")
if __name__=="__main__":unittest.main()
