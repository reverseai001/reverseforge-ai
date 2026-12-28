"""Commands for desktop programs and for private artifact storage."""
import json
from pathlib import Path

COMMANDS=("desktop-route","desktop-cases-split","desktop-spec-init","desktop-spec-check","desktop-brief","desktop-verify","desktop-tasks","artifact-add","artifact-list","transfer-plan","transfer-run","transfer-fetch")
_GOOD=("supported","partly_supported","ready","written","all_met","added","unchanged","ok","listed","planned","complete","paused","restored")

def register(sub):
    def add(name,help_text,*paths,authorized=True,cases=False,packets=False):
        p=sub.add_parser(name,help=help_text)
        for x in paths:p.add_argument(x,type=Path)
        if packets:p.add_argument("--packet",type=Path,action="append",required=True,help="Evidence packet or context pack; repeatable")
        if cases:p.add_argument("--examples",type=Path,required=cases=="yes");p.add_argument("--held-out",type=Path,required=cases=="yes")
        if authorized:p.add_argument("--authorized",action="store_true")
        return p
    p=add("desktop-route","Explain which adapters fit a program and which tools are missing","target");p.add_argument("--ghidra-home",type=Path)
    p=add("desktop-cases-split","Divide imported results into examples and held-out cases","source",cases="yes");p.add_argument("--percent",type=int,default=40,help="Share of held-out cases")
    p=add("desktop-spec-init","Write an empty specification tied to evidence packets and case files",cases="yes",packets=True);p.add_argument("--out",type=Path,required=True)
    add("desktop-spec-check","Check a specification against its evidence","spec",authorized=False,cases="optional",packets=True)
    p=add("desktop-brief","Write the folder for whoever writes the new program, without decompiled code","spec",cases="yes",packets=True);p.add_argument("--out",type=Path,required=True)
    p=add("desktop-verify","Compile a new program in a container and compare it with the imported results","spec","source",cases="yes",packets=True);p.add_argument("--image",required=True,help="Local image with gcc, sh and cat");p.add_argument("--out",type=Path,required=True);p.add_argument("--repeats",type=int,default=2);p.add_argument("--timeout",type=int,default=10)
    p.add_argument("--allow-execution",action="store_true",help="Confirms that you reviewed the source and that this machine is a disposable VM")
    add("desktop-tasks","Add the desktop steps to a private project ledger","root")
    p=add("artifact-add","Record a file of a private project by hash","root","path");p.add_argument("--origin",required=True,help="Where the file came from");p.add_argument("--kind",choices=("original","derived"),default="original");p.add_argument("--sensitivity",choices=("private","shareable"),default="private");p.add_argument("--keep-until",metavar="YYYY-MM-DD")
    p=add("artifact-list","List recorded files","root",authorized=False);p.add_argument("--verify",action="store_true",help="Read and hash every file")
    p=add("transfer-plan","Plan a copy to a private folder or to the connected Google Drive (gdrive:), with size and cost","root","destination");p.add_argument("--id",dest="ids",action="append",required=True);p.add_argument("--max-bytes",type=int,default=10*1024**3)
    p=add("transfer-run","Carry out or continue a transfer plan","root","plan");p.add_argument("--max-parts",type=int,help="Pause after this many 8 MiB parts")
    p=add("transfer-fetch","Copy one stored file back into the project from a folder or gdrive:","root","store");p.add_argument("--id",required=True);p.add_argument("--out",type=Path,help="New path below inputs/ or runs/ (default: the managed cache in runs/cache/)");p.add_argument("--max-parts",type=int,help="Pause after this many 8 MiB parts")

def tasks(root,*,authorized):
    """The steps as ledger tasks, each waiting for the one before."""
    if not authorized:raise ValueError("Explicit authorization required")
    from .projects import change,status
    steps=(("desktop-route","Check the authorized program with desktop-route"),("desktop-evidence","Decompile it, import the run and write context packs for each question"),("desktop-oracle","Record results of the original program in a separate VM, import them and hold out some cases"),("desktop-spec","Write the functional specification and the brief"),("desktop-program","Write the new program from the brief only"),("desktop-verify","Compare the new program with examples and held-out cases"))
    s=status(root)
    if {n for n,_ in steps}&{t["id"] for t in s["tasks"]}:raise ValueError("This project already has desktop tasks")
    before=()
    for name,note in steps:s=change(root,s["project_id"],s["revision"],name,"add","human",note,priority=2,depends=before);before=(name,)
    return {"status":"added","project_id":s["project_id"],"revision":s["revision"],"tasks":[n for n,_ in steps]}

def run(args,parser):
    from . import artifacts as a,desktop_route,desktop_spec as s
    try:
        c=args.command
        if c=="desktop-route":r=desktop_route.route(args.target,authorized=args.authorized,ghidra_home=args.ghidra_home)
        elif c=="desktop-cases-split":r=s.split(args.source,args.examples,args.held_out,authorized=args.authorized,percent=args.percent)
        elif c=="desktop-spec-init":r=s.template(args.packet,args.examples,args.held_out,args.out,authorized=args.authorized)
        elif c=="desktop-spec-check":r=s.check(args.spec,args.packet,args.examples,args.held_out)
        elif c=="desktop-brief":r=s.brief(args.spec,args.packet,args.examples,args.held_out,args.out,authorized=args.authorized)
        elif c=="desktop-verify":
            from .desktop_verify import verify
            r=verify(args.spec,args.packet,args.examples,args.held_out,args.source,args.image,args.out,authorized=args.authorized,allow_execution=args.allow_execution,repeats=args.repeats,timeout=args.timeout);r={k:r[k] for k in ("status","report_id","counts","shared_code","diagnostics","scope")}
        elif c=="desktop-tasks":r=tasks(args.root,authorized=args.authorized)
        elif c=="artifact-add":r=a.add(args.root,args.path,authorized=args.authorized,kind=args.kind,origin=args.origin,sensitivity=args.sensitivity,keep_until=args.keep_until)
        elif c=="artifact-list":r=a.overview(args.root,verify=args.verify)
        elif c=="transfer-plan":r=a.plan(args.root,args.destination,args.ids,authorized=args.authorized,max_bytes=args.max_bytes)
        elif c=="transfer-run":r=a.run(args.root,args.plan,authorized=args.authorized,max_parts=args.max_parts)
        else:r=a.fetch(args.root,args.store,args.id,args.out,authorized=args.authorized,max_parts=args.max_parts)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0 if r["status"] in _GOOD else 1
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
