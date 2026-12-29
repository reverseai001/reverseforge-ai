"""Commands behind ReverseForge Studio. What the window can do is also possible here."""
import json
import time
from pathlib import Path

COMMANDS=("studio-engine","studio-projects","monitor","notices","artifact-import","file-remove","result-export")

def register(sub):
    sub.add_parser("studio-engine",help="Answer the Studio on standard input and output; started by the window")
    p=sub.add_parser("studio-projects",help="List the projects that the Studio knows, or change that list");g=p.add_mutually_exclusive_group();g.add_argument("--open",type=Path,metavar="FOLDER");g.add_argument("--forget",metavar="PROJECT_ID",help="Files stay")
    p=sub.add_parser("notices",help="List what ended in all projects, newest first, or change that list only");g=p.add_mutually_exclusive_group();g.add_argument("--read",action="store_true",help="Mark all as read");g.add_argument("--clear",action="store_true",help="Empty the list; jobs and results stay")
    sub.add_parser("monitor",help="Show the load of CPU, memory, disk and NVIDIA GPU now")
    p=sub.add_parser("artifact-import",help="Copy a file into inputs/ of a project and record it by hash");p.add_argument("root",type=Path);p.add_argument("file",type=Path);p.add_argument("--origin",help="Where the file came from");p.add_argument("--sensitivity",choices=("private","shareable"),default="private");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("file-remove",help="Remove imported copies, whole results or single textures of a result from a project. The first call only shows the exact list");p.add_argument("root",type=Path);p.add_argument("--id",action="append",default=[],metavar="A-...");p.add_argument("--result",action="append",default=[],metavar="J-...");p.add_argument("--texture",action="append",default=[],metavar="J-.../OUTPUT",help="One texture of a result, as texture-versions or texture-set files name it");p.add_argument("--approve",metavar="CODE");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("result-export",help="Copy files of a finished result into a folder outside of the project; nothing there is replaced");p.add_argument("root",type=Path);p.add_argument("job");p.add_argument("folder",type=Path);p.add_argument("--file",action="append",help="Path as recorded in the result; all files without this option");p.add_argument("--authorized",action="store_true")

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
        elif c=="notices":
            from .notices import Notices
            n=Notices();out=n.read() if args.read else n.remove() if args.clear else n.list()
        elif c=="monitor":
            from .monitor import Monitor
            m=Monitor();time.sleep(0.5);out=m.sample()
        elif c=="file-remove":
            from . import filecare
            some=[dict(zip(("job","output"),x.split("/",1))) for x in args.texture]
            out=filecare.remove(args.root,args.id,args.result,pictures=some,approve=args.approve,authorized=args.authorized) if args.approve else filecare.plan(args.root,args.id,args.result,some)
        elif c=="result-export":
            from . import filecare
            names=args.file or [f["path"] for f in filecare.outputs(args.root,args.job)]
            if not names:raise ValueError("This job has no result here")
            out={"files":[filecare.export(args.root,args.job,n,args.folder.absolute(),authorized=args.authorized) for n in names]}
        else:
            from . import artifacts
            out=artifacts.bring(args.root,args.file,authorized=args.authorized,sensitivity=args.sensitivity,origin=args.origin)
        print(json.dumps(out,indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError) as e:parser.exit(2,f"error: {e}\n")
