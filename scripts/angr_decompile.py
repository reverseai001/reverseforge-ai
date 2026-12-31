"""Pseudo-C of chosen functions with angr (BSD-2-Clause), for scripts/bench-decompile.py. Runs in a Python that has angr, which this engine does not need.
Usage: angr_decompile.py PROGRAM STARTS.json OUT.json --base HEX [--each SECONDS]. Every start is given; the program is only read, never run."""
import argparse
import json
import logging
import resource
import signal
import time

logging.disable(logging.CRITICAL)
import angr
from angr.analyses.decompiler.decompilation_options import get_structurer_option  # noqa: F401  fails early with a version that has no decompiler

class Late(BaseException):pass
def _late(*_):raise Late()
def main():
    p=argparse.ArgumentParser();p.add_argument("program");p.add_argument("starts");p.add_argument("out");p.add_argument("--base",type=lambda v:int(v,16),required=True);p.add_argument("--each",type=int,default=60);a=p.parse_args()
    signal.signal(signal.SIGALRM,_late);at=time.time();starts=[a.base+x for x in json.load(open(a.starts))]
    prj=angr.Project(a.program,auto_load_libs=False,main_opts={"base_addr":a.base});cfg=prj.analyses.CFGFast(normalize=True,function_starts=starts,data_references=True);found=time.time()-at
    prj.analyses.CompleteCallingConventions(recover_variables=True,analyze_callsites=True);called=time.time()-at-found;code={};why={}
    for x in starts:
        f=prj.kb.functions.get_by_addr(x) if prj.kb.functions.contains_addr(x) else None
        if f is None:why[x]="no function";continue
        signal.alarm(a.each)
        try:
            d=prj.analyses.Decompiler(f,cfg=cfg.model)
            if d.codegen is not None and d.codegen.text:code[x-a.base]=d.codegen.text
            else:why[x]="no code"
        except Late:why[x]="time"
        except Exception as e:why[x]=type(e).__name__
        finally:signal.alarm(0)
    json.dump({"code":code,"why":{f"{k-a.base:x}":v for k,v in why.items()},"version":angr.__version__,"seconds":{"functions":round(found,1),"calls":round(called,1),"all":round(time.time()-at,1)},"peak_mib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024},open(a.out,"w"))
if __name__=="__main__":main()
