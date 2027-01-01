#!/usr/bin/env python3
"""Prepare this computer, or a container, as a ReverseForge worker. Works on Windows and Linux (x64).

Everything goes into one folder: a Python environment, a JDK, Ghidra and the start command rf. Needs no administrator,
changes no system setting, installs no service and does not start by itself. To remove it, delete that folder.

    python scripts/setup-worker.py                  shows what would be downloaded
    python scripts/setup-worker.py --authorized     does it
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import venv
from pathlib import Path
if sys.version_info>=(3,11):import tomllib
REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from reverseforge import toolbox
WINDOWS=os.name=="nt"
# (folder, address, SHA-256, size in bytes). The Ghidra values are the ones of install-ghidra.sh; a test compares them.
JDK,GHIDRA=((r["folder"],*r["get"][:3]) for r in (toolbox.RECIPES["java"],toolbox.RECIPES["ghidra"]))
ROOM=4*1024**3
# PyTorch for enlarging textures: package index, space in GB. cu128 is needed for RTX 50 cards. The versions are in pyproject.toml.
TORCH={"gpu":("https://download.pytorch.org/whl/cu128",7),"cpu":("https://download.pytorch.org/whl/cpu",2)}

def tool(folder,spec):
    """One pinned package becomes one folder. How it is fetched, checked and unpacked is in reverseforge/toolbox.py."""
    name,url,sha,size=spec;dest=folder/name
    if dest.is_dir():print(f"{name}: already there (not checked again)");return dest
    print(f"{name}: downloading");return toolbox.put(folder,name,url,sha,size)

def step(tool,name,stage):
    """Told to the window that waits for this setup. pip does not say how far it is, so only the stage and its time are known."""
    if os.environ.get("REVERSEFORGE_STEPS"):toolbox.Teller(tool,name,out=lambda x:print(x,flush=True))(stage)

# Only paths relative to the start command, so that names with accents work in every console.
CMD='''@echo off
setlocal
set "PYTHONUTF8=1"
set "REVERSEFORGE_MODELS=%~dp0models"
%TOOLS%"%~dp0venv\\Scripts\\python.exe" -m reverseforge.cli %*
exit /b %errorlevel%
'''
SH='''#!/bin/sh
here=$(cd "$(dirname "$0")" && pwd) || exit 1
export REVERSEFORGE_MODELS="$here/models"
%TOOLS%exec "$here/venv/bin/python" -m reverseforge.cli "$@"
'''
def start_command(folder,ghidra):
    if WINDOWS:
        t=f'set "JAVA_HOME=%~dp0tools\\{JDK[0]}"\nset "GHIDRA_HOME=%~dp0tools\\{GHIDRA[0]}"\nset "PATH=%~dp0tools\\{JDK[0]}\\bin;%PATH%"\n' if ghidra else "";p=folder/"rf.cmd";p.write_text(CMD.replace("%TOOLS%",t),encoding="ascii",newline="\r\n")
    else:
        t=f'export JAVA_HOME="$here/tools/{JDK[0]}" GHIDRA_HOME="$here/tools/{GHIDRA[0]}"\nexport PATH="$JAVA_HOME/bin:$PATH"\n' if ghidra else "";p=folder/"rf";p.write_text(SH.replace("%TOOLS%",t),encoding="ascii",newline="\n");p.chmod(0o755)
    return p

def refuse(folder,ghidra):
    if WINDOWS and ghidra and not str(folder).isascii():raise ValueError("Ghidra does not start on Windows if the folder of the JDK has letters like \u00e3 or \u00e7. Choose another one, for example --into C:\\ReverseForge. Your projects can stay where they are")

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--into",type=Path,default=Path.home()/"ReverseForge");p.add_argument("--no-ghidra",action="store_true",help="Without JDK and Ghidra: no decompile jobs");p.add_argument("--no-python",action="store_true",help="Only JDK and Ghidra, if another Python environment is used");p.add_argument("--upscale",choices=TORCH,help="Also PyTorch and the Real-ESRGAN models: gpu for NVIDIA cards, or cpu");p.add_argument("--authorized",action="store_true",help="Confirms the downloads");a=p.parse_args()
    try:
        if sys.version_info<(3,11):raise ValueError("Python 3.11 or newer is needed")
        if platform.machine().lower() not in ("x86_64","amd64") or platform.system() not in ("Windows","Linux"):raise ValueError("Only Windows and Linux on x64 are supported")
        folder=a.into.expanduser().resolve();specs=[] if a.no_ghidra else [JDK,GHIDRA]
        if folder==REPO or REPO in folder.parents:raise ValueError("Choose a folder outside the repository")
        refuse(folder,bool(specs))
        print(f"Folder: {folder}")
        for name,url,sha,size in specs:print(f"  {name}, about {size//10**6} MB, {url}, SHA-256 {sha}")
        if a.no_python and (a.no_ghidra or a.upscale):raise ValueError("--no-python is only for JDK and Ghidra")
        if not a.no_python:print("  Python environment with this repository, Pillow, NumPy, etcpak and Capstone, from pypi.org")
        if a.upscale:print(f"  PyTorch, torchvision and spandrel, from {TORCH[a.upscale][0]} and pypi.org: about {TORCH[a.upscale][1]} GB on disk\n  PBRify Upscaler V4 and PBRify SPAN V4 (CC0-1.0), 149 MB together, and on Windows texconv, from github.com with pinned SHA-256")
        if not a.authorized:print("Nothing was changed. Run again with --authorized.");return
        folder.mkdir(parents=True,exist_ok=True)
        if specs and any(not (folder/"tools"/s[0]).is_dir() for s in specs) and shutil.disk_usage(folder).free<ROOM:raise ValueError("At least 4 GiB of free disk space are needed")
        if a.upscale and shutil.disk_usage(folder).free<(TORCH[a.upscale][1]*2+2)*1024**3:raise ValueError(f"At least {TORCH[a.upscale][1]*2+2} GiB of free disk space are needed during the setup of PyTorch")
        (folder/"tools").mkdir(exist_ok=True)
        for s in specs:tool(folder/"tools",s)
        if a.no_python:
            if not all((folder/"tools"/n).is_file() for n in (JDK[0]+("/bin/java.exe" if WINDOWS else "/bin/java"),GHIDRA[0]+"/support/"+("analyzeHeadless.bat" if WINDOWS else "analyzeHeadless"))):raise ValueError("The check after the setup failed")
            print("SETUP_OK. The worker of the Studio finds these tools");return
        python=folder/"venv"/("Scripts/python.exe" if WINDOWS else "bin/python")
        if not python.is_file():
            try:venv.create(folder/"venv",with_pip=True)
            except subprocess.CalledProcessError:shutil.rmtree(folder/"venv",ignore_errors=True);raise ValueError("Python cannot create environments here. On Debian and Ubuntu, install python3-venv") from None
        step("python","Pillow, NumPy, etcpak, Capstone","packages");subprocess.run([python,"-m","pip","install","--disable-pip-version-check","-q","-e",f"{REPO}[textures,bc7,map]"],check=True);step("python","Pillow, NumPy, etcpak, Capstone","done");rf=start_command(folder,all((folder/"tools"/s[0]).is_dir() for s in (JDK,GHIDRA)))
        if a.upscale:
            pip=[python,"-m","pip","install","--disable-pip-version-check","--no-cache-dir","-q"];wanted=tomllib.loads((REPO/"pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]["upscale"]
            step("torch","PyTorch","packages");subprocess.run([*pip,"--index-url",TORCH[a.upscale][0],*(w for w in wanted if w.startswith("torch"))],check=True);subprocess.run([*pip,"-e",f"{REPO}[textures,bc7,map,upscale]"],check=True);step("torch","PyTorch","done");subprocess.run([rf,"texture-models","--download","--authorized"],check=True,stdout=subprocess.DEVNULL)
        import json
        caps=json.loads(subprocess.run([rf,"capabilities"],stdout=subprocess.PIPE,check=True).stdout)
        if specs and "ghidra" not in caps["tools"] or "pillow" not in caps["packages"]:raise ValueError("The check after the setup failed")
        if a.upscale and not {"torch","spandrel"}<=set(caps["packages"]) or a.upscale and not {"pbrify-v4","pbrify-span-v4"}<=set(caps["tools"]):raise ValueError("The check of PyTorch and the models failed")
        print(f"SETUP_OK. Start command: {rf}")
    except (ValueError,OSError,subprocess.CalledProcessError) as e:p.exit(1,f"Error: {e}\n")
if __name__=="__main__":main()
