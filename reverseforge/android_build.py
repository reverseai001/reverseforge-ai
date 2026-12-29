"""Build an original generated Android project with the official tools, then check the APK independently of the build."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from .android_apk import classes,intake
from .android_evidence import sdk_tool
from .android_project import PINS,copy,read
from .evidence import is_link,digest_object,load_object,read_bounded
from .largefiles import stream_hash

# Only these variables reach a build. No proxy settings, tokens, Gradle options or Java options are inherited by default.
_ENV=("PATH","JAVA_HOME","LANG","LC_ALL","SystemRoot","ComSpec","PATHEXT")

def environment(base,sdk,gradle_home=None,java_options=False):
    """Variables for one build, with its own home, temporary, Android and Gradle folders below base."""
    base=Path(base).resolve();r={k:os.environ[k] for k in _ENV if k in os.environ}
    for name in ("home","tmp","android","gradle-home"):(base/name).mkdir(exist_ok=True)
    from .needs import gradle_java
    if java:=gradle_java(r):r["JAVA_HOME"]=str(java);r["PATH"]=str(Path(java)/"bin")+os.pathsep+r.get("PATH","")  # Gradle does not run on every Java that Ghidra needs
    home=base/"gradle-home"
    if gradle_home is not None:
        home=Path(gradle_home).resolve()
        if not home.is_dir():raise ValueError("Gradle home folder is missing")
        extra=[p for p in ("gradle.properties","init.gradle","init.gradle.kts") if (home/p).exists()]
        if (home/"init.d").is_dir() and any((home/"init.d").iterdir()):extra.append("init.d")
        if extra:raise ValueError("Use a Gradle home without settings or init scripts; found: "+", ".join(extra))
    r|={"HOME":str(base/"home"),"USERPROFILE":str(base/"home"),"TMPDIR":str(base/"tmp"),"TEMP":str(base/"tmp"),"TMP":str(base/"tmp"),"ANDROID_HOME":str(sdk),"ANDROID_USER_HOME":str(base/"android"),"GRADLE_USER_HOME":str(home)}
    if java_options and os.environ.get("JAVA_TOOL_OPTIONS"):r["JAVA_TOOL_OPTIONS"]=os.environ["JAVA_TOOL_OPTIONS"]
    return r

def gradle_command(gradle):
    """Path of the chosen Gradle, refusing an installation that carries its own init scripts."""
    exe=shutil.which(str(gradle))
    if exe is None:raise ValueError("Gradle was not found")
    folder=Path(exe).resolve().parents[1]/"init.d"
    if folder.is_dir() and any(p.name.endswith((".gradle",".gradle.kts")) for p in folder.iterdir()):raise ValueError("This Gradle installation has init scripts; use a clean one")
    return exe

def arguments(exe,env,offline):return [exe,"--no-daemon","--console=plain","--no-configuration-cache","--no-build-cache","-Duser.home="+env["HOME"],*(["--offline"] if offline else [])]

def run(command,cwd,env,timeout):
    with tempfile.TemporaryFile() as log:
        p=subprocess.Popen(command,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:code=p.wait(timeout)
        except subprocess.TimeoutExpired:code=None
        finally:
            # Gradle starts helper processes, so stop the whole group where the system has groups.
            try:os.killpg(p.pid,9) if hasattr(os,"killpg") else p.kill()
            except (ProcessLookupError,PermissionError):pass
            p.wait()
        log.seek(max(0,log.seek(0,2)-200000));text=log.read().decode("utf-8",errors="replace")
    for name in ("JAVA_TOOL_OPTIONS",):
        if env.get(name):text=text.replace(env[name],f"<{name}>")
    return code,text

def blocked(log):
    """Whether Gradle could not get a dependency. For plugins it hides the server's answer, so the reason stays open."""
    return bool(re.search(r"status code \d{3} from server|[Cc]ould not resolve (?:plugin artifact|all files|all artifacts)|No cached version of ",log))

