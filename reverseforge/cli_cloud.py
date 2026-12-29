"""Commands for a temporary worker in the owner's Google Cloud project. See docs/CLOUD.md."""
import json
import sys
from pathlib import Path

COMMANDS=("cloud-check","cloud-plan","cloud-create","cloud-status","cloud-log","cloud-remove","cloud-limit")

def register(sub):
    from . import cloud
    for name,text in (("cloud-plan","Show the exact resources, the estimate and a code for approval; creates nothing"),("cloud-create","Create what an approved plan lists, with the installed gcloud")):
        p=sub.add_parser(name,help=text);p.add_argument("root",type=Path);p.add_argument("--cloud-project",required=True);p.add_argument("--machine",choices=tuple(cloud.HOUR),default="e2-standard-2");p.add_argument("--hours",type=int,default=2,help="Google deletes the machine after this time, 1 to 12 (default 2)");p.add_argument("--disk",type=int,default=30,metavar="GB");p.add_argument("--zone",default="us-central1-a");p.add_argument("--commit",help="Commit of this engine on GitHub; without it, the main branch is asked")
        if name=="cloud-create":p.add_argument("--approve",metavar="CODE",required=True);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("cloud-check",help="What a cloud worker still needs, and which waiting tasks it could do; changes nothing");p.add_argument("root",type=Path);p.add_argument("--cloud-project");p.add_argument("--machine",choices=tuple(cloud.HOUR),default="e2-standard-2");p.add_argument("--online",action="store_true",help="Also ask Google Cloud and GitHub")
    p=sub.add_parser("cloud-status",help="Machine of a project, running time and estimated cost");p.add_argument("root",type=Path);p.add_argument("--online",action="store_true",help="Ask Google Cloud for the state now")
    p=sub.add_parser("cloud-log",help="The newest boot messages of the machine");p.add_argument("root",type=Path)
    p=sub.add_parser("cloud-remove",help="Show, and after approval remove, everything that was created for a project");p.add_argument("root",type=Path);p.add_argument("--approve",metavar="CODE");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("cloud-limit",help="Show or set the most that this engine may plan in total, by estimate");p.add_argument("--usd",type=float)

def run(args,parser):
    from . import cloud
    log=lambda m:print(m,file=sys.stderr,flush=True)
    try:
        c=args.command;bad=False
        if c in ("cloud-plan","cloud-create"):
            want={"cloud":args.cloud_project,"commit":args.commit or cloud.newest(),"machine":args.machine,"hours":args.hours,"disk":args.disk,"zone":args.zone}
            if c=="cloud-plan":r=cloud.plan(args.root,**want);bad=bool(r["problems"])
            else:r=cloud.create(args.root,want,args.approve,authorized=args.authorized,log=log)
        elif c=="cloud-check":r=cloud.ready(args.root,args.cloud_project,args.machine,ask=args.online);r.pop("prices");bad=any(x["state"]=="missing" for x in r["checks"])
        elif c=="cloud-status":r=cloud.status(args.root,online=args.online)
        elif c=="cloud-log":r=cloud.console(args.root)
        elif c=="cloud-remove":r=cloud.remove(args.root,args.approve,authorized=args.authorized,log=log);bad=r["status"]=="incomplete"
        else:r=cloud.usage() if args.usd is None else cloud.limit(args.usd)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 1 if bad else 0
    except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
