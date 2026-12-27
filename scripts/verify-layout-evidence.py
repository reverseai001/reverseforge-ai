"""Original fixture: real DWARF report -> citable packet entry -> compile-time check. Nothing built here is run."""
import json
import subprocess
import tempfile
from pathlib import Path
from reverseforge.binary_evidence import dwarf_layout
from reverseforge.layout_evidence import assertions,collect

GOOD="#include <stdint.h>\nstruct ForgeStats { uint8_t rank; uint32_t score; uint16_t flags; };\n"
WRONG="#include <stdint.h>\nstruct ForgeStats { uint32_t score; uint8_t rank; uint16_t flags; };\n"
with tempfile.TemporaryDirectory() as t:
    p=Path(t);obj=p/"target.o"
    subprocess.run(["cc","-g","-O0","-c","examples/layout.c","-o",str(obj)],check=True,timeout=20)
    r=dwarf_layout(obj,"ForgeStats",authorized=True);assert r["status"]=="found",r
    (p/"layout.json").write_text(json.dumps(r))
    rows=collect([p/"layout.json"],r["input"]["sha256"]);check=assertions({"layouts":rows},"types.h")
    (p/"check.c").write_text(check["source"])
    for header,ok in ((GOOD,True),(WRONG,False)):
        (p/"types.h").write_text(header)
        c=subprocess.run(["cc","-std=c11","-fsyntax-only",str(p/"check.c")],capture_output=True,text=True,timeout=20)
        assert (c.returncode==0)==ok,c.stderr
    print("LAYOUT_EVIDENCE_OK",rows[0]["structure"],"assertions",check["assertions"],"skipped",check["skipped"],"tool",r["version"])
