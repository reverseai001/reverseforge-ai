#!/usr/bin/env bash
# Build the worker container and let it decompile one original program. Needs Docker and gcc.
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -q -f scripts/worker.Dockerfile -t reverseforge-worker .
work=$(mktemp -d); trap 'rm -rf -- "$work"' EXIT
rf() { python3 -m reverseforge.cli "$@"; }
rf project-init "$work/p" --slug container-pilot --title "Container pilot" --authorized >/dev/null
gcc -O1 -g0 -o "$work/p/inputs/timesheet" examples/desktop/timesheet.c
id=$(rf artifact-add "$work/p" inputs/timesheet --origin "original fixture" --sensitivity shareable --authorized | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')
job=$(rf job-submit "$work/p" decompile --id "$id" --mode cloud --authorized | python3 -c 'import json,sys;print(json.load(sys.stdin)["job_id"])')
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp --cap-drop ALL --security-opt no-new-privileges --network none -v "$work/p:/work/p" reverseforge-worker worker-run /work/p --location cloud --keep-free 0 --authorized
rf job-show "$work/p" "$job" | python3 -c 'import json,sys;d=json.load(sys.stdin);assert d["state"]=="done",d'
[[ "$(docker run --rm --entrypoint sh reverseforge-worker -c 'id -u; ls /opt/src')" != 0* ]]
echo "CONTAINER_OK"
