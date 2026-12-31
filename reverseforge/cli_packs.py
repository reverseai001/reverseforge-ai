"""Commands for the packages of games: list one without unpacking it and take one file out. Short output, because agents pay for it."""
import json
from pathlib import Path

COMMANDS=("pack-list","pack-take","pack-assets")
def register(sub):
    p=sub.add_parser("pack-list",help="What lies in a package of a game (VBF, PAK and UTOC of Unreal Engine, .archive of REDengine 4, BSA and BA2 of Bethesda), from its index. Nothing is unpacked");p.add_argument("file",type=Path);p.add_argument("--find",help="Only paths with this text. In an archive without names, a whole path finds its file");p.add_argument("--limit",type=int,default=50);p.add_argument("--hash",action="store_true",help="Also read the files shown to their end and give their SHA-256")
    p=sub.add_parser("pack-take",help="Copy one file out of a package of a game to a folder, as a new file");p.add_argument("file",type=Path);p.add_argument("path",help="As pack-list shows it");p.add_argument("folder",type=Path);p.add_argument("--authorized",action="store_true",help="You may read this package")
    p=sub.add_parser("pack-assets",help="Which files of a package are textures, materials, models and shaders, by their bytes: formats, sizes, classes, and what each one names");p.add_argument("file",type=Path);p.add_argument("--find",help="Only paths with this text");p.add_argument("--limit",type=int,default=30,help="Rows shown. The counts are of everything that was read");p.add_argument("--global",dest="shared",type=Path,help="The global.utoc of the game, for a mod that comes without it")
def run(args,parser):
    from . import inside
    try:
        if args.command=="pack-take":r=inside.take(args.file,args.path,args.folder.absolute(),authorized=args.authorized)
        elif args.command=="pack-assets":
            from . import assets
            if not 0<=args.limit<=assets.MOST_ROWS:raise ValueError("The limit goes from 0 to 2000")
            r=assets.survey(args.file,find=args.find,most=args.limit,shared=args.shared)
        else:
            if not 1<=args.limit<=100_000:raise ValueError("The limit goes from 1 to 100000")
            kind=inside.pack_kind(args.file);d=inside.packed(args.file,kind,most=args.limit,find=args.find,hashed=inside.MOST_HASHED if args.hash else -1)
            if not args.hash:
                for x in d["files"]:
                    x.pop("sha256")
                    if x["note"]=="large":x["note"]=None
                d.pop("without_hash");d.pop("limits");d["scope"]="The names and sizes are the ones that the package declares. No content was read."
            d["files"]=[{k:v for k,v in x.items() if v is not None} for x in d["files"]];r=d
    except (ValueError,OSError) as e:parser.error(str(e))
    print(json.dumps(r,ensure_ascii=False,separators=(",",":")));return 0
