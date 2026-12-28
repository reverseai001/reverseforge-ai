#!/usr/bin/env python3
"""Pilot for the connected Google Drive with random original data. Run it only after drive-connect.

It makes a temporary project, uploads one file with a pause and a new process state, continues, checks the hash, removes
the managed local copy, downloads it again with a pause, and compares. It changes nothing in Drive except its own new
project folder, which goes to the trash at the end.
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import artifacts,cache,drive,projects,stores  # noqa: E402

def pilot(size,log=print):
    parts=-(-size//stores.PART)
    if parts<3:raise ValueError(f"Use more than {2*stores.PART} bytes, so that there is something to continue")
    with tempfile.TemporaryDirectory(prefix="rf-drive-pilot-") as t:
        root=Path(t).resolve()/"pilot";projects.init(root,"drive-pilot","Drive pilot",authorized=True);file=root/"inputs/random.bin";file.parent.mkdir(exist_ok=True)
        with file.open("wb") as f:
            left=size
            while left:b=os.urandom(min(1<<20,left));f.write(b);left-=len(b)
        item=artifacts.add(root,"inputs/random.bin",authorized=True,origin="Random data of the pilot")["id"];store=None;result={"size":size,"parts":parts,"steps":[]}
        def step(name,value):result["steps"].append({"step":name,**value});log(f"{name}: {json.dumps(value)}")
        def expect(ok,what):
            if not ok:raise ValueError("The pilot failed: "+what)
        try:
            plan=artifacts.plan(root,"gdrive:",[item],authorized=True,max_bytes=size);start=time.monotonic()
            r=artifacts.run(root,plan["plan"],authorized=True,max_parts=1);expect(r["status"]=="paused" and r["parts_copied"]==1,"the upload did not pause");step("upload paused",{"parts":1})
            r=artifacts.run(root,plan["plan"],authorized=True);expect(r["status"]=="complete" and r["parts_kept"]==1 and r["parts_copied"]==parts-1,"the upload did not continue at the right place");step("upload continued",{"parts_kept":1,"parts_copied":r["parts_copied"],"seconds":round(time.monotonic()-start,1)})
            r=artifacts.run(root,plan["plan"],authorized=True);expect(r["parts_copied"]==0 and r["stored"]==[item],"the stored copy was not recognized");step("checksum of Google",{"equal":True})
            start=time.monotonic();r=artifacts.fetch(root,"gdrive:",item,authorized=True,max_parts=1);expect(r["status"]=="paused","the download did not pause");r=artifacts.fetch(root,"gdrive:",item,authorized=True);expect(r["parts_kept"]==1 and (root/r["path"]).read_bytes()==file.read_bytes(),"the download differs");step("download paused and continued",{"parts_kept":1,"equal":True,"seconds":round(time.monotonic()-start,1)})
            c=cache.clean(root,"gdrive:",max_bytes=0,authorized=True,apply=True);expect(len(c["removed"])==1 and not (root/r["path"]).exists() and file.is_file(),"the cache was not cleaned correctly");step("cache cleaned",{"removed":1,"original_kept":True})
        finally:
            project=projects.status(root)["project_id"];store=stores.open_store(stores.place("gdrive:"),project,root)
            if store.home:store.s.call("PATCH","/drive/v3/files/"+store.home,{"fields":"id"},{"trashed":True});log("The pilot folder is in the trash of Google Drive")
        return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--mib",type=int,default=40);p.add_argument("--authorized",action="store_true",help="Confirms the upload of random test data to your Google Drive");a=p.parse_args()
    if not a.authorized:p.exit(2,"Error: Explicit authorization required\n")
    try:pilot(a.mib*1024*1024);print("DRIVE_OK")
    except (ValueError,OSError) as e:p.exit(1,f"Error: {e}\n")
