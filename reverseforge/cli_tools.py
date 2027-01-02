"""Commands that say what a task needs on this computer, and get it after an approval. See docs/FERRAMENTAS.md."""
import json
import sys
from pathlib import Path

COMMANDS=("tools-needs","tools-install","tools-check","tools-environments","tools-use","tools-list","tools-try","tools-installed","tools-remove","tools-place","tools-align","doctor")

def register(sub):
    from .needs import PARTS,SHOWN,TASKS
    for name,text in (("tools-needs","Show what a task needs, what is there, sizes and a code for approval; changes nothing"),("tools-install","Get what an approved plan lists, then check it"),("tools-check","Start or read every part of a task once")):
        p=sub.add_parser(name,help=text);p.add_argument("task",choices=tuple(TASKS),nargs="?" if name!="tools-check" else None);p.add_argument("--device",choices=("gpu","cpu"),help="For AI: where it calculates; without it, the GPU if there is one")
        if name!="tools-check":p.add_argument("--parts",nargs="+",choices=tuple(PARTS),metavar="TOOL",help="These tools instead of a task");p.add_argument("--again",action="store_true",help="With --parts: get them once more, to repair or renew")
        if name=="tools-install":p.add_argument("--approve",metavar="CODE",required=True);p.add_argument("--authorized",action="store_true")
    sub.add_parser("tools-environments",help="Python environments in the folder of ReverseForge, with their packages")
    p=sub.add_parser("tools-list",help="Every outside tool: what this engine does with it, license, version and the newest proof that it works here");p.add_argument("--root",type=Path,action="append",default=[],help="Also look at the finished jobs of this project")
    from .registry import ROWS
    p=sub.add_parser("tools-try",help="Start one tool on a small program of our own and keep the result");p.add_argument("tool",choices=tuple(ROWS));p.add_argument("--authorized",action="store_true")
    sub.add_parser("tools-installed",help="What this program itself installed on this computer, with sizes")
    p=sub.add_parser("tools-remove",help="Take away tools that this program installed. Without --approve it only shows the list and its code");p.add_argument("ids",nargs="+",choices=(*PARTS,"venv","downloads"),metavar="TOOL");p.add_argument("--approve",metavar="CODE");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("tools-place",help="Use a tool that is already on this computer in a folder of its own; it is not copied or changed");p.add_argument("tool",choices=tuple(SHOWN));p.add_argument("folder",type=Path,nargs="?",help="Without it, the tool is forgotten again");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("tools-use",help="Work with a Python environment that is already there; it is checked and not changed");g=p.add_mutually_exclusive_group(required=True);g.add_argument("folder",type=Path,nargs="?");g.add_argument("--default",action="store_true",help="Back to the environment of the setup");p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("tools-align",help="Compare the Python environments with the one of the worker, and add the small packages that it lacks (etcpak and so on) after an approval. PyTorch and models are never fetched or copied");p.add_argument("--also",type=Path,nargs="+",metavar="FOLDER",help="Environments in other places too, for example the one of a lab");p.add_argument("--approve",metavar="CODE");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("doctor",help="Everything that textures need on this computer, really tried: environments, card, CUDA, DDS formats, models, and what a worker would take. Ends with 1 if something is wrong");p.add_argument("--device",choices=("gpu","cpu"),help="Without it, the card if there is one");p.add_argument("--infer",nargs="*",metavar="ID",help="Also a small picture through these models, or through the four of the profile");p.add_argument("--also",type=Path,nargs="+",metavar="FOLDER",help="Compare these environments too");p.add_argument("--out",type=Path,help="Write the answer to this new file too")

def run(args,parser):
    from . import needs,registry
    log=lambda m:print(m,file=sys.stderr,flush=True)
    try:
        c=args.command;bad=False
        if c=="tools-needs":r=needs.plan(args.task,needs.facts(),device=args.device,parts=args.parts,again=args.again);bad=not r["ready"]
        elif c=="tools-install":r=needs.install(args.task,device=args.device,parts=args.parts,again=args.again,approve=args.approve,authorized=args.authorized,log=log);bad=r["status"]=="failed"
        elif c=="tools-check":caps=needs.facts();r=needs.check(args.task,caps,needs.plan(args.task,caps,device=args.device));bad=not r["ok"]
        elif c=="tools-installed":r=needs.installed()
        elif c=="tools-remove":r=needs.remove(args.ids,approve=args.approve,authorized=args.authorized,log=log) if args.approve else needs.remove_plan(args.ids,needs.facts());bad=r.get("status")=="failed"
        elif c=="tools-place":r=needs.show(args.tool,args.folder,authorized=args.authorized)
        elif c=="tools-environments":r={"environments":needs.environments()}
        elif c=="tools-list":r=registry.look(needs.facts(),[(str(p),p) for p in args.root])
        elif c=="tools-try":r=registry.check(args.tool,needs.facts(),authorized=args.authorized);bad=not r["ok"]
        elif c in ("tools-align","doctor"):
            from . import doctor
            r=doctor.main(args);bad=c=="doctor" and not r["ready"]
            if c=="doctor" and args.out:
                with args.out.open("x",encoding="utf-8",newline="\n") as f:f.write(json.dumps(r,indent=1,ensure_ascii=False)+"\n")
        else:r=needs.use(None if args.default else args.folder,authorized=args.authorized)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 1 if bad else 0
    except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
