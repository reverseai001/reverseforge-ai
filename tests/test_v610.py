"""The choice of functions for a pack: more than one start, room for the neighbors of a long function, and a search that does not end with nothing."""
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import knowledge as k
from reverseforge.evidence import _excerpt,LONG
from test_v25 import Knowledge,function,call

LINES=["int long_one(void)","","{",*(f"  step_{i}();" for i in range(400)),'  fail("bad window size");',*(f"  after_{i}();" for i in range(400)),"}"]

class Excerpts(unittest.TestCase):
    def test_the_asked_lines_stay(self):
        code="\n".join(LINES);text=_excerpt(code,1500,["window","long_one"]);self.assertLessEqual(len(json.dumps(text)),1500);self.assertGreater(len(text),900)
        for line in (LINES[0],LINES[403],LINES[402],LINES[404]):self.assertIn(line,text)
        left=[int(l.split()[1]) for l in text.splitlines() if "left out" in l];kept=[l for l in text.splitlines() if "left out" not in l];self.assertEqual(sum(left)+len(kept),len(LINES));places=[LINES.index(l) for l in kept];self.assertEqual(places,sorted(places))
    def test_without_the_words_the_beginning_stays(self):
        text=_excerpt("\n".join(LINES),600,["nowhere"]);self.assertTrue(text.startswith("int long_one(void)\n\n{\n  step_0();"));self.assertIn("left out",text)
    def test_a_frequent_word_leaves_room_for_a_rare_one(self):
        text=_excerpt("\n".join(LINES),900,["step","window"]);self.assertIn("bad window size",text)
    def test_too_little_room(self):self.assertIsNone(_excerpt("x"*5000,300,["x"]))

class Packs(Knowledge):
    def names(self,r):return [x["name"] for x in self.packet(r)["selected_functions"]]
    def test_a_long_function_leaves_room_for_its_neighbors(self):
        rows=[function("long_one","1","\n".join(LINES*4),[call("2"),call("3")]),function("near","2","int near(void){ return 1; }"),function("other","3","int other(void){ return 2; }")];self.add("a",rows);r=self.pack(text="bad window size",max_bytes=16000)
        self.assertEqual(self.names(r),["long_one","near","other"]);self.assertLessEqual(r["bytes"],16000);first=self.packet(r)["selected_functions"][0];self.assertTrue(first["truncated"]);self.assertIn("bad window size",first["pseudo_c"]);self.assertIn("lines left out */",first["pseudo_c"]);self.assertTrue(self.packet(r)["partial"])
    def test_a_short_function_is_never_cut_for_others(self):
        rows=[function("a","1","int a(void){"+"x"*3000+"}",[call(str(i)) for i in range(2,8)]),*(function(f"f{i}",str(i),"int f(void){"+"y"*(LONG-2000)+"}") for i in range(2,8))];self.add("a",rows);r=self.pack(ids=["F0001"],max_bytes=12000);p=self.packet(r)
        self.assertGreater(len(p["selected_functions"]),1);self.assertFalse(any(x["truncated"] for x in p["selected_functions"]));self.assertEqual(len(p["selected_functions"])+r["omitted_total"],7)
    def test_a_small_function_after_a_big_one_still_fits(self):
        rows=[function("a","1","int a(void){}",[call("2"),call("3"),call("4")]),function("big","2","int big(void){"+"y"*5000+"}"),function("big2","3","int big2(void){"+"y"*5000+"}"),function("small","4","int small(void){}")];self.add("a",rows);r=self.pack(ids=["F0001"],max_bytes=8000)
        self.assertEqual(self.names(r),["a","big","small"]);self.assertEqual([x["name"] for x in r["omitted"]],["big2"])
    def test_equal_matches_start_together(self):
        rows=[function(f"f{i}",str(i),f'int f{i}(void)'+'{ return say("no room"); }',[call(str(i+10))]) for i in range(1,4)]+[function(f"g{i}",str(i+10),"int g(void){}") for i in range(1,4)];self.add("a",rows)
        self.assertEqual(self.names(self.pack(text="no room",depth=1)),["f1","f2","f3","g1","g2","g3"]);self.assertEqual(self.names(self.pack(text="no room",depth=1,seeds=1)),["f1","g1"])
    def test_nearest_first(self):
        rows=[function("a","1","int a(void){}",[call("2")]),function("b","2","int b(void){}",[call("3")]),function("c","3","int c(void){}"),function("user","4","int user(void){}",[call("1")])];self.add("a",rows);self.assertEqual(self.names(self.pack(ids=["F0001"])),["a","b","user","c"])
    def test_two_questions_about_one_function_are_two_packs(self):
        self.add("a",[function("long_one","1","\n".join(LINES*4)),function("near","2","int near(void){ long_one(); }",[call("1")])]);a=self.pack(text="bad window size",seeds=1,max_bytes=8000);b=self.pack(text="after_7",seeds=1,max_bytes=8000);self.assertNotEqual(a["packet"],b["packet"]);self.assertTrue(self.pack(text="bad window size",seeds=1,max_bytes=8000)["cached"])

class Searches(Knowledge):
    ROWS=[function("grow","1",'int grow(void){ fail("stack overflow"); }'),function("version","2",'int version(void){ say("xml version"); }'),function("both","3","int both(void){ version_of(xml); }"),function("stack_top","4","int stack_top(void){}")]
    def setUp(self):super().setUp();self.add("a",self.ROWS)
    def test_the_entry_with_most_words_when_none_has_all(self):
        r=k.search(self.p,"growstack stack overflow");self.assertEqual([(x["name"],x["words"]) for x in r["results"]],[("grow",["stack","overflow"])])
        self.assertEqual(k.search(self.p,"stack overflow")["results"][0].get("words"),None);self.assertEqual(k.search(self.p,"one two overflow")["status"],"no_match");self.assertEqual(k.search(self.p,"in of overflowing")["status"],"no_match")
        # A question written as a sentence finds what its words find; the words that hold it together are not asked for.
        for text in ("how is the stack overflow handled and where","como e onde a stack faz overflow","so where and when does it do the stack overflow that is what we had"):self.assertEqual([x["name"] for x in k.search(self.p,text)["results"]],["grow"],text)
        self.assertEqual(k.search(self.p,"what is this")["status"],"no_match")
    def test_the_whole_phrase_comes_first(self):self.assertEqual([x["name"] for x in k.search(self.p,"xml version")["results"]],["version","both"])
    def test_a_program_with_every_word_hides_the_others(self):
        self.add("b",[function("half","1","int half(void){ overflow(); }")],sha="ef"*32);self.assertEqual([x["name"] for x in k.find(self.p,"stack overflow")["results"]],["grow"]);self.assertEqual({x["name"] for x in k.find(self.p,"overflow nothing")["results"]},{"grow","half"})

if __name__=="__main__":unittest.main()
