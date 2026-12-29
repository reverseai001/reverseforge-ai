"""The real engine, with stand-ins in place of the programs of the agents. Usage: python engine_with_agents.py STATE_FOLDER"""
import os
import sys
from pathlib import Path
REPO=Path(__file__).resolve().parents[2];sys.path.insert(0,str(REPO))
from reverseforge import agents,cloud,studio
state=Path(sys.argv[1])
for p,how in (("claude","claude.ai"),("codex","none"),("agy","none")):
    (state/p).mkdir(parents=True,exist_ok=True)
    if not (state/p/"account").exists():(state/p/"account").write_text(how)
agents.find=lambda p:None if (state/p/"gone").exists() else [sys.executable,str(REPO/"tests/fake_agent.py"),p,str(state/p)]
# The makers' sites and installers too: this one only brings the stand-in back.
from reverseforge import agentsetup
agentsetup._windows=lambda:not (state/"not-windows").exists();agentsetup._arch=lambda:"x64"
agentsetup._claude=agentsetup._codex=agentsetup._antigravity=lambda arch:("9.9.9",328540832,"https://downloads.claude.ai/x.ps1",None)
agentsetup._get=lambda url,method="GET":type("Answer",(),{"body":b"Write-Output hello"})
def installed(self,provider,approve):
    if approve!=agentsetup.plan(provider)["code"]:raise ValueError("The list changed or was not approved. Look at the plan again")
    (state/provider/"gone").unlink();studio.home().mkdir(parents=True,exist_ok=True);(studio.home()/"setup.log").write_text("Setting up...\nSETUP_ENDED 0\n");return {"status":"started"}
studio.Service.agent_setup=installed
# Google Cloud is a stand-in too: a gcloud on the PATH that only changes a file.
sys.path.insert(0,str(REPO/"tests"))
import fake_gcloud
fake_gcloud.install(state/"cloud")
os.environ.update(XDG_STATE_HOME=str(state/"local"),LOCALAPPDATA=str(state/"local"))
cloud.newest=lambda:"c"*40
# So are the sites with mods: no test asks a real one.
from reverseforge import modsearch
def row(provider,ident,title,**more):return {**modsearch._row(provider,ident,title,{"github":"https://github.com/","nexus":"https://www.nexusmods.com/lab/mods/"}[provider]+ident),"summary":"Stand-in for the tests <b>x</b>","author":"Ana",**more}
def games(name,*,installed=False,allow_network):return {"sources":[{"provider":p,"status":"ok","games":[{"id":g,"name":name,"mods":2}] if g else [],"match":g} for p,g in (("nexus","lab"),("thunderstore",None),("modrinth",None),("gamebanana",None),("github",name))]}
def search(q,*,allow_network):
    rows=[] if q.get("text")=="nothing" else [row("github","ana/clear-hud","Clear HUD",license="MIT",downloads=40),row("nexus","7","Big HUD",game_versions=["1.2"],downloads=900)]
    return {"results":[{**r,"same_title":[]} for r in rows if r["provider"] in q["sources"]],"observed_at":1,"sources":[{"provider":p,"status":"ok","total":1,"count":1,"received":1,"page":1,"more":False,"filters":{},"sorted":True,"coverage":"all"} for p in q["sources"]]}
modsearch.games=games;modsearch.search=search
# Their files come from here too, slowly enough to see the progress.
import hashlib,io,time
from reverseforge import modlibrary
data=b"mod"*700000;filed=[modlibrary._file("8","clear-hud-1.2.zip","https://github.com/ana/clear-hud/releases/download/1/c.zip",size=len(data),date="2026-01-02T00:00:00Z",version="1.2",game_versions=["1.2"],hashes={"sha256":hashlib.sha256(data).hexdigest()},needs=[{"kind":"required","title":"Lib","url":"https://github.com/ana/lib","id":"ana/lib","provider":"github"}]),
    modlibrary._file("7","clear-hud-1.1.zip","https://github.com/ana/clear-hud/releases/download/1/b.zip",size=len(data),date="2025-01-02T00:00:00Z",version="1.1",hashes={"sha256":"0"*64},scan="warned")]
class Slow(io.BytesIO):
    headers={}
    def read(self,n=-1):time.sleep(.25);return super().read(n)
modlibrary._ASK["github"]=lambda m:(filed,None);modlibrary._open=lambda provider,url:Slow(data)
import types
from reverseforge import net,research
import webfake
research.net=types.SimpleNamespace(Answer=net.Answer,request=webfake.answers([]))
# And the stores with installed games: folders and notes as on Windows.
import gamesfake
gamesfake.install(state/"pc")
import webbrowser
webbrowser.open=lambda url:True
if os.environ.get("REVERSEFORGE_TEST_GOOGLE"):
    # Google Drive is a server on this computer, and a person who agrees after two seconds: the window looks every 0.7 s. Each part waits, so that the progress can be seen.
    import json,threading,time,urllib.request
    import fake_google
    from reverseforge import credentials,drive,stores
    g=fake_google.Google();folder=g.add("Pasta do teste");vault=type("Vault",(dict,),{"type":"Test","set":dict.__setitem__,"delete":lambda s,k:s.pop(k,None)})();real=stores._tell
    drive.API,drive.TOKEN,drive.REVOKE=g.url,g.url+"/token",g.url+"/revoke";net.ORIGINS={g.url};credentials.backend=lambda:vault;stores.PART=256*1024;os.environ.update(NO_PROXY="127.0.0.1",no_proxy="127.0.0.1")
    def slow(budget,sha,at):real(budget,sha,at);time.sleep(.3)
    stores._tell=slow
    def agree(url):threading.Thread(target=lambda:(time.sleep(2),urllib.request.urlopen(g.browse(url,pick=[folder]),timeout=10).read()),daemon=True).start();return True
    webbrowser.open=agree
    (state/"client.json").write_text(json.dumps({"installed":fake_google.CLIENT}))
# PresentMon runs as another program, as the real one would, and one program with a window is open.
from reverseforge import framecapture
_run=framecapture.Captures._run;framecapture.Captures._run=lambda s,args,**kw:_run(s,[sys.executable,*args],**kw);framecapture._places=lambda:[]
framecapture.programs=lambda folders=():{"supported":True,"programs":[{"pid":4242,"name":"jogo.exe","title":"Jogo de teste","game":True}]}
raise SystemExit(studio.main([]))
