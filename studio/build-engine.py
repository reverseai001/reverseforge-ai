"""Fill studio/engine/ for the Windows installer: a pinned Python, three pinned packages and this engine.

Works on Windows and Linux, because nothing of the result is started. Nothing here is committed to Git.
"""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent;REPO=HERE.parent
# The full Python for x64 from the Python project, https://www.nuget.org/packages/python
PYTHON=("https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg","dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5")
UNUSED=("include/","libs/","Lib/site-packages/","Lib/idlelib/","Lib/turtledemo/")

def main():
    out=HERE/"engine"
    for p in out.iterdir():
        if p.name!="README.txt":shutil.rmtree(p) if p.is_dir() else p.unlink()
    with tempfile.TemporaryDirectory() as t:
        pack=Path(t)/"python.zip"
        with urllib.request.urlopen(PYTHON[0],timeout=120) as r,pack.open("wb") as f:shutil.copyfileobj(r,f)
        if hashlib.sha256(pack.read_bytes()).hexdigest()!=PYTHON[1]:raise SystemExit("Python does not have the pinned SHA-256")
        with zipfile.ZipFile(pack) as z:
            for i in z.infolist():
                name=i.filename.removeprefix("tools/")
                if name==i.filename or i.is_dir() or name.startswith(UNUSED) or ".." in Path(name).parts:continue
                p=out/"python"/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(i))
    subprocess.run([sys.executable,"-m","pip","install","-q","--disable-pip-version-check","--no-deps","--no-compile","--only-binary",":all:","--platform","win_amd64","--python-version","3.13","--implementation","cp","--require-hashes","--target",str(out/"python/Lib/site-packages"),"-r",str(HERE/"engine-windows.txt")],check=True)
    for name in subprocess.run(["git","ls-files","reverseforge","scripts/setup-worker.py","scripts/gcp-startup.sh","pyproject.toml","README.md"],cwd=REPO,capture_output=True,text=True,check=True).stdout.splitlines():
        p=out/"app"/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(REPO/name,p)
    (out/"python/Lib/site-packages/reverseforge.pth").write_text("../../../app\n",newline="\n") # python.exe -m reverseforge.cli works from any folder
    files=[p for p in out.rglob("*") if p.is_file()];print(f"ENGINE_READY {len(files)} files, {sum(p.stat().st_size for p in files)>>20} MB")

if __name__=="__main__":main()
