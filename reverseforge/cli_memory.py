"""Commands for the memory of the engine: what holds for technologies and tools, in every project. Short output, because agents pay for it."""
import json
from pathlib import Path

COMMANDS=("memory-look","memory-show","memory-add","memory-weigh","memory-retire","memory-status","memory-export","memory-import")

def register(sub):
    from .memory import EVIDENCE,LEVELS,STATES
    def add(name,text,*more):
        p=sub.add_parser(name,help=text)
        for x in more:p.add_argument(x)
        return p
    def proof(p):
        p.add_argument("--evidence",required=True,choices=EVIDENCE,help="measured, source (official page) and person can confirm; observed: seen once; told: only said");p.add_argument("--ref",required=True,help="Where the evidence is: a page, a document of this project, a test")
        p.add_argument("--tool");p.add_argument("--tool-version");p.add_argument("--sha256",help="Of the public or own file that it was seen in");p.add_argument("--by",default="person",help="person, or agent:NAME. An agent cannot say that a person confirmed something")
    p=add("memory-look","Find facts about technologies and tools by words, for one case, or both");p.add_argument("text",nargs="?",default="");p.add_argument("--for",dest="case",action="append",default=[],metavar="KEY=VALUE",help="format, architecture, technology, tool, size and others; repeatable");p.add_argument("--level",choices=LEVELS);p.add_argument("--state",action="append",choices=STATES,help="Default: confirmed, inferred and contradicted");p.add_argument("--limit",type=int,default=10)
    add("memory-show","One fact with its evidence and history","id")
    p=add("memory-add","Remember a general fact. Nothing about a private project belongs here: use its notes","level","topic","text");p.add_argument("--for",dest="case",action="append",default=[],metavar="KEY=VALUE",help="What the fact holds for");proof(p)
    p=add("memory-weigh","More evidence for a fact, or against it","id");proof(p);p.add_argument("--against",action="store_true")
    p=add("memory-retire","A fact does not hold any more. It stays readable","id","why");p.add_argument("--replaced-by");p.add_argument("--by",default="person")
    add("memory-status","How many facts there are, and how the analyses of each tool went on this computer")
    add("memory-export","Write the memory to a new file, for another computer").add_argument("file",type=Path)
    add("memory-import","Join the memory of another computer. Nothing here is overwritten, and what differs is shown").add_argument("file",type=Path)

def _case(rows):
    out={}
    for x in rows:
        k,eq,v=x.partition("=")
        if not eq:raise ValueError("Use KEY=VALUE")
        if k=="size" or k.endswith("_size"):
            if not v.isdecimal():raise ValueError(f"{k} is a number of bytes")
            v=int(v)
        out[k]=v
    return out
def run(args,parser):
    from . import memory as m
    from .evidence import load_object
    from .largefiles import MIB
    try:
        c=args.command
        if c=="memory-look":r=m.look(args.text,about=_case(args.case),level=args.level,limit=args.limit,**({"states":tuple(args.state)} if args.state else {}))
        elif c=="memory-show":r=m.show(args.id)
        elif c=="memory-status":r=m.overview()
        elif c=="memory-retire":r=m.retire(args.id,args.why,replaced_by=args.replaced_by,by=args.by)
        elif c=="memory-export":
            with args.file.open("x",encoding="utf-8",newline="\n") as f:d=m.export();json.dump(d,f,ensure_ascii=False,indent=1);f.write("\n")
            r={"status":"ok","facts":len(d["facts"]),"runs":len(d["runs"]),"sha256":d["sha256"]}
        elif c=="memory-import":r=m.bring(load_object(args.file,64*MIB))
        else:
            e={"kind":args.evidence,"ref":args.ref,**{k:v for k,v in (("tool",args.tool),("tool_version",args.tool_version),("sha256",args.sha256)) if v}}
            r=m.add(args.level,args.topic,args.text,applies=_case(args.case),evidence=[e],by=args.by) if c=="memory-add" else m.weigh(args.id,{**e,"agrees":not args.against},by=args.by)
    except (ValueError,OSError,KeyError,TypeError) as e:parser.error(str(e))
    print(json.dumps(r,ensure_ascii=False,separators=(",",":")));return 0
