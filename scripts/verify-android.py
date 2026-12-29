"""Full Android path on two original apps. Needs an Android SDK (platform 36, build-tools 36.0.0, cmdline-tools), Gradle 8.14, Java 17+ and network access.
Usage: verify-android.py SDK [--gradle PATH] [--jadx PATH] [--gradle-home FOLDER] [--inherit-java-options] [--keep FOLDER]
Run it only on a disposable machine: Gradle, its plugins and both apps' tests run as the current user. Exit code 3 means that Gradle could not get its dependencies."""
import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
from reverseforge import cli_android
from reverseforge.android_apk import intake
from reverseforge.android_build import arguments,blocked,build,environment,gradle_command,results,run,verify
from reverseforge.android_evidence import collect
from reverseforge.android_project import scaffold
from reverseforge.android_spec import check
from reverseforge.evidence import prepare
from reverseforge.projects import init

HERE=Path(__file__).resolve().parents[1]/"examples/android"
CLASS="org.reverseforge.sample.trailunits.TrailConverter"

def stop(log):
    # A refused download says nothing about the code, so it must not look like a pass or a failure.
    if blocked(log):print("ANDROID_PILOT_BLOCKED: Gradle could not get its dependencies, for example because a server refused the download. The build was not verified.");raise SystemExit(3)
    raise SystemExit(log[-4000:])

def reference(sdk,exe,base,home,java_options):
    work=base/"reference";shutil.copytree(HERE/"reference",work);folder=base/"reference-build";folder.mkdir();env=environment(folder,sdk,home,java_options)
    code,log=run([*arguments(exe,env,False),"assembleDebug","testDebugUnitTest"],work,env,900)
    if code:stop(log)
    rows,bad=results(work/"app/build/test-results/testDebugUnitTest",[("org.reverseforge.sample.trailunits.ExamplesTest",n) for n in ("miles","minutes")]);assert not bad and all(r["passed"] for r in rows),(rows,bad)
    return work/"app/build/outputs/apk/debug/app-debug.apk"

def in_the_window(base,apk,sdk,exe):
    """The same from notes to APK, as the page Android does it: the engine of the window, its queue and a worker."""
    from reverseforge import android_app,artifacts,flow,guide,jobs,knowledge,outline,worker
    os.environ["ANDROID_HOME"]=str(sdk);os.environ["PATH"]=str(Path(exe).resolve().parent)+os.pathsep+os.environ["PATH"];root=base/"window";init(root,"window","Window",authorized=True);shutil.copyfile(apk,root/"inputs/reference.apk")
    file=artifacts.add(root,"inputs/reference.apk",authorized=True,origin="own app of this repository")["id"];outline.write(root/"inputs/reference.apk",root/"runs/map");knowledge.add(root,root/"runs/map",authorized=True);entry=knowledge.search(root,"TrailConverter",kind="function")["results"][0]["id"]
    spec=json.loads((HERE/"pilot/spec.json").read_text());[guide.note(root,"observed",r["statement"],entry) for r in reversed(spec["requirements"][:2])];d=android_app.begin(root,file,"Hike Desk",spec["app"]["package"],authorized=True);ids={r["statement"]:r["id"] for r in d["spec"]["requirements"]}
    for f in spec["functions"]:f["requirements"]=[ids.get(next(r["statement"] for r in spec["requirements"] if r["id"]==x),x) for x in f["requirements"]]
    android_app.take(root,d["slug"],json.dumps({"requirements":[{**spec["requirements"][2]}],"functions":spec["functions"]}));d=android_app.take(root,d["slug"],"```kotlin\n"+(HERE/"pilot/Logic.kt").read_text()+"```");assert d["complete"],d
    j=flow.start(root,"android-build",android_app.freeze(root,d["slug"],authorized=True)["files"],params={"trusted":True},authorized=True);worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=1024**3);state={x["job_id"]:x["state"] for x in jobs.Queue(root).list()}[j["job_id"]]
    assert state=="done",(state,(root/"runs/jobs"/j["job_id"]/"log.txt").read_text()[-3000:] if (root/"runs/jobs"/j["job_id"]/"log.txt").is_file() else None);out=root/"runs/jobs"/j["job_id"]/"out/build";v=json.loads((out/"verification.json").read_text());assert v["status"]=="verified" and (out/"app-debug.apk").is_file()
    print("7 window path ok:",len(d["spec"]["requirements"]),"requirements, job",state,",",len(v["checks"]),"checks")

def main():
    p=argparse.ArgumentParser();p.add_argument("sdk",type=Path);p.add_argument("--gradle",default="gradle");p.add_argument("--jadx");p.add_argument("--gradle-home",type=Path);p.add_argument("--inherit-java-options",action="store_true");p.add_argument("--keep",type=Path);a=p.parse_args();sdk=a.sdk.resolve()
    with tempfile.TemporaryDirectory(prefix="rf-mobile-") as t:
        base=Path(t);home=a.gradle_home or base/"gradle-home";home.mkdir(exist_ok=True);apk=reference(sdk,gradle_command(a.gradle),base,home,a.inherit_java_options);r=intake(apk,authorized=True);m=r["manifest"]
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
        b=build(base/"app",base/"out",sdk=sdk,gradle=a.gradle,authorized=True,trusted=True,gradle_home=home,java_options=a.inherit_java_options,packet=packet_path,allow_network=True,run_tests=True)
        if b["status"]=="dependencies_unavailable":stop(b["log_tail"] if blocked(b["log_tail"]) else "No cached version of ")
        assert b["status"]=="built_and_tested" and len(b["tests"]["passed"])==s["cases"]==9,(b["status"],b["tests"],b["log_tail"])
        print("4 build ok:",b["apk"]["sha256"],b["tools"],f"{len(b['tests']['passed'])} examples passed")
        v=verify(base/"out",base/"app",sdk=sdk,authorized=True,packet=packet_path);assert v["status"]=="verified",v;print("5 verification ok:",len(v["checks"]),"checks")
        # A wrong implementation must fail its examples, and a different APK must fail verification.
        wrong=base/"Wrong.kt";wrong.write_text((HERE/"pilot/Logic.kt").read_text().replace("1.609344","1.6"));scaffold(path,packet_path,base/"bad",authorized=True,logic=wrong)
        w=build(base/"bad",base/"bad-out",sdk=sdk,gradle=a.gradle,authorized=True,trusted=True,gradle_home=home,java_options=a.inherit_java_options,run_tests=True);assert w["status"]=="tests_failed" and {x["name"] for x in w["tests"]["failed"]}=={"toMilesCase1","toMilesCase2"},(w["status"],w["tests"],w["log_tail"])
        shutil.copyfile(apk,base/"bad-out/app-debug.apk");assert verify(base/"bad-out",base/"bad",sdk=sdk,authorized=True)["status"]=="failed";print("6 wrong logic and wrong APK rejected")
        if not a.gradle_home:in_the_window(base,apk,sdk,gradle_command(a.gradle))
        if a.keep:shutil.copytree(base/"out",a.keep)
    print("ANDROID_PILOT_OK (no device or emulator was used)")

if __name__=="__main__":main()
