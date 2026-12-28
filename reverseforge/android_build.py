"""Build an original generated Android project with the official tools, then check the APK independently of the build."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from .android_apk import classes,intake
from .android_evidence import sdk_tool
from .android_project import PINS,copy,read
from .evidence import digest_object,load_object
from .largefiles import stream_hash

_ENV=("PATH","HOME","LANG","LC_ALL","TMPDIR","JAVA_HOME","JAVA_TOOL_OPTIONS","GRADLE_USER_HOME","HTTP_PROXY","HTTPS_PROXY","NO_PROXY","http_proxy","https_proxy","no_proxy","SSL_CERT_FILE")

def _run(command,cwd,env,timeout):
    with tempfile.TemporaryFile() as log:
        p=subprocess.Popen(command,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:code=p.wait(timeout)
        except BaseException as why:
            # Gradle starts helper processes, so stop the whole group where the system has groups.
            try:os.killpg(p.pid,9) if hasattr(os,"killpg") else p.kill()
            except ProcessLookupError:pass
            p.wait()
            if not isinstance(why,subprocess.TimeoutExpired):raise
            code=None
        log.seek(max(0,log.seek(0,2)-200000));return code,log.read().decode("utf-8",errors="replace")

def _tests(folder):
    rows=[]
    for p in sorted(Path(folder).glob("TEST-*.xml")):
        if p.stat().st_size>16*1024*1024:raise ValueError("Test report exceeds size cap")
        try:cases=list(ET.parse(p).getroot().iter("testcase"))
        except ET.ParseError:raise ValueError("Unreadable test report") from None
        for c in cases:
            why=next((x for x in c if x.tag in ("failure","error")),None);rows.append({"name":c.get("name"),"passed":why is None and c.find("skipped") is None,**({"message":(why.get("message") or "")[:300]} if why is not None else {})})
    return rows

def build(project,out,*,sdk,gradle="gradle",authorized,allow_network=False,run_tests=False,timeout=900):
    """Compile in a temporary copy. Tests run Logic.kt on this machine, so they need their own opt-in."""
    if not authorized:raise ValueError("Explicit authorization required")
    if type(timeout) is not int or not 60<=timeout<=3600:raise ValueError("Use a time limit from 60 to 3600 seconds")
    m,d,wanted=read(project);out=Path(out);sdk=Path(sdk).resolve();exe=shutil.which(str(gradle))
    if out.exists() or out.is_symlink():raise ValueError("Use a fresh output directory")
    if exe is None:raise ValueError("Gradle was not found")
    if not (sdk/f"platforms/android-{PINS['compile_sdk']}/android.jar").is_file():raise ValueError(f"Android platform {PINS['compile_sdk']} is not installed in this SDK")
    with tempfile.TemporaryDirectory(prefix="rf-android-") as t:
        work=Path(t)/"project";work.mkdir();copy(wanted,work);keys=Path(t)/"android";keys.mkdir()
        # Only listed variables reach the build. The debug key is created in the temporary folder and removed with it.
        env={k:os.environ[k] for k in _ENV if k in os.environ}|{"ANDROID_HOME":str(sdk),"ANDROID_USER_HOME":str(keys)}
        code,version=_run([exe,"--version"],t,env,60);found=re.search(r"^Gradle (\S+)",version,re.M);java=re.search(r"^(?:Launcher JVM|JVM):\s*(.+)$",version,re.M)
        common=[exe,"--no-daemon","--console=plain","--no-configuration-cache",*([] if allow_network else ["--offline"])]
        code,log=_run([*common,"assembleDebug"],work,env,timeout);apk=work/"app/build/outputs/apk/debug/app-debug.apk"
        ok=code==0 and apk.is_file();tests=None
        if ok and run_tests:
            code,more=_run([*common,"testDebugUnitTest","--continue"],work,env,timeout);log+=more;tests=_tests(work/"app/build/test-results/testDebugUnitTest")
        total=sum(len(f["cases"]) for f in d["functions"]);passed=sum(x["passed"] for x in tests or [])
        status="build_failed" if not ok else "built_untested" if tests is None else "built_and_tested" if passed==len(tests)==total and code==0 else "tests_failed"
        r={"schema_version":1,"kind":"android-build","status":status,"spec_id":m["spec_id"],"package":m["package"],"source_id":digest_object(wanted),"tools":{"gradle":found[1] if found else None,"java":java[1].strip()[:100] if java else None,**{k:PINS[k] for k in ("agp","kotlin","compile_sdk","build_tools")}},"network":allow_network,
           "apk":stream_hash(apk) if ok else None,"signing":"throwaway debug key" if ok else None,"tests":None if tests is None else {"expected":total,"run":len(tests),"passed":passed,"failed":[x for x in tests if not x["passed"]][:50]},"log_tail":log.replace(t,"<build>")[-4000:],
           "scope":"Unit tests run Logic.kt on a Java VM. The app itself was not started on a device or emulator."}
        out.mkdir(parents=True)
        if ok:shutil.copyfile(apk,out/"app-debug.apk")
        (out/"build-report.json").write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return r

def verify(folder,project,*,sdk,authorized):
    """Read the finished APK again and compare it with the specification and the build report."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder);apk=folder/"app-debug.apk";report=load_object(folder/"build-report.json",4*1024*1024);m,d,wanted=read(project);a=d["app"];r=intake(apk,authorized=True);info=r["manifest"] or {};package=a["package"];rows=[]
    def check(name,passed,detail=None):rows.append({"check":name,"passed":bool(passed),"detail":detail})
    check("same_file_as_build_report",report.get("apk")==r["input"],r["input"]["sha256"]);check("same_source_as_build_report",report.get("source_id")==digest_object(wanted) and report.get("spec_id")==m["spec_id"])
    for key,want in (("package",package),("version_code",a["version_code"]),("version_name",a["version_name"]),("min_sdk",a["min_sdk"]),("target_sdk",PINS["compile_sdk"])):check(key,info.get(key)==want,info.get(key))
    check("no_permissions",info.get("permissions")==[],info.get("permissions"));check("only_main_activity",[c["name"] for c in info.get("components",[])]==[package+".MainActivity"],[c["name"] for c in info.get("components",[])])
    names={c["name"] for c in classes(apk,authorized=True,contains=package,limit=5000)["classes"]};check("app_classes",{package+".MainActivity",package+".Logic"}<=names,len(names))
    def tool(name,*args):
        p=subprocess.run([str(sdk_tool(sdk,f"build-tools/{PINS['build_tools']}/{name}",f"build-tools/*/{name}")),*args,str(apk)],capture_output=True,text=True,errors="replace",timeout=120);return p.returncode,p.stdout+p.stderr
    code,text=tool("apksigner","verify","--verbose");schemes=re.findall(r"^Verified using (v[\d.]+) scheme[^:]*: true",text,re.M);check("signature",code==0 and schemes,schemes)
    code,text=tool("zipalign","-c","-P","16","4");check("zip_alignment_16k",code==0)
    return {"schema_version":1,"kind":"android-verification","status":"verified" if all(x["passed"] for x in rows) else "failed","apk":r["input"],"tests":report.get("tests"),"debuggable":info.get("debuggable"),"native_libraries":r["native_libraries"],"checks":rows,
            "scope":"Static checks of a debug APK. It was not installed or started. The signature is valid for a throwaway key, which identifies nobody."}
