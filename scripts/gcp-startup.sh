#!/usr/bin/env bash
# Runs on the temporary Google Cloud machine that cloud-create makes. It prints no secret.
set -euo pipefail
meta=http://metadata.google.internal/computeMetadata/v1
get() { curl -fsS --retry 5 -H 'Metadata-Flavor: Google' "$meta/$1"; }
commit=$(get instance/attributes/rf-commit)
project=$(get instance/attributes/rf-project)
idle=$(get instance/attributes/rf-idle)
secret=$(get instance/attributes/rf-secret)
[[ "$commit" =~ ^[0-9a-f]{40}$ && "$project" =~ ^[0-9a-f]{32}$ && "$idle" =~ ^[0-9]{1,5}$ && "$secret" =~ ^rf-[0-9a-f]{12}$ ]] || { echo "RF: invalid settings"; exit 2; }
# However this script ends, the machine deletes itself. If Google refuses, it stays on: then Google deletes it at its
# fixed end. A machine that is only switched off would keep a disk that costs money.
goodbye() {
  echo "RF: ENDING"
  sync
  python3 - <<'PY' || echo "RF: not deleted here; Google deletes this machine at its fixed end"
import json,time,urllib.request
def ask(url,headers,method="GET"):return urllib.request.urlopen(urllib.request.Request(url,headers=headers,method=method),timeout=20).read().decode()
m="http://metadata.google.internal/computeMetadata/v1/";h={"Metadata-Flavor":"Google"}
project=ask(m+"project/project-id",h);zone=ask(m+"instance/zone",h).rsplit("/",1)[1];name=ask(m+"instance/name",h)
for n in range(5):
    try:
        token=json.loads(ask(m+"instance/service-accounts/default/token",h))["access_token"]
        ask(f"https://compute.googleapis.com/compute/v1/projects/{project}/zones/{zone}/instances/{name}",{"Authorization":"Bearer "+token},"DELETE");print("RF: DELETING");break
    except OSError as e:print("RF: cannot delete yet:",type(e).__name__,getattr(e,"code",""));time.sleep(30)
else:raise SystemExit(1)
PY
}
trap goodbye EXIT
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -yq --no-install-recommends git python3-venv ca-certificates libfreetype6 fontconfig iptables
id rf >/dev/null 2>&1 || useradd --create-home rf
[[ -d /opt/src/.git ]] || git clone -q https://github.com/reverseai001/reverseforge-ai.git /opt/src
git -C /opt/src checkout -q --detach "$commit"
python3 /opt/src/scripts/setup-worker.py --into /opt/rf --authorized
# In memory only. New permissions can take some minutes at Google.
install -d -m 700 -o rf /run/rf-secrets
for try in $(seq 20); do
  if RF_SECRET="$secret" python3 - <<'PY'
import base64,json,os,shutil,urllib.request
def ask(url,headers):return json.load(urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=20))
try:
    m="http://metadata.google.internal/computeMetadata/v1/";h={"Metadata-Flavor":"Google"}
    project=urllib.request.urlopen(urllib.request.Request(m+"project/project-id",headers=h),timeout=20).read().decode()
    token=ask(m+"instance/service-accounts/default/token",h)["access_token"]
    value=base64.b64decode(ask(f"https://secretmanager.googleapis.com/v1/projects/{project}/secrets/{os.environ['RF_SECRET']}/versions/latest:access",{"Authorization":"Bearer "+token})["payload"]["data"])
    p="/run/rf-secrets/google-drive";fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o400);os.write(fd,value);os.close(fd);shutil.chown(p,"rf")
except (OSError,KeyError,ValueError) as e:print("RF: no secret yet:",type(e).__name__);raise SystemExit(1)
PY
  then break; fi
  [[ "$try" != 20 ]] || exit 3
  sleep 15
done
# The worker and its jobs cannot ask this machine for Google Cloud permissions. Port 53 of this address stays: it is the name server.
iptables -C OUTPUT -d 169.254.169.254 -p tcp --dport 80 -m owner ! --uid-owner 0 -j REJECT 2>/dev/null || iptables -A OUTPUT -d 169.254.169.254 -p tcp --dport 80 -m owner ! --uid-owner 0 -j REJECT
cd /home/rf
runuser -u rf -- env HOME=/home/rf REVERSEFORGE_SECRETS_DIR=/run/rf-secrets /opt/rf/rf worker-run "/home/rf/$project" --shared --project "$project" --location cloud --idle-seconds "$idle" --authorized
echo "RF: WORKER_ENDED"
