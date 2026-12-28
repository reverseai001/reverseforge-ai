#!/usr/bin/env python3
"""List the exact resources, the estimated cost and the commands for one temporary worker in the Google Cloud trial.

This script only prints. It runs nothing, asks for no sign-in and creates nothing. The owner reads the list, approves
it, and runs the commands. The machine is deleted by Google at the end of its running time, whatever happens on it.
"""
import argparse
import re
# USD, from Google's price pages on 2026-12-28, us-central1
HOUR={"e2-standard-2":0.06701142,"e2-standard-4":0.13402284}
DISK_GB_HOUR=0.000136986
ADDRESS_HOUR=0.005
NAME="rf-worker"

def plan(cloud,project,commit,machine="e2-standard-2",hours=2,disk=30,zone="us-central1-a"):
    for ok,what in ((re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]",cloud),"Google Cloud project ID"),(re.fullmatch(r"[0-9a-f]{32}",project),"ReverseForge project ID"),(re.fullmatch(r"[0-9a-f]{40}",commit),"commit, all 40 characters"),(machine in HOUR,"machine type"),(type(hours) is int and 1<=hours<=12,"running time, 1 to 12 hours"),(type(disk) is int and 20<=disk<=100,"disk size, 20 to 100 GB"),(re.fullmatch(r"us-central1-[a-f]",zone),"zone")):
        if not ok:raise ValueError("Invalid "+what)
    region=zone[:-2];p=f"--project={cloud}";who=f"{NAME}@{cloud}.iam.gserviceaccount.com";cost=hours*(HOUR[machine]+disk*DISK_GB_HOUR+ADDRESS_HOUR)
    return {"cost":round(cost,2),
        "resources":[f"1 machine {machine}, Debian 12, {zone}, deleted by Google after {hours} h",f"1 disk of {disk} GB (balanced), deleted with the machine","1 temporary public address, only for outgoing connections",f"1 private network and subnet ({NAME}-net) without any rule for incoming connections",f"1 service account ({NAME}) that can read only the secret below","1 secret (rf-google-drive) with the Drive connection"],
        "create":[f"gcloud services enable compute.googleapis.com secretmanager.googleapis.com iam.googleapis.com {p}",
            f"gcloud iam service-accounts create {NAME} {p}",
            f"python -m reverseforge.cli credential-pipe google-drive --authorized -- gcloud secrets create rf-google-drive --replication-policy=automatic --data-file=- {p}",
            f"gcloud secrets add-iam-policy-binding rf-google-drive --member=serviceAccount:{who} --role=roles/secretmanager.secretAccessor {p}",
            f"gcloud compute networks create {NAME}-net --subnet-mode=custom {p}",
            f"gcloud compute networks subnets create {NAME}-net --network={NAME}-net --region={region} --range=10.77.0.0/28 {p}",
            f"gcloud compute instances create {NAME} --zone={zone} --machine-type={machine} --image-family=debian-12 --image-project=debian-cloud --boot-disk-size={disk}GB --boot-disk-type=pd-balanced --subnet={NAME}-net --service-account={who} --scopes=cloud-platform --max-run-duration={hours}h --instance-termination-action=DELETE --metadata=rf-commit={commit},rf-project={project},rf-idle=900 --metadata-from-file=startup-script=scripts/gcp-startup.sh {p}"],
        "watch":[f"gcloud compute instances get-serial-port-output {NAME} --zone={zone} {p}","python -m reverseforge.cli job-list PROJECT_FOLDER --shared"],
        "remove":[f"gcloud compute instances delete {NAME} --zone={zone} --quiet {p}",f"gcloud compute networks subnets delete {NAME}-net --region={region} --quiet {p}",f"gcloud compute networks delete {NAME}-net --quiet {p}",f"gcloud secrets delete rf-google-drive --quiet {p}",f"gcloud iam service-accounts delete {who} --quiet {p}"],
        "check":[f"gcloud compute instances list {p}",f"gcloud compute disks list {p}",f"gcloud compute addresses list {p}",f"gcloud secrets list {p}"]}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--cloud-project",required=True);p.add_argument("--project",required=True,help="ReverseForge project ID");p.add_argument("--commit",required=True,help="Reviewed commit of the main branch");p.add_argument("--machine",choices=tuple(HOUR),default="e2-standard-2");p.add_argument("--hours",type=int,default=2);p.add_argument("--disk",type=int,default=30);p.add_argument("--zone",default="us-central1-a");a=p.parse_args()
    try:d=plan(a.cloud_project,a.project,a.commit,a.machine,a.hours,a.disk,a.zone)
    except ValueError as e:p.exit(2,f"Error: {e}\n")
    print("NOTHING WAS CREATED. This is a list for approval. It was not tested on Google Cloud yet.\n\nResources:");print("\n".join("- "+r for r in d["resources"]));print(f"\nEstimate: {d['cost']:.2f} USD of trial credit for the full time, without network traffic. Prices of 2026-12-28; check them again.")
    for k,t in (("create","Create, one after the other"),("watch","Watch"),("remove","Remove everything (the first one fails if Google already deleted the machine)"),("check","Check that nothing is left")):print(f"\n{t}:");print("\n".join(d[k]))
if __name__=="__main__":main()
