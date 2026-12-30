"""Commands for credentials, Google Drive and the local cache."""
import getpass
import json
import sys
import time
import webbrowser
from pathlib import Path

COMMANDS=("updates","credential-list","credential-set","credential-delete","credential-check","drive-connect","drive-status","drive-disconnect","cache-clean","artifact-pin","credential-pipe","project-rebuild","backup-make","backup-list","backup-check","backup-restore","backup-name","backup-drop","drive-place")
NAMES=("gemini","nexus","github","curseforge","modio","steam")

def register(sub):
    p=sub.add_parser("updates",help="Tell what is known about newer versions of this program; ask GitHub only with --allow-network");p.add_argument("--allow-network",action="store_true");p.add_argument("--early",choices=("on","off"),help="Count versions for testing too");p.add_argument("--auto",choices=("on","off"),help="Let the Studio look once a day while it is open")
    sub.add_parser("credential-list",help="Show which credentials are saved on this computer, never their values")
    p=sub.add_parser("credential-set",help="Save a credential in the store of the operating system; asks for it without showing it");p.add_argument("name",choices=NAMES);p.add_argument("--stdin",action="store_true",help="Read it from standard input, for a password manager")
    p=sub.add_parser("credential-delete",help="Remove a credential from this computer");p.add_argument("name",choices=NAMES)
    p=sub.add_parser("credential-check",help="Ask the service whether it accepts a credential; free and changes nothing");p.add_argument("name",choices=NAMES);p.add_argument("--allow-network",action="store_true")
    p=sub.add_parser("drive-connect",help="Sign in to Google and select the Drive folder to use, with the scope drive.file only");p.add_argument("--client-file",type=Path,required=True,help="JSON of your OAuth client for desktop apps");p.add_argument("--folder",help="Link or ID of the folder, to offer only that one");p.add_argument("--own-folder",action="store_true",help="Use a new folder that the app makes, instead of an existing one");p.add_argument("--no-browser",action="store_true",help="Print the address instead of opening it");p.add_argument("--allow-network",action="store_true")
    for n,t in (("drive-status","Show the connected folder, project folders and free space"),("drive-disconnect","End the Google permission and forget the sign-in; files in Drive stay")):sub.add_parser(n,help=t).add_argument("--allow-network",action="store_true")
    p=sub.add_parser("cache-clean",help="Show fetched copies and job results that the store also has, oldest first, and remove them only after approval");p.add_argument("root",type=Path);p.add_argument("store",nargs="?",help="Folder, or gdrive:");p.add_argument("--max-bytes",type=int,help="Local size that may stay");p.add_argument("--approve",metavar="CODE",help="Remove exactly the files of the preview with this code");p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("artifact-pin",help="Protect a recorded file or the result of a job from every cleanup");p.add_argument("root",type=Path);p.add_argument("id");p.add_argument("--off",action="store_true",help="Take the protection away");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("credential-pipe",help="Give a saved credential to another program on its standard input, without showing it");p.add_argument("name",choices=(*NAMES,"google-drive"));p.add_argument("--authorized",action="store_true");p.add_argument("program",nargs="+",help="Program and arguments, after --")
    p=sub.add_parser("project-rebuild",help="Make a project folder on this computer from the connected Google Drive");p.add_argument("root",type=Path);p.add_argument("--project",help="Project ID; without it, the only stored project");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("drive-place",help="Show the address of the connected Drive folder, or of the folder of a project in it");p.add_argument("root",type=Path,nargs="?");p.add_argument("--allow-network",action="store_true")
    where="A private folder, for example on another disk, or gdrive: for the connected Google Drive"
    p=sub.add_parser("backup-make",help="Store the whole project as one more version; only new contents travel");p.add_argument("root",type=Path);p.add_argument("place",help=where);p.add_argument("--name",default="",help="What you want to call this version");p.add_argument("--anyway",action="store_true",help="Also when another copy of the project stored a newer version");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("backup-list",help="Show the projects of a place, or the versions of one");p.add_argument("place",help=where);p.add_argument("--project",help="Project ID")
    p=sub.add_parser("backup-check",help="Check that every content of a version is still whole");p.add_argument("root",type=Path);p.add_argument("place",help=where);p.add_argument("--version")
    p=sub.add_parser("backup-name",help="Give a version a name on this computer; an empty one takes it away");p.add_argument("root",type=Path);p.add_argument("version");p.add_argument("name")
    p=sub.add_parser("backup-drop",help="Show what would go with one version, and remove it only after approval; what another version or a stored file needs always stays");p.add_argument("root",type=Path);p.add_argument("place",help=where);p.add_argument("version");p.add_argument("--approve",metavar="CODE",help="Remove exactly what the preview with this code showed");p.add_argument("--authorized",action="store_true")
    p=sub.add_parser("backup-restore",help="Bring a version back into a new folder; the same call goes on after an interruption");p.add_argument("place",help=where);p.add_argument("folder",type=Path);p.add_argument("--project",help="Project ID; without it, the only one there");p.add_argument("--version");p.add_argument("--authorized",action="store_true")

