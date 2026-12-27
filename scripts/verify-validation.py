"""Real Docker compile/link of original test fixtures; no candidate execution."""
import sys
from pathlib import Path
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tests"))
from test_v15 import make_session
from reverseforge.validation import build,revision
with tempfile.TemporaryDirectory() as td:
    path=Path(td)
    for label,source,expected in [
            ("good","int main(void){return 0;}","linked"),
            ("bad","extern int missing(void); int main(void){return missing();}","build_failed")]:
        base=path/label;base.mkdir()
        root=make_session(base,source)
        r=build(root,"gpt","gcc:14",base/"build.json",authorized=True)
        print(label,r["status"],r["image_id"],r["diagnostics"][:2000])
        assert r["status"]==expected
        if label=="bad":
            assert "undefined reference" in r["diagnostics"]
            d=revision(root,"gpt",base/"build.json",base/"revision",authorized=True)
            assert d["round"]==1
print("Original fixture compilation and revision receipt verified; no executable run")
