"""Runs one authorized program on listed inputs, inside a separate VM that you control, and records what it printed.

This file is copied into an oracle kit and used on its own there. ReverseForge never starts it. It needs only Python 3.8+.
Usage in the VM: python vm_runner.py --program PATH --label "my VM" --confirm-isolated-vm
"""
import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import time

CAP=65536

def validate_request(r):
    """Validate the kit before running anything; a checksum is not authentication."""
    keys={"schema_version","kind","packet_id","target_sha256","repeats","timeout_seconds","cases","request_id"}
    if not isinstance(r,dict) or set(r)!=keys or r["schema_version"]!=1 or r["kind"]!="oracle-request":
        raise ValueError("Invalid oracle request")
    if any(not isinstance(r[k],str) or not re.fullmatch(r"[0-9a-f]{64}",r[k]) for k in ("packet_id","target_sha256","request_id")):
        raise ValueError("Invalid request identity")
    if type(r["repeats"]) is not int or not 2<=r["repeats"]<=10 or type(r["timeout_seconds"]) is not int or not 1<=r["timeout_seconds"]<=120:
        raise ValueError("Invalid request limits")
    rows=r["cases"]
    if not isinstance(rows,list) or not 1<=len(rows)<=50:raise ValueError("Invalid case count")
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={"id","args","stdin"} or not isinstance(row["id"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",row["id"]) or row["id"] in seen:
            raise ValueError("Invalid or duplicate case")
        seen.add(row["id"])
        if not isinstance(row["args"],list) or len(row["args"])>20 or any(not isinstance(a,str) or len(a)>256 or "\0" in a for a in row["args"]) or not isinstance(row["stdin"],str) or len(row["stdin"])>65536:
            raise ValueError("Invalid case input")
    try:raw=json.dumps({k:v for k,v in r.items() if k!="request_id"},sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    except UnicodeError:raise ValueError("Invalid UTF-8 request") from None
    if hashlib.sha256(raw).hexdigest()!=r["request_id"]:raise ValueError("Request checksum mismatch")
    return r

def file_hash(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for part in iter(lambda:f.read(1<<20),b""):h.update(part)
    return h.hexdigest()

def run_once(program,args,stdin,timeout):
    """One run in a fresh empty folder. Output past the cap or time past the limit stops the program."""
    buffers=[bytearray(),bytearray()];over=threading.Event()
    def read(pipe,into):
        while True:
            part=pipe.read1(65536)
            if not part:return
            into.extend(part[:CAP+1-len(into)])
            if len(into)>CAP:over.set();return
    with tempfile.TemporaryDirectory(prefix="rf-oracle-",ignore_cleanup_errors=True) if sys.version_info>=(3,10) else tempfile.TemporaryDirectory(prefix="rf-oracle-") as folder,tempfile.TemporaryFile() as feed:
        feed.write(stdin);feed.seek(0)
        try:p=subprocess.Popen([program,*args],stdin=feed,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=folder)
        except OSError:return {"state":"start_failed","exit":None,"stdout":"","stderr":""}
        threads=[threading.Thread(target=read,args=x,daemon=True) for x in ((p.stdout,buffers[0]),(p.stderr,buffers[1]))]
        for t in threads:t.start()
        end=time.monotonic()+timeout;state="ok"
        while p.poll() is None:
            if over.is_set() or time.monotonic()>end:state="output_limit" if over.is_set() else "timeout";p.kill();break
            time.sleep(0.01)
        code=p.wait()
        for t in threads:t.join(5)
        if not any(t.is_alive() for t in threads):p.stdout.close();p.stderr.close()
        if over.is_set():state="output_limit"
    return {"state":state,"exit":code if state=="ok" else None,"stdout":bytes(buffers[0][:CAP]).hex(),"stderr":bytes(buffers[1][:CAP]).hex()}

def main():
    here=os.path.dirname(os.path.abspath(__file__));p=argparse.ArgumentParser()
    p.add_argument("--program",required=True);p.add_argument("--label",required=True,help="Your own short name for this VM. Do not use a personal name");p.add_argument("--confirm-isolated-vm",action="store_true")
    p.add_argument("--request",default=os.path.join(here,"request.json"));p.add_argument("--out",default=os.path.join(here,"observations.json"));a=p.parse_args()
    if not a.confirm_isolated_vm:p.exit(2,"Run this only in a VM with a snapshot and no network, on a program you may analyze. Then add --confirm-isolated-vm\n")
    if not 1<=len(a.label)<=80:p.exit(2,"Use a label of 1 to 80 characters\n")
    if os.path.exists(a.out):p.exit(2,"Choose a new output file\n")
    try:
        with open(a.request,"rb") as f:raw=f.read(4*1024*1024+1)
        if len(raw)>4*1024*1024:raise ValueError("Request exceeds size cap")
        request=validate_request(json.loads(raw.decode("utf-8")))
    except (OSError,ValueError) as e:p.exit(2,"Invalid request: "+str(e)+"\n")
    program=os.path.abspath(a.program);digest=file_hash(program)
    if digest!=request["target_sha256"]:p.exit(2,"This program is not the one in the request\n")
    rows=[]
    for case in request["cases"]:
        runs=[run_once(program,case["args"],case["stdin"].encode("utf-8"),request["timeout_seconds"]) for _ in range(request["repeats"])]
        rows.append({"id":case["id"],"runs":runs});print(case["id"],runs[0]["state"],runs[0]["exit"],flush=True)
    if file_hash(program)!=digest:p.exit(2,"The program file changed while it ran; restore the snapshot and start again\n")
    with open(a.out,"x",encoding="utf-8") as f:
        json.dump({"schema_version":1,"kind":"oracle-observations","request_id":request["request_id"],"target_sha256":digest,"environment":{"label":a.label,"system":platform.system(),"release":platform.release(),"machine":platform.machine()},"cases":rows},f,indent=1);f.write("\n")
    print("Wrote",a.out)

if __name__=="__main__":main()
