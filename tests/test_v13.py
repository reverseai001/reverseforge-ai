import importlib.util
from pathlib import Path
import tempfile
import unittest
from reverseforge.binary_evidence import dwarf_layout,angr_cfg

class BinaryEvidenceTests(unittest.TestCase):
    def test_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad";p.write_bytes(b"not ELF")
            for fn in (dwarf_layout,angr_cfg):
                for auth in (False,True):
                    with self.assertRaises(ValueError):fn(p,"target",authorized=auth)
    def test_name_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"file";p.write_bytes(b"\x7fELF")
            link=Path(d)/"link";link.symlink_to(p)
            for fn in (dwarf_layout,angr_cfg):
                with self.assertRaises(ValueError):fn(p,"../x",authorized=True)
                with self.assertRaises(ValueError):fn(link,"target",authorized=True)
