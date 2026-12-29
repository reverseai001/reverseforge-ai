import sys,importlib.util,json
sys.path.insert(0,"/home/user/reverseforge-ai")
s=importlib.util.spec_from_file_location("b","/home/user/reverseforge-ai/scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
from pathlib import Path
def get(n,bd,tag=None,eng=None):
    w=Path(sys.path[0] and "/tmp/claude-0/s/833650508693/scratchpad/engine/bench");t,f=b.build(w,n,bd,tag);run=t.parent.parent/("run-"+(eng or b.engine()));return b.truth(f,"compiler" in b.PLAN["builds"][bd]),b.rows_of(run),run
