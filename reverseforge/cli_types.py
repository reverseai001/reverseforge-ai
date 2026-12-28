"""Commands for type layouts, Ghidra types and behavior comparison. First step of splitting cli.py by area."""
import json
from pathlib import Path

COMMANDS=("type-layout","type-list","type-header","type-compare","ghidra-types","ghidra-type","session-behavior")
_AGENTS=("gpt","claude","gemini")

def register(sub):
    def add(name,help_text,*paths):
        p=sub.add_parser(name,help=help_text)
        for x in paths:p.add_argument(x,type=Path)
        return p
    p=add("type-layout","Read one C/C++ class, struct or union from ELF or PE debug information","input");p.add_argument("name",help="Qualified name, such as game::Player");p.add_argument("--authorized",action="store_true")
    p=add("type-list","List named records in ELF or PE debug information","input");p.add_argument("--contains");p.add_argument("--limit",type=int,default=500);p.add_argument("--authorized",action="store_true")
    p=add("type-header","Draft a C++ header for one class with its layout checks","input");p.add_argument("name");p.add_argument("--out",type=Path,required=True,help="Fresh directory for types.hpp, layout_check.cpp and report.json");p.add_argument("--authorized",action="store_true")
    add("type-compare","Compare two type-layout or ghidra-type reports by position","target","candidate")
    p=add("ghidra-types","List the types exported by a Ghidra run","run");p.add_argument("--contains");p.add_argument("--authorized",action="store_true")
    p=add("ghidra-type","Turn one Ghidra type into an inferred layout report","run");p.add_argument("name",help="Type name or full Ghidra path");p.add_argument("--authorized",action="store_true")
    p=add("session-behavior","Opt-in: run two proposals on the same inputs in isolated containers","session")
    p.add_argument("first",choices=_AGENTS);p.add_argument("second",choices=_AGENTS);p.add_argument("cases",type=Path);p.add_argument("--image",required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--repeats",type=int,default=2);p.add_argument("--timeout",type=int,default=10,help="Seconds per case");p.add_argument("--authorized",action="store_true")
    p.add_argument("--allow-execution",action="store_true",help="Confirm that you reviewed both proposals and that this machine is a disposable VM")

def _header(args):
    from .type_header import header
    if args.out.exists() or args.out.is_symlink():raise ValueError("Use a fresh output directory")
    r=header(args.input,args.name,"types.hpp",authorized=args.authorized);text,checks=r.pop("header"),r.pop("checks")
    if text is None:return r
    args.out.mkdir(parents=True)
    for name,content in (("types.hpp",text),("layout_check.cpp",checks),("report.json",json.dumps(r,indent=2,ensure_ascii=False)+"\n")):
        with (args.out/name).open("x",encoding="utf-8") as f:f.write(content)
    return r

def run(args,parser):
    try:
        if args.command=="type-layout":
            from .type_layout import layout
            r=layout(args.input,args.name,authorized=args.authorized)
        elif args.command=="type-list":
            from .type_layout import inventory
            r=inventory(args.input,authorized=args.authorized,contains=args.contains,limit=args.limit)
        elif args.command=="type-header":r=_header(args)
        elif args.command=="type-compare":
            from .type_compare import compare_files
            r=compare_files(args.target,args.candidate)
        elif args.command=="ghidra-types":
            from .ghidra_types import inventory
            r=inventory(args.run,authorized=args.authorized,contains=args.contains)
        elif args.command=="ghidra-type":
            from .ghidra_types import layout
            r=layout(args.run,args.name,authorized=args.authorized)
        else:
            from .behavior import compare
            r=compare(args.session,args.first,args.second,args.cases,args.image,args.out,authorized=args.authorized,allow_execution=args.allow_execution,repeats=args.repeats,timeout=args.timeout)
        print(json.dumps(r,indent=2,ensure_ascii=False))
        return 0 if r["status"] in ("found","listed","drafted","observed_agreement","inferred_agreement","observed_match") else 1
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
