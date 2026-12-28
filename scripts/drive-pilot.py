#!/usr/bin/env python3
"""Pilot for the connected Google Drive with random original data. Run it only after drive-connect.

It makes a temporary project, uploads one file with a pause and a new process state, continues, checks the hash, removes
the managed local copy, downloads it again with a pause, and compares. It changes nothing in Drive except its own new
project folder. The folder stays there, unless you ask for the trash with --trash-pilot-folder.
"""
import argparse
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import __version__,artifacts,cache,policy,projects,stores  # noqa: E402

def pilot(size,log=print,trash=False):
    parts=-(-size//stores.PART)
    if parts<3:raise ValueError(f"Use more than {2*stores.PART} bytes, so that there is something to continue")
    with tempfile.TemporaryDirectory(prefix="rf-drive-pilot-") as t:
        root=Path(t).resolve()/"pilot";projects.init(root,"drive-pilot","Drive pilot",authorized=True);policy.configure(root,storage="manual");file=root/"inputs/random.bin";file.parent.mkdir(exist_ok=True)
        with file.open("wb") as f:
            left=size
            while left:b=os.urandom(min(1<<20,left));f.write(b);left-=len(b)
        item=artifacts.add(root,"inputs/random.bin",authorized=True,origin="Random data of the pilot")["id"];result={"size":size,"parts":parts,"steps":[]}
        def step(name,value):result["steps"].append({"step":name,**value});log(f"{name}: {json.dumps(value)}")
        def expect(ok,what):
            if not ok:raise ValueError("The pilot failed: "+what)
        try:
            plan=artifacts.plan(root,"gdrive:",[item],authorized=True,max_bytes=size);start=time.monotonic()
            r=artifacts.run(root,plan["plan"],authorized=True,max_parts=1);expect(r["status"]=="paused" and r["parts_copied"]==1,"the upload did not pause");step("upload paused",{"parts":1})
            r=artifacts.run(root,plan["plan"],authorized=True);expect(r["status"]=="complete" and r["parts_kept"]==1 and r["parts_copied"]==parts-1,"the upload did not continue at the right place");step("upload continued",{"parts_kept":1,"parts_copied":r["parts_copied"],"seconds":round(time.monotonic()-start,1)})
            r=artifacts.run(root,plan["plan"],authorized=True);expect(r["parts_copied"]==0 and r["stored"]==[item],"the stored copy was not recognized");step("checksum of Google",{"equal":True})
            s=stores.open_store(stores.place("gdrive:"),projects.status(root)["project_id"],root);m=s.current("manifest");expect(s.s.meta(s.home).get("parents")==[s.path] and [f["id"] for f in m["files"]]==[item],"the project folder or its manifest is not as expected");step("project folder in the connected folder, with manifest",{"equal":True})
            start=time.monotonic();r=artifacts.fetch(root,"gdrive:",item,authorized=True,max_parts=1);expect(r["status"]=="paused","the download did not pause");r=artifacts.fetch(root,"gdrive:",item,authorized=True);expect(r["parts_kept"]==1 and (root/r["path"]).read_bytes()==file.read_bytes(),"the download differs");step("download paused and continued",{"parts_kept":1,"equal":True,"seconds":round(time.monotonic()-start,1)})
            c=cache.apply(root,cache.preview(root,"gdrive:",max_bytes=0,authorized=True)["approve"],authorized=True);expect(len(c["removed"])==1 and not (root/r["path"]).exists() and file.is_file(),"the cache was not cleaned correctly");step("cache cleaned",{"removed":1,"original_kept":True})
        finally:
            # Only the folder that this run made. A problem here must not hide the reason of a failure above.
            if not trash:log("The pilot folder stays in Google Drive. Remove the folder that starts with drive-pilot when you like, or use --trash-pilot-folder next time")
            else:
                try:
                    store=stores.open_store(stores.place("gdrive:"),projects.status(root)["project_id"],root)
                    if store.home:store.s.call("PATCH","/drive/v3/files/"+store.home,{"fields":"id"},{"trashed":True});log("The pilot folder is in the trash of Google Drive")
                except (ValueError,OSError):log("The pilot folder could not be put into the trash. Remove the folder that starts with drive-pilot by hand")
        return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--mib",type=int,default=40);p.add_argument("--authorized",action="store_true",help="Confirms the upload of random test data to your Google Drive");p.add_argument("--trash-pilot-folder",action="store_true",help="At the end, put the new test folder of this run into the trash of Google Drive");a=p.parse_args()
    if not a.authorized:p.exit(2,"Error: Explicit authorization required\n")
    print(f"ReverseForge {__version__}, Python {platform.python_version()}, {platform.system()} {platform.release()}. This output contains no secrets.")
    try:pilot(a.mib*1024*1024,trash=a.trash_pilot_folder);print("DRIVE_OK")
    except (ValueError,OSError) as e:p.exit(1,f"Error: {e}\n")
