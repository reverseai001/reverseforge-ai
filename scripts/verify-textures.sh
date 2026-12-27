#!/usr/bin/env bash
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
python -m reverseforge.cli texture-generate --style stone --size 128 --seed 2026 --out "$work/material" --authorized
python -m reverseforge.cli texture-convert "$work/material/albedo.png" --format dds --compression DXT1 --out "$work/dds" --authorized
python -m reverseforge.cli texture-mipmaps "$work/material/normal.png" --semantic normal --out "$work/mips" --authorized
python - "$work" <<'PY'
import json,sys,pathlib
w=pathlib.Path(sys.argv[1])
m=json.loads((w/"material/texture-manifest.json").read_text())
d=json.loads((w/"dds/texture-manifest.json").read_text())
x=json.loads((w/"mips/texture-manifest.json").read_text())
assert len(m["files"])==6 and d["output"]["dds_fourcc"]=="DXT1" and len(x["files"])==8
r=json.loads(pathlib.Path("examples/releases/score-nexus.json").read_text())
r.update(id="original-texture-demo",title="Original material demo",game="TextureForge fixture (not a real game)",game_versions=["0.9.0"],platforms=["Generic image fixture"],summary="Six original procedural maps.",changelog=["Original material demonstration"],distribution_rights="Original generated fixture; not approved for game upload")
r["installation"].update(steps=["Inspect image maps in an authorized material editor"],uninstall=["Remove imported fixture maps"],load_order="Not applicable",conflicts="No game target")
r["tests"]=[{"name":"Generate six maps, convert DDS and create mip chain","status":"passed","evidence":"Original fixture assertions"},{"name":"Game installation","status":"not_tested","evidence":""}]
r["ai"].update(tags=["AI-Generated Content","AI Media"],tools=["ChatGPT (generator code and listing)"],outputs=["Original procedural generator code and draft metadata"])
r["files"]=[{"source":f["path"],"destination":"textures/"+f["path"],"rights":"original","provenance":"Original procedural material"} for f in m["files"]]
(w/"release.json").write_text(json.dumps(r))
PY
python -m reverseforge.cli mod-package "$work/release.json" --payload "$work/material" --out "$work/release" --authorized
python -m reverseforge.cli mod-release-verify "$work/release"
echo "TextureForge original material, DDS conversion, normal mip chain and Nexus draft package verified"
