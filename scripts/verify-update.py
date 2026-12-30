"""Does a newer Studio keep what an older one left? The older engine makes projects and settings, the newer one opens the same folders.

    python scripts/verify-update.py make STATE [--python EXE --app FOLDER]     with the older engine
    python scripts/verify-update.py check STATE [--python EXE --app FOLDER]    with the newer one

STATE is a new, empty folder. It takes the place of the home of the engine, so nothing of the person is read. No agent and no network. The check ends with a worker that does the job that waited."""
import argparse
import hashlib
import json
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path

class Engine:
    """The engine as the window starts it: a process that answers one JSON object per line."""
    def __init__(self,python,app,state):
        self.p=subprocess.Popen([python,"-m","reverseforge.studio"],cwd=app,stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding="utf-8",env={**os.environ,"REVERSEFORGE_HOME":str(state/"home"),"PYTHONUTF8":"1"});self.n=0
    def ask(self,method,change=False,**p):
        self.n+=1;self.p.stdin.write(json.dumps({"id":self.n,"method":method,"params":{**p,**({"confirmed":True} if change else {})}})+"\n");self.p.stdin.flush()
        while True:
            line=self.p.stdout.readline()
            if not line:raise SystemExit(f"UPDATE_FAILED the engine ended during {method}")
            r=json.loads(line)
            if r.get("id")==self.n:break
        if "error" not in r:return r["result"]
        if r["error"]["message"]=="Unknown method":return None  # the older engine did not have it yet
        raise SystemExit(f"UPDATE_FAILED {method}: {r['error']}")
    def close(self):
        self.p.stdin.close();code=self.p.wait(30)
        if code:raise SystemExit(f"UPDATE_FAILED the engine ended with {code}")

def _png(n):
    part=lambda kind,data:struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data));return b"\x89PNG\r\n\x1a\n"+part(b"IHDR",struct.pack(">IIBBBBB",n,n,8,2,0,0,0))+part(b"IDAT",zlib.compress(b"".join(b"\0"+bytes(range(n*3)) for _ in range(n))))+part(b"IEND",b"")
def make(e,state):
    """What a person leaves behind: projects, files, a waiting job, a conversation, a team, a work, notes and settings. What this engine does not have is left out."""
    here=state/"Meus projetos é";here.mkdir();done=[]
    def try_(method,**p):
        r=e.ask(method,True,**p)
        if r is not None:done.append(method)
        return r
    ids=[try_("projects.create",parent=str(here),slug=s,title=t)["id"] for s,t in (("primeiro","Textura é teste"),("segundo","Outro"))];one=ids[0]
    a=state/"soma.py";a.write_text("def soma(a, b):\n    return a + b\n",encoding="utf-8",newline="\n");b=state/"antigo.exe";b.write_bytes(b"MZ"+bytes(range(256))*40)
    files=[try_("files.import",project=one,path=str(p)) for p in (a,b)];ident=[x["id"] for x in e.ask("files.list",project=one)["files"]]
    try_("projects.mode",project=one,mode="local");try_("jobs.start",project=one,type="inspect",files=[ident[0]])
    account=(try_("agents.add",provider="claude",title="Conta de teste") or {}).get("id")
    if account:
        try_("agents.rename",profile=account,title="Conta com outro nome")
        chat=try_("chats.create",project=one,profile=account)
        if chat:try_("chats.update",project=one,chat=chat["id"],title="Conversa guardada")
        team=try_("teams.create",project=one,goal="Somar dois números",members={"build":account,"review":account})
        if team:try_("teams.checkpoint",project=one,team=team["id"],title="Antes de tudo")
    try_("workshop.create",project=one,kind="new",fields={"name":"Meu mod","goal":"Mudar a velocidade"});try_("notes.add",project=one,kind="decision",text="Usar a pasta de testes");try_("agents.alert_set",warn=61,stop=83)
    game=state/"Jogo é meu";game.mkdir();(game/"jogo.exe").write_bytes(b"MZ"+bytes(range(256))*4);linked=try_("games.link",project=one,path=str(game/"jogo.exe"))
    if linked:try_("games.set",project=one,game=linked["id"],title="Jogo de teste",version="1.2")
    pictures=state/"Texturas";pictures.mkdir();(pictures/"rocha_d.png").write_bytes(_png(8));try_("textures.add",project=one,path=str(pictures));copies=state/"Cópias";copies.mkdir();try_("backup.settings",project=one,auto=False,place=str(copies),every=240)
    return done

