"""The other ways through the models that look (texture_fast), without a model: what is read, in which order, how often, and how the batch is chosen."""
import threading
import unittest
from types import SimpleNamespace as N
from reverseforge import texture_fast as fast
try:
    import numpy as np
    from PIL import Image
    from reverseforge import dds
except ImportError:np=None
class Fit(unittest.TestCase):
    def go(self,speed,need=lambda n:n*10,free=10**9,leave=0):
        asked=[]
        def measure(n):
            asked.append(n)
            if need(n)>free:raise MemoryError
            return speed[n],need(n)+5,5
        return fast.fit(measure,lambda:free-need(asked[-1]) if asked else free,leave=leave),asked
    def test_the_smallest_batch_that_is_as_fast(self):
        (b,seen),asked=self.go({8:400,16:800,32:985,64:1000});self.assertEqual((32,[8,16,32,64]),(b,asked));self.assertEqual(64,len(seen)*16)
    def test_what_would_take_the_memory_of_others_is_not_even_tried(self):
        (b,seen),asked=self.go({8:1,16:2,32:3,64:4},free=300,leave=100);self.assertEqual((16,[8,16]),(b,asked));self.assertIn("skipped",seen[-1])
    def test_a_batch_that_does_not_fit_ends_it(self):
        (b,_),asked=self.go({8:1,16:2},need=lambda n:10 if n==8 else 10**10);self.assertEqual((8,[8,16]),(b,asked));self.assertEqual(None,self.go({},need=lambda n:10**10)[0][0])
class Pack:
    def __init__(self,files):self.files=files;self.read=[];self.inside=0;self.most=0;self.lock=threading.Lock()
    def pieces(self,r):
        with self.lock:self.inside+=1;self.most=max(self.most,self.inside);self.read.append(r["path"])
        try:
            b=self.files[r["path"]]
            if b is None:raise ValueError("damaged")
            yield b
        finally:
            with self.lock:self.inside-=1
class Model:
    def __init__(self,batch):self.batch=batch;self.sizes=[]
    def see(self,v):self.sizes.append(len(v));return np.stack([p.mean((0,1)) for p in v])
@unittest.skipIf(np is None,"needs Pillow and numpy")
class Stream(unittest.TestCase):
    def setUp(self):
        tex=lambda c:dds.build([np.full((16,16,4),(*c,255),np.uint8)],"bc1");f={f"a/{i:02}.dds":tex((i*8,90,200-i*4)) for i in range(20)};f["a/05.dds"]=f["a/02.dds"];f["a/07.dds"]=None;self.pack=Pack(f);self.rows=[({"path":p,"size":1},p) for p in sorted(f)]
    def go(self,models,**k):
        kept={i:{} for i in models};r=fast.stream(self.pack,self.rows,models,lambda i,s,v:kept[i].update(zip(s,v)),**k);return r,kept
    def test_each_texture_is_read_once_for_all_models(self):
        m={"a":Model(8),"b":Model(5)};r,kept=self.go(m,workers=3);self.assertEqual(sorted(self.pack.files),sorted(self.pack.read));self.assertEqual(({"a":18,"b":18},1,{"damaged":1}),(r["seen"],r["same_picture_or_seen_before"],r["could_not_be_read"]))
        self.assertEqual(([8,8,2],[5,5,5,3]),(m["a"].sizes,m["b"].sizes));self.assertEqual(r["seats"]["a/05.dds"],r["seats"]["a/02.dds"]);self.assertIsNone(r["seats"]["a/07.dds"])
        for s,v in kept["a"].items():np.testing.assert_array_equal(v,kept["b"][s])
    def test_one_reader_unless_the_package_is_known_to_allow_more(self):
        self.go({"a":Model(4)},workers=4);self.assertEqual(1,self.pack.most)
    def test_what_a_model_saw_before_is_not_seen_again(self):
        r,_=self.go({"a":Model(4)});all_={s for s in r["seats"].values() if s};some=set(sorted(all_)[:6]);again,kept=self.go({"a":Model(4),"b":Model(4)},have={"a":all_,"b":some});self.assertEqual({"a":0,"b":12},again["seen"]);self.assertEqual(all_-some,set(kept["b"]))
    def test_facts_decide_what_the_models_get(self):
        r,_=self.go({"a":Model(4)},facts=lambda name,b:{"ok":name<"a/10"},wanted=lambda f:f["ok"]);self.assertEqual((8,10),(r["seen"]["a"],r["not_for_the_models"]))
    def test_an_error_of_the_model_is_not_hidden(self):
        bad=N(batch=4,see=lambda v:1/0)
        with self.assertRaises(ZeroDivisionError):self.go({"a":bad})
    def test_same_says_how_far_vectors_are_apart(self):
        a=np.random.default_rng(0).normal(size=(9,16));self.assertEqual((100.0,1.0),tuple(fast.same(a,a)[k] for k in ("same_closest_picture_percent","cosine_least")));self.assertFalse(fast.same(a,a*np.nan)["finite"])
class Apart(unittest.TestCase):
    def test_the_engine_does_not_use_it_before_it_was_measured(self):
        """When the owner's numbers decide for it, this goes together with the change."""
        from pathlib import Path
        d=Path(fast.__file__).parent;self.assertEqual([],[p.name for p in d.glob("*.py") if p.name!="texture_fast.py" and "texture_fast" in p.read_text(encoding="utf-8")])
