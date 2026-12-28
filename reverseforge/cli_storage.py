"""Commands for credentials, Google Drive and the local cache."""
import getpass
import json
import sys
import webbrowser
from pathlib import Path

COMMANDS=("credential-list","credential-set","credential-delete","credential-check","drive-connect","drive-status","drive-disconnect","cache-clean","credential-pipe","project-rebuild")
NAMES=("gemini","nexus","github")

def register(sub):
    sub.add_parser("credential-list",help="Show which credentials are saved on this computer, never their values")
    p=sub.add_parser("credential-set",help="Save a credential in the store of the operating system; asks for it without showing it");p.add_argument("name",choices=NAMES);p.add_argument("--stdin",action="store_true",help="Read it from standard input, for a password manager")
    p=sub.add_parser("credential-delete",help="Remove a credential from this computer");p.add_argument("name",choices=NAMES)
    p=sub.add_parser("credential-check",help="Ask the service whether it accepts a credential; free and changes nothing");p.add_argument("name",choices=NAMES);p.add_argument("--allow-network",action="store_true")
    p=sub.add_parser("drive-connect",help="Sign in to Google and select the Drive folder to use, with the scope drive.file only");p.add_argument("--client-file",type=Path,required=True,help="JSON of your OAuth client for desktop apps");p.add_argument("--folder",help="Link or ID of the folder, to offer only that one");p.add_argument("--own-folder",action="store_true",help="Use a new folder that the app makes, instead of an existing one");p.add_argument("--no-browser",action="store_true",help="Print the address instead of opening it");p.add_argument("--allow-network",action="store_true")
    for n,t in (("drive-status","Show the connected folder, project folders and free space"),("drive-disconnect","End the Google permission and forget the sign-in; files in Drive stay")):sub.add_parser(n,help=t).add_argument("--allow-network",action="store_true")
    p=sub.add_parser("cache-clean",help="Remove fetched copies and job results that the store also has, oldest first; shows them first");p.add_argument("root",type=Path);p.add_argument("store",help="Folder, or gdrive:");p.add_argument("--max-bytes",type=int,required=True,help="Local size that may stay");p.add_argument("--apply",action="store_true",help="Really remove them");p.add_argument("--authorized",action="store_true")

    p=sub.add_parser("credential-pipe",help="Give a saved credential to another program on its standard input, without showing it");p.add_argument("name",choices=(*NAMES,"google-drive"));p.add_argument("--authorized",action="store_true");p.add_argument("program",nargs="+",help="Program and arguments, after --")
    p=sub.add_parser("project-rebuild",help="Make a project folder on this computer from the connected Google Drive");p.add_argument("root",type=Path);p.add_argument("--project",help="Project ID; without it, the only stored project");p.add_argument("--authorized",action="store_true")

def run(args,parser):
    from . import cache,credentials,drive
    try:
        c=args.command
        if getattr(args,"allow_network",True) is not True:raise ValueError("This command needs --allow-network")
        if c=="credential-list":r=credentials.overview()
        elif c=="credential-set":
            credentials.backend();v=sys.stdin.readline() if args.stdin else getpass.getpass(credentials.KNOWN[args.name][0]+": ");r={"status":"saved","saved_in":credentials.put(args.name,v.strip())}
        elif c=="credential-delete":r={"status":"deleted" if credentials.delete(args.name) else "was_not_set"}
        elif c=="credential-check":r={"status":credentials.check(args.name)}
        elif c=="credential-pipe":
            if not args.authorized:raise ValueError("Explicit authorization required")
            code,text=credentials.pipe(args.name,args.program);print(text,end="");return 1 if code else 0
        elif c=="project-rebuild":
            from . import shared
            r=shared.rebuild(args.root,args.project,authorized=args.authorized)
        elif c=="drive-connect":
            def show(url):
                if args.no_browser or not webbrowser.open(url):print("Open this address in a browser on this computer:\n"+url,file=sys.stderr,flush=True)
            r=drive.connect(args.client_file,folder=args.folder,own=args.own_folder,show=show)
        elif c=="drive-status":r=drive.status()
        elif c=="drive-disconnect":r=drive.disconnect()
        else:r=cache.clean(args.root,args.store,max_bytes=args.max_bytes,authorized=args.authorized,apply=args.apply)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0 if r.get("status") not in ("refused","in_trash","over_limit") and not str(r.get("status")).startswith("no clear") else 1
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
