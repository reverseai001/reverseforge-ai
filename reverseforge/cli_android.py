"""Commands for the Android path: intake, evidence, specification, project, build and verification."""
import json
from pathlib import Path

COMMANDS=("apk-intake","apk-classes","apk-evidence","app-spec-init","app-spec-check","app-scaffold","app-build","app-verify","app-tasks","apk-unpack","app-draft","apk-native","apk-native-take","apk-parts")
_GOOD=("read","listed","ok","ready","written","added","built_and_tested","built_untested","verified")

def register(sub):
    def add(name,help_text,*paths,authorized=True):
        p=sub.add_parser(name,help=help_text)
        for x in paths:p.add_argument(x,type=Path)
        if authorized:p.add_argument("--authorized",action="store_true")
        return p
    add("apk-intake","Read an APK's identity, permissions, components, libraries and framework clues","apk")
    p=add("apk-classes","List classes and method names stored in an APK","apk");p.add_argument("--contains");p.add_argument("--limit",type=int,default=500)
    p=add("apk-evidence","Read selected classes with an external static tool and write an evidence run","apk");p.add_argument("--class",dest="classes",action="append",required=True,metavar="NAME",help="Full class name; repeatable, up to 20")
    p.add_argument("--tool",choices=("apkanalyzer","jadx"),default="apkanalyzer");p.add_argument("--sdk",type=Path,help="Android SDK folder, for apkanalyzer");p.add_argument("--jadx",default="jadx",help="JADX command or path");p.add_argument("--out",type=Path,required=True)
    p=add("app-spec-init","Write an empty app specification tied to an Android evidence packet","packet");p.add_argument("--project-id",help="ID of the private project");p.add_argument("--out",type=Path,required=True)
    add("app-spec-check","Check a specification against its evidence packet","spec","packet",authorized=False)
    p=add("app-scaffold","Generate an original Kotlin project from a ready specification","spec","packet");p.add_argument("--logic",type=Path,help="Your own Logic.kt; without it a stub is written");p.add_argument("--out",type=Path,required=True)
    p=add("app-build","Compile a generated project into a debug APK","project");p.add_argument("--sdk",type=Path,required=True);p.add_argument("--gradle",default="gradle",help="Gradle command or path");p.add_argument("--out",type=Path,required=True);p.add_argument("--timeout",type=int,default=900)
    p.add_argument("--allow-network",action="store_true",help="Let Gradle download its plugins; otherwise only its cache is used");p.add_argument("--run-tests",action="store_true",help="Also run the example tests, which run Logic.kt")
    p.add_argument("--trusted-build",action="store_true",help="Required. Confirms that this machine is disposable, that you reviewed the project, and that you trust the SDK, Gradle and its cache. Nothing here is isolated")
    p.add_argument("--gradle-home",type=Path,help="Trusted Gradle cache without settings or init scripts; by default a new empty one is used");p.add_argument("--inherit-java-options",action="store_true",help="Pass JAVA_TOOL_OPTIONS to the build, for example for a proxy");p.add_argument("--packet",type=Path,help="Also check the specification against its evidence packet")
    p=add("app-verify","Check a built APK against its specification with separate tools","build","project");p.add_argument("--sdk",type=Path,required=True);p.add_argument("--packet",type=Path,help="Also check the specification against its evidence packet")
    p=add("apk-unpack","Take the APKs out of an .apks or .xapk of the project, as new files","root");p.add_argument("file")
    add("apk-parts","An app in several parts (.apks, .xapk, .aab) as one app: what each part is for, processors, languages, and what does not fit","apk")
    p=add("apk-native","Native libraries of an APK, or of a set of them (.apks, .xapk): processor, pages of 16 KB, and which Java method belongs to which exported function","apk");p.add_argument("--limit",type=int,default=200,help="How many native methods are listed")
    p=add("apk-native-take","Put one native library of an APK of the project into the project, ready for decompile","root");p.add_argument("file");p.add_argument("library",help="Its path in the package, such as lib/arm64-v8a/libapp.so")
    p=add("app-draft","An original app inside a project: from notes about a program to files for a build","root");p.add_argument("action",choices=("list","show","begin","ask","take","project","freeze"));p.add_argument("app",nargs="?",help="Short name of the app")
    p.add_argument("--file",help="begin: ID of the APK");p.add_argument("--title",help="begin: name of the new app");p.add_argument("--package",help="begin: its package name");p.add_argument("--what",choices=("functions","logic"),default="functions",help="ask: what an agent shall write");p.add_argument("--text",type=Path,help="take: file with the answer")
    add("app-tasks","Add the Android steps to a private project ledger","root")

