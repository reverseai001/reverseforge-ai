"""Commands for the packages of games: list one without unpacking it, take one file out, study it with what is known, and put changed files into a new one. Short output, because agents pay for it."""
import json
from pathlib import Path

COMMANDS=("pack-list","pack-odd","pack-take","pack-assets","pack-study","pack-shaders","pack-plan","pack-edit","pack-carry","pack-check","graphics-plan","graphics-run","graphics-show","specialist-start","specialist-go","specialist-tell","specialist-show")
def register(sub):
    p=sub.add_parser("pack-list",help="What lies in a package of a game (VBF, PAK and UTOC of Unreal Engine, .archive of REDengine 4, BSA and BA2 of Bethesda, bundles of Unity), from its index. Nothing is unpacked");p.add_argument("file",type=Path);p.add_argument("--find",help="Only paths with this text. In an archive without names, a whole path finds its file");p.add_argument("--limit",type=int,default=50);p.add_argument("--hash",action="store_true",help="Also read the files shown to their end and give their SHA-256")
    p=sub.add_parser("pack-odd",help="Why some files of a .vbf cannot be read: counts only, without a path of the game, so the answer can be shown to others");p.add_argument("file",type=Path);p.add_argument("--names",action="store_true",help="Also the paths, for your own eyes");p.add_argument("--look",metavar="WORDS",help="Also open the .phyre files with these words in their path, and count why some are no texture that is read here")
    p=sub.add_parser("pack-take",help="Copy one file out of a package of a game to a folder, as a new file");p.add_argument("file",type=Path);p.add_argument("path",help="As pack-list shows it");p.add_argument("folder",type=Path);p.add_argument("--as",dest="form",choices=("png","dds","glb","json"),help="A texture as a picture (.dds, and textures of Unreal Engine 4 and 5), or a model as .glb for Blender (.nif of the Creation Engine with its movements, animations of Skyrim and Fallout 4 in .hkx, meshes and animations of Unity, and .uasset of Unreal with the program of docs/PACOTES.md)");p.add_argument("--textures",type=Path,action="append",default=[],help="With glb: another package that holds its textures; for a mod of Unreal, the global.utoc of the game");p.add_argument("--engine",help="With glb: the version of Unreal, such as 5.1, when the game does not say it");p.add_argument("--names",type=Path,help="With glb: a .usmap of this game, when you have one");p.add_argument("--authorized",action="store_true",help="You may read this package")
    p=sub.add_parser("pack-assets",help="Which files of a package are textures, materials, models and shaders, by their bytes: formats, sizes, classes, and what each one names");p.add_argument("file",type=Path);p.add_argument("--find",help="Only paths with this text");p.add_argument("--limit",type=int,default=30,help="Rows shown. The counts are of everything that was read");p.add_argument("--global",dest="shared",type=Path,help="The global.utoc of the game, for a mod that comes without it")
    p=sub.add_parser("pack-study",help="Everything about a package: what each file is and who uses it. What was read before comes from memory, so a second look or a new version costs little");p.add_argument("file",type=Path);p.add_argument("--find",help="Show only paths with this text");p.add_argument("--limit",type=int,default=20);p.add_argument("--global",dest="shared",type=Path,help="global.utoc of the game");p.add_argument("--fresh",action="store_true",help="Read it all again")
    p=sub.add_parser("pack-shaders",help="The shaders in a container of Unreal Engine 5: how many for each stage, and which material uses which. From the index of the engine, so it also works where the code is packed");p.add_argument("file",type=Path);p.add_argument("--find",help="Only materials with this text in their path");p.add_argument("--take",type=Path,metavar="FOLDER",help="Write the shaders of the one material that --find names. Code packed with Oodle needs ooz on this computer");p.add_argument("--library",help="With --take: only from libraries with this text in their name, such as SM6");p.add_argument("--authorized",action="store_true",help="With --take: you may read this package");p.add_argument("--limit",type=int,default=20)
    p=sub.add_parser("pack-plan",help="Before a file of a package is changed: what it is, who names it, how it would be written");p.add_argument("file",type=Path);p.add_argument("path");p.add_argument("--beside",type=Path,action="append",default=[],help="A plugin (.esm, .esp, .esl, .omwaddon) that may name it too")
    p=sub.add_parser("pack-edit",help="A new package with changed files (BSA, BA2, VBF, bundles of Unity; with --only-changed also PAK and UTOC of Unreal). The old one is only read. A PNG becomes a texture in the format of the old one, a .glb that pack-take made goes back into its model");p.add_argument("file",type=Path);p.add_argument("out",type=Path);p.add_argument("--put",nargs=2,metavar=("PATH","FILE"),action="append",required=True);p.add_argument("--use",choices=("color","cutout","ui","normal","normal-xy","data"),help="What the textures are for. Without it, a guess from the name and the format");p.add_argument("--mipmaps",choices=("keep","all","none"),default="keep");p.add_argument("--only-changed",action="store_true",help="A small archive with only these files, for games that load several. For Unreal its name ends with _P; a .utoc comes with its .ucas and .pak");p.add_argument("--authorized",action="store_true",help="You may change this package")
    p=sub.add_parser("pack-carry",help="After an update of the game: put a change that was made before into the new version of the package, where the files under it are still the same. Without --out it only says what fits");p.add_argument("receipt",type=Path);p.add_argument("file",type=Path,help="The new version of the package");p.add_argument("--out",type=Path);p.add_argument("--leave-changed",action="store_true",help="Go on without the files that the update changed too");p.add_argument("--authorized",action="store_true",help="You may read and change this package")
    p=sub.add_parser("pack-check",help="Whether a changed package, and the original, are still the ones of the receipt");p.add_argument("receipt",type=Path,help="The receipt; or, with --witness, a package");p.add_argument("--original",type=Path);p.add_argument("--witness",nargs="?",const="",metavar="PROGRAM",help="Let a program that you have open the package too: repak for PAK, retoc for UTOC, bsatool of OpenMW for BSA. Without PROGRAM it is looked for on the PATH")
    p=sub.add_parser("graphics-plan",help="From a wish in plain words, such as 'ground textures 2x with ai', to a plan for one package: what is possible, why not, and what else. Nothing changes");p.add_argument("file",type=Path);p.add_argument("wish");p.add_argument("folder",type=Path,help="A new folder for the plan and what it makes");p.add_argument("--beside",type=Path,action="append",default=[],help="Another package whose models use these textures");p.add_argument("--put",nargs=2,metavar=("PATH","FILE"),action="append",default=[],help="A file that you changed, such as a .glb from Blender or a PNG: it goes into the same new package");p.add_argument("--largest",type=int,default=4096,help="No texture gets larger than this");p.add_argument("--loose",action="store_true",help="Only for a .vbf: the changed files alone, as open files for a file loader, instead of a whole new package");p.add_argument("--model",help="One of texture-models for every color texture. Without it, the one that was measured as nearest for each kind, of those on this computer");p.add_argument("--goal",choices=("faithful","detailed","fast"),default="detailed");p.add_argument("--authorized",action="store_true",help="You may read this package")
    p=sub.add_parser("graphics-run",help="Carry out the plan of a folder: a new package, checked, with the steps to install and to go back. Goes on where it stopped");p.add_argument("folder",type=Path);p.add_argument("--device",choices=("auto","gpu","cpu"),default="auto");p.add_argument("--authorized",action="store_true",help="You may change this package")
    p=sub.add_parser("graphics-show",help="Where a graphics plan is, step by step");p.add_argument("folder",type=Path)
    p=sub.add_parser("specialist-start",help="A guide for a person who knows no tools: looks at an installed game and a wish, and finds the way step by step. Nothing of the game changes");p.add_argument("game",type=Path,help="The folder of the game, or one of its packages");p.add_argument("wish",help="Such as 'texturas do chão 2x', 'mudar o modelo 3D da espada'");p.add_argument("folder",type=Path,help="A new folder for this case, outside of the game");p.add_argument("--authorized",action="store_true",help="You may read and change this game")
    p=sub.add_parser("specialist-go",help="Do every step of a case that needs no person, and name the next one that does");p.add_argument("folder",type=Path);p.add_argument("--pick",action="append",default=[],metavar="PATH",help="The file of the package that you want to change");p.add_argument("--device",choices=("auto","gpu","cpu"),default="auto");p.add_argument("--engine",metavar="VERSION",help="For a model of Unreal: 5.1 or 4.27, when the program file of the game does not say it");p.add_argument("--names",type=Path,help="For a model of Unreal: a .usmap file with the names of its properties");p.add_argument("--authorized",action="store_true",help="You may read and change this game")
    p=sub.add_parser("specialist-tell",help="Say whether the change was seen in the game");p.add_argument("folder",type=Path);p.add_argument("seen",choices=("yes","no"));p.add_argument("--note",help="What was seen, or what went wrong. It stays in the case")
    p=sub.add_parser("specialist-show",help="Where a case is, and its one next step");p.add_argument("folder",type=Path)
