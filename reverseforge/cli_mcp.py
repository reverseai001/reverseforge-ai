"""Commands for the MCP server: allow a project, take that back, and serve."""
import json
from pathlib import Path

COMMANDS=("mcp-allow","mcp-deny","mcp-list","mcp-serve")

def register(sub):
    p=sub.add_parser("mcp-allow",help="Let agents that use the MCP server read the knowledge index of one project");p.add_argument("root",type=Path);p.add_argument("--jobs",default="",metavar="TYPE,TYPE",help="Also let them queue these types of job on this computer");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("mcp-deny",help="Take that permission back; works at once");p.add_argument("project_id")
    sub.add_parser("mcp-list",help="List the projects that agents may read")
    p=sub.add_parser("mcp-serve",help="Answer an MCP client on standard input and output; started by the client");p.add_argument("--project",metavar="ID",help="Serve only this one of the allowed projects")

def run(args,parser):
    from . import mcp_server as m
    try:
        if args.command=="mcp-serve":return m.main(args.project)
        g=m.Grants()
        if args.command=="mcp-allow":g.allow(args.root,types=[x for x in args.jobs.split(",") if x],authorized=args.authorized)
        elif args.command=="mcp-deny":g.deny(args.project_id)
        print(json.dumps({"projects":g.rows()},indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError) as e:parser.exit(2,f"error: {e}\n")
