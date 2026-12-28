"""Commands behind ReverseForge Studio. What the window can do is also possible here."""
import json
import time
from pathlib import Path

COMMANDS=("studio-engine","studio-projects","monitor","artifact-import")

def register(sub):
    sub.add_parser("studio-engine",help="Answer the Studio on standard input and output; started by the window")
    p=sub.add_parser("studio-projects",help="List the projects that the Studio knows, or change that list");g=p.add_mutually_exclusive_group();g.add_argument("--open",type=Path,metavar="FOLDER");g.add_argument("--forget",metavar="PROJECT_ID",help="Files stay")
    sub.add_parser("monitor",help="Show the load of CPU, memory, disk and NVIDIA GPU now")
    p=sub.add_parser("artifact-import",help="Copy a file into inputs/ of a project and record it by hash");p.add_argument("root",type=Path);p.add_argument("file",type=Path);p.add_argument("--origin",help="Where the file came from");p.add_argument("--sensitivity",choices=("private","shareable"),default="private");p.add_argument("--authorized",action="store_true")

def run(args,parser):
    try:
        c=args.command
        if c=="studio-engine":
            from . import studio
            return studio.main([])
        if c=="studio-projects":
            from . import studio
            r=studio.Register()
            if args.open:r.add(args.open)
            if args.forget:r.forget(args.forget)
            out={"projects":r.rows()}
        elif c=="monitor":
            from .monitor import Monitor
            m=Monitor();time.sleep(0.5);out=m.sample()
        else:
            from . import artifacts
            out=artifacts.bring(args.root,args.file,authorized=args.authorized,sensitivity=args.sensitivity,origin=args.origin)
        print(json.dumps(out,indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError) as e:parser.exit(2,f"error: {e}\n")
