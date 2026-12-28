"""Commands for enlarging textures."""
import json
import sys
from pathlib import Path

COMMANDS=("texture-classify","texture-models","texture-upscale")

def register(sub):
    p=sub.add_parser("texture-classify",help="Suggest what each texture in a folder is: color, normal map, data and so on");p.add_argument("folder",type=Path);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-models",help="Show the pinned Real-ESRGAN models, or download them");p.add_argument("--download",action="store_true",help="Get missing models, about 64 MB each, from github.com");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-upscale",help="Enlarge one texture 2 or 4 times. For many files, use a texture-upscale job");p.add_argument("source",type=Path);p.add_argument("--out",type=Path,required=True,help="New folder for image.png and receipt.json")
    p.add_argument("--class",dest="kind",required=True,help="color, cutout, data, normal, normal-xy or ui");p.add_argument("--scale",type=int,choices=(2,4),default=2);p.add_argument("--backend",choices=("lanczos","realesrgan"),default="lanczos");p.add_argument("--edges",choices=("mirror","wrap"),default="mirror",help="wrap for textures that repeat")
    p.add_argument("--model",choices=("x4plus","x2plus"),default="x4plus",help="x2plus is faster at scale 2, but less faithful");p.add_argument("--tones",choices=("source","model"),default="source",help="source: keep the colors of the original over larger areas");p.add_argument("--device",choices=("auto","cpu","gpu"),default="auto");p.add_argument("--precision",choices=("fp32","fp16"),default="fp32");p.add_argument("--tile",type=int,help="Largest tile side; without it, the free GPU memory decides");p.add_argument("--memory-percent",type=int,default=80,help="Share of the free GPU memory to plan with");p.add_argument("--authorized",action="store_true")

def run(args,parser):
    try:
        from . import tiles,upscale as u
        if args.command=="texture-classify":r=u.classify(args.folder,authorized=args.authorized)
        elif args.command=="texture-models":r=u.download(authorized=args.authorized) if args.download else u.models()
        else:
            if not args.authorized:raise ValueError("Explicit authorization required")
            u.check(args.kind,args.scale,args.backend,args.edges);model=limit=None
            if args.out.exists():raise ValueError("Choose a new output folder")
            if args.backend=="realesrgan":model=u.Model(args.model,args.scale,device=args.device,precision=args.precision);limit=tiles.budget(model,percent=args.memory_percent,tile=args.tile)
            r=u.enlarge_file(args.source,args.out,kind=args.kind,scale=args.scale,edges=args.edges,tones=args.tones,model=model,limit=limit,tick=lambda done,total:print(f"{done}/{total} rows",file=sys.stderr))
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0
    except ImportError as e:parser.exit(2,f"Error: {e.name} is missing. Install the textures extra\n")
    except (ValueError,OSError,SyntaxError) as e:parser.exit(2,f"Error: {e}\n")