def _backup(args):
    import os
    from . import backup,stores
    if args.command=="backup-name":
        if not backup.IDENT.fullmatch(args.version):raise ValueError("This backup is not there")
        return {"status":"named",**backup.name(args.root,args.version,args.name)}
    place=args.place if args.place=="gdrive:" else os.path.abspath(args.place)
    if args.command=="backup-make":r=backup.save(args.root,place,authorized=args.authorized,anyway=args.anyway,name=args.name);return {"status":"nothing_changed"} if r is None else {"status":"stored" if r["whole"] else "incomplete",**{k:r[k] for k in ("id","files","bytes","sent","left")}}
    if args.command=="backup-drop":
        store=backup._open(args.root,place);folder=backup._partial(backup._root(args.root))
        return {"status":"preview",**backup.drop_plan(args.root,store,args.version,folder=folder)[0]} if not args.approve else {"status":"removed",**backup.drop(args.root,store,args.version,args.approve,authorized=args.authorized,folder=folder)}
    if args.command=="backup-check":r=backup.check(backup._open(args.root,place),args.version,folder=backup._partial(backup._root(args.root)));backup.checked(args.root,r["id"],{"done_at":int(time.time()),**{k:v for k,v in r.items() if k not in ("id","at")},"bad":r["bad"][:20]});return {"status":"incomplete" if r["bad_count"] else "whole",**r}
    rows=backup.places(place)
    if args.command=="backup-list" and not args.project:return {"projects":[{"project":x["project"],"name":x["name"]} for x in rows]}
    rows=[x for x in rows if args.project in (None,x["project"])]
    if len(rows)!=1:raise ValueError("Choose a project with --project: "+(", ".join(f"{x['project']} ({x['name']})" for x in rows) or "none is stored here"))
    if args.command=="backup-list":v=backup.versions(stores.open_store(rows[0]["place"],rows[0]["project"]));return {"versions":[{k:x.get(k) for k in ("id","at","files","bytes","engine","whole")} for x in v["versions"]],"more":v["more"],"damaged":v["damaged"]}
    return {"status":"restored",**backup.restore(rows[0],args.folder.absolute(),args.version,authorized=args.authorized)}

def run(args,parser):
    from . import cache,credentials,drive
    try:
        c=args.command
        if getattr(args,"allow_network",True) is not True:raise ValueError("This command needs --allow-network")
        if c=="credential-list":r=credentials.overview()
        elif c=="credential-set":
            credentials.backend();v=sys.stdin.readline() if args.stdin else getpass.getpass(credentials.KNOWN[args.name][0]+": ");r={"status":"saved","saved_in":credentials.put(args.name,v.strip())}
        elif c=="updates":
            from . import updater
            new={k:v=="on" for k,v in (("early",args.early),("auto",args.auto)) if v};r=updater.configure(**new) if new else None;r=updater.look() if args.allow_network else r or updater.overview()
        elif c=="credential-delete":r={"status":"deleted" if credentials.delete(args.name) else "was_not_set"}
        elif c=="credential-check":r={"status":credentials.check(args.name)}
        elif c=="credential-pipe":
            if not args.authorized:raise ValueError("Explicit authorization required")
            code,text=credentials.pipe(args.name,args.program);print(text,end="");return 1 if code else 0
        elif c.startswith("backup-"):r=_backup(args)
        elif c=="project-rebuild":
            from . import shared
            r=shared.rebuild(args.root,args.project,authorized=args.authorized)
        elif c=="drive-connect":
            def show(url):
                if args.no_browser or not webbrowser.open(url):print("Open this address in a browser on this computer:\n"+url,file=sys.stderr,flush=True)
            r=drive.connect(args.client_file,folder=args.folder,own=args.own_folder,show=show)
        elif c=="drive-status":r=drive.status()
        elif c=="drive-place":
            from . import projects
            r=drive.place(projects.status(args.root)["project_id"] if args.root else None)
        elif c=="drive-disconnect":r=drive.disconnect()
        elif c=="artifact-pin":r=cache.pin(args.root,args.id,off=args.off,authorized=args.authorized)
        elif args.approve:
            if args.store or args.max_bytes is not None:raise ValueError("The code already stands for a store and a list; leave the rest out")
            r=cache.apply(args.root,args.approve,authorized=args.authorized)
        else:
            if not args.store or args.max_bytes is None:raise ValueError("Say the store and --max-bytes, or --approve with the code of a preview")
            r=cache.preview(args.root,args.store,max_bytes=args.max_bytes,authorized=args.authorized)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0 if r.get("status") not in ("refused","in_trash","over_limit","incomplete") and not str(r.get("status")).startswith("no clear") else 1
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
