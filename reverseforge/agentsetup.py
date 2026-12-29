"""Install or update Claude Code, Codex and Antigravity with the installer of their makers, after the person saw what it is and agreed.

Windows only. The installer comes from the address in the maker's own instructions; it downloads the program and compares its hash
itself. Nothing here signs in, and no key, account or setting is touched. On other systems the plan only names the official command.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from . import agents,net
from .evidence import digest_object

GIB=1024**3
SPACE=3*GIB  # a download, its unpacked copy and an older version next to each other
CLAUDE="https://downloads.claude.ai/claude-code-releases";CODEX="https://releases.openai.com/codex"
GOOGLE="https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests";PACKAGES="https://storage.googleapis.com/antigravity-public/"
HOSTS={"https://claude.ai","https://downloads.claude.ai","https://releases.openai.com","https://antigravity.google","https://antigravity-cli-auto-updater-974169037036.us-central1.run.app","https://storage.googleapis.com"}
MAKERS={"claude":{"page":"https://code.claude.com/docs/en/setup","windows":"irm https://claude.ai/install.ps1 | iex","other":"curl -fsSL https://claude.ai/install.sh | bash","folders":["~/.local/bin","~/.local/share/claude"]},
    "codex":{"page":"https://github.com/openai/codex","windows":'powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"',"other":"curl -fsSL https://chatgpt.com/codex/install.sh | sh","folders":["%LOCALAPPDATA%/Programs/OpenAI/Codex/bin","~/.codex/packages/standalone"]},
    "agy":{"page":"https://antigravity.google/docs/cli/","windows":"irm https://antigravity.google/cli/install.ps1 | iex","other":"curl -fsSL https://antigravity.google/cli/install.sh | bash","folders":["%LOCALAPPDATA%/agy/bin"]}}
VERSION=r"\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?"

def _get(url,method="GET"):
    a=net.request(method,url,origins=HOSTS,timeout=60)
    if a.status!=200:raise ValueError(f"The maker's site answered with {a.status} for {urlsplit(url).netloc}. Nothing was installed")
    return a
def _claude(arch):
    v=_get(CLAUDE+"/latest").body.decode("utf-8","replace").strip()
    if not re.fullmatch(VERSION,v):raise ValueError("The maker's site sent an unexpected answer. Nothing was installed")
    size=json.loads(_get(f"{CLAUDE}/{v}/manifest.json").body)["platforms"]["win32-"+arch]["size"]
    # The address in the instructions leads to this one. Another target is not followed.
    url="https://claude.ai/install.ps1";a=net.request("GET",url,origins=HOSTS)
    if a.status in (301,302,303,307,308):
        url=str(a.headers.get("Location"))
        if not url.startswith(CLAUDE+"/"):raise ValueError("The maker's installer moved to another place. Use the official page")
    return v,size,url,None
def _codex(arch):
    d=json.loads(_get(CODEX+"/channels/latest").body);v=str(d["tag_name"]).removeprefix("rust-v")
    if not re.fullmatch(VERSION,v):raise ValueError("The maker's site sent an unexpected answer. Nothing was installed")
    told=next((str(x.get("digest")) for x in d["assets"] if x.get("name")=="install.ps1"),"");size=_get(f"{CODEX}/releases/{v}/codex-package-{'aarch64' if arch=='arm64' else 'x86_64'}-pc-windows-msvc.tar.gz","HEAD").headers.get("Content-Length")
    if not re.fullmatch("sha256:[0-9a-f]{64}",told):raise ValueError("The maker's site names no checksum for its installer. Use the official page")
    return v,int(size),f"{CODEX}/releases/{v}/install.ps1",told[7:]

def _antigravity(arch):
    d=json.loads(_get(f"{GOOGLE}/windows_{'amd64' if arch=='x64' else arch}.json").body);v,url=str(d["version"]),str(d["url"])
    if not re.fullmatch(VERSION,v) or not url.startswith(PACKAGES):raise ValueError("The maker's site sent an unexpected answer. Nothing was installed")
    return v,int(_get(url,"HEAD").headers["Content-Length"]),"https://antigravity.google/cli/install.ps1",None

def _windows():return os.name=="nt"
def _arch():return {"amd64":"x64","x86_64":"x64","arm64":"arm64","aarch64":"arm64"}.get(platform.machine().lower())
def _here(provider):
    cmd=agents.find(provider)
    if cmd is None:return None
    try:return agents.program(provider)["version"]
    except (agents.Unavailable,OSError,subprocess.SubprocessError):return "?"
def _look(provider):
    if provider not in MAKERS:raise ValueError("Unknown program")
    m=MAKERS[provider];r={"provider":provider,"name":agents.PROVIDERS[provider],"page":m["page"],"command":m["windows" if _windows() else "other"],"installed":_here(provider),"code":None};arch=_arch()
    if not _windows() or arch is None:return {**r,"reason":"system"},None
    try:v,size,url,told={"claude":_claude,"codex":_codex,"agy":_antigravity}[provider](arch);script=_get(url).body
    except (KeyError,TypeError,ValueError) as e:raise e if type(e) is ValueError else ValueError("The maker's site sent an unexpected answer. Nothing was installed") from None
    updates=provider=="agy" and r["installed"] is not None  # its installer leaves a program that is there; the program updates itself
    mine=hashlib.sha256(script).hexdigest()
    if told and mine!=told:raise ValueError("The installer does not have the checksum that its maker names. Nothing was installed")
    free=shutil.disk_usage(Path.home()).free
    return {**r,"reason":None if free>=SPACE else "space","version":v,"download_bytes":size,"disk_free_bytes":free,"space_needed_bytes":SPACE,"folders":m["folders"],"installer":{"host":urlsplit(url).netloc,"bytes":len(script),"sha256":mine,"checked":told is not None},"updates_itself":updates,"code":digest_object([provider,v,mine])[:12]},script
def plan(provider):
    """What would be installed, from where and how large. Nothing is changed. code is what the person approves."""
    return _look(provider)[0]

def _run(path,env):
    shell=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/WindowsPowerShell/v1.0/powershell.exe"
    return subprocess.run([str(shell),"-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass","-File",str(path)],env=env,stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)).returncode
def install(provider,*,approve,authorized,log=print):
    """Look again, and run the installer only if it is the approved one. Then ask the program itself for its version."""
    if not authorized:raise ValueError("Explicit authorization required")
    p,script=_look(provider)
    if script is None:raise ValueError("The Studio installs this only on 64-bit Windows. Use the official command")
    if p["code"]!=approve:raise ValueError("The list changed or was not approved. Look at the plan again")
    if p["reason"]=="space":raise ValueError("Not enough free disk space")
    log(f"{p['name']} {p['version']} · {p['installer']['host']} · SHA-256 {p['installer']['sha256']}")
    # Without the keys and settings of the programs, so that it goes to the usual place. It must not ask or start anything.
    env={k:v for k,v in agents.clean_env({"provider":provider,"folder":None}).items() if k.upper()!="PSMODULEPATH"};env["CODEX_NON_INTERACTIVE"]="1"
    if p["updates_itself"]:
        done=subprocess.run([*agents.find(provider),"update"],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=1200,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0));log(done.stdout[-4000:].decode("utf-8","replace"));code=done.returncode
    else:
        with tempfile.TemporaryDirectory(prefix="reverseforge-setup-") as t:
            f=Path(t)/"install.ps1";f.write_bytes(script);code=_run(f,env)
    if code:raise ValueError(f"The installer of {p['name']} ended with an error ({code}). Its own text is above")
    r=agents.program(provider);log(f"{p['name']} {r['version']} · {r['command'][0]}");return {"status":"installed","version":r["version"]}