def look(e):
    """What the person would see, without what changes by itself: times, places of programs, texts of a newer version."""
    out={"projects":[]}
    for p in sorted(e.ask("projects.list")["projects"],key=lambda p:p["slug"]):
        i=p["id"];row={"id":i,"title":p["title"],"slug":p["slug"],"mode":p["mode"],"state":p["state"],"files":sorted((f["id"],f["path"],f["size"]) for f in e.ask("files.list",project=i)["files"]),"jobs":sorted((j["job_id"],j["type"],j["state"]) for j in e.ask("jobs.list",project=i)["jobs"])}
        for name,method,key,keep in (("chats","chats.list","chats",("id","title","profile","archived")),("teams","teams.list","teams",("id","title","state","members")),("works","workshop.list","works",("id","name","kind")),("notes","notes.list","notes",("id","kind","text","state")),("games","games.list","games",("id","title","folder","version")),("textures","textures.sets","sets",("id","name","folder"))):
            r=e.ask(method,project=i);row[name]=None if r is None else sorted(([x.get(k) for k in keep] for x in r[key]),key=str)
        row["checkpoints"]=None if row["teams"] is None else sorted([t[0],c["id"],c["title"]] for t in row["teams"] for c in (e.ask("teams.checkpoints",project=i,team=t[0]) or {"checkpoints":[]})["checkpoints"])
        r=e.ask("backup.overview",project=i,online=False);row["backup"]=None if r is None else r["settings"];out["projects"].append(row)
    r=e.ask("agents.list");out["accounts"]=None if r is None else sorted([a["id"],a["provider"],a["name"]] for a in r["accounts"]);r=e.ask("agents.alerts");out["alerts"]=None if r is None else {k:r.get(k) for k in ("warn","stop")};return out

def originals(state):
    """The files of the person inside the projects. An update has no reason to touch one."""
    return {p.relative_to(state).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for d in sorted((state/"Meus projetos é").iterdir()) for p in sorted((d/"inputs").rglob("*")) if p.is_file()}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("what",choices=("make","check"));p.add_argument("state",type=Path);p.add_argument("--python",default=sys.executable);p.add_argument("--app",default=str(Path(__file__).resolve().parents[1]));a=p.parse_args();state=a.state.resolve();kept=state/"seen.json"
    if a.what=="make":
        state.mkdir(parents=True,exist_ok=True)
        if any(state.iterdir()):raise SystemExit("Choose a new, empty folder")
        e=Engine(a.python,a.app,state);version=e.ask("hello")["engine"];done=make(e,state);seen=look(e);e.close();kept.write_text(json.dumps({"engine":version,"seen":seen,"files":originals(state),"done":done},indent=1,ensure_ascii=False),encoding="utf-8",newline="\n");print(f"UPDATE_MADE {version}: {', '.join(done)}");return 0
    old=json.loads(kept.read_text(encoding="utf-8"));e=Engine(a.python,a.app,state);version=e.ask("hello")["engine"];now=json.loads(json.dumps(look(e)));lost=[]
    def same(was,is_,where):
        if was is None:return  # the older one did not have it
        if isinstance(was,dict):
            for k in was:same(was[k],is_.get(k) if isinstance(is_,dict) else None,f"{where}.{k}")
        elif isinstance(was,list) and where.endswith("projects"):
            for x,y in zip(was,is_+[None]*len(was)):same(x,y,"projects."+x["slug"])
        elif was!=is_:lost.append(f"{where}: {was} -> {is_}")
    # A new version can know one more program, which brings its own first account. That is no loss; every account from before has to be as it was.
    before={tuple(a) for a in old["seen"].get("accounts") or []};known={a[1] for a in before};fresh=[a for a in now.get("accounts") or [] if a[0]==a[1] and a[1] not in known]
    if before and fresh:print("NEW",", ".join(a[2] for a in fresh));now={**now,"accounts":[a for a in now["accounts"] if a not in fresh]}
    same(json.loads(json.dumps(old["seen"])),now,"home")
    if originals(state)!=old["files"] or not old["files"]:lost.append("files of the projects changed")
    # And work goes on in the old project.
    one=next(p["id"] for p in now["projects"] if p["slug"]=="primeiro");more=state/"novo.txt";more.write_text("novo\n",encoding="utf-8",newline="\n");e.ask("files.import",True,project=one,path=str(more));e.close()
    # A job that waited in the old version is done by this one.
    for job in [j[0] for p in now["projects"] if p["id"]==one for j in p["jobs"] if j[2]=="queued"]:
        run=subprocess.run([a.python,"-m","reverseforge.cli","worker-run",str(next(state.glob("*/primeiro/project.json")).parent),"--location","local","--keep-free","0","--max-jobs","1","--authorized"],cwd=a.app,stdin=subprocess.DEVNULL,capture_output=True,encoding="utf-8",errors="replace",timeout=300,env={**os.environ,"REVERSEFORGE_HOME":str(state/"home"),"PYTHONUTF8":"1"})
        e=Engine(a.python,a.app,state);got=next(j["state"] for j in e.ask("jobs.list",project=one)["jobs"] if j["job_id"]==job);e.close();print("JOB",job,got)
        if got!="done":lost.append(f"the job {job} that waited is {got}: {(run.stdout+run.stderr)[-500:]}")
    for x in lost:print("LOST",x)
    print(f"{'UPDATE_FAILED' if lost else 'UPDATE_OK'} {old['engine']} -> {version}: {len(now['projects'])} projects, {len(old['files'])} files, {len(old['done'])} kinds of data");return 1 if lost else 0

if __name__=="__main__":raise SystemExit(main())