def expected(d):
    """Identity of every test that the specification asks for."""
    return [(d["app"]["package"]+".ContractTest",f"{f['name']}Case{i}") for f in d["functions"] for i in range(len(f["cases"]))]

def results(folder,wanted):
    """Read the JUnit XML files. Each wanted test must appear exactly once, and nothing else may appear."""
    rows=[];bad=[]
    for p in sorted(Path(folder).glob("TEST-*.xml")):
        raw=read_bounded(p,16*1024*1024)
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:raise ValueError("Unexpected declaration in a test report")
        try:cases=list(ET.fromstring(raw).iter("testcase"))
        except ET.ParseError:raise ValueError("Unreadable test report") from None
        for c in cases:
            why=next((x for x in c if x.tag in ("failure","error")),None);rows.append({"class":c.get("classname"),"name":c.get("name"),"passed":why is None and c.find("skipped") is None,**({"message":(why.get("message") or "")[:300]} if why is not None else {})})
        if len(rows)>10000:raise ValueError("Test report cap")
    got=Counter((r["class"],r["name"]) for r in rows);want=set(wanted)
    bad+=[f"missing: {n}" for c,n in wanted if not got[c,n]]+[f"repeated: {n}" for (c,n),k in got.items() if k>1]+[f"unexpected: {c}.{n}" for c,n in got if (c,n) not in want]
    return rows,[x[:200] for x in bad[:50]]

def build(project,out,*,sdk,gradle="gradle",authorized,trusted=False,allow_network=False,run_tests=False,gradle_home=None,java_options=False,packet=None,timeout=900):
    """Compile in a temporary copy. This is not isolation: Gradle, its plugins and any tests run as the current user."""
    if not authorized:raise ValueError("Explicit authorization required")
    if not trusted:raise ValueError("Building runs Gradle, its plugins and the compiler as you, without isolation. Confirm that this machine is disposable, that you reviewed the project, and that you trust the SDK, Gradle and its cache")
    if not allow_network and gradle_home is None:raise ValueError("An offline build needs a filled Gradle home that you trust; otherwise allow network access")
    if type(timeout) is not int or not 60<=timeout<=3600:raise ValueError("Use a time limit from 60 to 3600 seconds")
    m,d,wanted=read(project,packet);out=Path(out);sdk=Path(sdk).resolve()
    if out.exists() or is_link(out):raise ValueError("Use a fresh output directory")
    exe=gradle_command(gradle)
    if not (sdk/f"platforms/android-{PINS['compile_sdk']}/android.jar").is_file():raise ValueError(f"Android platform {PINS['compile_sdk']} is not installed in this SDK")
    with tempfile.TemporaryDirectory(prefix="rf-android-") as t:
        base=Path(t).resolve();work=base/"project";work.mkdir();env=environment(base,sdk,gradle_home,java_options);copy(wanted,work)
        code,version=run([exe,"--version"],base,env,60);found=re.search(r"^Gradle (\S+)",version,re.M);java=re.search(r"^(?:Launcher JVM|JVM):\s*(.+)$",version,re.M)
        common=arguments(exe,env,not allow_network);code,log=run([*common,"assembleDebug"],work,env,timeout);apk=work/"app/build/outputs/apk/debug/app-debug.apk"
        ok=code==0 and apk.is_file();wants=expected(d);tests=None;bad=[]
        if ok:shutil.copyfile(apk,base/"built.apk")
        if ok and run_tests:
            code,more=run([*common,"testDebugUnitTest","--continue"],work,env,timeout);log+=more;tests,bad=results(work/"app/build/test-results/testDebugUnitTest",wants)
        passed=[r["name"] for r in tests or [] if r["passed"]]
        if not ok:status="dependencies_unavailable" if blocked(log) else "build_failed"
        elif tests is None:status="built_untested"
        elif not tests and blocked(log):status="dependencies_unavailable"
        elif any(not r["passed"] for r in tests):status="tests_failed"
        elif bad or code!=0:status="tests_incomplete"
        else:status="built_and_tested"
        r={"schema_version":2,"kind":"android-build","status":status,"spec_id":m["spec_id"],"evidence":{**m["evidence"],"checked_against_packet":packet is not None},"package":m["package"],"source_id":digest_object(wanted),"tools":{"gradle":found[1] if found else None,"java":java[1].strip()[:100] if java else None,**{k:PINS[k] for k in ("agp","kotlin","compile_sdk","build_tools")}},
           "gradle_downloads_allowed":allow_network,"own_gradle_home":gradle_home is None,"java_options_inherited":"JAVA_TOOL_OPTIONS" in env,"apk":stream_hash(base/"built.apk") if ok else None,"signing":"throwaway debug key" if ok else None,
           "tests":None if tests is None else {"expected":len(wants),"run":len(tests),"passed":passed[:5000],"failed":[x for x in tests if not x["passed"]][:50],"identity_problems":bad},"log_tail":log.replace(str(base),"<build>")[-4000:],
           "scope":"A local receipt, not authenticated proof: anyone who can edit this folder can edit it, and project code ran in the process that wrote the test results. The build was not isolated from this machine. Unit tests run Logic.kt on a Java VM. The app itself was not started on a device or emulator."}
        out.mkdir(parents=True)
        if ok:shutil.copyfile(base/"built.apk",out/"app-debug.apk")
        (out/"build-report.json").write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    return r

