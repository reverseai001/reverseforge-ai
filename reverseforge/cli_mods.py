"""Commands that search what exists: mods with filters, and projects, packages, documentation and answers. See docs/MOD_SCOUT.md.
Also the build of a C# mod, settings files of several mods merged field by field, and 7z and RAR packages as ZIP."""
import json
from pathlib import Path

COMMANDS=("mod-games","mod-options","mod-search","research","research-read","research-list","research-clear","mod-build","package-open","mod-merge")

def register(sub):
    kinds=("mod","textures","shaders")
    p=sub.add_parser("mod-games",help="The ID of a game in each mod site");p.add_argument("game");p.add_argument("--allow-network",action="store_true")
    p=sub.add_parser("mod-options",help="Categories, tags, languages and loaders that one site names for a game");p.add_argument("source",metavar="SITE=GAME",help="Such as nexus=skyrimspecialedition");p.add_argument("--kind",choices=kinds,default="mod");p.add_argument("--allow-network",action="store_true")
    p=sub.add_parser("mod-search",help="Search mods in several sites with filters; says which filter each site applied");p.add_argument("text",nargs="?");p.add_argument("--in",dest="sources",action="append",required=True,metavar="SITE=GAME",help="Such as nexus=skyrimspecialedition; more than once is possible")
    p.add_argument("--description",action="store_true",help="Look into the descriptions too");p.add_argument("--kind",choices=kinds,default="mod");p.add_argument("--sort",choices=("relevance","downloads","unique","likes","created","updated","name"),default="relevance")
    for k in ("category","without-category"):p.add_argument("--"+k,action="append",default=[],metavar="SITE=NAME")
    for k in ("tag","without-tag"):p.add_argument("--"+k,action="append",default=[])
    p.add_argument("--days",type=int,help="Only the last days");p.add_argument("--days-of",choices=("updated","created"),default="updated")
    for k in ("author","game-version","loader","language","license"):p.add_argument("--"+k)
    for k,t in (("min-downloads",None),("min-likes",None),("min-size","Bytes"),("max-size","Bytes")):p.add_argument("--"+k,type=int,help=t)
    p.add_argument("--dependencies",choices=("with","without"));p.add_argument("--adult",action="store_true",help="Do not leave out adult content");p.add_argument("--deprecated",action="store_true",help="Do not leave out abandoned mods")
    p.add_argument("--page",type=int,default=1);p.add_argument("--per-page",type=int,choices=(10,20,30,50),default=20);p.add_argument("--allow-network",action="store_true")

    from . import research
    p=sub.add_parser("research",help="Search public services for what already exists; the answer is kept in the project and shared with its agents");p.add_argument("root",type=Path);p.add_argument("kind",choices=research.KINDS);p.add_argument("text");p.add_argument("--game",help="For mods");p.add_argument("--version");p.add_argument("--place",choices=research.PLACES,help="Only one package index");p.add_argument("--page",type=int,default=1);p.add_argument("--again",action="store_true",help="Ask the services again");p.add_argument("--allow-network",action="store_true")
    p=sub.add_parser("research-read",help="Read the page of one result");p.add_argument("root",type=Path);p.add_argument("id",metavar="SOURCE:NAME");p.add_argument("--offset",type=int,default=0);p.add_argument("--allow-network",action="store_true")
    p=sub.add_parser("research-list",help="Searches that the project keeps");p.add_argument("root",type=Path)
    p=sub.add_parser("research-clear",help="Delete the kept searches of the project");p.add_argument("root",type=Path);p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("mod-build",help="Compile the C# source of a mod against the DLLs of the linked game. Without --authorized: what would be used, and what is missing");p.add_argument("root",type=Path);p.add_argument("files",nargs="+",metavar="ID",help=".cs, .csproj, .dll or .zip files of the project");p.add_argument("--game",metavar="G-ID");p.add_argument("--name",help="Name of the DLL");p.add_argument("--approve",help="Code of a list of files that you have seen");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("package-open",help="The content of a 7z or RAR package of the project as a ZIP, with a program of this computer");p.add_argument("root",type=Path);p.add_argument("file",metavar="ID");p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("mod-merge",help="The same JSON or INI file in several mods: which fields disagree, and a merged file when nothing is left to decide");p.add_argument("files",nargs="+",metavar="MOD=FILE");p.add_argument("--original",type=Path,help="The file as the game has it; without it, a removed field cannot be told from one that was never there")
    p.add_argument("--choose",action="append",default=[],metavar="FIELD=MOD",help="Which mod decides a field that is in conflict, or 'original'");p.add_argument("--out",type=Path,help="New file for the result");p.add_argument("--authorized",action="store_true")

def _pair(v):
    site,sep,name=v.partition("=")
    if not sep or not name:raise ValueError(f"Write SITE=NAME instead of {v[:80]}")
    return site,name
def _groups(rows):
    out={}
    for site,name in map(_pair,rows):out.setdefault(site,[]).append(name)
    return out

def run(args,parser):
    from . import modsearch,research
    try:
        if args.command in ("mod-build","package-open"):
            from . import archives,capabilities,modbuild
            r=archives.as_zip(args.root,args.file,authorized=args.authorized) if args.command=="package-open" else modbuild.start(args.root,args.files,game=args.game,name=args.name,approve=args.approve,authorized=True) if args.authorized else modbuild.plan(args.root,args.files,args.game,capabilities.discover(args.root))
            print(json.dumps(r,indent=2,ensure_ascii=False));return 0
        if args.command=="mod-merge":
            from .mod_merge import merge
            files=dict(map(_pair,args.files))
            if len(files)!=len(args.files) or any("=" not in x for x in args.choose):raise ValueError("Give each mod once, and choices as FIELD=MOD")
            r=merge(files,base=args.original,choices=dict(x.rsplit("=",1) for x in args.choose),output=args.out,authorized=args.authorized);print(json.dumps(r,indent=2,ensure_ascii=False));return 1 if r["status"]=="conflicts" else 0
        if args.command.startswith("research"):
            from .projects import _root
            root=_root(args.root);r=research.look(root,args.kind,args.text,game=args.game,place=args.place,version=args.version,page=args.page,again=args.again,allow_network=args.allow_network) if args.command=="research" else research.read(root,args.id,offset=args.offset,allow_network=args.allow_network) if args.command=="research-read" else research.clear(root,authorized=args.authorized) if args.command=="research-clear" else research.history(root)
        elif args.command=="mod-games":r=modsearch.games(args.game,allow_network=args.allow_network)
        elif args.command=="mod-options":r=modsearch.options(*_pair(args.source),args.kind,allow_network=args.allow_network)
        else:
            q={k:getattr(args,k) for k in ("text","kind","sort","author","game_version","loader","language","license","min_downloads","min_likes","min_size","max_size","dependencies","adult","deprecated","page","per_page")}
            q.update(sources=dict(map(_pair,args.sources)),fields=["name","description"] if args.description else ["name"],tags=args.tag,without_tags=args.without_tag,categories=_groups(args.category),without_categories=_groups(args.without_category),period={"of":args.days_of,"days":args.days} if args.days else None)
            r=modsearch.search(q,allow_network=args.allow_network)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0
    except (ValueError,OSError) as e:parser.exit(2,f"Error: {e}\n")
