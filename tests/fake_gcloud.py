"""A stand-in for the Google Cloud CLI. It keeps the resources in a file and reaches no network.

install() puts it on the PATH as a program, so that also gcloud.cmd of Windows is tested with real arguments.
"""
import json
import os
import sys
from datetime import datetime,timezone
from pathlib import Path

def install(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if os.name=="nt":(folder/"gcloud.cmd").write_text(f'@echo off\r\n"{sys.executable}" "{Path(__file__).resolve()}" %*\r\n')
    else:p=folder/"gcloud";p.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{Path(__file__).resolve()}" "$@"\n');p.chmod(0o755)
    os.environ["PATH"]=str(folder)+os.pathsep+os.environ["PATH"];os.environ["FAKE_GCLOUD"]=str(folder/"state.json");save({"things":{},"calls":[],"faults":[],"signed_in":True,"inputs":[]});return folder
def load():return json.loads(Path(os.environ["FAKE_GCLOUD"]).read_text(encoding="utf-8"))
def save(d):Path(os.environ["FAKE_GCLOUD"]).write_text(json.dumps(d),encoding="utf-8")

def fail(text):print("ERROR: "+text,file=sys.stderr);raise SystemExit(1)
def main(argv):
    d=load();d["calls"].append(argv);line=" ".join(argv);flags=dict(a[2:].split("=",1) for a in argv if a.startswith("--") and "=" in a);words=[a for a in argv if not a.startswith("--")];lose=False
    assert "--quiet" in argv and os.environ["CLOUDSDK_CORE_DISABLE_PROMPTS"]=="1"
    hit=next((f for f in d["faults"] if f[0] in line),None)
    if hit:
        d["faults"].remove(hit)
        if hit[1]=="lose":lose=True
        else:save(d);fail(hit[1])
    if words[:2]==["auth","list"]:save(d);print(json.dumps([{"account":"someone@example.com"}] if d["signed_in"] else []));return
    if words[:3]==["config","get-value","project"]:save(d);print(d.get("project",""));return
    if words[:2] in (["projects","describe"],["projects","get-iam-policy"]) or words[:3]==["billing","projects","describe"]:
        save(d);assert words[-1]=="example-project",argv
        print(json.dumps({"describe":{"projectId":"example-project","name":"Exemplo","lifecycleState":"ACTIVE"},"get-iam-policy":{"bindings":[{"role":d.get("role","roles/owner"),"members":["user:someone@example.com"]}]}}[words[1]] if words[0]=="projects" else {"billingEnabled":d.get("billing",True)}));return
    assert flags["project"]=="example-project",argv
    if words[:2]==["services","enable"]:
        save(d)
        return fail("The connection was lost") if lose else None
    if words[-1]!=words[-2] and "get-serial-port-output" in words:save(d);print("boot\nRF: ENDING");return
    verb=next(w for w in words if w in ("create","describe","delete","add","add-iam-policy-binding"));kind=" ".join(words[:words.index(verb)]);name=words[words.index(verb)+1];key=kind+"/"+name.split("@")[0];things=d["things"]
    if verb=="describe":
        save(d)
        if key not in things:fail(f"(gcloud.{kind.replace(' ','.')}.describe) Could not fetch resource:\n - The resource '{name}' was not found")
        print(json.dumps(things[key]));return
    if verb=="delete":
        if key not in things:save(d);fail(f"{name} was not found")
        if kind=="compute networks" and any(k.startswith("compute networks subnets/") for k in things) or kind=="compute networks subnets" and any(k.startswith("compute instances/") for k in things):save(d);fail("The resource is already being used")
        del things[key]
    elif verb=="create":
        if key in things:save(d);fail(f"The resource '{name}' already exists")
        if "data-file" in flags:d["inputs"].append(sys.stdin.read())
        if kind=="compute instances":assert Path(flags["metadata-from-file"].split("=",1)[1]).read_bytes().startswith(b"#!/usr/bin/env bash\n");assert flags["service-account"].split("@")[0] in [k.split("/")[1] for k in things if k.startswith("iam")] and any(k.startswith("compute networks subnets/") for k in things)
        things[key]={"name":name,"status":"RUNNING","creationTimestamp":datetime.now(timezone.utc).isoformat(),"labels":dict(x.split("=") for x in flags.get("labels","").split(",") if x),"flags":flags}
    elif verb=="add":assert key.replace("secrets versions","secrets") in things;d["inputs"].append(sys.stdin.read())
    else:assert key in things
    save(d)
    if lose:fail("The connection was lost")
if __name__=="__main__":main(sys.argv[1:])
