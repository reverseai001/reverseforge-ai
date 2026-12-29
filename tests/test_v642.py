"""RF-62: the number of an entry counts only inside one analysis, and a program can have several. The runs are written by hand."""
import unittest
from reverseforge import guide,knowledge as k,mcp_server,notes,studio
from tests.test_v560 import Base,run_of
from tests.test_v570 import TEXT,code,moved
from reverseforge.projects import init

class Runs(Base):
    def setUp(self):
        super().setUp();self.p=self.root/"p";init(self.p,"demo","Runs",authorized=True);(self.p/"runs").mkdir(exist_ok=True)
        self.old=self.put("one",first=("00101000","1"),second=("00101100","2"));self.new=self.put("two",zero=("00101000","0"),first=("00101100","1"),second=("00101200","2"))
    def put(self,name,**f):return k.add(self.p,moved(run_of(self.p/"runs"/name,**{n:(TEXT%v,code(at,"NOP","RET")) for n,(at,v) in f.items()}),"a"),authorized=True)["run"]
    def test_the_same_number_is_another_function_in_another_run(self):
        self.assertEqual([k.show(self.p,"F0001",run=r)["name"] for r in (self.old,self.new)],["first","zero"]);self.assertEqual(k.show(self.p,"F0001")["name"],"zero")
    def test_each_row_of_the_window_says_its_run(self):
        for r in (k.browse(self.p,runs=True),k.find(self.p,"first",runs=True)):
            self.assertTrue(r["results"])
            for x in r["results"]:self.assertEqual((x["binary"],x["run"]),("a"*12,self.new));self.assertEqual(k.show(self.p,x["id"],binary=x["binary"],run=x["run"])["name"],x["name"])
    def test_an_earlier_run_can_be_listed_and_searched_alone(self):
        self.assertEqual([x["name"] for x in k.browse(self.p,binary="aaaa",run=self.old,runs=True)["results"]],["first","second"]);self.assertEqual(k.find(self.p,"zero",binary="aaaa",run=self.old)["status"],"no_match")
        with self.assertRaisesRegex(ValueError,"needs its binary"):k.browse(self.p,run=self.old)
        with self.assertRaisesRegex(ValueError,"No such run in this index"):k.browse(self.p,binary="aaaa",run="0"*16)
    def test_a_note_belongs_to_the_run_that_was_open(self):
        guide.note(self.p,"observed","A primeira","F0001","aaaa",self.old);s=notes.show(self.p)["notes"][0]["source"];self.assertEqual((s["run"],s["name"]),(self.old,"first"));self.assertEqual(k.show(self.p,s["entry"],binary=s["index"],run=s["run"])["name"],"first")
    def test_agents_do_not_pay_for_it(self):
        self.assertFalse(any("run" in x for x in k.find(self.p,"first")["results"]+k.browse(self.p)["results"]))
    def test_a_comparison_names_both_runs(self):
        other=k.add(self.p,moved(run_of(self.p/"runs/three",first=(TEXT%"1",code("00101000","NOP","RET"))),"b"),authorized=True)["run"];r=k.show(self.p,"changes",binary="bbbb",since="aaaa");self.assertEqual((r["run"],r["since_run"]),(other,self.new))
        gone=[x for x in r["rows"] if x["state"]=="removed"];self.assertTrue(gone)
        for x in gone:self.assertEqual(k.show(self.p,x["id"],binary="aaaa",run=r["since_run"])["name"],x["name"])
    def test_the_window_can_name_the_run(self):
        for m in ("knowledge.show","knowledge.browse","knowledge.search","notes.add"):self.assertIn("run",studio.METHODS[m].params,m)

if __name__=="__main__":unittest.main()
