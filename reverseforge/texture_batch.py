"""Resumable color-texture 2x batches, one image at a time."""
from pathlib import Path
import json
import shutil
import tempfile
import sys
import os
import subprocess
from .evidence import digest_object,load_object
from .largefiles import inventory,stream_hash
from .releases import _source, _path
from .textureforge import _read,_pillow
from .projects import _lock

EXT={".png",".jpg",".jpeg",".tga",".dds",".bmp",".webp"}

def init(source,out,*,backend,authorized,script=None,weights=None):
    if not authorized:raise ValueError("Explicit permission required")
    source=Path(source);out=Path(out)
    if source.is_symlink() or not source.is_dir():raise ValueError("Expected real source directory")
    source=source.resolve();out=out.resolve()
    if out.exists() or out==source or source in out.parents:raise ValueError("Use fresh output outside source")
    if backend not in ("lanczos","realesrgan"):raise ValueError("Unknown backend")
    cfg={"backend":backend,"scale":2,"semantic":"color"}
    if backend=="realesrgan":
        if script is None or weights is None:raise ValueError("Supply trusted installed Real-ESRGAN script and x2plus weights")
        cfg.update(script=stream_hash(script),weights=stream_hash(weights),model="RealESRGAN_x2plus")
    inv=inventory(source,authorized=True,extensions=EXT)
    if inv["partial"] or not inv["files"]:raise ValueError("Inventory partial or empty; divide input by folder")
    rows=[{"id":digest_object(_path(f["path"])),**f} for f in inv["files"]]
    doc={"schema_version":1,"config":cfg,"items":rows}
    doc["batch_id"]=digest_object(doc)
    out.mkdir(parents=True,exist_ok=False)
    (out/"items").mkdir()
    (out/"batch.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8",newline="\n")
    return {"batch_id":doc["batch_id"],"files":len(rows),"bytes":inv["total_bytes"],"backend":backend}

def _load(out):
    if out.is_symlink() or (out/"batch.json").is_symlink() or (out/"items").is_symlink():raise ValueError("Unsafe batch path")
    d=load_object(out/"batch.json",16*1024*1024)
    if d.get("schema_version")!=1 or digest_object({k:v for k,v in d.items() if k!="batch_id"})!=d.get("batch_id"):
        raise ValueError("Batch manifest integrity mismatch")
    if any(row["id"]!=digest_object(_path(row["path"])) for row in d["items"]):raise ValueError("Invalid batch item path")
    return d

def _valid_item(dir,row,doc):
    if dir.is_symlink() or (dir/"receipt.json").is_symlink() or (dir/"image.png").is_symlink():raise ValueError("Unsafe receipt")
    r=load_object(dir/"receipt.json",65536)
    if r.get("batch_id")!=doc["batch_id"] or r.get("input")!=row or r.get("output")!=stream_hash(dir/"image.png"):raise ValueError("Existing item changed")
    return True

def status(out):
    out=Path(out);d=_load(out)
    done=0;errors=[]
    for row in d["items"]:
        p=out/"items"/row["id"]
        if p.exists() or p.is_symlink():
            try:_valid_item(p,row,d);done+=1
            except (ValueError,OSError):errors.append(row["path"])
    return {"batch_id":d["batch_id"],"total":len(d["items"]),"completed":done,"invalid":errors,"pending":len(d["items"])-done-len(errors)}

def _esrgan(src,stage,script,weights):
    # Existing user-installed trusted implementation only, no model download here.
    inp=stage/"source.png";src.save(inp,format="PNG")
    output=stage/"esrgan";output.mkdir()
    cmd=[sys.executable,str(Path(script).resolve()),"--input",str(inp),"--output",str(output),
         "--model_name","RealESRGAN_x2plus","--model_path",str(Path(weights).resolve()),"--outscale","2",
         "--suffix","rf","--ext","png","--tile","128","--fp32"]
    with tempfile.TemporaryFile() as log:
        p=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=600)
        if p.returncode!=0:raise ValueError("Real-ESRGAN process failed")
    result=output/"source_rf.png"
    if result.is_symlink() or not result.is_file():raise ValueError("Real-ESRGAN output absent")
    return result

def run(source,out,*,authorized,limit=20,script=None,weights=None):
    if not authorized:raise ValueError("Explicit permission required")
    if not 1<=limit<=100:raise ValueError("Limit 1–100 per invocation")
    source=Path(source);out=Path(out)
    if source.is_symlink() or out.is_symlink() or not source.is_dir() or not out.is_dir() or (out/"items").is_symlink():raise ValueError("Unsafe paths")
    if source.resolve()==out.resolve() or source.resolve() in out.resolve().parents:raise ValueError("Output must remain separate")
    Image,version=_pillow()
    with _lock(out):
        doc=_load(out);cfg=doc["config"]
        if cfg["backend"]=="realesrgan":
            if script is None or weights is None or stream_hash(script)!=cfg["script"] or stream_hash(weights)!=cfg["weights"]:raise ValueError("Tool/model mismatch")
        processed=0
        for row in doc["items"]:
            dest=out/"items"/row["id"]
            if dest.exists() or dest.is_symlink():_valid_item(dest,row,doc);continue
            if processed>=limit:break
            src=_source(source.resolve(),row["path"])
            image,meta=_read(src)
            if meta["sha256"]!=row["sha256"] or meta["size"]!=row["size"]:raise ValueError("Input changed: "+row["path"])
            if max(image.size)>2048:raise ValueError("2x output exceeds 4096; use specialized large-image tool")
            if shutil.disk_usage(out).free<image.width*image.height*16+64*1024*1024:raise ValueError("Insufficient disk space")
            with tempfile.TemporaryDirectory(dir=out,prefix=".rf-item-") as td:
                stage=Path(td)
                record=stage/"record";record.mkdir()
                p=record/"image.png"
                if cfg["backend"]=="lanczos":
                    image.info.clear();image.resize((image.width*2,image.height*2),Image.Resampling.LANCZOS).save(p,format="PNG")
                else:
                    result=_esrgan(image,stage,script,weights)
                    candidate,meta2=_read(result);candidate.info.clear();candidate.save(p,format="PNG")
                _,check=_read(p)
                if (check["width"],check["height"])!=(image.width*2,image.height*2):raise ValueError("Upscale dimension mismatch")
                if meta["transparent_pixels"] and not check["transparent_pixels"]:raise ValueError("Upscale lost transparency")
                receipt={"batch_id":doc["batch_id"],"input":row,"output":stream_hash(p),"backend":cfg["backend"],"pillow":version}
                (record/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
                if dest.exists():raise ValueError("Item appeared during processing")
                record.rename(dest)
            processed+=1
        return {**status(out),"processed_this_run":processed,"backend":cfg["backend"],
                "limitations":"Color images only. Lanczos is not AI; Real-ESRGAN external script/weights require trusted installation and isolated execution. No game layout or visual correctness validated."}
