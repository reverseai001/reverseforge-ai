"""Commands for the MCP server: allow a project, take that back, and serve."""
import json
from pathlib import Path

COMMANDS=("mcp-allow","mcp-deny","mcp-list","mcp-serve","note-list","note-add","note-decide")

def register(sub):
    from .notes import KINDS,STATES
    p=sub.add_parser("note-list",help="What the agents of a project are told, and what they proposed");p.add_argument("root",type=Path);p.add_argument("--state",choices=STATES)
    p=sub.add_parser("note-add",help="Add a note that every agent of the project gets");p.add_argument("root",type=Path);p.add_argument("kind",choices=KINDS);p.add_argument("text")
    p=sub.add_parser("note-decide",help="Accept or drop a proposed note");p.add_argument("root",type=Path);p.add_argument("note");p.add_argument("state",choices=("accepted","dropped"))
    p=sub.add_parser("mcp-allow",help="Let agents that use the MCP server read the knowledge index of one project, and more only as you say");p.add_argument("root",type=Path);p.add_argument("--data",action="store_true",help="Also its files, jobs, results, logs and workers, read only");p.add_argument("--work",action="store_true",help="With --data: also let them make textures and packs of the texture folders in it, with this computer and its card");p.add_argument("--no-index",action="store_true",help="Not the index of analyzed programs");p.add_argument("--web",action="store_true",help="Also let them send short searches to public services such as GitHub, NuGet and Nexus Mods");p.add_argument("--jobs",default="",metavar="TYPE,TYPE",help="Also let them queue these types of job on this computer");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("mcp-deny",help="Take that permission back; works at once");p.add_argument("project_id")
    sub.add_parser("mcp-list",help="List the projects that agents may read")
    p=sub.add_parser("mcp-serve",help="Answer an MCP client on standard input and output; started by the client");p.add_argument("--project",metavar="ID",help="Serve only this one of the allowed projects")

def run(args,parser):
    from . import mcp_server as m,notes
    try:
        if args.command.startswith("note-"):
            from .projects import _root
            root=_root(args.root);r=notes.show(root,args.state) if args.command=="note-list" else notes.add(root,args.kind,args.text) if args.command=="note-add" else notes.decide(root,args.note,args.state)
            print(json.dumps(r,indent=2,ensure_ascii=False));return 0
        if args.command=="mcp-serve":return m.main(args.project)
        g=m.Grants()
        if args.command=="mcp-allow":g.allow(args.root,types=[x for x in args.jobs.split(",") if x],index=not args.no_index,data=args.data,web=args.web,work=args.work,authorized=args.authorized)
        elif args.command=="mcp-deny":g.deny(args.project_id)
        print(json.dumps({"projects":g.rows()},indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError) as e:parser.exit(2,f"error: {e}\n")
