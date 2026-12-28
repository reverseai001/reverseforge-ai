#!/usr/bin/env python3
"""Pilot for the shared queue with the connected Google Drive and a small original text. Run it only after drive-connect.

One temporary project plays the owner's computer, and a second folder plays a worker elsewhere: it is rebuilt from
Drive, takes the job, and sends the result back. The new folder stays in Drive, unless you use --trash-pilot-folder.
"""
import argparse
import platform
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import __version__,artifacts,jobs,policy,projects,shared,stores,worker  # noqa: E402

def pilot(log=print,trash=False):
    def expect(ok,what):
        if not ok:raise ValueError("The pilot failed: "+what)
    with tempfile.TemporaryDirectory(prefix="rf-shared-pilot-",ignore_cleanup_errors=True) as t:
        root=Path(t).resolve()/"owner";away=root.parent/"away";projects.init(root,"shared-pilot","Shared pilot",authorized=True);policy.configure(root,storage="manual");(root/"inputs/note.txt").write_text(f"Original pilot text {time.time_ns()}\n",encoding="utf-8",newline="\n");start=time.monotonic()
        try:
            item=artifacts.add(root,"inputs/note.txt",authorized=True,origin="Text of the pilot",sensitivity="shareable")["id"];plan=artifacts.plan(root,"gdrive:",[item],authorized=True);expect(artifacts.run(root,plan["plan"],authorized=True)["status"]=="complete","the file was not stored");project=projects.status(root)["project_id"]
            q=shared.SharedQueue(root,log);spec=jobs.describe(root,"inspect",[item],mode="cloud");expect(q.submit(spec)["status"]=="queued" and q.submit(spec)["status"]=="unchanged","the job was not queued once");log("job queued in Drive")
            shared.rebuild(away,project,authorized=True);expect(not (away/"inputs/note.txt").exists(),"the rebuild fetched too much");log("project rebuilt in another folder")
            r=worker.work(root,location="local",authorized=True,keep_free=0,log=log,queue=q);expect(not r["jobs"] and len(r["not_for_this_worker"])==1,"a local worker took a cloud job")
            r=worker.work(away,location="cloud",authorized=True,keep_free=0,log=log,queue=shared.SharedQueue(away,log));expect([x["state"] for x in r["jobs"]]==["done"],"the worker did not finish: "+str(q.show(spec["job_id"])["error"]));log("job done by the other worker, result in Drive")
            expect(q.cancel(spec["job_id"])=="done","a finished job could be cancelled");r=q.fetch(spec["job_id"]);worker.check_result(root,spec["job_id"],spec);log(f"result fetched and checked: {r['files']} files, {time.monotonic()-start:.0f} s in total")
            other=jobs.describe(root,"inspect",[item],mode="cloud",limits={"attempts":1});q.submit(other);expect(q.cancel(other["job_id"])=="cancelled" and not worker.work(away,location="cloud",authorized=True,keep_free=0,log=log,queue=shared.SharedQueue(away,log))["jobs"],"a cancelled job was taken");log("cancelled job was not taken")
        finally:
            # Only the folder that this run made. A problem here must not hide the reason of a failure above.
            if not trash:log("The pilot folder stays in Google Drive. Remove the folder that starts with shared-pilot when you like, or use --trash-pilot-folder next time")
            else:
                try:
                    store=stores.open_store(stores.place("gdrive:"),projects.status(root)["project_id"],root)
                    if store.home:store.s.call("PATCH","/drive/v3/files/"+store.home,{"fields":"id"},{"trashed":True});log("The pilot folder is in the trash of Google Drive")
                except (ValueError,OSError):log("The pilot folder could not be put into the trash. Remove the folder that starts with shared-pilot by hand")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--authorized",action="store_true",help="Confirms the upload of a small test text to your Google Drive");p.add_argument("--trash-pilot-folder",action="store_true",help="At the end, put the new test folder of this run into the trash of Google Drive");a=p.parse_args()
    if not a.authorized:p.exit(2,"Error: Explicit authorization required\n")
    print(f"ReverseForge {__version__}, Python {platform.python_version()}, {platform.system()} {platform.release()}. This output contains no secrets.")
    try:pilot(trash=a.trash_pilot_folder);print("SHARED_OK")
    except (ValueError,OSError) as e:p.exit(1,f"Error: {e}\n")
