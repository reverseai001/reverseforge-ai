#!/usr/bin/env python3
"""List the exact resources, the estimated cost and the commands for one temporary worker in the Google Cloud trial.

This script only prints. It runs nothing, asks for no sign-in and creates nothing. cloud-plan and cloud-create of the
engine use the same list and can also run it after approval, see docs/CLOUD.md.
"""
import argparse
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import cloud as c

def plan(cloud,project,commit,machine="e2-standard-2",hours=2,disk=30,zone="us-central1-a"):
    d=c.steps(cloud,project,commit,machine,hours,disk,zone);p=f"--project={cloud}";say=lambda s,k:("python -m reverseforge.cli credential-pipe google-drive --authorized -- " if s.get("secret") and k=="create" else "")+c.show(s[k]).replace("startup-script=start.sh","startup-script=scripts/gcp-startup.sh")
    return {"cost":round(c.price(machine,hours,disk),2),"resources":[s["what"] for s in d["steps"] if s["what"]],"create":[say(s,"create") for s in d["steps"]],
        "watch":[f"gcloud compute instances get-serial-port-output {d['name']} --zone={zone} {p}","python -m reverseforge.cli job-list PROJECT_FOLDER --shared"],
        "remove":[say(s,"remove") for s in reversed(d["steps"]) if s.get("remove")],"check":[f"gcloud {x} list {p}" for x in ("compute instances","compute disks","compute addresses","secrets")]}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--cloud-project",required=True);p.add_argument("--project",required=True,help="ReverseForge project ID");p.add_argument("--commit",required=True,help="Reviewed commit of the main branch");p.add_argument("--machine",choices=tuple(c.HOUR),default="e2-standard-2");p.add_argument("--hours",type=int,default=2);p.add_argument("--disk",type=int,default=30);p.add_argument("--zone",default="us-central1-a");a=p.parse_args()
    try:d=plan(a.cloud_project,a.project,a.commit,a.machine,a.hours,a.disk,a.zone)
    except ValueError as e:p.exit(2,f"Error: {e}\n")
    print("NOTHING WAS CREATED. This is a list for approval. It was not tested on Google Cloud yet.\n\nResources:");print("\n".join("- "+r for r in d["resources"]));print(f"\nEstimate: {d['cost']:.2f} USD of trial credit for the full time, without network traffic. Prices of {c.PRICES_FROM}; check them again.")
    for k,t in (("create","Create, one after the other"),("watch","Watch"),("remove","Remove everything (the first one fails if Google already deleted the machine)"),("check","Check that nothing is left")):print(f"\n{t}:");print("\n".join(d[k]))
if __name__=="__main__":main()