def tasks(root,*,authorized):
    """The six steps as ledger tasks, each waiting for the one before."""
    if not authorized:raise ValueError("Explicit authorization required")
    from .projects import change,status
    steps=(("mobile-intake","Read the authorized APK with apk-intake and list the classes that matter"),("mobile-evidence","Write an evidence run for the selected classes and prepare the packet"),("mobile-spec","Write the functional specification and its examples in your own words"),("mobile-logic","Write original logic from the specification, without the decompiled text"),("mobile-build","Build the APK and run the example tests on a disposable machine"),("mobile-verify","Verify the APK and record what was not tested"))
    s=status(root)
    if {n for n,_ in steps}&{t["id"] for t in s["tasks"]}:raise ValueError("This project already has Android tasks")
    before=()
    for name,note in steps:s=change(root,s["project_id"],s["revision"],name,"add","human",note,priority=2,depends=before);before=(name,)
    return {"status":"added","project_id":s["project_id"],"revision":s["revision"],"tasks":[n for n,_ in steps]}

def draft(a):
    from . import android_app as m
    if a.action not in ("list","show","ask") and not a.authorized:raise ValueError("Explicit authorization required")
    if a.action=="list":return {"apps":m.listing(a.root)}
    if a.action=="begin":return m.begin(a.root,a.file,a.title or "",a.package or "",authorized=True)
    if a.action=="ask":return {"text":m.ask(a.root,a.app,a.what)}
    if a.action=="take":
        from .evidence import read_bounded
        if a.text is None:raise ValueError("Name the file with the answer: --text")
        return m.take(a.root,a.app,read_bounded(a.text,1024*1024).decode("utf-8"))
    return m.show(a.root,a.app) if a.action=="show" else getattr(m,a.action)(a.root,a.app,authorized=True)

def run(args,parser):
    try:
        c=args.command
        if c in ("apk-intake","apk-classes"):
            from .android_apk import classes,intake
            r=intake(args.apk,authorized=args.authorized) if c=="apk-intake" else classes(args.apk,authorized=args.authorized,contains=args.contains,limit=args.limit)
        elif c=="apk-evidence":
            from .android_evidence import collect
            r=collect(args.apk,args.out,args.classes,authorized=args.authorized,tool=args.tool,sdk=args.sdk,jadx=args.jadx)
        elif c=="app-spec-init":
            from .android_spec import template
            r=template(args.packet,args.out,authorized=args.authorized,project_id=args.project_id)
        elif c=="app-spec-check":
            from .android_spec import check
            r=check(args.spec,args.packet)
        elif c=="app-scaffold":
            from .android_project import scaffold
            r=scaffold(args.spec,args.packet,args.out,authorized=args.authorized,logic=args.logic)
        elif c=="app-build":
            from .android_build import build
            r=build(args.project,args.out,sdk=args.sdk,gradle=args.gradle,authorized=args.authorized,allow_network=args.allow_network,trusted=args.trusted_build,run_tests=args.run_tests,gradle_home=args.gradle_home,java_options=args.inherit_java_options,packet=args.packet,timeout=args.timeout)
        elif c=="app-verify":
            from .android_build import verify
            r=verify(args.build,args.project,sdk=args.sdk,authorized=args.authorized,packet=args.packet)
        elif c=="apk-unpack":
            from .android_app import unpack
            r=unpack(args.root,args.file,authorized=args.authorized)
        elif c=="app-draft":r=draft(args)
        elif c=="apk-parts":
            from .android_set import whole
            r=whole(args.apk,authorized=args.authorized)
        elif c in ("apk-native","apk-native-take"):
            from . import android_native as native
            r=native.libraries(args.apk,authorized=args.authorized,limit=args.limit) if c=="apk-native" else native.take(args.root,args.file,args.library,authorized=args.authorized)
        else:r=tasks(args.root,authorized=args.authorized)
        print(json.dumps(r,indent=2,ensure_ascii=False));return 0 if r.get("status","ok") in _GOOD else 1
    except (ValueError,OSError,KeyError,TypeError) as e:parser.exit(2,f"Error: {e}\n")
