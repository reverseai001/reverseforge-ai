"""Commands that say what a task needs on this computer, and get it after an approval. See docs/FERRAMENTAS.md."""
import json
import sys
from pathlib import Path

COMMANDS=("tools-needs","tools-install","tools-check","tools-environments","tools-use","tools-list","tools-try")

def register(sub):
    from .needs import TASKS
    for name,text in (("tools-needs","Show what a task needs, what is there, sizes and a code for approval; changes nothing"),("tools-install","Get what an approved plan lists, then check it"),("tools-check","Start or read every part of a task once")):
        p=sub.add_parser(name,help=text);p.add_argument("task",choices=tuple(TASKS));p.add_argument("--device",choices=("gpu","cpu"),help="For AI: where it calculates; without it, the GPU if there is one")
        if name=="tools-install":p.add_argument("--approve",metavar="CODE",required=True);p.add_argument("--authorized",action="store_true")
    sub.add_parser("tools-environments",help="Python environments in the folder of ReverseForge, with their packages")
    p=sub.add_parser("tools-list",help="Every outside tool: what this engine does with it, license, version and the newest proof that it works here");p.add_argument("--root",type=Path,action="append",default=[],help="Also look at the finished jobs of this project")
    from .registry import ROWS
    p=sub.add_parser("tools-try",help="Start one tool on a small program of our own and keep the result");p.add_argument("tool",choices=tuple(ROWS));p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("tools-use",help="Work with a Python environment that is already there; it is checked and not changed");g=p.add_mutually_exclusive_group(required=True);g.add_argument("folder",type=Path,nargs="?");g.add_argument("--default",action="store_true",help="Back to the environment of the setup");p.add_argument("--authorized",action="store_true")

def run(args,parser):
    from . import needs,registry
    log=lambda m:print(m,file=sys.stderr,flush=True)
    try:
        c=args.command;bad=False
        if c=="tools-needs":r=needs.plan(args.task,needs.facts(),device=args.device);bad=not r["ready"]
        elif c=="tools-install":r=needs.install(args.task,device=args.device,approve=args.approve,authorized=args.authorized,log=log);bad=r["status"]=="failed"
        elif c=="tools-check":caps=needs.facts();r=needs.check(args.task,caps,needs.plan(args.task,caps,device=args.device));bad=not r["ok"]
        elif c=="tools-environments":r={"environments":needs.environments()}
        elif c=="tools-list":r=registry.look(needs.facts(),[(str(p),p) for p in args.root])
        elif c=="tools-try":r=registry.check(args.tool,needs.facts(),authorized=args.authorized);bad=not r["ok"]
        else:r=needs.use(None if args.default else args.folder,authorized=args.authorized)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 1 if bad else 0
    except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
