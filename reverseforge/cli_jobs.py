"""Commands for jobs, workers and the capabilities of this computer."""
import json
from pathlib import Path

COMMANDS=("capabilities","job-submit","job-list","job-show","job-route","job-cancel","job-retry","job-fetch","worker-run")

SHARED="Use the queue in the connected Google Drive, which workers on several computers share"

def register(sub):
    p=sub.add_parser("capabilities",help="Show system, memory, disk, tools and GPU of this computer");p.add_argument("--probe-gpu",action="store_true",help="Also calculate on the GPU with PyTorch")
    p=sub.add_parser("job-submit",help="Queue a job for recorded artifacts of a private project");p.add_argument("root",type=Path);p.add_argument("type")
    p.add_argument("--id",dest="ids",action="append",required=True,help="Artifact ID; repeatable");p.add_argument("--param",action="append",default=[],metavar="NAME=VALUE");p.add_argument("--mode",choices=("cloud","local","hybrid"),default="local",help="Which workers may take it (default local)")
    p.add_argument("--share-private",action="store_true",help="Allow cloud workers to read artifacts marked private");p.add_argument("--seconds",type=int);p.add_argument("--output-bytes",type=int);p.add_argument("--attempts",type=int);p.add_argument("--priority",type=int,default=3)
    p.add_argument("--dry-run",action="store_true",help="Show the job and which workers could take it; queue nothing");p.add_argument("--shared",action="store_true",help=SHARED);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("job-list",help="List jobs and known workers");p.add_argument("root",type=Path);p.add_argument("--shared",action="store_true",help=SHARED);p.add_argument("--state",choices=("queued","running","done","failed","cancelled"))
    for name,text in (("job-show","Show one job with its events and the end of its log"),("job-route","Explain which workers can take a job"),("job-cancel","Cancel a job"),("job-retry","Queue a failed or cancelled job again; it continues from its checkpoint")):
        p=sub.add_parser(name,help=text);p.add_argument("root",type=Path);p.add_argument("job")
        if name!="job-route":p.add_argument("--shared",action="store_true",help=SHARED)
    p=sub.add_parser("job-fetch",help="Bring the result of a finished job from the shared queue into this project");p.add_argument("root",type=Path);p.add_argument("job")
    p=sub.add_parser("worker-run",help="Run queued jobs here until none is left that fits");p.add_argument("root",type=Path);p.add_argument("--location",choices=("local","cloud"),required=True);p.add_argument("--max-jobs",type=int);p.add_argument("--idle-seconds",type=int,default=0,help="Wait this long for new jobs before ending")
    p.add_argument("--keep-free",type=int,default=5*1024**3,metavar="BYTES",help="Disk space that jobs must leave free (default 5 GiB)");p.add_argument("--probe-gpu",action="store_true");p.add_argument("--shared",action="store_true",help=SHARED);p.add_argument("--project",help="With --shared: rebuild this project first if the folder does not exist");p.add_argument("--authorized",action="store_true")

def _params(rows):
    out={}
    for r in rows:
        k,sep,v=r.partition("=")
        if not sep or not k or k in out:raise ValueError("Write parameters as NAME=VALUE, each once")
        out[k]=int(v) if v.isascii() and v.isdigit() else v
    return out

def run(args,parser):
    from . import capabilities,jobs,worker
    try:
        c=args.command;bad=False
        def queue():
            if c=="job-fetch" or args.shared:
                from .shared import SharedQueue
                return SharedQueue(args.root)
            return jobs.Queue(args.root)
        if c=="capabilities":r=capabilities.discover(probe=args.probe_gpu)
        elif c=="job-submit":
            if not args.authorized:raise ValueError("Explicit authorization required")
            limits={k:v for k,v in (("seconds",args.seconds),("output_bytes",args.output_bytes),("attempts",args.attempts)) if v is not None}
            spec=jobs.describe(args.root,args.type,args.ids,params=_params(args.param),mode=args.mode,limits=limits,share_private=args.share_private)
            r={"status":"planned","job":spec,"route":jobs.route(args.root,spec)} if args.dry_run else queue().submit(spec,priority=args.priority)
        elif c=="job-list" and args.shared:r={"jobs":queue().list(args.state)}
        elif c=="job-show" and args.shared:r=queue().show(args.job)
        elif c=="job-fetch":r=queue().fetch(args.job)
        elif c=="job-list":q=jobs.Queue(args.root);r={"jobs":q.list(args.state),"workers":[{"id":w["id"],"location":w["location"],"os":w["caps"]["os"],"tools":w["caps"]["tools"]} for w in q.workers()]}
        elif c=="job-show":
            q=jobs.Queue(args.root);r=q.show(args.job);log=jobs.folder(q.root,args.job)/"log.txt"
            if log.is_file():
                with log.open("rb") as f:f.seek(max(0,log.stat().st_size-4096));r["log_end"]=f.read().decode(errors="replace")
            if r["state"]=="done":
                try:r["result"]={k:v for k,v in worker.check_result(q.root,args.job,r["spec"]).items() if k in ("files","bytes","seconds","location")}
                except (ValueError,OSError) as e:r["result"]=None;r["result_problem"]=f"{e}. Files that cache-clean removed can be fetched again";bad=True
        elif c=="job-route":q=jobs.Queue(args.root);r=jobs.route(args.root,q.show(args.job)["spec"])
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
