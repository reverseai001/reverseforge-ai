"""A newer Studio: look for it, tell what changed, fetch its installer and open it. Each step is a separate request of the person.

    HOME/updates/state.json     the settings and what the last look found
    HOME/updates/*-setup.exe    the installer that was fetched, only after its size and SHA-256 were right

The only source is the releases page of this program on GitHub, over HTTPS. GitHub calculates the SHA-256 of each file when it is stored there,
and an installer without that sum is never offered. This proves that the file is the one of the release. It is no signature of a publisher.
Projects, settings and credentials are outside of the folder that the installer changes. Nothing is looked up by itself before the person turns it on."""
import contextlib
import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path
from . import __version__,net,stores,toolbox
from .evidence import is_link,load_object
from .moves import Runner

REPO="reverseai001/reverseforge-ai";ASK=f"https://api.github.com/repos/{REPO}/releases?per_page=30";FILES=f"https://github.com/{REPO}/releases/download/";PAGE=f"https://github.com/{REPO}/releases"
VERSION=re.compile(r"(\d{1,4})\.(\d{1,4})\.(\d{1,4})(?:-([0-9A-Za-z.]{1,30}))?");LARGEST=1024**3;SPARE=1024**3;NOTES=8000;MOST=12
SETTINGS={"auto":False,"early":False};LEAVING=600  # seconds that the mark for the workers counts

def home():
    from .needs import home as h
    return h()/"updates"
def order(v):
    """A key that sorts versions as semver does: 5.2.0-rc.2 is before 5.2.0-rc.10, and both are before 5.2.0. None: not a version."""
    m=VERSION.fullmatch(v) if isinstance(v,str) else None
    return m and (*(int(m[i]) for i in (1,2,3)),m[4] is None,tuple((0,int(x),"") if x.isdigit() else (1,0,x) for x in (m[4] or "").split(".")))
def _clean(v,n):return "".join(c for c in v.replace("\r\n","\n") if c=="\n" or c.isprintable())[:n].strip() if isinstance(v,str) else ""

def _state():
    p=home()/"state.json"
    try:d=load_object(p,4*1024*1024) if p.exists() and not is_link(p) else {}
    except (OSError,ValueError,RecursionError):d={}  # nothing here is worth more than a new look
    s=d.get("settings") if isinstance(d.get("settings"),dict) else {};seen=d.get("seen") if isinstance(d.get("seen"),dict) and isinstance(d["seen"].get("versions"),list) else None
    return {"schema_version":1,"settings":{k:s[k] if type(s.get(k)) is bool else v for k,v in SETTINGS.items()},"seen":seen}
def _keep(**changes):
    d={**_state(),**changes};h=home()
    if is_link(h):raise ValueError("Unsafe link in the folder of the updates")
    h.mkdir(parents=True,exist_ok=True);h=h.resolve();stores._write(h,h/"state.json",d);return d

def _installer(r,version):
    """The installer of one release for 64-bit Windows, or why there is none."""
    for a in r.get("assets") if isinstance(r.get("assets"),list) else []:
        if not isinstance(a,dict) or not isinstance(a.get("name"),str) or not re.fullmatch(rf"ReverseForge[ ._-]Studio_{re.escape(version)}_x64-setup\.exe",a["name"]):continue
        url,size,told=str(a.get("browser_download_url")),a.get("size"),str(a.get("digest"))
        if not url.startswith(FILES) or not re.fullmatch(r"[A-Za-z0-9._/%+-]+",url[len(FILES):]) or ".." in url or type(size) is not int or not 0<size<=LARGEST:return None,"unexpected"
        return ({"name":a["name"],"size":size,"sha256":told[7:],"url":url},None) if re.fullmatch("sha256:[0-9a-f]{64}",told) else (None,"no_checksum")
    return None,"no_installer"
def look():
    """Ask GitHub now. It learns the address of this computer, as every site does, and nothing else."""
    a=net.request("GET",ASK,headers={"Accept":"application/vnd.github+json","User-Agent":"ReverseForge"},timeout=30,cap=8*1024*1024)
    if a.status in (403,429):raise ValueError("GitHub allows no more questions from this network for now. Try again in an hour")
    if a.status!=200:raise ValueError(f"GitHub answered with {a.status} to the question about new versions. Nothing was changed")
    try:rows=json.loads(a.body)
    except (ValueError,RecursionError):rows=None
    if not isinstance(rows,list):raise ValueError("GitHub sent an unexpected answer about new versions. Nothing was changed")
    out=[]
    for r in rows:
        v=str(r.get("tag_name") or "").removeprefix("v") if isinstance(r,dict) else ""
        if order(v) is None or r.get("draft"):continue
        get,why=_installer(r,v);out.append({"version":v,"early":bool(r.get("prerelease")) or not order(v)[3],"title":_clean(r.get("name"),120),"published":_clean(r.get("published_at"),30)[:10],"notes":_clean(r.get("body"),NOTES),"page":f"{PAGE}/tag/{r['tag_name']}","installer":get,"without":why})
    _keep(seen={"at":int(time.time()),"versions":sorted(out,key=lambda r:order(r["version"]),reverse=True)[:MOST]});return overview()