def run(args,parser):
    from . import inside
    try:
        if args.command.startswith("specialist-"):
            from . import specialist as x
            r=x.start(args.game,args.wish,args.folder,authorized=args.authorized) if args.command=="specialist-start" else x.go(args.folder,pick=args.pick,authorized=args.authorized,device=args.device,engine=args.engine,names=args.names) if args.command=="specialist-go" else x.tell(args.folder,args.seen=="yes",note=args.note) if args.command=="specialist-tell" else x.show(args.folder)
        elif args.command.startswith("graphics-"):
            from . import graphics
            if args.command=="graphics-plan" and len(dict(args.put))!=len(args.put):raise ValueError("The same file of the package is named twice")
            r=graphics.plan(args.file,args.wish,args.folder,beside=args.beside,put=dict(args.put),authorized=args.authorized,most=args.largest,model=args.model,goal=args.goal,loose=args.loose) if args.command=="graphics-plan" else graphics.run(args.folder,authorized=args.authorized,device=args.device) if args.command=="graphics-run" else graphics.show(args.folder)
        elif args.command=="pack-odd":
            from . import vbf
            r=vbf.odd(args.file,names=args.names,look=args.look)
        elif args.command=="pack-take" and args.form:
            from . import rework
            r=rework.picture(args.file,args.path,args.folder.absolute(),args.form,authorized=args.authorized,beside=args.textures,engine=args.engine,names=args.names)
        elif args.command=="pack-take":r=inside.take(args.file,args.path,args.folder.absolute(),authorized=args.authorized)
        elif args.command=="pack-study":
            from . import studies
            if not 0<=args.limit<=2000:raise ValueError("The limit goes from 0 to 2000")
            r=studies.short(studies.study(args.file,shared=args.shared,fresh=args.fresh),find=args.find,most=args.limit)
        elif args.command=="pack-shaders":
            from . import shaders
            if not 0<=args.limit<=2000:raise ValueError("The limit goes from 0 to 2000")
            r=shaders.take(args.file,args.take,find=args.find or "",library=args.library,authorized=args.authorized) if args.take else shaders.survey(args.file,find=args.find,most=args.limit)
        elif args.command in ("pack-plan","pack-edit","pack-carry","pack-check"):
            from . import rework
            if args.command=="pack-plan":r=rework.plan(args.file,args.path,beside=args.beside)
            elif args.command=="pack-carry":r=rework.carry(args.receipt,args.file,args.out,leave=args.leave_changed,authorized=args.authorized)
            elif args.command=="pack-check":r=rework.check(args.receipt,args.original,args.witness)
            else:
                if len(dict(args.put))!=len(args.put):raise ValueError("The same file of the package is named twice")
                r=(rework.patch if args.only_changed else rework.edit)(args.file,args.out,dict(args.put),use=args.use,mips={"keep":None,"all":True,"none":False}[args.mipmaps],authorized=args.authorized)
                if args.only_changed and r["from"]["package"]=="VBF":to=args.out.with_name(args.out.stem+"_open");r["open_files"]={"folder":str(to),"files":rework.lay(r["receipt"],to)}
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
