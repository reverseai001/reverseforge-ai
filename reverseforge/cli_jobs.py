"""Commands for jobs, workers and the capabilities of this computer."""
import json
import sys
from pathlib import Path

COMMANDS=("tools-for","capabilities","job-submit","job-list","job-show","job-route","job-cancel","job-retry","job-fetch","worker-run","project-mode","project-overview","job-start","work-here","results-save","results-restore")

SHARED="Use the queue in the connected Google Drive, which workers on several computers share"

def _depth(root,kind,ids,params):
    """A depth becomes the job that reads this program so."""
    from . import readers
    if kind not in readers.DEPTHS:return kind,params
    from .artifacts import _inside,_load
    from .identify import identify
    rows=[r for r in _load(root)["items"] if r["id"] in ids]
    if len(rows)!=1 or len(ids)!=1 or params:raise ValueError("A depth reads one recorded program and takes no other options")
    return readers.plan(kind,identify(_inside(root,rows[0]["path"])[1]))[:2]
def register(sub):
    p=sub.add_parser("tools-for",help="Which tools fit a wish in your own words, for which files, and why; starts nothing");p.add_argument("root",type=Path);p.add_argument("goal");p.add_argument("--file",action="append",metavar="ID",help="Only these files of the project")
    p=sub.add_parser("capabilities",help="Show system, memory, disk, tools and GPU of this computer");p.add_argument("--probe-gpu",action="store_true",help="Also calculate on the GPU with PyTorch")
    p=sub.add_parser("job-submit",help="Queue a job for recorded artifacts of a private project");p.add_argument("root",type=Path);p.add_argument("type",help="A type of job, or how deep to read one program: quick, targeted, deep, complete")
    p.add_argument("--id",dest="ids",action="append",required=True,help="Artifact ID; repeatable");p.add_argument("--param",action="append",default=[],metavar="NAME=VALUE");p.add_argument("--mode",choices=("cloud","local","hybrid"),default="local",help="Which workers may take it (default local)")
    p.add_argument("--share-private",action="store_true",help="Allow cloud workers to read artifacts marked private");p.add_argument("--seconds",type=int);p.add_argument("--output-bytes",type=int);p.add_argument("--attempts",type=int);p.add_argument("--priority",type=int,default=3)
    p.add_argument("--dry-run",action="store_true",help="Show the job and which workers could take it; queue nothing");p.add_argument("--shared",action="store_true",help=SHARED);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("job-list",help="List jobs and known workers");p.add_argument("root",type=Path);p.add_argument("--shared",action="store_true",help=SHARED);p.add_argument("--state",choices=("queued","running","done","failed","cancelled"))
    for name,text in (("job-show","Show one job with its events and the end of its log"),("job-route","Explain which workers can take a job"),("job-cancel","Cancel a job"),("job-retry","Queue a failed or cancelled job again; it continues from its checkpoint")):
        p=sub.add_parser(name,help=text);p.add_argument("root",type=Path);p.add_argument("job")
        p.add_argument("--shared",action="store_true",help=SHARED)
    p=sub.add_parser("job-fetch",help="Bring the result of a finished job from the shared queue into this project");p.add_argument("root",type=Path);p.add_argument("job")
    p=sub.add_parser("worker-run",help="Run queued jobs here until none is left that fits");p.add_argument("root",type=Path);p.add_argument("--location",choices=("local","cloud"),required=True);p.add_argument("--max-jobs",type=int);p.add_argument("--idle-seconds",type=int,default=0,help="Wait this long for new jobs before ending")
    p.add_argument("--keep-free",type=int,default=5*1024**3,metavar="BYTES",help="Disk space that jobs must leave free (default 5 GiB)");p.add_argument("--probe-gpu",action="store_true");p.add_argument("--shared",action="store_true",help=SHARED);p.add_argument("--project",help="With --shared: rebuild this project first if the folder does not exist");p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("project-mode",help="Show or change where the jobs of a project run and where results are kept");p.add_argument("root",type=Path);p.add_argument("--mode",choices=("cloud","local","hybrid"));p.add_argument("--store",help="gdrive:, the full path of a private folder, or none");p.add_argument("--storage",choices=("local-only","manual","sync-keep-local"),help="local-only: nothing goes to Google Drive (default). manual: only files that you approved. sync-keep-local: finished results are copied by themselves and stay here too");p.add_argument("--cache-bytes",type=int,help="Disk budget for fetched files and results. When it is full, work pauses; nothing is removed")
    g=p.add_mutually_exclusive_group();g.add_argument("--share-private",dest="share",action="store_true",default=None,help="Allow cloud workers to read private files");g.add_argument("--keep-private",dest="share",action="store_false")
    p=sub.add_parser("project-overview",help="Mode, files, jobs, results and cache of a project");p.add_argument("root",type=Path);p.add_argument("--online",action="store_true",help="Also ask Google Drive for shared jobs and workers")
    p=sub.add_parser("job-start",help="Queue a job where the mode of the project says");p.add_argument("root",type=Path);p.add_argument("type");p.add_argument("--id",dest="ids",action="append",required=True);p.add_argument("--param",action="append",default=[],metavar="NAME=VALUE");p.add_argument("--priority",type=int,default=3);p.add_argument("--authorized",action="store_true",help="Confirms the job itself");p.add_argument("--approve",metavar="CODE",help="Send the files that the first call listed, for a job on cloud workers")
    p=sub.add_parser("work-here",help="Run the jobs that this computer may do in the mode of the project, and record the results");p.add_argument("root",type=Path);p.add_argument("--idle-seconds",type=int,default=0);p.add_argument("--max-jobs",type=int);p.add_argument("--keep-free",type=int,default=5*1024**3,metavar="BYTES");p.add_argument("--probe-gpu",action="store_true");p.add_argument("--follow-stdin",action="store_true",help="Stop when standard input is closed; for programs that start a worker");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("results-save",help="Copy finished results to the store of the project; shows the list first");p.add_argument("root",type=Path);p.add_argument("--fetch",action="store_true",help="First bring results of shared jobs here");p.add_argument("--approve",metavar="CODE",help="Copy the files that the first call listed");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("results-restore",help="Bring back files of a result that a cleanup removed");p.add_argument("root",type=Path);p.add_argument("job");p.add_argument("--authorized",action="store_true")

