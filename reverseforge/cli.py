import argparse
import json
from pathlib import Path
from .analysis import analyze
from . import cli_android,cli_cloud,cli_desktop,cli_handover,cli_jobs,cli_knowledge,cli_mcp,cli_memory,cli_mods,cli_packs,cli_storage,cli_studio,cli_textures,cli_tools,cli_types

def main(argv=None):
    parser=argparse.ArgumentParser(prog="reverseforge")
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("analyze",help="Identify an authorized file and create evidence report")
    p.add_argument("input",type=Path)
    p.add_argument("--out",type=Path,default=Path("runs/latest"))
    p.add_argument("--authorized",action="store_true",help="Confirm permission to analyze the file")
    p.add_argument("--external-tools",action="store_true",help="Use local readelf/objdump when appropriate")
    g=sub.add_parser("decompile",help="Optional, bounded Ghidra headless export")
    g.add_argument("input",type=Path)
    g.add_argument("--out",type=Path,required=True)
    g.add_argument("--ghidra-home",type=Path,required=True)
    g.add_argument("--max-functions",type=int,default=100)
    g.add_argument("--timeout",type=int,default=300)
    g.add_argument("--max-types",type=int,default=500,help="Structures and unions to export; 0 skips them")
    g.add_argument("--project",type=Path,help="Keep the Ghidra project in this empty folder, so that --after can go on without a new analysis")
    g.add_argument("--after",type=Path,help="Go on from this earlier run that reached its limit: read the next functions with the project in --project, and write one run with all of them")
    g.add_argument("--authorized",action="store_true")
    v=sub.add_parser("verify-demo",help="Compare original checked-in C fixtures")
    v.add_argument("--out",type=Path,required=True)
    v.add_argument("--seed",type=int,default=2026)
    v.add_argument("--random-cases",type=int,default=100)
    e=sub.add_parser("prepare",help="Generate bounded agent evidence from a Ghidra run")
    e.add_argument("run",type=Path)
    e.add_argument("--out",type=Path,required=True)
    e.add_argument("--authorized",action="store_true")
    e.add_argument("--max-functions",type=int,default=30)
    e.add_argument("--max-chars",type=int,default=120000)
    e.add_argument("--layout",type=Path,action="append",default=[],help="dwarf-layout, type-layout or ghidra-type JSON report of the same binary; repeatable")
    e.add_argument("--role",choices=("reconstruct","review","test"),default="reconstruct")
    q=sub.add_parser("validate-proposal",help="Check proposal structure and evidence references")
    q.add_argument("packet",type=Path)
    q.add_argument("proposal",type=Path)
    batch=sub.add_parser("session-init",help="Create a private work session for the chosen agents")
    batch.add_argument("packet",type=Path)
    batch.add_argument("--agent",action="append",choices=("gpt","claude","gemini"),help="Repeatable; default gpt and claude")
    batch.add_argument("--out",type=Path,required=True)
    add=sub.add_parser("session-import",help="Import a manually produced proposal")
    add.add_argument("session",type=Path);add.add_argument("provider",choices=("gpt","claude","gemini"));add.add_argument("proposal",type=Path)
    run=sub.add_parser("session-generate",help="Opt-in API request; may incur charges")
    run.add_argument("session",type=Path);run.add_argument("provider",choices=("gpt","claude","gemini"))
    run.add_argument("--model",required=True);run.add_argument("--max-output-tokens",type=int,default=4096)
    run.add_argument("--authorized",action="store_true");run.add_argument("--allow-network",action="store_true")
    diff=sub.add_parser("session-compare",help="Compare collected candidates without executing them")
    diff.add_argument("session",type=Path)
    check=sub.add_parser("session-syntax",help="Opt-in isolated C/C++ syntax check; no execution")
    check.add_argument("session",type=Path);check.add_argument("provider",choices=("gpt","claude","gemini"))
    check.add_argument("--layout-header",help="Proposed header to check against the packet layout evidence")
    check.add_argument("--include-inferred",action="store_true",help="Also check Ghidra's inferred layouts")
    check.add_argument("--image",required=True);check.add_argument("--authorized",action="store_true")
    for name in ("session-build","session-semantic-review","session-revision"):
        x=sub.add_parser(name);x.add_argument("session",type=Path);x.add_argument("provider",choices=("gpt","claude","gemini"))
        x.add_argument("--out",type=Path,required=True);x.add_argument("--authorized",action="store_true")
        if name=="session-build":x.add_argument("--image",required=True)
        elif name=="session-semantic-review":
            for arg in ("build_report","contract","observations"):x.add_argument(arg,type=Path)
        else:x.add_argument("feedback",type=Path)
    pi=sub.add_parser("project-init",help="Create an independent local project")
    pi.add_argument("root",type=Path);pi.add_argument("--slug",required=True);pi.add_argument("--title",required=True)
    pi.add_argument("--authorized",action="store_true")
    for name in ("project-status","project-history","project-verify-artifacts"):
        ps=sub.add_parser(name);ps.add_argument("root",type=Path)
    pc=sub.add_parser("project-task",help="Record a task transition with a revision check")
    pc.add_argument("root",type=Path);pc.add_argument("task");pc.add_argument("action",choices=("add","claim","submit","review-pass","review-changes","approve","release","attach"))
    pc.add_argument("--project-id",required=True);pc.add_argument("--revision",type=int,required=True)
    pc.add_argument("--actor",choices=("human","gpt","claude","gemini"),required=True)
    pc.add_argument("--note",required=True);pc.add_argument("--priority",type=int,default=3)
    pc.add_argument("--depends",action="append",default=[])
    pc.add_argument("--artifact",help="Relative file under the project runs/ directory")
    tp=sub.add_parser("tool-plan",help="Choose static tools and supported mod workflow")
    tp.add_argument("target",type=Path,nargs="?");tp.add_argument("--engine",choices=("godot","unity","unreal","fabric"));tp.add_argument("--authorized",action="store_true")
    ti=sub.add_parser("tool-inspect",help="Run an opt-in static adapter")
    ti.add_argument("target",type=Path);ti.add_argument("--tool",choices=("javap","wasm-objdump","ilspycmd","jadx","rabin2"),required=True);ti.add_argument("--out",type=Path,required=True);ti.add_argument("--class-name");ti.add_argument("--authorized",action="store_true")
    mod=sub.add_parser("mod-scaffold",help="Generate an original mod scaffold")
    mod.add_argument("--slug",required=True);mod.add_argument("--out",type=Path,required=True);mod.add_argument("--authorized",action="store_true")
    mod.add_argument("--kind",choices=("godot","rules-demo","unity","unreal","godot-mod","ue4ss-lua","skse","bepinex","bepinex6-il2cpp","melonloader","fabric","reshade"),default="godot")
    md=sub.add_parser("mod-demo",help="Run original data-only scoring fixture")
    md.add_argument("--rules",type=Path);md.add_argument("--coins",type=int,required=True);md.add_argument("--enemies",type=int,required=True);md.add_argument("--finished",action="store_true")
    ep=sub.add_parser("engine-profile",help="Inventory engine/backend filename clues")
    ep.add_argument("root",type=Path);ep.add_argument("--authorized",action="store_true");ep.add_argument("--max-entries",type=int,default=4000)
    dp=sub.add_parser("dependencies",help="List statically declared native dependencies")
    dp.add_argument("target",type=Path);dp.add_argument("--out",type=Path,required=True);dp.add_argument("--authorized",action="store_true")
    ri=sub.add_parser("mod-release-init",help="Create a release metadata template")
    ri.add_argument("manifest",type=Path);ri.add_argument("--slug",required=True);ri.add_argument("--channel",choices=("common","nexus"),required=True)
    rp=sub.add_parser("mod-package",help="Package explicitly authorized mod files")
    rp.add_argument("manifest",type=Path);rp.add_argument("--payload",type=Path,required=True);rp.add_argument("--out",type=Path,required=True);rp.add_argument("--authorized",action="store_true")
    rv=sub.add_parser("mod-release-verify",help="Verify mod archive receipt without extraction")
    rv.add_argument("out",type=Path)
    tx=sub.add_parser("texture-inspect",help="Inspect an authorized texture")
    tx.add_argument("source",type=Path);tx.add_argument("--authorized",action="store_true")
    tg=sub.add_parser("texture-generate",help="Generate original procedural PBR-like material")
    tg.add_argument("--style",choices=("stone","wood","metal"),required=True);tg.add_argument("--size",type=int,default=256);tg.add_argument("--seed",type=int,default=2026);tg.add_argument("--out",type=Path,required=True);tg.add_argument("--authorized",action="store_true")
    tc=sub.add_parser("texture-convert",help="Convert authorized texture to PNG/TGA/DDS")
    tc.add_argument("source",type=Path);tc.add_argument("--format",choices=("png","tga","dds"),required=True);tc.add_argument("--compression",choices=("none","DXT1","DXT5"),default="none");tc.add_argument("--normal-y-flip",action="store_true");tc.add_argument("--out",type=Path,required=True);tc.add_argument("--authorized",action="store_true")
    tm=sub.add_parser("texture-mipmaps",help="Generate separate PNG mip levels")
    tm.add_argument("source",type=Path);tm.add_argument("--semantic",choices=("color","data","normal"),required=True);tm.add_argument("--out",type=Path,required=True);tm.add_argument("--authorized",action="store_true")
    iv=sub.add_parser("file-inventory",help="Stream local file hashes without reading entire files")
    iv.add_argument("root",type=Path);iv.add_argument("--out",type=Path);iv.add_argument("--max-entries",type=int,default=10000);iv.add_argument("--authorized",action="store_true")
    pp=sub.add_parser("mod-package-parts",help="Stream independent ZIP parts for large mod releases")
    pp.add_argument("manifest",type=Path);pp.add_argument("--payload",type=Path,required=True);pp.add_argument("--out",type=Path,required=True);pp.add_argument("--part-mib",type=int,default=1024);pp.add_argument("--authorized",action="store_true")
    pv=sub.add_parser("mod-verify-parts",help="Stream-verify independent release ZIPs")
    pv.add_argument("out",type=Path)
    bi=sub.add_parser("texture-batch-init",help="Inventory authorized color textures for resumable 2x processing")
    bi.add_argument("source",type=Path);bi.add_argument("--out",type=Path,required=True);bi.add_argument("--backend",choices=("lanczos","realesrgan"),required=True);bi.add_argument("--script",type=Path);bi.add_argument("--weights",type=Path);bi.add_argument("--authorized",action="store_true")
    br=sub.add_parser("texture-batch-run",help="Process a limited number of pending color textures")
    br.add_argument("source",type=Path);br.add_argument("out",type=Path);br.add_argument("--limit",type=int,default=20);br.add_argument("--script",type=Path);br.add_argument("--weights",type=Path);br.add_argument("--authorized",action="store_true")
    bs=sub.add_parser("texture-batch-status",help="Verify resumable texture results")
    bs.add_argument("out",type=Path)
    mp=sub.add_parser("mod-plan",help="Plan prerequisites and acceptance tests for a mod category")
    mp.add_argument("kind",choices=("texture","qol","offline-cheat","bugfix","dlss","ray-reconstruction","blackwell"));mp.add_argument("--authorized",action="store_true")
    pd=sub.add_parser("practice-demo",help="Original offline practice and QoL fixture")
    pd.add_argument("--damage",type=int,required=True);pd.add_argument("--practice",action="store_true");pd.add_argument("--qol",action="store_true");pd.add_argument("--online",action="store_true")
    cg=sub.add_parser("callgraph",help="Build verified static call/reference graph")
    cg.add_argument("run",type=Path);cg.add_argument("--out",type=Path,required=True);cg.add_argument("--authorized",action="store_true")
    mr=sub.add_parser("match-runs",help="Find the same functions in two Ghidra runs, for example two versions")
    mr.add_argument("reference",type=Path,help="Run of the program whose names are known");mr.add_argument("run",type=Path);mr.add_argument("--report",type=Path);mr.add_argument("--named",type=Path,help="New folder: a copy of RUN with the names of the reference");mr.add_argument("--weak",action="store_true",help="Also carry names found only by their place");mr.add_argument("--authorized",action="store_true")
    lm=sub.add_parser("library-make",help="Make a reference of a library from a Ghidra run that has its names; it keeps no code")
    lm.add_argument("run",type=Path);lm.add_argument("--name",required=True);lm.add_argument("--version",default="");lm.add_argument("--only",help="Pattern for the names that belong to the library");lm.add_argument("--without",type=Path,action="append",default=[],help="Reference whose functions are left out, such as the C library; repeatable");lm.add_argument("--out",type=Path,required=True);lm.add_argument("--authorized",action="store_true")
    lf=sub.add_parser("library-find",help="Which known libraries a program without names contains, and which function is which")
    lf.add_argument("run",type=Path);lf.add_argument("references",type=Path,nargs="+");lf.add_argument("--report",type=Path);lf.add_argument("--named",type=Path,help="New folder: a copy of RUN with the names of the recognized functions");lf.add_argument("--authorized",action="store_true")
    pc=sub.add_parser("pseudo-c",help="Write the pseudo-C of a Ghidra run as files that a C compiler accepts, and say what is doubtful")
    pc.add_argument("run",type=Path);pc.add_argument("--address",action="append",help="Only this function; repeatable");pc.add_argument("--out",type=Path,required=True);pc.add_argument("--check",action="store_true",help="Ask gcc or clang whether each file is correct C; nothing is run");pc.add_argument("--authorized",action="store_true")
    bug=sub.add_parser("bug-review",help="Compare baseline and revised regression observations")
    bug.add_argument("before",type=Path);bug.add_argument("after",type=Path);bug.add_argument("--out",type=Path,required=True);bug.add_argument("--authorized",action="store_true")
    bd=sub.add_parser("bug-demo",help="Compile and test original intentionally buggy/fixed fixtures")
    bd.add_argument("--out",type=Path,required=True)
    sy=sub.add_parser("symbolic-compare",help="Compare explicit bounded bit-vector models using optional Z3")
    sy.add_argument("spec",type=Path);sy.add_argument("--timeout-ms",type=int,default=2000);sy.add_argument("--authorized",action="store_true")
    for name,help_text in (("dwarf-layout","Read named structure from ELF debug information"),("angr-cfg","Recover named ELF function's static control flow")):
        ev=sub.add_parser(name,help=help_text)
        ev.add_argument("input",type=Path);ev.add_argument("name");ev.add_argument("--authorized",action="store_true")
    lr=sub.add_parser("layout-compare",help="Compare observed DWARF member layout of two authorized ELF files")
    lr.add_argument("target",type=Path);lr.add_argument("candidate",type=Path);lr.add_argument("target_name");lr.add_argument("candidate_name");lr.add_argument("--mapping",type=Path);lr.add_argument("--authorized",action="store_true")
    sr=sub.add_parser("mod-sdk-review",help="Validate SDK descriptors and rehearse disposable installation/removal")
    sr.add_argument("scaffold",type=Path);sr.add_argument("--rehearse",action="store_true");sr.add_argument("--authorized",action="store_true")
    sp=sub.add_parser("mod-stack-plan",help="Resolve reviewed exact-version mod catalog and detect conflicts")
    sp.add_argument("spec",type=Path);sp.add_argument("--authorized",action="store_true")
    sr=sub.add_parser("mod-stack-rehearse",help="Rehearse stack install and reversal in disposable copy")
    sr.add_argument("spec",type=Path);sr.add_argument("fixture",type=Path);sr.add_argument("--authorized",action="store_true")
    sf=sub.add_parser("mod-stack-release-files",help="Import verified release receipt file inventory")
    sf.add_argument("release",type=Path);sf.add_argument("--authorized",action="store_true")
    fc=sub.add_parser("mod-fabric-catalog",help="Build a mod-stack catalog from Fabric metadata in authorized local JARs")
    fc.add_argument("intake",type=Path);fc.add_argument("jars",type=Path);fc.add_argument("--out",type=Path,help="Fresh file for the mod-stack-plan input");fc.add_argument("--authorized",action="store_true")
    lc=sub.add_parser("mod-loader-catalog",help="Build a mod-stack catalog from declared loader metadata in authorized local files")
    lc.add_argument("intake",type=Path);lc.add_argument("files",type=Path);lc.add_argument("--loader",required=True,choices=("fabric","quilt","forge","neoforge","thunderstore"))
    lc.add_argument("--out",type=Path,help="Fresh file for the mod-stack-plan input");lc.add_argument("--authorized",action="store_true")
    sk=sub.add_parser("skse-inspect",help="Read declared version data from an authorized SKSE64 plugin without loading it")
    sk.add_argument("plugin",type=Path);sk.add_argument("--runtime",help="Game version, such as 1.6.1170");sk.add_argument("--store",choices=("steam","gog","epic"),default="steam")
    sk.add_argument("--skse",help="Installed SKSE64 version, such as 2.2.6");sk.add_argument("--address-library",choices=("present","absent","unknown"),default="unknown");sk.add_argument("--authorized",action="store_true")
    ue=sub.add_parser("ue4ss-review",help="Review which UE4SS mods an authorized Mods folder would start")
    ue.add_argument("mods",type=Path);ue.add_argument("--extra-mods",type=Path,action="append",default=[],metavar="DIR",help="Another Mods folder, lowest priority first; repeatable");ue.add_argument("--controlling-list",type=Path,metavar="FILE",help="The file that ControllingModsTxt names");ue.add_argument("--authorized",action="store_true")
    la=sub.add_parser("layout-assertions",help="Generate compile-time checks from packet layout evidence")
    la.add_argument("packet",type=Path);la.add_argument("--header",required=True);la.add_argument("--language",choices=("c","cpp"),default="c");la.add_argument("--include-inferred",action="store_true",help="Also check Ghidra's inferred layouts");la.add_argument("--out",type=Path,required=True)
    rm=sub.add_parser("roadmap",help="Show the shared engine roadmap")
    rm.add_argument("--file",type=Path,default=Path("docs/roadmap.json"));rm.add_argument("--agent");rm.add_argument("--markdown",action="store_true")
    ig=sub.add_parser("integrations",help="Outside tools by technology: how each could be connected, its license and how far that is")
    ig.add_argument("--file",type=Path,default=Path("docs/integrations.json"));ig.add_argument("--markdown",action="store_true")
    for k in ("technology","level","plan","text"):ig.add_argument("--"+k)
    ig.add_argument("--limit",type=int,default=20);ig.add_argument("--offset",type=int,default=0)
    ap=sub.add_parser("agent-prompt",help="Print a short start prompt for one agent")
    ap.add_argument("agent");ap.add_argument("--file",type=Path,default=Path("docs/roadmap.json"));ap.add_argument("--project",type=Path,help="Private project ledger instead of the engine")
    cli_types.register(sub);cli_android.register(sub);cli_knowledge.register(sub);cli_memory.register(sub);cli_packs.register(sub);cli_handover.register(sub);cli_desktop.register(sub);cli_jobs.register(sub);cli_storage.register(sub);cli_textures.register(sub);cli_studio.register(sub);cli_mcp.register(sub);cli_cloud.register(sub);cli_tools.register(sub);cli_mods.register(sub)
    ms=sub.add_parser("mod-scout",help="Plan or opt into bounded mod metadata discovery")
    ms.add_argument("game");ms.add_argument("feature");ms.add_argument("--version");ms.add_argument("--edition")
    ms.add_argument("--provider",action="append",choices=("github","gamebanana","nexus","modrinth","thunderstore"),default=[])
    ms.add_argument("--gamebanana-id",type=int);ms.add_argument("--nexus-domain");ms.add_argument("--thunderstore-community",help="The name after /c/ in the address, such as lethal-company");ms.add_argument("--pages",type=int,default=1,help="1 to 3 pages per source");ms.add_argument("--allow-network",action="store_true");ms.add_argument("--limit",type=int,default=10)
    mv=sub.add_parser("mod-versions",help="Newest releases of one mod page and what they declare about a game version");mv.add_argument("url");mv.add_argument("--game-version");mv.add_argument("--loader");mv.add_argument("--limit",type=int,default=10);mv.add_argument("--allow-network",action="store_true")
    mr=sub.add_parser("mod-review",help="Review candidate version and reuse permission evidence");mr.add_argument("record",type=Path);mr.add_argument("--authorized",action="store_true")
    mi=sub.add_parser("mod-intake",help="Hash and inventory an authorized local ZIP without extraction");mi.add_argument("archive",type=Path);mi.add_argument("--source",required=True);mi.add_argument("--authorized",action="store_true")
    mf=sub.add_parser("mod-source-fetch",help="Fetch selected reviewed public GitHub text files at a pinned commit")
    mf.add_argument("record",type=Path);mf.add_argument("--commit",required=True);mf.add_argument("--file",action="append",required=True);mf.add_argument("--out",type=Path,required=True);mf.add_argument("--authorized",action="store_true");mf.add_argument("--allow-network",action="store_true")
    args=parser.parse_args(argv)
    if args.command in cli_types.COMMANDS:return cli_types.run(args,parser)
    if args.command in cli_android.COMMANDS:return cli_android.run(args,parser)
    if args.command in cli_knowledge.COMMANDS:return cli_knowledge.run(args,parser)
    if args.command in cli_desktop.COMMANDS:return cli_desktop.run(args,parser)
    if args.command in cli_packs.COMMANDS:return cli_packs.run(args,parser)
    if args.command in cli_handover.COMMANDS:return cli_handover.run(args,parser)
    if args.command in cli_memory.COMMANDS:return cli_memory.run(args,parser)
    if args.command in cli_jobs.COMMANDS:return cli_jobs.run(args,parser)
    if args.command in cli_storage.COMMANDS:return cli_storage.run(args,parser)
    if args.command in cli_textures.COMMANDS:return cli_textures.run(args,parser)
    if args.command in cli_studio.COMMANDS:return cli_studio.run(args,parser)
    if args.command in cli_mcp.COMMANDS:return cli_mcp.run(args,parser)
    if args.command in cli_cloud.COMMANDS:return cli_cloud.run(args,parser)
    if args.command in cli_tools.COMMANDS:return cli_tools.run(args,parser)
    if args.command in cli_mods.COMMANDS:return cli_mods.run(args,parser)
    if args.command in ("roadmap","agent-prompt"):
        from .roadmap import status,markdown,prompt
        try:
            if args.command=="agent-prompt":print(prompt(args.file,args.agent,args.project),end="")
            elif args.markdown:print(markdown(args.file),end="")
            else:print(json.dumps(status(args.file,args.agent),indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command=="integrations":
        from .integrations import look,markdown
        try:print(markdown(args.file),end="") if args.markdown else print(json.dumps(look(args.file,**{k:getattr(args,k) for k in ("technology","level","plan","text","limit","offset")}),indent=2,ensure_ascii=False));return 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("skse-inspect","ue4ss-review"):
        try:
            if args.command=="skse-inspect":
                from .skse_plugin import inspect
                r=inspect(args.plugin,authorized=args.authorized,runtime=args.runtime,store=args.store,skse=args.skse,address_library=args.address_library)
            else:
                from .ue4ss import review
                r=review(args.mods,authorized=args.authorized,extra=args.extra_mods,controlling=args.controlling_list)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0 if r["status"] in ("inspected","declared_compatible","consistent") else 1
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command=="layout-assertions":
        from .evidence import load_packet
        from .layout_evidence import assertions
        try:
            r=assertions(load_packet(args.packet),args.header,args.language,include_inferred=args.include_inferred)
            with args.out.open("x",encoding="utf-8",newline="\n") as f:f.write(r.pop("source"))
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("mod-fabric-catalog","mod-loader-catalog"):
        from .mod_loaders import catalog
        try:
            fabric=args.command=="mod-fabric-catalog"
            r=catalog(args.intake,args.jars if fabric else args.files,loader="fabric" if fabric else args.loader,authorized=args.authorized)
            if args.out and r["stack_spec"] is not None:
                with args.out.open("x",encoding="utf-8",newline="\n") as f:json.dump(r["stack_spec"],f,indent=2,ensure_ascii=False)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 1 if r["status"]=="blocked" else 0
        except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("mod-stack-plan","mod-stack-rehearse","mod-stack-release-files"):
        from .mod_stack import plan,rehearse,release_files
        try:
            if args.command=="mod-stack-plan":r=plan(args.spec,authorized=args.authorized)
            elif args.command=="mod-stack-rehearse":r=rehearse(args.spec,args.fixture,authorized=args.authorized)
            else:r=release_files(args.release,authorized=args.authorized)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 1 if r.get("status") in ("blocked","search_limit","rehearsal_failed") else 0
        except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("layout-compare","mod-sdk-review"):
        try:
            if args.command=="layout-compare":
                from .layout_review import compare
                r=compare(args.target,args.candidate,args.target_name,args.candidate_name,mapping_path=args.mapping,authorized=args.authorized)
            else:
                from .sdk_review import review
                r=review(args.scaffold,authorized=args.authorized,rehearse=args.rehearse)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0 if r["status"] in ("observed_layout_match","descriptor_checked","rehearsal_passed") else 1
        except (ValueError,OSError,TypeError,KeyError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("mod-scout","mod-versions","mod-review","mod-intake","mod-source-fetch"):
        from .mod_scout import discover,review,intake,fetch_source,versions
        try:
            if args.command=="mod-scout":r=discover(args.game,args.feature,version=args.version,edition=args.edition,providers=args.provider,gamebanana_id=args.gamebanana_id,nexus_domain=args.nexus_domain,thunderstore_community=args.thunderstore_community,pages=args.pages,allow_network=args.allow_network,limit=args.limit)
            elif args.command=="mod-versions":r=versions(args.url,game_version=args.game_version,loader=args.loader,allow_network=args.allow_network,limit=args.limit)
            elif args.command=="mod-review":r=review(args.record,authorized=args.authorized)
            elif args.command=="mod-intake":r=intake(args.archive,args.source,authorized=args.authorized)
            else:r=fetch_source(args.record,args.commit,args.file,args.out,authorized=args.authorized,allow_network=args.allow_network)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 1 if args.command=="mod-scout" and any(x["status"]!="ok" for x in r["provider_status"]) else 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("dwarf-layout","angr-cfg"):
        from .binary_evidence import dwarf_layout,angr_cfg
        try:
            r=(dwarf_layout if args.command=="dwarf-layout" else angr_cfg)(args.input,args.name,authorized=args.authorized)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0 if r["status"] in ("found","observed") else 1
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command=="symbolic-compare":
        from .symbolic import compare
        try:
            r=compare(args.spec,authorized=args.authorized,timeout_ms=args.timeout_ms)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0 if r["status"]=="equivalent_in_model" else 1
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command=="match-runs":
        from .match import compare,carry
        try:
            if args.report and args.report.exists():raise ValueError("Choose a fresh report file")
            r=carry(args.reference,args.run,args.named,authorized=args.authorized,weak=args.weak) if args.named else compare(args.reference,args.run,authorized=args.authorized)
            if args.report:args.report.write_text((args.named/"match.json").read_text(encoding="utf-8") if args.named else json.dumps(r,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
            print(json.dumps({k:v for k,v in r.items() if k not in ("functions","only_a","only_b")},indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("library-make","library-find","pseudo-c"):
        from . import libraries,pseudo
        try:
            if args.command=="library-make":r=libraries.make(args.run,args.out,name=args.name,version=args.version,only=args.only,without=args.without,authorized=args.authorized)
            elif args.command=="pseudo-c":r=pseudo.write(args.run,args.out,addresses=args.address,checked=args.check,authorized=args.authorized)
            else:
                if args.report and args.report.exists():raise ValueError("Choose a fresh report file")
                r=libraries.name(args.run,args.references,args.named,authorized=args.authorized) if args.named else libraries.recognize(args.run,args.references,authorized=args.authorized)
                if args.report:args.report.write_text((args.named/"libraries.json").read_text(encoding="utf-8") if args.named else json.dumps(r,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
            print(json.dumps({k:v for k,v in r.items() if k!="functions" or type(v) is int},indent=2,ensure_ascii=False));return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("callgraph","bug-review","bug-demo"):
        from .callgraph import graph
        from .bugforge import review,demo
        import subprocess
        try:
            if args.command=="callgraph":r=graph(args.run,args.out,authorized=args.authorized)
            elif args.command=="bug-review":r=review(args.before,args.after,args.out,authorized=args.authorized)
            else:r=demo(args.out)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("file-inventory","mod-package-parts","mod-verify-parts","texture-batch-init","texture-batch-run","texture-batch-status","mod-plan","practice-demo"):
        from .largefiles import inventory,package_parts,verify_parts
        from .texture_batch import init,run,status
        from .mod_profiles import plan,practice_demo
        import subprocess
        import zipfile
        try:
            if args.command=="file-inventory":
                r=inventory(args.root,authorized=args.authorized,max_entries=args.max_entries)
                if args.out:
                    if args.root.resolve() in args.out.resolve().parents:raise ValueError("Store inventory outside input root")
                    with args.out.open("x",encoding="utf-8",newline="\n") as f:json.dump(r,f,indent=2,ensure_ascii=False)
                    r={"files":len(r["files"]),"total_bytes":r["total_bytes"],"partial":r["partial"],"inventory":str(args.out)}
            elif args.command=="mod-package-parts":r=package_parts(args.manifest,args.payload,args.out,authorized=args.authorized,part_mib=args.part_mib)
            elif args.command=="mod-verify-parts":r=verify_parts(args.out)
            elif args.command=="texture-batch-init":r=init(args.source,args.out,backend=args.backend,authorized=args.authorized,script=args.script,weights=args.weights)
            elif args.command=="texture-batch-run":r=run(args.source,args.out,authorized=args.authorized,limit=args.limit,script=args.script,weights=args.weights)
            elif args.command=="texture-batch-status":r=status(args.out)
            elif args.command=="mod-plan":r=plan(args.kind,authorized=args.authorized)
            else:r=practice_demo(damage=args.damage,practice=args.practice,qol=args.qol,offline=not args.online)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError,subprocess.TimeoutExpired,zipfile.BadZipFile) as e:parser.exit(2,f"Error: {e}\n")
    if args.command.startswith("texture-"):
        from .textureforge import inspect,generate,convert,mipmaps
        try:
            if args.command=="texture-inspect":r=inspect(args.source,authorized=args.authorized)
            elif args.command=="texture-generate":r=generate(args.out,style=args.style,size=args.size,seed=args.seed,authorized=args.authorized)
            elif args.command=="texture-convert":r=convert(args.source,args.out,format=args.format,compression=args.compression,normal_y_flip=args.normal_y_flip,authorized=args.authorized)
            else:r=mipmaps(args.source,args.out,semantic=args.semantic,authorized=args.authorized)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError,SyntaxError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("mod-release-init","mod-package","mod-release-verify"):
        from .releases import template, package, verify
        try:
            if args.command=="mod-release-init":r=template(args.manifest,args.slug,args.channel)
            elif args.command=="mod-package":r=package(args.manifest,args.payload,args.out,authorized=args.authorized)
            else:r=verify(args.out)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError,KeyError,TypeError,AttributeError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("engine-profile","dependencies"):
        from .engine_profile import profile
        from .dependencies import dependencies
        try:
            r=profile(args.root,authorized=args.authorized,max_entries=args.max_entries) if args.command=="engine-profile" else dependencies(args.target,args.out,authorized=args.authorized)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 1 if args.command=="dependencies" and r["tool"]["status"]!="ok" else 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("tool-plan","tool-inspect","mod-scaffold","mod-demo"):
        from .toolkit import plan,inspect
        from .modding import SCAFFOLDS,score_demo
        try:
            if args.command=="tool-plan":r=plan(args.target,engine=args.engine,authorized=args.authorized)
            elif args.command=="tool-inspect":r=inspect(args.target,args.out,args.tool,authorized=args.authorized,class_name=args.class_name)
            elif args.command=="mod-demo":r=score_demo(args.rules,coins=args.coins,enemies=args.enemies,finished=args.finished)
            else:r=SCAFFOLDS[args.kind](args.out,args.slug,authorized=args.authorized)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 1 if args.command=="tool-inspect" and r["result"]["status"]!="ok" else 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command.startswith("project-"):
        from .projects import init,status,history,change,verify_artifacts
        try:
            if args.command=="project-init":r=init(args.root,args.slug,args.title,authorized=args.authorized)
            elif args.command=="project-status":r=status(args.root)
            elif args.command=="project-history":r=history(args.root)
            elif args.command=="project-verify-artifacts":r=verify_artifacts(args.root)
            else:r=change(args.root,args.project_id,args.revision,args.task,args.action,args.actor,args.note,
                          priority=args.priority,depends=args.depends,artifact=args.artifact)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command.startswith("session-"):
        from .session import DEFAULT_AGENTS,init_session,import_proposal,run_provider,compare
        try:
            if args.command=="session-init":r=init_session(args.packet,args.out,args.agent or DEFAULT_AGENTS)
            elif args.command=="session-import":r=import_proposal(args.session,args.provider,args.proposal)
            elif args.command=="session-generate":r=run_provider(args.session,args.provider,args.model,args.max_output_tokens,
                allow_network=args.allow_network,authorized=args.authorized)
            elif args.command=="session-compare":r=compare(args.session)
            elif args.command=="session-build":
                from .validation import build
                r=build(args.session,args.provider,args.image,args.out,authorized=args.authorized)
            elif args.command=="session-semantic-review":
                from .validation import semantic_review
                r=semantic_review(args.session,args.provider,args.build_report,args.contract,args.observations,args.out,authorized=args.authorized)
            elif args.command=="session-revision":
                from .validation import revision
                r=revision(args.session,args.provider,args.feedback,args.out,authorized=args.authorized)
            else:
                from .buildcheck import syntax_check
                r=syntax_check(args.session,args.provider,args.image,authorized=args.authorized,layout_header=args.layout_header,include_inferred=args.include_inferred)
            print(json.dumps(r,indent=2,ensure_ascii=False))
            return 1 if r.get("status") in ("invalid","syntax_failed","build_failed","runner_error","needs_revision") else 0
        except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
    if args.command in ("prepare","validate-proposal"):
        try:
            if args.command=="prepare":
                from .evidence import prepare
                result=prepare(args.run,args.out,authorized=args.authorized,max_functions=args.max_functions,
                               max_chars=args.max_chars,role=args.role,layouts=args.layout)
                print(json.dumps({"packet_id":result["packet_id"],"selected_functions":len(result["selected_functions"]),
                                  "partial":result["partial"]},indent=2))
                return 0
            from .proposals import validate
            result=validate(args.packet,args.proposal)
            print(json.dumps(result,indent=2))
            return 0 if result["status"]=="ready_for_human_review" else 1
        except (ValueError,OSError) as e:
            parser.exit(2,f"Error: {e}\n")
    if args.command=="verify-demo":
        from .verify import compare_demo
        try:
            result=compare_demo(args.out,seed=args.seed,random_cases=args.random_cases)
        except (ValueError,OSError) as e:
            parser.exit(2,f"Error: {e}\n")
        print(json.dumps({k:result[k] for k in ("status","total_cases","passed","failed")},indent=2))
        return 0 if result["status"]=="passed" else 1
    if args.command=="decompile":
        from .ghidra import decompile
        try:
            result=decompile(args.input,args.out,args.ghidra_home,authorized=args.authorized,
                             max_functions=args.max_functions,timeout=args.timeout,max_types=args.max_types,project=args.project,after=args.after)
        except (ValueError,OSError) as e:
            parser.exit(2,f"Error: {e}\n")
        print(json.dumps({k:v for k,v in result.items() if k not in ("stdout","stderr")},indent=2))
        return 0 if result.get("status")=="ok" else 1
    try:
        report=analyze(args.input,args.out,authorized=args.authorized,external_tools=args.external_tools)
    except (ValueError,OSError) as e:
        parser.exit(2,f"Error: {e}\n")
    print(json.dumps({"format":report["input"]["format"],"architecture":report["input"]["architecture"],
                      "next_step":report["next_step"],"report":str(args.out/"report.json")},indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
