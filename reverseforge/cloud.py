"""A temporary worker in the owner's Google Cloud project: exact list, approval, creation, watching and removal.

Nothing happens without two steps: the first call shows the resources, the estimate and a code; the second one needs that
code, which stands for exactly that list. The installed gcloud and its own sign-in do the work; no key is stored here.
Google deletes the machine at a fixed time, whatever happens on it, and an idle machine deletes itself earlier.

The estimate is not a bill. The limit in this file only stops new plans of this engine. See docs/CLOUD.md.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from . import __version__,credentials,diagnostics,jobs,net,policy,projects,stores
from .evidence import load_object
from .largefiles import MIB

# USD for one hour, from Google's price pages on 2026-12-28, us-central1
HOUR={"e2-standard-2":0.06701142,"e2-standard-4":0.13402284}
DISK_GB_HOUR=0.000136986
ADDRESS_HOUR=0.005
PRICES_FROM="2026-12-28"
BUDGET=5.0   # USD for all machines together, until the owner chooses another limit
IDLE=900
REPO="reverseai001/reverseforge-ai"
LABEL="reverseforge"
SCRIPT=Path(__file__).resolve().parents[1]/"scripts/gcp-startup.sh"
_CLOUD=re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]");_COMMIT=re.compile(r"[0-9a-f]{40}")
WAIT=5

class Failed(OSError):
    """gcloud refused something. The text has no account name."""

# ---- plan

def _check(cloud,commit,machine,hours,disk,zone):
    for ok,what in ((isinstance(cloud,str) and _CLOUD.fullmatch(cloud),"Google Cloud project ID"),(isinstance(commit,str) and _COMMIT.fullmatch(commit),"commit, all 40 characters"),(machine in HOUR,"machine type"),(type(hours) is int and 1<=hours<=12,"running time, 1 to 12 hours"),(type(disk) is int and 20<=disk<=100,"disk size, 20 to 100 GB"),(isinstance(zone,str) and re.fullmatch(r"us-central1-[a-f]",zone),"zone")):
        if not ok:raise ValueError("Invalid "+what)

def price(machine,hours,disk):return hours*(HOUR[machine]+disk*DISK_GB_HOUR+ADDRESS_HOUR)

def steps(cloud,project,commit,machine="e2-standard-2",hours=2,disk=30,zone="us-central1-a"):
    """Everything that would exist, each with the commands to look for it, to create it and to remove it."""
    _check(cloud,commit,machine,hours,disk,zone)
    if not isinstance(project,str) or not re.fullmatch(r"[0-9a-f]{32}",project):raise ValueError("Invalid ReverseForge project ID")
    n="rf-"+project[:12];region=zone[:-2];p="--project="+cloud;who=f"{n}@{cloud}.iam.gserviceaccount.com";at="--zone="+zone;c="compute"
    return {"name":n,"steps":[
        {"id":"services","what":"The services Compute Engine, Secret Manager and IAM are switched on; this alone costs nothing","create":["services","enable","compute.googleapis.com","secretmanager.googleapis.com","iam.googleapis.com",p]},
        {"id":"account","what":f"1 service account ({n}) that can read only the secret below and delete only its own machine","find":["iam","service-accounts","describe",who,p],"create":["iam","service-accounts","create",n,p],"remove":["iam","service-accounts","delete",who,p]},
        {"id":"secret","what":f"1 secret ({n}) with the Drive connection","secret":True,"find":["secrets","describe",n,p],"create":["secrets","create",n,"--replication-policy=automatic","--labels="+LABEL+"=worker","--data-file=-",p],"again":["secrets","versions","add",n,"--data-file=-",p],"remove":["secrets","delete",n,p]},
        {"id":"read","what":None,"create":["secrets","add-iam-policy-binding",n,"--member=serviceAccount:"+who,"--role=roles/secretmanager.secretAccessor",p]},
        {"id":"network","what":f"1 private network with 1 subnet ({n}), without any rule for incoming connections","find":[c,"networks","describe",n,p],"create":[c,"networks","create",n,"--subnet-mode=custom",p],"remove":[c,"networks","delete",n,p]},
        {"id":"subnet","what":None,"find":[c,"networks","subnets","describe",n,"--region="+region,p],"create":[c,"networks","subnets","create",n,"--network="+n,"--region="+region,"--range=10.77.0.0/28",p],"remove":[c,"networks","subnets","delete",n,"--region="+region,p]},
        {"id":"machine","what":f"1 machine {machine} with Debian 12 in {zone}, a disk of {disk} GB and a temporary public address for outgoing connections. All three are deleted together, by Google after {hours} h at the latest","find":[c,"instances","describe",n,at,p],
            "create":[c,"instances","create",n,at,"--machine-type="+machine,"--image-family=debian-12","--image-project=debian-cloud",f"--boot-disk-size={disk}GB","--boot-disk-type=pd-balanced","--boot-disk-auto-delete","--subnet="+n,"--service-account="+who,"--scopes=cloud-platform",f"--max-run-duration={hours}h","--instance-termination-action=DELETE","--labels="+LABEL+"=worker",f"--metadata=rf-commit={commit},rf-project={project},rf-idle={IDLE},rf-secret={n}","--metadata-from-file=startup-script=start.sh",p],
            "remove":[c,"instances","delete",n,at,p]},
        {"id":"goodbye","what":None,"create":[c,"instances","add-iam-policy-binding",n,at,"--member=serviceAccount:"+who,"--role=roles/compute.instanceAdmin.v1",p]}]}

def show(argv):return "gcloud "+" ".join(argv)

def plan(root,cloud,commit,machine="e2-standard-2",hours=2,disk=30,zone="us-central1-a"):
    """The list for approval. Asks nobody and changes nothing."""
    root=projects._root(root);project=projects.status(root)["project_id"];s=policy.settings(root);d=steps(cloud,project,commit,machine,hours,disk,zone);cost=price(machine,hours,disk);book=ledger();again=_unfinished(project);spent=sum(cost_of(r) for r in book["runs"] if not again or r["id"]!=again["id"]);left=book["budget_usd"]-spent;stop=[]
    if s["mode"]=="local":stop.append("This project is in the mode local, so no cloud worker would get a job. Choose cloud or hybrid first")
    if cost>left+1e-9:stop.append(f"The estimate of {cost:.2f} USD is above what is left of your limit ({max(0,left):.2f} of {book['budget_usd']:.2f} USD). Change it with cloud-limit")
    if again and any(again[k]!=v for k,v in (("cloud",cloud),("zone",zone),*((("machine",machine),("hours",hours),("disk",disk),("commit",commit)) if again["created_at"] else ()))):stop.append("An earlier try left parts with other settings. Use the same ones to continue, or remove them first with cloud-remove")
    elif not again and any(r["project_id"]==project and not r["ended_at"] and not over(r) for r in book["runs"]):stop.append("This project already has a machine. Look at it with cloud-status or remove it with cloud-remove")
    want={"project":project,"cloud":cloud,"commit":commit,"machine":machine,"hours":hours,"disk":disk,"zone":zone}
    return {"status":"blocked" if stop else "needs_approval","problems":stop,"want":want,"name":d["name"],"engine":__version__,"continues":again is not None,"resources":[x["what"] for x in d["steps"] if x["what"]],"commands":[show(x["create"]) for x in d["steps"]],"remove":[show(x["remove"]) for x in reversed(d["steps"]) if x.get("remove")],
        "estimate_usd":round(cost,2),"spent_usd":round(spent,2),"budget_usd":book["budget_usd"],"approve":policy.ticket("cloud",want,[x["create"] for x in d["steps"]],round(cost,4),time.strftime("%Y-%m-%d",time.gmtime())),
        "note":f"Prices of {PRICES_FROM}, without network traffic. An estimate, not a bill. This engine cannot see whether the account is still in the free trial: check that in the console, and do not upgrade it. The trial has no GPUs."}

# ---- what was created from this computer, outside of the projects

def _book():
    from .drive import state_home
    return state_home()/"cloud.json"
def ledger():
    p=_book()
    if not p.exists():return {"schema_version":1,"budget_usd":BUDGET,"runs":[]}
    d=load_object(p,4*MIB);keys={"id","project_id","cloud","name","machine","hours","disk","zone","commit","approved_at","created_at","ended_at","done","problem"}
    if set(d)!={"schema_version","budget_usd","runs"} or d["schema_version"]!=1 or type(d["budget_usd"]) not in (int,float) or not isinstance(d["runs"],list) or any(not isinstance(r,dict) or set(r)!=keys or r["machine"] not in HOUR for r in d["runs"]):raise ValueError(f"Invalid list of cloud workers: {p}")
    return d
@contextmanager
def _change():
    p=_book();fd=projects.open_lock(p.with_name("cloud.lock"))
    try:
        projects.lock_file(fd);d=ledger();yield d
        stores._write(p.parent,p,d)
    finally:os.close(fd)
@contextmanager
def _alone():
    """One creation or removal at a time on this computer."""
    fd=projects.open_lock(_book().with_name("cloud-work.lock"))
    try:
        if not projects.take_lock(fd):raise ValueError("Another window or command is creating or removing a cloud worker now")
        yield
    finally:os.close(fd)

def working():
    """Is a creation or removal running now, in whatever window or command?"""
    p=_book().with_name("cloud-work.lock")
    if not p.exists():return False
    fd=projects.open_lock(p)
    try:return not projects.lock_file(fd,wait=False)
    finally:os.close(fd)

def over(r,now=None):
    """Google has deleted this machine by now, because its time is over."""
    return r["created_at"] is not None and (now or time.time())-r["created_at"]>r["hours"]*3600+600
def cost_of(r,now=None):
    """Estimate for one machine: its time until now, or the whole time if the end is not known."""
    if r["created_at"] is None:return 0.0 if r["ended_at"] else price(r["machine"],r["hours"],r["disk"])
    end=r["ended_at"] or (now or time.time());return price(r["machine"],min(r["hours"],max(0.02,(end-r["created_at"])/3600)),r["disk"])

def _unfinished(project):
    """A creation that stopped in the middle. The same list can be approved again to continue."""
    return next((r for r in ledger()["runs"] if r["project_id"]==project and "goodbye" not in r["done"] and not r["ended_at"] and not over(r)),None)

def limit(usd):
    """The most that this engine may plan in total. Google does not know this number."""
    if type(usd) not in (int,float) or not 0<=usd<=300:raise ValueError("Choose a limit from 0 to 300 USD")
    with _change() as d:d["budget_usd"]=round(float(usd),2)
    return usage()
def usage():
    d=ledger();return {"budget_usd":d["budget_usd"],"spent_usd":round(sum(cost_of(r) for r in d["runs"]),2),"machines":len(d["runs"]),"note":"Estimated from running times. The bill is only in the Google Cloud console."}

# ---- gcloud

def _clean(text):
    """Error text without account names."""
    return re.sub(r"[\w.+-]+@[\w.-]+","(account)"," ".join(str(text).split()))[-600:]
def _program():
    exe=shutil.which("gcloud")
    if exe is None:raise ValueError("The Google Cloud CLI (gcloud) is not on the PATH of this computer")
    return exe
def gcloud(argv,*,value=None,folder=None,timeout=600):
    """Run one fixed command. Every argument was built above from checked parts."""
    env={**os.environ,"CLOUDSDK_CORE_DISABLE_PROMPTS":"1","CLOUDSDK_CORE_DISABLE_USAGE_REPORTING":"1"};extra={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}
    try:
        with diagnostics.operation("gcloud",part="cloud",expected=(ValueError,subprocess.TimeoutExpired),data={"command":" ".join(argv[:2])}) as seen:p=subprocess.run([_program(),*argv,"--quiet"],input=b"" if value is None else value.encode(),capture_output=True,cwd=folder,env=env,timeout=timeout,**extra);seen["code"]=p.returncode
    except subprocess.TimeoutExpired:raise Failed("gcloud did not answer in time. Look with cloud-status before you try again") from None
    return p.returncode,p.stdout.decode(errors="replace"),_clean(p.stderr.decode(errors="replace"))
_MISSING=re.compile(r"was not found|NOT_FOUND|notFound|does not exist|could not be found|Unknown service account",re.I)
def _find(argv):
    """The resource as a dictionary, or None if Google says that it is not there. Anything else is an error, not an absence."""
    code,out,err=gcloud([*argv,"--format=json"])
    if code==0:
        try:d=json.loads(out)
        except ValueError:raise Failed("gcloud sent an unexpected answer") from None
        return d if isinstance(d,dict) else {}
    if _MISSING.search(err):return None
    raise Failed(err or "gcloud failed")

def newest():
    """The commit of the main branch on GitHub, if it has the version of this engine. Both sides need the same one."""
    a=net.request("GET",f"https://api.github.com/repos/{REPO}/commits/main",headers={"Accept":"application/vnd.github.sha"});sha=a.body.decode(errors="replace").strip() if a.status==200 else ""
    if not _COMMIT.fullmatch(sha):raise ValueError("GitHub did not name the commit of the main branch")
    b=net.request("GET",f"https://raw.githubusercontent.com/{REPO}/{sha}/reverseforge/__init__.py");m=re.search(r'__version__\s*=\s*"([^"]{1,30})"',b.body.decode(errors="replace")) if b.status==200 else None
    if not m:raise ValueError("The version of the main branch could not be read")
    if m[1]!=__version__:raise ValueError(f"The main branch has version {m[1]} and this engine {__version__}. A worker needs the same version: update this engine, or name a commit with --commit")
    return sha

# ---- before a plan: what is missing, and what such a machine could do

GIB=1024**3
RAM={"e2-standard-2":8*GIB,"e2-standard-4":16*GIB}
CAN={"tools":["ghidra"],"packages":["pillow","numpy","etcpak","capstone"]}  # what scripts/setup-worker.py puts there; a test compares it
FREE=20*GIB  # of the disk of 30 GB, after Debian and the tools. An assumption

def fitting(root,machine="e2-standard-2"):
    """The waiting tasks of a project and whether such a machine could do them, by what they need."""
    if machine not in RAM:raise ValueError("Invalid machine type")
    q=jobs.Queue(root);rows=[];caps={"engine":__version__,"ram_bytes":RAM[machine],"disk_free_bytes":FREE,"gpu_check":None,**CAN}
    for r in q.list("queued",away=False)[:200]:
        spec=q.show(r["job_id"])["spec"];rows.append({"job_id":r["job_id"],"type":spec["type"],"local":spec["mode"]=="local","why":jobs.why_not({**spec,"mode":"hybrid"},caps,"cloud")})
    return {"waiting":len(rows),"fit":sum(not r["why"] for r in rows),"local":sum(r["local"] and not r["why"] for r in rows),"rows":[r for r in rows if r["why"]][:20]}

def ready(root,cloud=None,machine="e2-standard-2",*,ask=False):
    """Each thing that a cloud worker needs: ok, missing, or unknown. Nothing is changed. Google and GitHub are asked only with ask; without it gcloud only reads what it has on this computer."""
    root=projects._root(root)
    if cloud is not None and not (isinstance(cloud,str) and _CLOUD.fullmatch(cloud)):raise ValueError("Invalid Google Cloud project ID")
    out=[];say=lambda i,state,text=None:out.append({"id":i,"state":state,"text":text});mode=policy.settings(root)["mode"];mine=None;who=None
    say("mode","ok" if mode!="local" else "missing",mode)
    try:say("drive","ok" if credentials.get("google-drive") is not None else "missing")
    except (ValueError,OSError) as e:say("drive","unknown",_clean(e))
    if shutil.which("gcloud") is None:say("gcloud","missing");signed=False
    else:
        say("gcloud","ok");signed=False
        try:
            code,text,err=gcloud(["auth","list","--filter=status:ACTIVE","--format=json"],timeout=60);rows=json.loads(text or "[]") if code==0 else None
            if rows is None:say("login","unknown",err)
            else:signed=bool(rows);who=rows[0].get("account") if rows else None;say("login","ok" if rows else "missing")
            code,text,_=gcloud(["config","get-value","project"],timeout=60);mine=text.strip() if code==0 and _CLOUD.fullmatch(text.strip()) else None
        except (ValueError,OSError,AttributeError) as e:say("login","unknown",_clean(e))
    if ask:
        try:newest();say("version","ok",__version__)
        except (ValueError,OSError) as e:say("version","missing" if "has version" in str(e) else "unknown",_clean(e))
        if signed and cloud:out+=_look(cloud,who)
    return {"checks":out,"asked":ask,"project":mine,"mode":mode,"tasks":fitting(root,machine),"prices":[{"machine":m,"hours":h,"usd":round(price(m,h,30),2)} for m in HOUR for h in range(1,13)],"prices_from":PRICES_FROM}
def _look(cloud,who):
    """Three questions to Google that change nothing. That a right is there is said only if it is seen."""
    out=[]
    def one(ident,argv,judge):
        try:
            code,text,err=gcloud([*argv,"--format=json"],timeout=60)
            if code:out.append({"id":ident,"state":"missing" if ident=="project" and re.search(r"permission|not found|does not exist",err,re.I) else "unknown","text":err});return False
            state,said=judge(json.loads(text));out.append({"id":ident,"state":state,"text":said});return state=="ok"
        except (ValueError,OSError,AttributeError,TypeError,KeyError) as e:out.append({"id":ident,"state":"unknown","text":_clean(e)});return False
    if not one("project",["projects","describe",cloud],lambda d:("ok",str(d.get("name") or cloud)[:100]) if d.get("lifecycleState")=="ACTIVE" else ("missing",str(d.get("lifecycleState"))[:40])):return out
    one("billing",["billing","projects","describe",cloud],lambda d:("ok" if d.get("billingEnabled") is True else "missing",None))
    one("rights",["projects","get-iam-policy",cloud],lambda d:("ok" if who and any(b.get("role")=="roles/owner" and "user:"+who in (b.get("members") or []) for b in d.get("bindings") or []) else "unknown",None))
    return out

# ---- create, watch, remove

def create(root,want,approve,*,authorized,log=lambda _:None):
    """Create what the approved list names. Each part is looked for first, so that a broken run can be repeated."""
    if not authorized:raise ValueError("Explicit authorization required")
    with _alone():
        p=plan(root,want["cloud"],want["commit"],want["machine"],want["hours"],want["disk"],want["zone"])
        again=_unfinished(p["want"]["project"])
        if p["problems"]:raise ValueError(p["problems"][0])
        if approve!=p["approve"]:raise ValueError("This approval belongs to another list. Look at the new one")
        value=credentials.get("google-drive")
        if value is None:raise ValueError("Google Drive is not connected on this computer. Cloud workers get files and jobs through it")
        code,out,err=gcloud(["auth","list","--filter=status:ACTIVE","--format=json"])  # no parentheses in arguments: gcloud.cmd on Windows cannot take them
        if code or out.strip() in ("","[]"):raise ValueError("gcloud is not signed in on this computer. Run: gcloud auth login")
        if not SCRIPT.is_file():raise ValueError("This installation has no start script for a cloud worker")
        start=SCRIPT.read_bytes().replace(b"\r\n",b"\n");w=p["want"];d=steps(w["cloud"],w["project"],w["commit"],w["machine"],w["hours"],w["disk"],w["zone"])
        row=dict(again) if again else {"id":time.strftime("%Y%m%dT%H%M%SZ",time.gmtime()),"project_id":w["project"],"cloud":w["cloud"],"name":d["name"],"approved_at":time.time(),"created_at":None,"ended_at":None,"done":[],"problem":None}
        row.update({k:w[k] for k in ("machine","hours","disk","zone","commit")},problem=None)
        def keep():
            with _change() as b:b["runs"]=[r for r in b["runs"] if r["id"]!=row["id"]]+[row]
        keep()  # first, so that nothing can exist that this list does not know
        with tempfile.TemporaryDirectory(prefix="rf-cloud-") as td:
            (Path(td)/"start.sh").write_bytes(start)
            try:
                for s in d["steps"]:
                    log(show(s["create"]));there=_find(s["find"]) if s.get("find") else None
                    if there is not None and s["id"]=="machine" and (there.get("labels") or {}).get(LABEL)!="worker":raise ValueError("A machine with this name exists that this engine did not create")
                    if there is None or s.get("again"):_do(s["create"] if there is None else s["again"],value if s.get("secret") else None,td)
                    if s["id"]=="machine":row["created_at"]=_time((there or {}).get("creationTimestamp")) or time.time()
                    row["done"]=[*[x for x in row["done"] if x!=s["id"]],s["id"]];keep()
            except (ValueError,OSError) as e:
                row["problem"]=_clean(e);keep();raise Failed(f"Stopped at this part: {show(s['create'])}. {row['problem']}. What exists is listed by cloud-status. Repeat the same command to continue, or remove everything with cloud-remove") from None
        return {"status":"created","name":row["name"],"ends_at":_iso(row["created_at"]+row["hours"]*3600),"estimate_usd":p["estimate_usd"],"note":"The machine needs some minutes to install its tools. It deletes itself after 15 minutes without a job. You can turn this computer off."}

def _do(argv,value,folder):
    """A new service account is not known everywhere at once, so such an answer is tried again."""
    for n in range(6):
        code,_,err=gcloud(argv,value=value,folder=folder)
        if code==0:return
        if re.search(r"already exists|alreadyExists",err):return
        if not re.search(r"service account.{0,80}does not exist|serviceAccount.{0,80}(not found|does not exist|invalid)|has not been used in project|propagat",err,re.I):break
        time.sleep(WAIT*(n+1))
    raise Failed(err or "gcloud failed")

def _time(text):
    try:return datetime.fromisoformat(text).timestamp()
    except (TypeError,ValueError):return None
def _iso(t):return None if t is None else datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _rows(root):
    project=projects.status(projects._root(root))["project_id"];return [r for r in ledger()["runs"] if r["project_id"]==project]

def status(root,*,online=False):
    """The newest machine of this project. online asks Google; jobs and workers come from Drive with project-overview."""
    rows=_rows(root);out={"machine":None,"history":[{"id":r["id"],"machine":r["machine"],"started_at":_iso(r["created_at"]),"ended_at":_iso(r["ended_at"]),"estimate_usd":round(cost_of(r),2)} for r in rows[-20:]],**usage()}
    if not rows:return out
    r=rows[-1];state="ended" if r["ended_at"] else "over" if over(r) else "incomplete" if r["created_at"] is None or "goodbye" not in r["done"] else "expected"
    if online and not r["ended_at"]:
        s=next(x for x in steps(r["cloud"],r["project_id"],r["commit"],r["machine"],r["hours"],r["disk"],r["zone"])["steps"] if x["id"]=="machine");m=_find(s["find"])
        if m is None:
            state="gone" if r["created_at"] else "incomplete"
        else:state={"RUNNING":"running","PROVISIONING":"starting","STAGING":"starting"}.get(m.get("status"),"stopped")
    out["machine"]={"name":r["name"],"cloud":r["cloud"],"zone":r["zone"],"machine":r["machine"],"state":state,"checked":bool(online),"started_at":_iso(r["created_at"]),"ends_at":None if r["created_at"] is None else _iso(r["created_at"]+r["hours"]*3600),"estimate_usd":round(cost_of(r),2),"parts":r["done"],"problem":r["problem"],"needs_cleanup":not r["ended_at"]}
    if state in ("gone","over"):out["machine"]["note"]="The machine is deleted. Network, service account and secret are still there; they cost nothing or almost nothing. cloud-remove takes them away"
    if state=="stopped":out["machine"]["note"]="A stopped machine still has a disk that costs money. Remove it with cloud-remove"
    return out

def console(root):
    """The end of the boot messages of the machine, to see how far it is."""
    r=next(iter(_rows(root)[::-1]),None)
    if r is None or r["ended_at"]:raise ValueError("This project has no machine")
    code,out,err=gcloud(["compute","instances","get-serial-port-output",r["name"],"--zone="+r["zone"],"--project="+r["cloud"]])
    if code:raise Failed(err)
    return {"lines":[x[-400:] for x in out.splitlines()[-80:]]}

def remove(root,approve=None,*,authorized,log=lambda _:None):
    """Take away everything that belongs to the newest machine of this project, then look that nothing is left."""
    if not authorized:raise ValueError("Explicit authorization required")
    with _alone():
        r=next((x for x in _rows(root)[::-1] if not x["ended_at"]),None)
        if r is None:return {"status":"nothing","note":"This project has no parts in Google Cloud that this computer knows"}
        d=steps(r["cloud"],r["project_id"],r["commit"],r["machine"],r["hours"],r["disk"],r["zone"]);rows=[s for s in reversed(d["steps"]) if s.get("remove")];code=policy.ticket("cloud-remove",r["id"],[s["remove"] for s in rows])
        if approve is None:return {"status":"needs_approval","approve":code,"commands":[show(s["remove"]) for s in rows],"note":"A job that runs on the machine stops. Its checkpoint on the machine is lost, and another worker starts it again. Results that are already in Drive stay."}
        if approve!=code:raise ValueError("This approval belongs to another list. Look at the new one")
        left=[];ended=None
        for s in rows:
            try:
                there=_find(s["find"])
                if there is None:continue
                if s["id"]=="machine":
                    if (there.get("labels") or {}).get(LABEL)!="worker":raise ValueError("this machine was not created by this engine")
                    ended=time.time()
                log(show(s["remove"]));c,_,err=gcloud(s["remove"])
                if _find(s["find"]) is not None:raise Failed(err or "it is still there")
            except (ValueError,OSError) as e:left.append({"command":show(s["remove"]),"problem":_clean(e)})
        with _change() as b:
            for x in b["runs"]:
                same=all(x[k]==r[k] for k in ("project_id","cloud","zone")) and not x["ended_at"]  # an older run whose time was over left the same parts
                if same and not left:x["ended_at"]=min(ended or time.time(),(x["created_at"] or time.time())+x["hours"]*3600)
                if x["id"]==r["id"]:x["problem"]=left[0]["problem"] if left else None
        if left:return {"status":"incomplete","left":left,"note":"These parts are still there or could not be checked. Repeat cloud-remove, or remove them in the console."}
        return {"status":"removed","checked":[s["id"] for s in rows],"estimate_usd":round(cost_of(next(x for x in ledger()["runs"] if x["id"]==r["id"])),2)}
