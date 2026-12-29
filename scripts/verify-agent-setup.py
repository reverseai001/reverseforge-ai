"""Really install Claude Code, Codex and Antigravity the way the Studio does, on a computer that is thrown away. Signs in nowhere.

Usage: python scripts/verify-agent-setup.py --authorized
Downloads about 900 MB from the makers. Do not run it on your own computer for a test: use the button in Contas de IA.
"""
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import agents,agentsetup

def main():
    if sys.argv[1:]!=["--authorized"] or os.name!="nt":print(__doc__);return 2
    for p in agentsetup.MAKERS:
        old=agents.find(p);d=agentsetup.plan(p);print(p,"before:",old,"plan:",{k:d[k] for k in ("version","download_bytes","installer","installed","reason")},flush=True)
        r=agentsetup.install(p,approve=d["code"],authorized=True,log=lambda m:print(m,flush=True));found=agents.program(p)
        # The PATH of this process is the old one, as in a Studio that was open the whole time.
        print("after:",found,flush=True);assert r["version"]==d["version"]==found["version"],(r,d["version"],found)
        assert agentsetup.plan(p)["installed"]==d["version"]
        a=agents.account({"id":p,"provider":p,"folder":None,"name":p});print("account:",a["state"],flush=True);assert a["state"]=="signed_out",a
    print("AGENT_SETUP_OK");return 0
if __name__=="__main__":raise SystemExit(main())
