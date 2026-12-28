"""Full Android path on two original apps. Needs an Android SDK (platform 36, build-tools 36.0.0, cmdline-tools), Gradle 8.14, Java 17+ and network access.
Usage: verify-android.py SDK [--gradle PATH] [--jadx PATH] [--keep FOLDER]"""
import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from reverseforge import cli_android
from reverseforge.android_apk import intake
from reverseforge.android_build import _ENV,_tests,build,verify
from reverseforge.android_evidence import collect
from reverseforge.android_project import scaffold
from reverseforge.android_spec import check
from reverseforge.evidence import prepare
from reverseforge.projects import init
import os

HERE=Path(__file__).resolve().parents[1]/"examples/android"
CLASS="org.reverseforge.sample.trailunits.TrailConverter"

def reference(sdk,gradle,base):
    work=base/"reference";shutil.copytree(HERE/"reference",work);(base/"keys").mkdir()
    env={k:os.environ[k] for k in _ENV if k in os.environ}|{"ANDROID_HOME":str(sdk),"ANDROID_USER_HOME":str(base/"keys")}
    p=subprocess.run([gradle,"--no-daemon","--console=plain","assembleDebug","testDebugUnitTest"],cwd=work,env=env,capture_output=True,text=True,timeout=900)
    if p.returncode:raise SystemExit(p.stdout[-4000:]+p.stderr[-4000:])
    tests=_tests(work/"app/build/test-results/testDebugUnitTest");assert len(tests)==2 and all(t["passed"] for t in tests),tests
    return work/"app/build/outputs/apk/debug/app-debug.apk"

def main():
    p=argparse.ArgumentParser();p.add_argument("sdk",type=Path);p.add_argument("--gradle",default="gradle");p.add_argument("--jadx");p.add_argument("--keep",type=Path);a=p.parse_args();sdk=a.sdk.resolve()
    with tempfile.TemporaryDirectory(prefix="rf-mobile-") as t:
        base=Path(t);apk=reference(sdk,a.gradle,base);r=intake(apk,authorized=True);m=r["manifest"]
        assert (r["status"],m["package"],m["version_name"],m["permissions"])==("read","org.reverseforge.sample.trailunits","1.2.0",["android.permission.VIBRATE"]) and r["frameworks"][0]["variant"]=="kotlin",r
        print("1 intake ok:",m["package"],m["version_name"],r["frameworks"][0]["framework"])
        project=init(base/"private","hike-desk","Hike Desk pilot",authorized=True);steps=cli_android.tasks(base/"private",authorized=True);assert steps["revision"]==6
        run=base/"private/runs/evidence";e=collect(apk,run,[CLASS],authorized=True,sdk=sdk);assert e["status"]=="ok" and "milesFromKilometers" in (run/"functions.jsonl").read_text(),e
        print("2 evidence ok:",e["tool"],e["tool_version"],e["facts"],"facts")
        if a.jadx:
            j=collect(apk,base/"private/runs/jadx",[CLASS],authorized=True,tool="jadx",jadx=a.jadx);assert j["status"]=="ok" and "1.609344" in (base/"private/runs/jadx/functions.jsonl").read_text(),j;print("  jadx ok:",j["tool_version"])
        packet=prepare(run,base/"private/runs/packet",authorized=True);spec=json.loads((HERE/"pilot/spec.json").read_text());spec.update(packet_id=packet["packet_id"],project_id=project["project_id"]);path=base/"private/spec.json";path.write_text(json.dumps(spec))
        c=check(path,base/"private/runs/packet/packet.json");assert c["status"]=="ready",c;print("3 specification ok:",c["requirements"])
        packet_path=base/"private/runs/packet/packet.json";s=scaffold(path,packet_path,base/"app",authorized=True,logic=HERE/"pilot/Logic.kt")
        b=build(base/"app",base/"out",sdk=sdk,gradle=a.gradle,authorized=True,allow_network=True,run_tests=True);assert b["status"]=="built_and_tested" and b["tests"]["passed"]==s["cases"]==9,(b["status"],b["tests"],b["log_tail"])
        print("4 build ok:",b["apk"]["sha256"],b["tools"],f"{b['tests']['passed']} examples passed")
        v=verify(base/"out",base/"app",sdk=sdk,authorized=True);assert v["status"]=="verified",v;print("5 verification ok:",len(v["checks"]),"checks")
        # A wrong implementation must fail its examples, and a different APK must fail verification.
        wrong=base/"Wrong.kt";wrong.write_text((HERE/"pilot/Logic.kt").read_text().replace("1.609344","1.6"));scaffold(path,packet_path,base/"bad",authorized=True,logic=wrong)
        w=build(base/"bad",base/"bad-out",sdk=sdk,gradle=a.gradle,authorized=True,run_tests=True);assert w["status"]=="tests_failed" and {x["name"] for x in w["tests"]["failed"]}=={"toMilesCase1","toMilesCase2"},(w["status"],w["tests"],w["log_tail"])
        shutil.copyfile(apk,base/"bad-out/app-debug.apk");assert verify(base/"bad-out",base/"bad",sdk=sdk,authorized=True)["status"]=="failed";print("6 wrong logic and wrong APK rejected")
        if a.keep:shutil.copytree(base/"out",a.keep)
    print("ANDROID_PILOT_OK (no device or emulator was used)")

if __name__=="__main__":main()
