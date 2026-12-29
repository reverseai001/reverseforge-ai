"""How much text does the Studio send to the agents of a team, for the same task and the same answers?

The agents are the stand-ins of the tests: each version of the engine gets the same answers and the same files, so the
only thing that can differ is what the Studio sends. The size of a message is new input each time, whatever is in the
cache. This counts bytes. It says nothing about the answers of a real model, and nothing about its tokens.

    python scripts/measure-team.py [--engine FOLDER OF ANOTHER VERSION] [--json FILE]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

def module(name,changed=()):
    """A made source file of about 12 KB. changed: numbers of the functions that a round corrected."""
    return f'"""Part {name} of a made program."""\n\n'+"\n".join(f'def {name}_{n}(value, factor={n}):\n    """Step {n} of {name}: scale the value and keep it in its range."""\n    result = value * factor + {n + (1000 if n in changed else 0)}\n    if result > 100000:\n        result = 100000\n    return result\n' for n in range(60))
FILES=[{f"{x}.py":module(x) for x in ("loader","index","report")},{"index.py":module("index",(7,))},{"index.py":module("index",(7,31))}]
PLAN="Plan.\n"+"\n".join(f"{n}. Write and check point {n} of the program, with its limits and what it does when a value is missing or too large." for n in range(1,31))
STEPS="STEP 1: The loader\nCHECK: it loads\nSTEP 2: The index\nAFTER: 1\nCHECK: it finds\n"
CHANGES="index.py: function {}: the constant is wrong.\n\nVERDICT: CHANGES";OK="Nothing wrong found.\nVERDICT: APPROVE"
CASES={ # name: (plan, files of each answer of the builder, answers of the reviewer)
    "one round":(PLAN,FILES[:1],[OK]),
    "three rounds":(PLAN,FILES,[CHANGES.format(7),CHANGES.format(31),OK]),
    "two steps, one with a correction":(STEPS+PLAN,[{"loader.py":module("loader")},{"index.py":module("index")},{"index.py":module("index",(7,))}],[OK,CHANGES.format(7),OK,OK]),
}

def run(engine):
    sys.path[:0]=[str(engine),str(engine/"tests")]
    import test_v465
    out={}
    for name,(plan,files,reviews) in CASES.items():
        class One(test_v465.Flow):
            def runTest(self):
                t=self.task(prove="never",members={"plan":"claude","build":"claude","review":"codex"},mode="assisted",rounds=5);self.writes(*files)
                self.script("claude",plan,*["Done. TEST (not run): no shell"]*len(files));self.script("codex",*reviews)
                sent=[];real=self.s.teams.chats.send
                def look(root,chat,*a,about=None,**kw):
                    r=real(root,chat,*a,about=about,**kw);e=next(e for e in reversed(self.s.chats.show(root,chat)["events"]) if e["kind"]=="user");sent.append((about["phase"],chat,sum(e["sent"][k] for k in ("studio","message","files"))));return r
                self.s.teams.chats.send=look;v=self.go(t)
                while v["state"]=="plan_ready":self.do("plan",t,agree=True);v=self.wait(t) if self.see(t)["state"]=="running" else self.go(t)
                if v["state"]!="ready":raise SystemExit(json.dumps({k:v.get(k) for k in ("state","reason","problem")}))
                rows={}
                for phase,_,n in sent:x=rows.setdefault(phase,[0,0]);x[0]+=1;x[1]+=n
                folder=self.root/"runs/agents"/self.s.teams._load(self.root,t)["chats"]["build"];made=hashlib.sha256(b"".join(p.name.encode()+p.read_bytes() for p in sorted(folder.glob("*.py")))).hexdigest()
                out[name]={"state":v["state"],"files_sha256":made,"answers":len(sent),"bytes":sum(n for *_,n in sent),"phases":rows}
        import unittest
        r=unittest.TestResult();One().run(r)
        if r.errors or r.failures:raise SystemExit((r.errors+r.failures)[0][1])
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__.split("\n")[0]);p.add_argument("--engine",type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument("--json",type=Path);a=p.parse_args();got=run(a.engine.resolve())
    for name,r in got.items():print(f"{name:34}{r['state']:8}{r['answers']:3} answers {r['bytes']:8,} bytes  "+", ".join(f"{k} {n}x {b:,}" for k,(n,b) in r["phases"].items())+"  files "+r["files_sha256"][:8])
    if a.json:a.json.write_text(json.dumps(got,indent=1),encoding="utf-8",newline="\n")