def _file(got):return home()/f"ReverseForge-Studio_{got['sha256'][:16]}-setup.exe"
def _whole(p,got):
    if is_link(p) or not p.is_file() or p.stat().st_size!=got["size"]:return False
    h=hashlib.sha256()
    with p.open("rb") as f:
        while b:=f.read(1<<20):h.update(b)
    return h.hexdigest()==got["sha256"]
def overview():
    """What is known without asking anyone. `state`: unknown, none (nothing was published yet), current, or available. `versions`: what lies between, the newest first."""
    d=_state();seen=d["seen"];out={"installed":__version__,"settings":d["settings"],"page":PAGE,"windows":os.name=="nt","checked":seen and seen.get("at"),"state":"unknown","newest":None,"versions":[],"fetched":False}
    if seen is None:return out
    rows=[r for r in seen["versions"] if isinstance(r,dict) and order(r.get("version")) and (d["settings"]["early"] or not r.get("early"))]
    if not rows:return {**out,"state":"none"}
    more=[r for r in rows if order(r["version"])>order(__version__)];new=more[0] if more else None
    if new is None:return {**out,"state":"current","newest":rows[0]}
    got=new["installer"];p=got and _file(got);return {**out,"state":"available","newest":new,"versions":more,"fetched":bool(p and p.is_file() and p.stat().st_size==got["size"])}
def configure(**changes):
    s={**_state()["settings"],**changes}
    if any(k not in SETTINGS or type(v) is not bool for k,v in s.items()):raise ValueError("Invalid settings of the updates")
    _keep(settings=s);return overview()
def _wanted(sha):
    got=(overview()["newest"] or {}).get("installer")
    if overview()["state"]!="available" or not got or got["sha256"]!=sha:raise ValueError("This is not the installer that the last look found. Look for updates again")
    return got
def fetch(sha,*,say=toolbox._quiet,stop=toolbox._never):
    """The installer on this computer, whole and with the right sum. An interrupted one goes on from where it was."""
    got=_wanted(sha);h=home();target=_file(got)
    if _whole(target,got):return target
    if shutil.disk_usage(h).free<got["size"]+SPARE:raise ValueError("Not enough free disk space for the update")
    target.unlink(missing_ok=True);part=h/(target.name+".part")
    for p in h.glob("ReverseForge-Studio_*-setup.exe*"):  # of a version that is not wanted any more
        if p!=part and not is_link(p):
            with contextlib.suppress(OSError):p.unlink()
    toolbox.download(got["url"],sha,target,size=got["size"],say=say,stop=stop,part=part);return target

class Fetching(Runner):
    PART="update";BUSY="The update is being downloaded already"
    def start(self,sha):
        got=_wanted(sha)
        def work(tell):
            fetch(sha,say=lambda stage,done=None,total=None,**k:self._count(done) if done is not None else tell(step=stage),stop=self.end.is_set);return {"bytes_done":got["size"]}
        return self._start("fetch",work,name=got["name"],bytes_total=got["size"],bytes_done=0,step="download")

def leaving():
    """An installer is about to change the program: a worker without a job ends, because it runs from the same folder."""
    try:return -5<time.time()-(home()/"leaving").stat().st_mtime<LEAVING  # Windows may write a time a moment ahead of its clock
    except OSError:return False
def stay():(home()/"leaving").unlink(missing_ok=True)
def _open(p):os.startfile(str(p))
def install(sha,*,authorized,workers=lambda:False,wait=45):
    """Open the installer after its sum was calculated again. The caller made sure that nothing works. workers: does a worker still run?"""
    if not authorized:raise ValueError("Explicit authorization required")
    if os.name!="nt":raise ValueError("The installer is for Windows. On this system, update the source")
    got=_wanted(sha);p=_file(got)
    if not _whole(p,got):p.unlink(missing_ok=True);raise ValueError("The installer is not whole any more, so it was removed. Download it again")
    (home()/"leaving").write_text("update",encoding="ascii",newline="\n");end=time.monotonic()+wait
    try:
        while workers():
            if time.monotonic()>end:raise ValueError("A worker of a project still runs. Wait until its task has ended, and install then")
            time.sleep(0.2)
        _open(p)
    except BaseException:stay();raise
    return {"status":"opened","version":overview()["newest"]["version"]}
