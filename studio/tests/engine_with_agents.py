"""The real engine, with stand-ins in place of Claude Code and Codex. Usage: python engine_with_agents.py STATE_FOLDER"""
import sys
from pathlib import Path
REPO=Path(__file__).resolve().parents[2];sys.path.insert(0,str(REPO))
from reverseforge import agents,studio
state=Path(sys.argv[1])
for p,how in (("claude","claude.ai"),("codex","none")):
    (state/p).mkdir(parents=True,exist_ok=True)
    if not (state/p/"account").exists():(state/p/"account").write_text(how)
agents.find=lambda p:[sys.executable,str(REPO/"tests/fake_agent.py"),p,str(state/p)]
import webbrowser
webbrowser.open=lambda url:True
raise SystemExit(studio.main([]))
