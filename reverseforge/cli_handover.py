"""Commands for a step that a person does on another computer: make the packet, check the result there, bring the answer back."""
import json
from pathlib import Path

COMMANDS=("handover-make","handover-check","handover-back","handover-list")
def register(sub):
    p=sub.add_parser("handover-make",help="Write down one step for a person on another computer: files by hash, tool, what to do, how to see that it worked and how to undo it. No file is copied into it")
    p.add_argument("project",type=Path);p.add_argument("files",nargs="+",help="Ids of imported files");p.add_argument("--next",required=True,help="What to do, in one sentence");p.add_argument("--tool",required=True);p.add_argument("--version",required=True);p.add_argument("--page",required=True,help="Official page of the tool, https");p.add_argument("--expect",required=True,action="append",help="Name of a file that has to come out; repeat for more");p.add_argument("--good",required=True,help="How to see that it worked");p.add_argument("--undo",required=True);p.add_argument("--after",help="Id of the step that has to have worked first");p.add_argument("--out",type=Path,help="Existing folder for a copy of the packet and its page to read");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("handover-check",help="On the computer where the step was done: compare the files with the packet and write the answer");p.add_argument("packet",type=Path);p.add_argument("inputs",type=Path);p.add_argument("outputs",type=Path);p.add_argument("--worked",choices=("yes","no"),required=True);p.add_argument("--note");p.add_argument("--out",type=Path,required=True,help="New file for the answer")
    p=sub.add_parser("handover-back",help="Keep the answer of a step in the project");p.add_argument("project",type=Path);p.add_argument("answer",type=Path);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("handover-list",help="Steps of a project that wait for a person, and those that are back");p.add_argument("project",type=Path);p.add_argument("--id",help="All about one step")
def _new(path,text):
    with path.open("x",encoding="utf-8",newline="\n") as f:f.write(text)
def run(args,parser):
    from . import handover as h
    try:
        if args.command=="handover-make":
            r=h.make(args.project,args.files,next=args.next,tool=args.tool,version=args.version,page=args.page,expect=args.expect,good=args.good,undo=args.undo,after=args.after,authorized=args.authorized)
            if args.out:d={k:v for k,v in h.show(args.project,r["id"]).items() if k not in ("state","answer")};_new(args.out/f"{r['id']}.json",json.dumps(d,ensure_ascii=False,indent=1)+"\n");_new(args.out/f"{r['id']}.md",h.page(d))
        elif args.command=="handover-check":
            r=h.check(args.packet,args.inputs,args.outputs,worked=args.worked=="yes",note=args.note);_new(args.out,json.dumps(r,ensure_ascii=False,indent=1)+"\n");r={"status":"written",**{k:r[k] for k in ("id","state","missing","inputs_wrong")},"outputs":len(r["outputs"])}
        elif args.command=="handover-back":r=h.back(args.project,args.answer,authorized=args.authorized)
        else:r=h.show(args.project,args.id) if args.id else {"steps":h.listing(args.project)}
    except (ValueError,OSError,KeyError,TypeError) as e:parser.error(str(e))
    print(json.dumps(r,ensure_ascii=False,separators=(",",":")));return 0
