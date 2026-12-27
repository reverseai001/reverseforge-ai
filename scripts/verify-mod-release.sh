#!/usr/bin/env bash
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
python -m reverseforge.cli mod-scaffold --kind rules-demo --slug example_mod --out "$work/payload" --authorized
python -m reverseforge.cli mod-demo --rules "$work/payload/rules.json" --coins 3 --enemies 2 --finished
python -m reverseforge.cli mod-package examples/releases/score-nexus.json --payload "$work/payload" --out "$work/release" --authorized
python -m reverseforge.cli mod-release-verify "$work/release"
test -f "$work/release/NEXUS_DRAFT.md"
echo "Original mod release ZIP and Nexus draft verified; no upload"
