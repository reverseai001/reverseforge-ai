"""The real engine, with stand-ins in place of Claude Code and Codex. Usage: python engine_with_agents.py STATE_FOLDER"""
import os
import sys
from pathlib import Path
REPO=Path(__file__).resolve().parents[2];sys.path.insert(0,str(REPO))
from reverseforge import agents,cloud,studio
state=Path(sys.argv[1])
for p,how in (("claude","claude.ai"),("codex","none")):
    (state/p).mkdir(parents=True,exist_ok=True)
    if not (state/p/"account").exists():(state/p/"account").write_text(how)
agents.find=lambda p:[sys.executable,str(REPO/"tests/fake_agent.py"),p,str(state/p)]
# Google Cloud is a stand-in too: a gcloud on the PATH that only changes a file.
sys.path.insert(0,str(REPO/"tests"))
import fake_gcloud
fake_gcloud.install(state/"cloud")
os.environ.update(XDG_STATE_HOME=str(state/"local"),LOCALAPPDATA=str(state/"local"))
cloud.newest=lambda:"c"*40
# So are the sites with mods: no test asks a real one.
from reverseforge import modsearch
def row(provider,ident,title,**more):return {**modsearch._row(provider,ident,title,{"github":"https://github.com/","nexus":"https://www.nexusmods.com/lab/mods/"}[provider]+ident),"summary":"Stand-in for the tests <b>x</b>","author":"Ana",**more}
def games(name,*,allow_network):return {"sources":[{"provider":p,"status":"ok","games":[{"id":g,"name":name,"mods":2}] if g else [],"match":g} for p,g in (("nexus","lab"),("thunderstore",None),("modrinth",None),("gamebanana",None),("github",name))]}
def search(q,*,allow_network):
    rows=[] if q["text"]=="nothing" else [row("github","ana/clear-hud","Clear HUD",license="MIT",downloads=40),row("nexus","7","Big HUD",game_versions=["1.2"],downloads=900)]
    return {"results":[r for r in rows if r["provider"] in q["sources"]],"sources":[{"provider":p,"status":"ok","total":1} for p in q["sources"]]}
modsearch.games=games;modsearch.search=search
import types
from reverseforge import net,research
import webfake
research.net=types.SimpleNamespace(Answer=net.Answer,request=webfake.answers([]))
# And the stores with installed games: folders and notes as on Windows.
import gamesfake
gamesfake.install(state/"pc")
import webbrowser
webbrowser.open=lambda url:True
raise SystemExit(studio.main([]))
