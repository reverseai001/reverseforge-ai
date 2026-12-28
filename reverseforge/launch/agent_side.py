"""Started by an agent's program, in the agent's working folder. This folder holds nothing else, so no other module can be found first."""
import os
import sys
from pathlib import Path
sys.path[:]=[str(Path(__file__).resolve().parents[2]),*(p for p in sys.path if p and Path(p).resolve() not in (Path.cwd(),Path(__file__).resolve().parent))]
what,value=sys.argv[1:]
if what=="gate":
    from reverseforge import agent_gate
    for s in (sys.stdin,sys.stdout):s.reconfigure(encoding="utf-8",newline="\n")
    agent_gate.serve(Path(value),sys.stdin,sys.stdout)
    os._exit(0)
elif what=="mcp":
    from reverseforge import mcp_server
    raise SystemExit(mcp_server.main(value,os.environ.get("REVERSEFORGE_GRANTS")))