def _params(rows):
    out={}
    for r in rows:
        k,sep,v=r.partition("=")
        if not sep or not k or k in out:raise ValueError("Write parameters as NAME=VALUE, each once")
        out[k]=[x.strip().lower().removeprefix("0x") for x in v.split(",")] if k=="functions" else int(v) if v.isascii() and v.isdigit() else v  # an address such as 401000 is no number
    return out

def run(args,parser):
    from . import diagnostics
    if args.command not in ("worker-run","work-here"):return _run(args,parser)
    diagnostics.begin("worker");code=1
    try:code=_run(args,parser);return code
    except SystemExit as e:code=e.code;raise
    finally:diagnostics.end(code)
def _run(args,parser):
    from . import capabilities,jobs,usage,worker
    try:
        c=args.command;bad=False
        def queue():
            if c=="job-fetch" or args.shared:
                from .shared import SharedQueue
                return SharedQueue(args.root)
            return jobs.Queue(args.root)
        if c in ("project-mode","project-overview","job-start","work-here","results-save","results-restore"):
            from . import flow
            if c=="project-mode":
                change={k:v for k,v in (("mode",args.mode),("storage",args.storage),("store",args.store),("cache_bytes",args.cache_bytes),("share_private",args.share)) if v is not None}
                if change.get("store")=="none":change["store"]=None
                r=flow.configure(args.root,**change) if change else flow.settings(args.root)
            elif c=="project-overview":r=flow.overview(args.root,online=args.online)
            elif c=="job-start":r=flow.start(args.root,args.type,args.ids,params=_params(args.param),priority=args.priority,approve=args.approve,authorized=args.authorized)
            elif c=="work-here":r=flow.here(args.root,authorized=args.authorized,idle_seconds=args.idle_seconds,max_jobs=args.max_jobs,keep_free=args.keep_free,probe=args.probe_gpu,follow_stdin=args.follow_stdin,log=lambda m:print(m,file=sys.stderr,flush=True));bad=r["status"]!="ok"
            elif c=="results-save":
                log=lambda m:print(m,file=sys.stderr,flush=True);got=flow.collect(args.root,authorized=args.authorized,log=log) if args.fetch else None
                r=flow.send(args.root,approve=args.approve,authorized=args.authorized,log=log);bad=r["status"]=="incomplete" or bool(got and got["status"]=="incomplete")
                if got:r["fetched"]=got["fetched"];r["problems"]=got["problems"]+[x for x in r["problems"] if x not in got["problems"]]
            else:r=flow.restore(args.root,args.job,authorized=args.authorized)
        elif c=="tools-for":
            from . import choice
            r=choice.look(args.root,args.goal,files=args.file,caps=capabilities.discover(args.root))
        elif c=="capabilities":r=capabilities.discover(probe=args.probe_gpu)
        elif c=="job-submit":
            if not args.authorized:raise ValueError("Explicit authorization required")
            limits={k:v for k,v in (("seconds",args.seconds),("output_bytes",args.output_bytes),("attempts",args.attempts)) if v is not None}
            kind,params=_depth(args.root,args.type,args.ids,_params(args.param))
            spec=jobs.describe(args.root,kind,args.ids,params=params,mode=args.mode,limits=limits,share_private=args.share_private)
            r={"status":"planned","job":spec,"route":jobs.route(args.root,spec)} if args.dry_run else queue().submit(spec,priority=args.priority)
        elif c=="job-list" and args.shared:q=queue();r={"jobs":q.list(args.state),"workers":[{**{k:w[k] for k in ("id","location","on")},"os":w["caps"]["os"],"tools":w["caps"]["tools"]} for w in q.workers()]}
        elif c=="job-show" and args.shared:r=queue().show(args.job)
        elif c=="job-fetch":r=queue().fetch(args.job)
        elif c=="job-list":q=jobs.Queue(args.root);r={"jobs":q.list(args.state),"workers":[{"id":w["id"],"location":w["location"],"os":w["caps"]["os"],"tools":w["caps"]["tools"]} for w in q.workers()]}
        elif c=="job-show":
            q=jobs.Queue(args.root);r=q.show(args.job);r["usage"]=usage.of(q.root,args.job);log=jobs.folder(q.root,args.job)/"log.txt"
            if log.is_file():
                with log.open("rb") as f:f.seek(max(0,log.stat().st_size-4096));r["log_end"]=f.read().decode(errors="replace")
            if r["state"]=="done":
                try:r["result"]={k:v for k,v in worker.check_result(q.root,args.job,r["spec"]).items() if k in ("files","bytes","seconds","location")}
                except (ValueError,OSError) as e:r["result"]=None;r["result_problem"]=f"{e}. Files that cache-clean removed can be fetched again";bad=True
        elif c=="job-route":q=queue();r=jobs.route(args.root,q.show(args.job)["spec"],q)
        elif c=="job-cancel":r={"job_id":args.job,"state":queue().cancel(args.job)}
        elif c=="job-retry":r={"job_id":args.job,"state":queue().retry(args.job)}
        else:
            if args.project and not args.shared:raise ValueError("--project needs --shared")
            if args.shared and not args.root.exists():
                from .shared import rebuild
                print(json.dumps(rebuild(args.root,args.project,authorized=args.authorized)))
            r=worker.work(args.root,queue=queue() if args.shared else None,location=args.location,authorized=args.authorized,max_jobs=args.max_jobs,idle_seconds=args.idle_seconds,probe=args.probe_gpu,keep_free=args.keep_free);bad=r["status"]!="ok"
        print(json.dumps(r,indent=2,ensure_ascii=False));return 1 if bad else 0
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
