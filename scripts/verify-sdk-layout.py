"""Smoke: compile original ELF fixtures only, static DWARF comparison and source scaffold rehearsal."""
from pathlib import Path
import tempfile
import subprocess
from reverseforge.layout_review import compare
from reverseforge.modding import godot_scaffold,unity_scaffold,unreal_scaffold
from reverseforge.sdk_review import review

with tempfile.TemporaryDirectory() as t:
    p=Path(t);a=p/"target.o";b=p/"same.o";c=p/"different.o"
    subprocess.run(["cc","-g","-O0","-c","examples/layout.c","-o",str(a)],check=True,timeout=20)
    src=Path("examples/layout.c").read_text()
    source=p/"different.c";source.write_text(src.replace("uint8_t rank;\n    uint32_t score;","uint32_t score;\n    uint8_t rank;"))
    subprocess.run(["cc","-g","-O0","-c","examples/layout.c","-o",str(b)],check=True,timeout=20)
    subprocess.run(["cc","-g","-O0","-c",str(source),"-o",str(c)],check=True,timeout=20)
    good=compare(a,b,"ForgeStats","ForgeStats",authorized=True)
    bad=compare(a,c,"ForgeStats","ForgeStats",authorized=True)
    assert good["status"]=="observed_layout_match",good
    assert bad["status"]=="layout_mismatch",bad
    print("DWARF_MATCH",len(good["matches"]),"DWARF_MISMATCH",bad["differences"])
    for f in (godot_scaffold,unity_scaffold,unreal_scaffold):
        d=p/f.__name__;f(d,"sample",authorized=True)
        r=review(d,authorized=True,rehearse=True)
        assert r["status"]=="rehearsal_passed",r
        print("SDK_REHEARSAL",r["kind"],r["rehearsal"])
print("Original fixtures only; no game binary or engine executed")
