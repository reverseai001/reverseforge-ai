import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from reverseforge.symbolic import compare

class SymbolicTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'model.json'
        self.x={'var':'x'}; self.c=lambda n:{'const':n}
        self.op=lambda name,*args:{'op':name,'args':list(args)}
    def model(self,a,b,width=8):
        self.path.write_text(json.dumps(dict(width=width,baseline=a,candidate=b)))
        return self.path
    def test_permission_and_width(self):
        self.model(self.x,self.x,7)
        with self.assertRaises(ValueError): compare(self.path,authorized=False)
        with self.assertRaises(ValueError): compare(self.path,authorized=True)
    @unittest.skipUnless(importlib.util.find_spec('z3'),'Optional Z3 not installed')
    def test_equivalence_wraparound(self):
        a=self.op('add',self.x,self.c(255));b=self.op('sub',self.x,self.c(1))
        self.assertEqual(compare(self.model(a,b),authorized=True)['status'],'equivalent_in_model')
    @unittest.skipUnless(importlib.util.find_spec('z3'),'Optional Z3 not installed')
    def test_counterexample(self):
        a=self.op('ite_ult',self.x,self.c(7),self.x,self.c(7));b=self.x
        r=compare(self.model(a,b),authorized=True)
        self.assertEqual(r['status'],'different');self.assertGreater(r['counterexample']['x'],7)
        self.assertNotEqual(r['counterexample']['baseline'],r['counterexample']['candidate'])
    @unittest.skipUnless(importlib.util.find_spec('z3'),'Optional Z3 not installed')
    def test_reject_invalid_ast(self):
        for a in [self.op('exec',self.x),self.c(256),self.c(True),{'var':'y'}]:
            with self.assertRaises(ValueError):compare(self.model(a,self.x),authorized=True)
