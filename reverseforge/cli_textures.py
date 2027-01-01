"""Commands for textures and for measuring graphics."""
import json
import sys
from pathlib import Path

COMMANDS=("texture-purpose","texture-learn","texture-forget","texture-set","texture-kinds","texture-packs","texture-versions","texture-classify","texture-models","texture-advice","texture-profile","texture-map","normal-convention","texture-trial","texture-upscale","texture-dds","texture-dds-info","frame-report","frame-compare")

def _dds(p,need):
    p.add_argument("--format",required=need,default="png",choices=(*(() if need else ("png",)),"rgba8","bc1","bc3","bc4","bc5","bc7"));p.add_argument("--header",choices=("auto","legacy","dx10"),default="auto",help="auto: legacy for bc1 and bc3, dx10 for the others");p.add_argument("--encoder",choices=("etcpak","texconv"),default="etcpak",help="For bc7; texconv only on Windows");p.add_argument("--no-mipmaps",dest="mips",action="store_false")

def _frames(p):p.add_argument("--application",help="Name of the program, if the capture has several");p.add_argument("--skip-seconds",type=float,default=0,help="Leave out the start of each capture, for example loading")

def register(sub):
    p=sub.add_parser("texture-purpose",help="What textures are for (color, normal, roughness, packed channels and so on), from the materials of the project, the format, the pixels and names, and how sure that is");p.add_argument("files",type=Path,nargs="+");p.add_argument("--materials",type=Path,help="Folder of an open project (Unity, Godot, glTF, .nif) whose materials may name them");p.add_argument("--authorized",action="store_true",help="You may read these files")
    p=sub.add_parser("texture-learn",help="Learn from the materials of a project how it names its textures, for all later projects. Only words and counts are kept");p.add_argument("folder",type=Path);p.add_argument("--authorized",action="store_true",help="You may read this project")
    p=sub.add_parser("texture-forget",help="What one source taught counts no more");p.add_argument("source",help="S-..., as texture-learn gave it");p.add_argument("why")
    p=sub.add_parser("texture-set",help="A whole folder of textures: read it, group it and plan it. The folder is never changed");p.add_argument("action",choices=("add","scan","list","show","plan","settle","run","status","files","methods","clean"));p.add_argument("root",type=Path,help="Folder of the project");p.add_argument("what",nargs="?",help="add: the folder with textures. Else the ID of a set");p.add_argument("--authorized",action="store_true");p.add_argument("--follow",action="store_true",help="scan: tell each step, and end when standard input closes");p.add_argument("--device",choices=("cpu","gpu"),help="run: where the model calculates. It is never exchanged");p.add_argument("--sample",action="store_true",help="run: only a few textures of each group");p.add_argument("--find",help="files: only textures with these words in their place");p.add_argument("--only",choices=("planned","ready","missing","failed","out","hidden"),help="files: only textures in this state")
    p.add_argument("--compare",action="store_true",help="run: the same few textures with each model that is here, instead of the plan");p.add_argument("--models",nargs="+",metavar="ID",help="methods and run --compare: only these models");p.add_argument("--control",action="store_true",help="methods and run --compare: the exact method (Lanczos) too, as a control for the numbers. It is no remaster and is left out without this")
    p.add_argument("--profile",help="settle: take this profile (texture-profile), or none");p.add_argument("--maps",choices=("keep","exact"),help="settle: keep leaves normal maps, data and writing as they are; exact enlarges them by calculation, without a model");p.add_argument("--method",choices=("best","classic"),help="settle: classic makes everything without a model");p.add_argument("--kinds",nargs="+",choices=("comparisons","old","packed"),help="clean: what to take away");p.add_argument("--zips",type=Path,nargs="+",help="clean packed: the finished ZIPs that hold the results");p.add_argument("--approve",metavar="CODE",help="clean: the code of the list. Without it nothing is removed")
    p.add_argument("--scale",type=int,choices=(1,2,4),help="settle: for the whole folder");p.add_argument("--model",help="settle: an id of texture-models, or auto for the advice texture by texture");p.add_argument("--goal",choices=("faithful","detailed","fast","remaster","creative"),help="settle: what auto looks for");p.add_argument("--normal-model",help="settle: an id, or none");p.add_argument("--format",choices=("same","png","dds"),help="settle");p.add_argument("--proposed",action="store_true",help="settle: take the plan that an agent proposed (show tells it)");p.add_argument("--rules",type=Path,help="settle: a JSON list of rules for some textures: [{\"where\": {\"object\": \"creatures\"}, \"scale\": 4, \"model\": \"pbrify-v4\"}]")
    p=sub.add_parser("texture-kinds",help="What the textures of a folder show, what kind of map each is and what it is made of, with how sure that is and who says so");p.add_argument("action",choices=("sort","list","correct","packs","tell","eye"));p.add_argument("root",type=Path,nargs="?",help="Folder of the project");p.add_argument("set",nargs="?",help="The ID of texture-set");p.add_argument("--game",help="Id of a knowledge pack (texture-kinds packs), or none");p.add_argument("--where",nargs="+",metavar="WHAT=VALUE",help="object=ground,sky stuff=wood map=normal group=monster path=**/door_*");p.add_argument("--to",nargs="+",metavar="WHAT=VALUE",help="correct: object=, map= or stuff= with its new value, or auto")
    p.add_argument("--paths",nargs="+",help="correct and tell: textures by their path");p.add_argument("--find",help="list: words of the path");p.add_argument("--limit",type=int,default=50);p.add_argument("--offset",type=int,default=0);p.add_argument("--only-here",action="store_true",help="correct: learn nothing from it for other projects");p.add_argument("--file",type=Path,help="packs: take this knowledge pack");p.add_argument("--models",type=Path,nargs="+",metavar="PLACE",help="sort: folders or packages of the game whose models (.nif, glTF, PhyreEngine, REDengine) say what wears each texture; needs --authorized");p.add_argument("--look",action="store_true",help="sort: a model also looks at the pictures (eye --authorized gets it, 1.5 GB). It answers only stone and wood, and only when sure");p.add_argument("--authorized",action="store_true",help="You may read these files")
    p=sub.add_parser("texture-packs",help="Finished textures as mods that can be installed one by one, by kind of object, map, material or scale, with manifest, sums, licenses and the way out");p.add_argument("action",choices=("take","plan","build","check"));p.add_argument("what",type=Path,help="take: a package of a game. plan and build: the folder of the project. check: a finished ZIP");p.add_argument("set",nargs="?",help="plan and build: the ID of texture-set");p.add_argument("--more",type=Path,nargs="+",help="check: other ZIPs, to see what two of them both hold");p.add_argument("--out",type=Path,help="take and build: a new folder");p.add_argument("--find",nargs="+",metavar="PATTERN",help="take: only these, like **/c1004/**")
    p.add_argument("--by",choices=("object","map","stuff","group","scale","all"),default="object");p.add_argument("--scales",type=int,nargs="+",choices=(2,4),help="One pack for each scale, as alternatives. Without it, the scales of the plan");p.add_argument("--custom",type=Path,help="A JSON list of packs: [{\"title\": \"...\", \"parts\": [{\"where\": {\"object\": \"sky\"}, \"scale\": 2, \"model\": \"pbrify-v4\"}]}]");p.add_argument("--model",help="Only results of this model, or none for the exact method");p.add_argument("--game",help="Id of a knowledge pack");p.add_argument("--base",help="Where the chosen folder lies in the game, if its path does not say it");p.add_argument("--package",type=Path,help="The package, or a folder, with the original files, for games that need them (FFXII)")
    p.add_argument("--title");p.add_argument("--version",default="1.0.0");p.add_argument("--partial",action="store_true",help="Also when something is missing. The packs say so in their name");p.add_argument("--fomod",action="store_true",help="One more ZIP that asks what to install (Mod Organizer 2, Vortex)");p.add_argument("--game-folder",type=Path,help="check: what lies in these places of the game");p.add_argument("--authorized",action="store_true",help="You may read and use these files")
    p=sub.add_parser("texture-versions",help="Every texture that single texture jobs made, with its original, method, size and time");p.add_argument("root",type=Path)
    p=sub.add_parser("texture-classify",help="Suggest what each texture in a folder is: color, normal map, data and so on");p.add_argument("folder",type=Path);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-models",help="Every AI model for textures that was looked at: purpose, license, origin, bytes, and whether it is here; or download some");p.add_argument("--download",action="store_true",help="Get PBRify Upscaler V4 and PBRify SPAN V4 (CC0-1.0, 149 MB), or the ones that --only names, from their fixed addresses");p.add_argument("--only",nargs="+",metavar="ID",help="With --download: these models of the list");p.add_argument("--import",dest="bring",type=Path,metavar="FILE",help="Take a model file that you have (.pth, .safetensors). It is copied beside the others and never given to anybody");p.add_argument("--license",help="--import: under which license you have it, when the list does not know the file");p.add_argument("--name",help="--import: its name");p.add_argument("--scale",type=int,choices=(2,4),help="--import: how many times it enlarges");p.add_argument("--for",dest="reads",nargs="+",choices=("color","cutout","normal","normal-xy"),help="--import: what it was made for");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-profile",help="Your own order of models by kind of object, material, map and goal. What you saw with your eyes stands above every measured number");p.add_argument("action",choices=("list","show","edit","remove"));p.add_argument("profile",nargs="?",help="Its id, for example remaster");p.add_argument("--where",nargs="+",metavar="WHAT=VALUE",help="edit: only for these, like object=ground stuff=stone map=albedo");p.add_argument("--models",nargs="+",metavar="ID",help="edit: models in your order, the best first. The first one that is here is used, and none outside of the order");p.add_argument("--scale",type=int,choices=(2,4));p.add_argument("--goal",choices=("faithful","detailed","fast","remaster","creative"));p.add_argument("--keep",action="store_true",help="edit --where: these keep the original");p.add_argument("--maps",choices=("keep","exact"));p.add_argument("--name");p.add_argument("--note",help="edit: what you saw, in your words");p.add_argument("--rule",type=int,help="remove: only the rule with this number")
    p=sub.add_parser("texture-advice",help="Which method or AI model for these textures: what was measured for their kind, form and goal, how sure that is, and what is missing here");p.add_argument("files",type=Path,nargs="+");p.add_argument("--class",dest="kind",help="What they are, if their names and pixels do not say it");p.add_argument("--scale",type=int,choices=(2,4),default=2);p.add_argument("--goal",choices=("faithful","detailed","fast","remaster","creative"),default="detailed",help="faithful: the model that changes the values least; detailed: like a surface of that size; fast: the cheapest that is clearly better; remaster: the ones that a person put first by eye; creative: the most detail, also invented");p.add_argument("--device",choices=("cpu","gpu"),default="cpu");p.add_argument("--only-here",action="store_true",help="Only models that are on this computer");p.add_argument("--authorized",action="store_true",help="You may read these files")
    p=sub.add_parser("texture-trial",help="Several methods on one texture, without opening the game: numbers, the files as the game reads them, and a page that shows all of them on a lit surface");p.add_argument("source",type=Path);p.add_argument("folder",type=Path,help="A new folder");p.add_argument("--models",nargs="+",metavar="ID",help="Of texture-models; without it, all that are on this computer, except Real-ESRGAN");p.add_argument("--control",action="store_true",help="The exact method (Lanczos) beside them, as a control for the numbers");p.add_argument("--class",dest="kind",default="color",choices=("color","cutout","normal","normal-xy"));p.add_argument("--scale",type=int,choices=(2,4),default=2);p.add_argument("--format",default="bc7",choices=("png","bc1","bc3","bc5","bc7"));p.add_argument("--device",choices=("auto","cpu","gpu"),default="auto");p.add_argument("--normal",type=Path,help="The normal map of the same material, for the light");p.add_argument("--green",choices=("up","down"),help="up is OpenGL, down is DirectX; without it the map is asked");p.add_argument("--rough",type=Path,help="The roughness map, gray");p.add_argument("--edges",choices=("mirror","wrap"),default="mirror");p.add_argument("--authorized",action="store_true",help="You may read this texture")
    p=sub.add_parser("normal-convention",help="Which way the green of the normal maps of a game points (OpenGL or DirectX), from their pixels alone");p.add_argument("files",type=Path,nargs="+",help="Normal maps, or folders with them");p.add_argument("--authorized",action="store_true",help="You may read these files")
    p=sub.add_parser("texture-map",help="A normal, roughness or height map made from a color texture by a model. It is a guess, and says so");p.add_argument("source",type=Path);p.add_argument("what",choices=("normal","roughness","height"));p.add_argument("--out",type=Path,required=True,help="New PNG file");p.add_argument("--engine",choices=("unreal","unity","unity-hdrp","godot","gltf","creation"),help="normal: whose convention");p.add_argument("--green",choices=("up","down"),help="normal: up is OpenGL, down is DirectX; normal-convention finds it in the maps of the game");p.add_argument("--edges",choices=("mirror","wrap"),default="mirror");p.add_argument("--device",choices=("auto","cpu","gpu"),default="auto");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-dds",help="Write one texture as DDS with mipmaps, without enlarging it");p.add_argument("source",type=Path);p.add_argument("--out",type=Path,required=True,help="New folder for image.dds and receipt.json");p.add_argument("--class",dest="kind",required=True,help="color, cutout, data, normal, normal-xy or ui");_dds(p,True);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-dds-info",help="Show format, size and mipmaps of a DDS file, and write a level as PNG");p.add_argument("source",type=Path);p.add_argument("--png",type=Path,help="New PNG file");p.add_argument("--level",type=int,default=0);p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("texture-upscale",help="Enlarge one texture 2 or 4 times. For many files, use a texture-upscale job");p.add_argument("source",type=Path);p.add_argument("--out",type=Path,required=True,help="New folder for image.png and receipt.json")
    p.add_argument("--class",dest="kind",required=True,help="color, cutout, data, normal, normal-xy or ui");p.add_argument("--scale",type=int,choices=(2,4),default=2);p.add_argument("--backend",choices=("lanczos","realesrgan","model"),default="lanczos",help="realesrgan: x4plus or x2plus; model: another one of texture-models");p.add_argument("--edges",choices=("mirror","wrap"),default="mirror",help="wrap for textures that repeat")
    p.add_argument("--model",help="An id of texture-models. It must be named: none is taken by itself");p.add_argument("--tones",choices=("source","model"),default="source",help="source: keep the colors of the original over larger areas");p.add_argument("--device",choices=("auto","cpu","gpu"),default="auto");p.add_argument("--precision",choices=("fp32","fp16"),default="fp32");p.add_argument("--tile",type=int,help="Largest tile side; without it, the free GPU memory decides");p.add_argument("--memory-percent",type=int,default=80,help="Share of the free GPU memory to plan with");_dds(p,False);p.add_argument("--authorized",action="store_true")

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
        if args.command=="texture-kinds":
            from . import texture_kinds
            print(json.dumps(texture_kinds.main(args),indent=2,ensure_ascii=False));return 0
        if args.command=="texture-profile":
            from . import texture_profiles
            print(json.dumps(texture_profiles.main(args),indent=2,ensure_ascii=False));return 0
        if args.command=="texture-packs":
            from . import modpacks
            print(json.dumps(modpacks.main(args),indent=2,ensure_ascii=False));return 0
        if args.command=="texture-versions":
            from . import filecare
            print(json.dumps(filecare.versions(args.root),indent=2,ensure_ascii=False));return 0
        from . import tiles,upscale as u
        if args.command=="texture-classify":r=u.classify(args.folder,authorized=args.authorized)
        elif args.command=="texture-models":
            r=u.bring(args.bring,authorized=args.authorized,license=args.license,name=args.name,scale=args.scale,reads=args.reads) if args.bring else u.download(authorized=args.authorized,only=args.only) if args.download else u.models()
            if not args.download and not args.bring:
                from . import texture_advice
                for m in r["models"]:m["measured"]=texture_advice.known(m["id"])
                r["how_to_read"]="measured: public textures that no model was trained on; [this model, the exact method]. error and degrees: distance from the true values. unlike: distance from a real surface of that size. Lower is nearer. faults: share of the textures with something that the original does not show"
        elif args.command=="texture-advice":
            if not args.authorized:raise ValueError("Explicit authorization required")
            from . import filecare,texture_advice,texture_names
            from .textureforge import _read
            r=[];have=u.found()
            for p in args.files:
                f=filecare.picture_facts(p)
                if not f:i=_read(p)[0];f={"format":p.suffix[1:].upper(),"width":i.width,"height":i.height}
                g={"class":args.kind,"why":"you said it"} if args.kind else texture_names.guess(p)
                if not g["class"]:r.append({"file":p.name,"class":None,"why":"Its name and pixels do not say what it is. Say it with --class"});continue
                r.append({"file":p.name,"form":f["format"],"said_by":g["why"],**texture_advice.advise(g["class"],scale=args.scale,form=f["format"],goal=args.goal,device=args.device,name=p.name,here=have,pixels=f["width"]*f["height"],only_here=args.only_here)})
        elif args.command=="texture-trial":
            from . import texture_trial
            r=texture_trial.run(args.source,args.folder,kind=args.kind,scale=args.scale,models=args.models,form=args.format,device=args.device,normal=args.normal,green=args.green,rough=args.rough,edges=args.edges,control=args.control,authorized=args.authorized,say=lambda t:print(t,file=sys.stderr,flush=True))
        elif args.command=="normal-convention":
            from . import texture_maps
            from .texture_batch import EXT
            r=texture_maps.convention([q for p in args.files for q in (sorted(x for x in p.rglob("*") if x.suffix.lower() in EXT and x.is_file())[:2000] if p.is_dir() else [p])],authorized=args.authorized)
        elif args.command=="texture-map":
            if not args.authorized:raise ValueError("Explicit authorization required")
            from PIL import Image
            from . import texture_maps
            from .textureforge import _read
            if args.out.exists() or args.out.suffix.lower()!=".png":raise ValueError("Choose a new .png file")
            net=u.Model(texture_maps.DOES[args.what],1,device=args.device);import numpy as np
            a=texture_maps.make(np.asarray(_read(args.source)[0].convert("RGB")),args.what,net=net,engine=args.engine,points=args.green,edges=args.edges)
            with args.out.open("xb") as f:Image.fromarray(a).save(f,format="PNG")
            r={"kind":"texture-map","what":args.what,"classification":"inferred","runtime":net.about,"file":args.out.name,"scope":"A model guessed this from colors. On 30 public materials a flat normal map was nearer to the real one 27 times, and one middle value of roughness 25 times (docs/BENCHMARK.md, 39). Look at it under a moving light before it goes into a game"}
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
            o={} if args.format=="png" else {"header":args.header,"encoder":args.encoder};args.model=args.model or ("x4plus" if args.backend=="realesrgan" else None);u.check(args.kind,args.scale,args.backend,args.edges,args.format,model=args.model if args.backend in u.NETS else None,**o);model=limit=None
            if args.out.exists():raise ValueError("Choose a new output folder")
            if args.backend in u.NETS:model=u.Model(args.model,args.scale,device=args.device,precision=args.precision);limit=tiles.budget(model,percent=args.memory_percent,tile=args.tile)
            r=u.enlarge_file(args.source,args.out,kind=args.kind,scale=args.scale,edges=args.edges,tones=args.tones,model=model,limit=limit,format=args.format,mips=args.mips,**o,tick=lambda done,total:print(f"{done}/{total} rows",file=sys.stderr))
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0
    except ImportError as e:parser.exit(2,f"Error: {e.name} is missing. Install the textures extra\n")
    except (ValueError,OSError,SyntaxError) as e:parser.exit(2,f"Error: {e}\n")
