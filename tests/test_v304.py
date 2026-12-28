import os
import re
import tempfile
import unittest
from pathlib import Path

from reverseforge import bepinex,desktop_verify,engine_profile,mod_stack,sdk_review,ue4ss
from reverseforge.evidence import is_link

class LinkTests(unittest.TestCase):
    """The same checks with a symlink on Linux and with a junction on Windows, which needs no rights and is no symlink."""
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();self.outside=self.root/"outside";self.outside.mkdir();(self.outside/"a.dll").write_bytes(b"MZ");(self.outside/"a.c").write_text("int a;\n")
    def link(self,at,target=None):
        at.parent.mkdir(parents=True,exist_ok=True);target=target or self.outside
        if os.name=="nt":
            import _winapi
            _winapi.CreateJunction(str(target),str(at));self.addCleanup(lambda:os.path.lexists(at) and os.rmdir(at))
        else:at.symlink_to(target,target_is_directory=True)
        self.assertTrue(is_link(at));return at
    def test_a_linked_folder_is_refused(self):
        at=self.link(self.root/"linked")
        for name,call in {"engine-profile":lambda:engine_profile.profile(at,authorized=True),"ue4ss-review":lambda:ue4ss.review(at,authorized=True),"bepinex-review":lambda:bepinex.review(at,authorized=True),"fixture":lambda:mod_stack._snapshot(at),"scaffold":lambda:sdk_review._read(at),"sources":lambda:desktop_verify.read_sources(at,"c")}.items():
            with self.subTest(name),self.assertRaisesRegex(ValueError,"(?i)real|local|link"):call()
    def test_a_link_inside_a_folder_is_not_followed(self):
        tree=self.root/"tree";tree.mkdir();(tree/"b.c").write_text("int b;\n");self.link(tree/"in")
        self.assertEqual(bepinex._files(tree),[]);self.assertNotIn("in/a.dll",str(engine_profile.profile(tree,authorized=True)))
        for call in (lambda:mod_stack._snapshot(tree),lambda:desktop_verify.read_sources(tree,"c")):
            with self.assertRaises(ValueError):call()
        mods=self.root/"Mods";(mods/"Real/dlls").mkdir(parents=True);(mods/"Real/dlls/main.dll").write_bytes(b"MZ");self.link(mods/"Linked",mods/"Real");r=str(ue4ss.review(mods,authorized=True));self.assertIn("symlink_ignored",r);self.assertNotIn("Linked",r)
    def test_nothing_uses_the_weaker_check(self):
        here=Path(bepinex.__file__).parent
        self.assertEqual([p.name for p in here.glob("*.py") if re.search(r"\.is_symlink\(|path\.islink\(",p.read_text(encoding="utf-8"))],[])

if __name__=="__main__":unittest.main()
