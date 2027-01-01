"""Commands for textures and for measuring graphics."""
import json
import sys
from pathlib import Path

COMMANDS=("texture-purpose","texture-learn","texture-forget","texture-set","texture-versions","texture-classify","texture-models","texture-upscale","texture-dds","texture-dds-info","frame-report","frame-compare")

def _dds(p,need):
    p.add_argument("--format",required=need,default="png",choices=(*(() if need else ("png",)),"rgba8","bc1","bc3","bc4","bc5","bc7"));p.add_argument("--header",choices=("auto","legacy","dx10"),default="auto",help="auto: legacy for bc1 and bc3, dx10 for the others");p.add_argument("--encoder",choices=("etcpak","texconv"),default="etcpak",help="For bc7; texconv only on Windows");p.add_argument("--no-mipmaps",dest="mips",action="store_false")

def _frames(p):p.add_argument("--application",help="Name of the program, if the capture has several");p.add_argument("--skip-seconds",type=float,default=0,help="Leave out the start of each capture, for example loading")

def register(sub):
    p=sub.add_parser("texture-purpose",help="What textures are for (color, normal, roughness, packed channels and so on), from the materials of the project, the format, the pixels and names, and how sure that is");p.add_argument("files",type=Path,nargs="+");p.add_argument("--materials",type=Path,help="Folder of an open project (Unity, Godot, glTF, .nif) whose materials may name them");p.add_argument("--authorized",action="store_true",help="You may read these files")
    p=sub.add_parser("texture-learn",help="Learn from the materials of a project how it names its textures, for all later projects. Only words and counts are kept");p.add_argument("folder",type=Path);p.add_argument("--authorized",action="store_true",help="You may read this project")
    p=sub.add_parser("texture-forget",help="What one source taught counts no more");p.add_argument("source",help="S-..., as texture-learn gave it");p.add_argument("why")
    p=sub.add_parser("texture-set",help="A whole folder of textures: read it, group it and plan it. The folder is never changed");p.add_argument("action",choices=("add","scan","list","show","plan","run","status","files","methods"));p.add_argument("root",type=Path,help="Folder of the project");p.add_argument("what",nargs="?",help="add: the folder with textures. Else the ID of a set");p.add_argument("--authorized",action="store_true");p.add_argument("--follow",action="store_true",help="scan: tell each step, and end when standard input closes");p.add_argument("--device",choices=("cpu","gpu"),help="run: where the model calculates. It is never exchanged");p.add_argument("--sample",action="store_true",help="run: only a few textures of each group");p.add_argument("--find",help="files: only textures with these words in their place");p.add_argument("--only",choices=("planned","ready","missing","failed","out","hidden"),help="files: only textures in this state")
    p=sub.add_parser("texture-versions",help="Every texture that single texture jobs made, with its original, method, size and time");p.add_argument("root",type=Path)
    p=sub.add_parser("texture-classify",help="Suggest what each texture in a folder is: color, normal map, data and so on");p.add_argument("folder",type=Path);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-models",help="Every AI model for textures that was looked at: purpose, license, origin, bytes, and whether it is here; or download some");p.add_argument("--download",action="store_true",help="Get the two Real-ESRGAN models, about 64 MB each, from github.com, or the ones that --only names, from their fixed addresses");p.add_argument("--only",nargs="+",metavar="ID",help="With --download: these models of the list");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-dds",help="Write one texture as DDS with mipmaps, without enlarging it");p.add_argument("source",type=Path);p.add_argument("--out",type=Path,required=True,help="New folder for image.dds and receipt.json");p.add_argument("--class",dest="kind",required=True,help="color, cutout, data, normal, normal-xy or ui");_dds(p,True);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-dds-info",help="Show format, size and mipmaps of a DDS file, and write a level as PNG");p.add_argument("source",type=Path);p.add_argument("--png",type=Path,help="New PNG file");p.add_argument("--level",type=int,default=0);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-upscale",help="Enlarge one texture 2 or 4 times. For many files, use a texture-upscale job");p.add_argument("source",type=Path);p.add_argument("--out",type=Path,required=True,help="New folder for image.png and receipt.json")
    p.add_argument("--class",dest="kind",required=True,help="color, cutout, data, normal, normal-xy or ui");p.add_argument("--scale",type=int,choices=(2,4),default=2);p.add_argument("--backend",choices=("lanczos","realesrgan"),default="lanczos");p.add_argument("--edges",choices=("mirror","wrap"),default="mirror",help="wrap for textures that repeat")
    p.add_argument("--model",choices=("x4plus","x2plus"),default="x4plus",help="x2plus is faster at scale 2, but less faithful");p.add_argument("--tones",choices=("source","model"),default="source",help="source: keep the colors of the original over larger areas");p.add_argument("--device",choices=("auto","cpu","gpu"),default="auto");p.add_argument("--precision",choices=("fp32","fp16"),default="fp32");p.add_argument("--tile",type=int,help="Largest tile side; without it, the free GPU memory decides");p.add_argument("--memory-percent",type=int,default=80,help="Share of the free GPU memory to plan with");_dds(p,False);p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("frame-report",help="Frame times from a PresentMon capture");p.add_argument("capture",type=Path);_frames(p)
    p=sub.add_parser("frame-compare",help="Compare PresentMon captures from before and after a change");p.add_argument("--before",type=Path,nargs="+",required=True);p.add_argument("--after",type=Path,nargs="+",required=True);_frames(p)

