"""Checks that every storage provider must pass. A provider test sets make() and mixes this in."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import stores
from reverseforge.evidence import digest_bytes

class StoreContract:
    PROJECT="a"*32
    def make(self,project=PROJECT):raise NotImplementedError
    def damage(self,store,sha):raise NotImplementedError
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();p=patch.object(stores,"PART",1000);p.start();self.addCleanup(p.stop)
        self.data=os.urandom(4500);self.sha=digest_bytes(self.data);self.source=self.root/"source.bin";self.source.write_bytes(self.data)
    def put(self,store,budget=None):return store.put(self.source,self.sha,len(self.data),[budget])
    def test_identity(self):
        s=self.make();self.assertIsNone(s.id);ident=s.begin();self.assertRegex(ident,"^[0-9a-f]{32}$");self.assertEqual((s.begin(),self.make().id),(ident,ident))
        with self.assertRaises(ValueError):self.make("b"*32)
    def test_put_and_get(self):
        s=self.make();s.begin()
        with s.lock():self.assertFalse(s.has(self.sha,4500));self.assertEqual(self.put(s),(True,5,0))
        s=self.make();self.assertTrue(s.has(self.sha,4500) and s.verify(self.sha,4500));out=self.root/"back.bin";self.assertEqual(s.get(self.sha,4500,self.root,out,self.root/"partial",[None])[0],True);self.assertEqual(out.read_bytes(),self.data)
    def test_continues_after_an_interruption(self):
        s=self.make();s.begin();self.assertEqual(self.put(s,2),(False,2,0));s=self.make();self.assertFalse(s.has(self.sha,4500));self.assertEqual(s.pending(self.sha,4500),2000);self.assertEqual(self.put(s),(True,3,2));self.assertTrue(s.verify(self.sha,4500));self.assertEqual(s.pending(self.sha,4500),0)
        out=self.root/"b.bin";self.assertEqual(s.get(self.sha,4500,self.root,out,self.root/"p",[1]),(False,1,0));self.assertFalse(out.exists());self.assertEqual(s.get(self.sha,4500,self.root,out,self.root/"p",[None]),(True,4,1))
    def test_wrong_content_is_never_finished(self):
        s=self.make();s.begin();self.source.write_bytes(self.data[:-1]+bytes([self.data[-1]^1]))
        with self.assertRaises(ValueError):self.put(s)
        self.assertFalse(self.make().has(self.sha,4500));self.source.write_bytes(self.data);self.assertTrue(self.put(s)[0])
    def test_damage_is_found(self):
        s=self.make();s.begin();self.put(s);self.damage(s,self.sha);s=self.make();self.assertFalse(s.verify(self.sha,4500))
        with self.assertRaises(ValueError):s.get(self.sha,4500,self.root,self.root/"c.bin",self.root/"p",[None])
        self.assertFalse((self.root/"c.bin").exists())
    def test_names_and_description(self):
        s=self.make();s.begin();s.receipt("ab"*16,{"kind":"x"})
        for bad in ("../x","AB"*16,"x",""):
            with self.assertRaises(ValueError):s.receipt(bad,{})
        self.assertEqual(s.describe()["type"],s.type)

class FolderTests(StoreContract,unittest.TestCase):
    def make(self,project=StoreContract.PROJECT):
        (self.root/"store").mkdir(exist_ok=True);return stores.open_store({"type":"folder","path":str(self.root/"store")},project)
    def damage(self,store,sha):p=store.path/"objects"/sha[:2]/sha;b=bytearray(p.read_bytes());b[7]^=1;p.write_bytes(b)
    def test_unknown_provider(self):
        with self.assertRaises(ValueError):stores.open_store({"type":"other","path":"x"},self.PROJECT)