def verify(folder,project,*,sdk,authorized,packet=None):
    """Read the finished APK again and compare it with the specification and the build report."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder);apk=folder/"app-debug.apk";report=load_object(folder/"build-report.json",4*1024*1024);m,d,wanted=read(project,packet);a=d["app"];r=intake(apk,authorized=True);info=r["manifest"] or {};package=a["package"];rows=[]
    def check(name,passed,detail=None):rows.append({"check":name,"passed":bool(passed),"detail":detail})
    check("same_file_as_build_report",report.get("apk")==r["input"],r["input"]["sha256"]);check("same_source_as_build_report",report.get("source_id")==digest_object(wanted) and report.get("spec_id")==m["spec_id"])
    tests=report.get("tests")
    if tests is not None:check("test_names_match_specification",isinstance(tests,dict) and isinstance(tests.get("passed"),list) and sorted(map(str,tests["passed"]))==sorted(n for _,n in expected(d)),report.get("status"))
    for key,want in (("package",package),("version_code",a["version_code"]),("version_name",a["version_name"]),("min_sdk",a["min_sdk"]),("target_sdk",PINS["compile_sdk"])):check(key,info.get(key)==want,info.get(key))
    check("no_permissions",info.get("permissions")==[],info.get("permissions"));check("only_main_activity",[c["name"] for c in info.get("components",[])]==[package+".MainActivity"],[c["name"] for c in info.get("components",[])])
    names={c["name"] for c in classes(apk,authorized=True,contains=package,limit=5000)["classes"]};check("app_classes",{package+".MainActivity",package+".Logic"}<=names,len(names))
    def tool(name,*args):
        p=subprocess.run([str(sdk_tool(sdk,f"build-tools/{PINS['build_tools']}/{name}",f"build-tools/*/{name}")),*args,str(apk)],capture_output=True,text=True,errors="replace",timeout=120);return p.returncode,p.stdout+p.stderr
    code,text=tool("apksigner","verify","--verbose");schemes=re.findall(r"^Verified using (v[\d.]+) scheme[^:]*: true",text,re.M);check("signature",code==0 and schemes,schemes)
    code,text=tool("zipalign","-c","-P","16","4");check("zip_alignment_16k",code==0)
    return {"schema_version":1,"kind":"android-verification","status":"verified" if all(x["passed"] for x in rows) else "failed","apk":r["input"],"evidence_checked_against_packet":packet is not None,"tests_reported":None if tests is None else report.get("status"),"debuggable":info.get("debuggable"),"native_libraries":r["native_libraries"],"checks":rows,
            "scope":"Static checks of a debug APK. Test results come from the build report, which is a local receipt and not authenticated proof. It was not installed or started. The signature is valid for a throwaway key, which identifies nobody."}