def run(args,parser):
    try:
        if args.command.startswith("frame-"):
            from . import presentmon
            o={"application":args.application,"skip_seconds":args.skip_seconds};r=presentmon.report(args.capture,**o) if args.command=="frame-report" else presentmon.compare(args.before,args.after,**o);print(json.dumps(r,indent=2,ensure_ascii=False));return 0
        if args.command in ("texture-purpose","texture-learn","texture-forget"):
            from . import purpose
            if args.command=="texture-purpose":
                if not args.authorized:raise ValueError("Explicit authorization required")
                known=purpose.sources();r=[purpose.one(p,materials=args.materials,known=known) for p in args.files]
            else:r=purpose.learn(args.folder,authorized=args.authorized) if args.command=="texture-learn" else purpose.forget(args.source,args.why)
            print(json.dumps(r,ensure_ascii=False,separators=(",",":")));return 0
        if args.command=="texture-set":
            from . import texture_sets
            print(json.dumps(texture_sets.main(args),ensure_ascii=False,**({} if args.follow else {"indent":2})));return 0
        if args.command=="texture-versions":
            from . import filecare
            print(json.dumps(filecare.versions(args.root),indent=2,ensure_ascii=False));return 0
        from . import tiles,upscale as u
        if args.command=="texture-classify":r=u.classify(args.folder,authorized=args.authorized)
        elif args.command=="texture-models":r=u.download(authorized=args.authorized,only=args.only) if args.download else u.models()
        elif args.command=="texture-dds-info":
            from . import dds
            r=dds.info(args.source,authorized=args.authorized)
            if args.png:
                from PIL import Image
                d=dds.read(args.source)
                if not 0<=args.level<len(d["levels"]):raise ValueError("The file has no such level")
                with args.png.open("xb") as f:Image.fromarray(dds.decode(d,args.level)).save(f,format="PNG")
        elif args.command=="texture-dds":
            if not args.authorized:raise ValueError("Explicit authorization required")
            o={"format":args.format,"header":args.header,"encoder":args.encoder};u.check(args.kind,1,"lanczos","mirror",**o);r=u.enlarge_file(args.source,args.out,kind=args.kind,scale=1,mips=args.mips,**o)
        else:
            if not args.authorized:raise ValueError("Explicit authorization required")
            o={} if args.format=="png" else {"header":args.header,"encoder":args.encoder};u.check(args.kind,args.scale,args.backend,args.edges,args.format,**o);model=limit=None
            if args.out.exists():raise ValueError("Choose a new output folder")
            if args.backend=="realesrgan":model=u.Model(args.model,args.scale,device=args.device,precision=args.precision);limit=tiles.budget(model,percent=args.memory_percent,tile=args.tile)
            r=u.enlarge_file(args.source,args.out,kind=args.kind,scale=args.scale,edges=args.edges,tones=args.tones,model=model,limit=limit,format=args.format,mips=args.mips,**o,tick=lambda done,total:print(f"{done}/{total} rows",file=sys.stderr))
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0
    except ImportError as e:parser.exit(2,f"Error: {e.name} is missing. Install the textures extra\n")
    except (ValueError,OSError,SyntaxError) as e:parser.exit(2,f"Error: {e}\n")
