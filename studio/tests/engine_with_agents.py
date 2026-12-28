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
import webbrowser
webbrowser.open=lambda url:True
raise SystemExit(studio.main([]))
