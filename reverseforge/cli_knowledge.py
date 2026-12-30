"""Commands for the knowledge index. Results are printed without extra spaces, because agents pay for each one."""
import json
from pathlib import Path

COMMANDS=("knowledge-import","knowledge-gather","knowledge-rebuild","knowledge-status","knowledge-search","knowledge-list","analysis-steps","analysis-look","analysis-report","knowledge-coverage","knowledge-show","knowledge-neighbors","knowledge-pack","notes-carry","notes-ask")

def register(sub):
    def add(name,help_text,*more,authorized=False,choose=False):
        p=sub.add_parser(name,help=help_text);p.add_argument("root",type=Path,help="Private project folder")
        for x in more:p.add_argument(x)
        if authorized:p.add_argument("--authorized",action="store_true")
        if choose:p.add_argument("--binary",help="First characters of the binary's SHA-256, when several are indexed");p.add_argument("--run",help="First characters of a run ID; the newest run is the default")
        return p
    add("knowledge-import","Index one run of Ghidra, an Android run or an outline from the project's runs folder","source",authorized=True)
    p=add("knowledge-gather","Index the results of finished jobs that are not in the index yet",authorized=True);p.add_argument("--job",help="Only this job")
    add("knowledge-rebuild","Build the project's indexes again from its runs",authorized=True)
    p=add("knowledge-status","List indexed binaries and runs");p.add_argument("--verify",action="store_true",help="Compare the index with the run files")
    p=add("knowledge-list","Every indexed entry by name, in pages",choose=True);p.add_argument("--kind",choices=("function","class","type","fact"));p.add_argument("--limit",type=int,default=20);p.add_argument("--offset",type=int,default=0)
    add("analysis-steps","What a file of the project is, and which analyses fit it and why","file")
    p=add("analysis-look","From a goal to findings: which local analyses it takes, what they found, what that means, what is not known, and the next step. It starts nothing","file");p.add_argument("--goal",choices=("understand","logic","depend","feature"),default="understand");p.add_argument("--subject",default="",help="What to look for, in your own words, for logic and feature")
    add("knowledge-coverage","How far one analysis went: did it end, was a limit reached, and what is not whole and why",choose=True)
    p=add("analysis-report","Write a Markdown report about a file of the project: facts, analyses, notes","file");p.add_argument("--authorized",action="store_true")
    p=add("knowledge-search","Find functions, types and facts by words or numbers","text",choose=True);p.add_argument("--kind",choices=("function","class","type","fact"));p.add_argument("--limit",type=int,default=20);p.add_argument("--offset",type=int,default=0)
    p=add("knowledge-show","Show one entry with its direct callers and callees","id",choose=True);p.add_argument("--max-chars",type=int,default=6000);p.add_argument("--offset",type=int,default=0);p.add_argument("--part",choices=("code","asm","cfg","flow","calls","callers","data","c"),default="code",help="of a function: its pseudo-C, machine code, blocks and loops, data flow, calls with arguments, who calls it with which arguments, the data that it uses, or its pseudo-C made ready for a compiler");p.add_argument("--at",help="start at this address");p.add_argument("--find",help="only lines with this text")
    p.add_argument("--since",help="First characters of the SHA-256 of an earlier program: the entry 'changes' lists what is not the same, and a function shows only its changed lines")
    add("notes-ask","Answer a question about the notes, files and jobs of the project from its records, without any AI").add_argument("text")
    p=add("notes-carry","Take the notes about functions that are the same to a new version of the program; without --authorized it only shows them",authorized=True);p.add_argument("--since",required=True,help="First characters of the SHA-256 of the earlier program");p.add_argument("--binary",required=True,help="First characters of the SHA-256 of the new program")
    p=add("knowledge-neighbors","List functions around one function, without their code","id",choose=True);p.add_argument("--limit",type=int,default=100);q=[p]
    p=add("knowledge-pack","Write or reuse a bounded evidence packet for one question",authorized=True,choose=True);q.append(p)
    p.add_argument("--id",dest="ids",action="append",default=[],help="Function ID; repeatable");p.add_argument("--search",help="Start from the best matches of this search instead");p.add_argument("--seeds",type=int,help="How many search matches to start from; without it, all that match as well as the best one, up to four")
    p.add_argument("--max-bytes",type=int,default=32000,help="Largest size of packet.json");p.add_argument("--role",choices=("reconstruct","review","test"),default="reconstruct");p.add_argument("--layout",type=Path,action="append",default=[],help="Layout report of the same binary; repeatable")
    for p,far in zip(q,(2,3)):p.add_argument("--depth",type=int,default=far);p.add_argument("--direction",choices=("callees","callers","both",*(("around",) if far==3 else ())),default="around" if far==3 else "callees",help="around: callees, then who calls the starting functions and what those use" if far==3 else None)

def run(args,parser):
    from . import knowledge as k
    try:
        c=args.command;pick={"binary":getattr(args,"binary",None),"run":getattr(args,"run",None)}
        if c=="knowledge-import":r=k.add(args.root,args.source,authorized=args.authorized)
        elif c=="knowledge-gather":r=k.gather(args.root,args.job,authorized=args.authorized)
        elif c=="knowledge-rebuild":r=k.rebuild(args.root,authorized=args.authorized)
        elif c=="knowledge-status":r=k.overview(args.root,verify=args.verify)
        elif c=="knowledge-list":r=k.browse(args.root,kind=args.kind,limit=args.limit,offset=args.offset,**pick)
        elif c=="analysis-steps":from .guide import steps;from .capabilities import discover;r=steps(args.root,args.file,discover())
        elif c=="analysis-look":from .explore import look;from .capabilities import discover;r=look(args.root,args.file,args.goal,args.subject,discover())
        elif c=="knowledge-coverage":from .explore import coverage;r=coverage(args.root,**pick)
        elif c=="analysis-report":
            if not args.authorized:raise ValueError("Explicit authorization required")
            from .guide import report;r=report(args.root,args.file)
        elif c=="notes-ask":from .localask import answer;r=answer(args.root,args.text)
        elif c=="notes-carry":from .guide import carry;r=carry(args.root,args.since,args.binary,write=args.authorized)
        elif c=="knowledge-search":r=k.find(args.root,args.text,kind=args.kind,limit=args.limit,offset=args.offset,**pick)
        elif c=="knowledge-show":r=k.show(args.root,args.id,max_chars=args.max_chars,offset=args.offset,part=args.part,at=args.at,find=args.find,since=args.since,**pick)
        elif c=="knowledge-neighbors":r=k.neighbors(args.root,args.id,depth=args.depth,direction=args.direction,limit=args.limit,**pick)
        else:r=k.pack(args.root,authorized=args.authorized,ids=args.ids,text=args.search,seeds=args.seeds,depth=args.depth,direction=args.direction,max_bytes=args.max_bytes,role=args.role,layouts=args.layout,**pick)
        print(json.dumps(r,ensure_ascii=False,separators=(",",":")));return 1 if r.get("status") in ("no_match","stale","partial") else 0
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
