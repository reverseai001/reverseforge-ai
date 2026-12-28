"""Commands for type layouts, PDB files, templates, Ghidra types, behavior comparison and BepInEx. Newer commands live here instead of cli.py."""
import json
from pathlib import Path
from .evidence import is_link

COMMANDS=("type-layout","type-list","type-header","type-compare","ghidra-types","ghidra-type","session-behavior",
          "template-list","template-draft","pdb-info","pdb-symbols","oracle-request","oracle-import","bepinex-inspect","bepinex-review")
_GOOD=("found","listed","drafted","observed_agreement","inferred_agreement","observed_match","matched","read","written","imported","inspected","consistent")
_AGENTS=("gpt","claude","gemini")

def register(sub):
    def add(name,help_text,*paths):
        p=sub.add_parser(name,help=help_text)
        for x in paths:p.add_argument(x,type=Path)
        return p
    def pdb(p):p.add_argument("--pdb",type=Path,help="PDB that belongs to this program; its GUID and age must match")
    p=add("type-layout","Read one C/C++ class, struct or union from ELF, PE or PDB debug information","input");p.add_argument("name",help="Qualified name, such as game::Player");p.add_argument("--authorized",action="store_true");pdb(p)
    p=add("type-list","List named records in ELF, PE or PDB debug information","input");p.add_argument("--contains");p.add_argument("--limit",type=int,default=500);p.add_argument("--authorized",action="store_true");pdb(p)
    p=add("type-header","Draft a C++ header for one class with its layout checks","input");p.add_argument("name");p.add_argument("--out",type=Path,required=True,help="Fresh directory for types.hpp, layout_check.cpp and report.json");p.add_argument("--authorized",action="store_true");pdb(p)
    add("type-compare","Compare two type-layout or ghidra-type reports by position","target","candidate")
    p=add("ghidra-types","List the types exported by a Ghidra run","run");p.add_argument("--contains");p.add_argument("--authorized",action="store_true")
    p=add("ghidra-type","Turn one Ghidra type into an inferred layout report","run");p.add_argument("name",help="Type name or full Ghidra path");p.add_argument("--authorized",action="store_true")
    p=add("session-behavior","Opt-in: run two proposals on the same inputs in isolated containers","session")
    p.add_argument("first",choices=_AGENTS);p.add_argument("second",choices=_AGENTS);p.add_argument("cases",type=Path);p.add_argument("--image",required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--repeats",type=int,default=2);p.add_argument("--timeout",type=int,default=10,help="Seconds per case");p.add_argument("--authorized",action="store_true")
    p.add_argument("--allow-execution",action="store_true",help="Confirm that you reviewed both proposals and that this machine is a disposable VM")

    p=add("template-list","List C++ templates with instances in debug information","input");p.add_argument("--contains");p.add_argument("--limit",type=int,default=200);p.add_argument("--authorized",action="store_true");pdb(p)
    p=add("template-draft","Infer one C++ template from its recorded instances","input");p.add_argument("name",help="Template name without arguments, such as game::Box");p.add_argument("--out",type=Path,required=True,help="Fresh directory for types.hpp, layout_check.cpp and report.json");p.add_argument("--authorized",action="store_true");pdb(p)
    p=add("pdb-info","Show the identity and contents of a PDB, or the PDB that a program needs","input");p.add_argument("--authorized",action="store_true");pdb(p)
    p=add("pdb-symbols","List functions, data and public names from a PDB","input");p.add_argument("--contains");p.add_argument("--kind",choices=("function","data","public"));p.add_argument("--limit",type=int,default=500);p.add_argument("--authorized",action="store_true");pdb(p)
    p=add("oracle-request","Write a kit that records the original program's results in a separate VM; runs nothing","packet","cases");p.add_argument("--out",type=Path,required=True);p.add_argument("--repeats",type=int,default=3);p.add_argument("--timeout",type=int,default=10,help="Seconds per run");p.add_argument("--authorized",action="store_true")
    p=add("oracle-import","Turn results recorded in the VM into expected results for session-behavior","request","observations");p.add_argument("--out",type=Path,required=True);p.add_argument("--newlines",choices=("exact","lf"),default="exact",help="lf treats Windows line ends as plain ones");p.add_argument("--harness",type=Path,help="Your own main for proposals that only have functions");p.add_argument("--authorized",action="store_true")
    p=add("bepinex-inspect","Read what one BepInEx plugin DLL declares, without loading it","input");p.add_argument("--authorized",action="store_true")
    p=add("bepinex-review","Review which BepInEx 5 plugins a plugins folder would load","root");p.add_argument("--process",help="Game executable name, for plugins limited to some games");p.add_argument("--authorized",action="store_true")

def _drafted(args,make):
    if args.out.exists() or is_link(args.out):raise ValueError("Use a fresh output directory")
    r=make(args.input,args.name,"types.hpp",authorized=args.authorized,pdb=args.pdb);text,checks=r.pop("header"),r.pop("checks")
    if text is None:return r
    args.out.mkdir(parents=True)
    for name,content in (("types.hpp",text),("layout_check.cpp",checks),("report.json",json.dumps(r,indent=2,ensure_ascii=False)+"\n")):
        with (args.out/name).open("x",encoding="utf-8",newline="\n") as f:f.write(content)
    return r

def run(args,parser):
    try:
        if args.command=="type-layout":
            from .type_layout import layout
            r=layout(args.input,args.name,authorized=args.authorized,pdb=args.pdb)
        elif args.command=="type-list":
            from .type_layout import inventory
            r=inventory(args.input,authorized=args.authorized,contains=args.contains,limit=args.limit,pdb=args.pdb)
        elif args.command=="type-header":
            from .type_header import header
            r=_drafted(args,header)
        elif args.command=="template-list":
            from .template_draft import inventory
            r=inventory(args.input,authorized=args.authorized,contains=args.contains,limit=args.limit,pdb=args.pdb)
        elif args.command=="template-draft":
            from .template_draft import draft
            r=_drafted(args,draft)
        elif args.command=="pdb-info":
            from .pdb_symbols import info
            r=info(args.input,authorized=args.authorized,pdb=args.pdb)
        elif args.command=="pdb-symbols":
            from .pdb_symbols import symbols
            r=symbols(args.input,authorized=args.authorized,pdb=args.pdb,contains=args.contains,kind=args.kind,limit=args.limit)
        elif args.command=="oracle-request":
            from .oracle import request
            r=request(args.packet,args.cases,args.out,authorized=args.authorized,repeats=args.repeats,timeout=args.timeout)
        elif args.command=="oracle-import":
            from .oracle import import_result
            r=import_result(args.request,args.observations,args.out,authorized=args.authorized,newlines=args.newlines,harness=args.harness)
        elif args.command=="bepinex-inspect":
            from .bepinex import inspect
            r=inspect(args.input,authorized=args.authorized)
        elif args.command=="bepinex-review":
            from .bepinex import review
            r=review(args.root,authorized=args.authorized,process=args.process)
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
        # Two proposals can agree with each other and still both miss the original's results.
        if args.command=="session-behavior" and r.get("oracle",{}).get("status","all_meet")!="all_meet":return 1
        return 0 if r["status"] in _GOOD else 1
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
