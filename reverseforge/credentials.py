"""Credentials in the store of the operating system.

Windows: Credential Manager. Linux: the desktop keyring through secret-tool. A cloud environment can mount its own
secrets as files; that folder is only read. If none of them exists, nothing is saved: there is no plain text fallback.
Values are never printed, logged, put into a project or passed on a command line.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from . import net
from .evidence import is_link

FOLDER="REVERSEFORGE_SECRETS_DIR"
SERVICE="reverseforge"
MAX=2400  # Windows accepts 2560 bytes
# name: what it is, form of the value, request that shows whether the service accepts it (never one that costs or changes something)
KNOWN={
    "google-drive":("Google Drive connection; written by drive-connect",None,None),
    "gemini":("Gemini API key of a project without billing",r"[A-Za-z0-9_.\-]{20,200}",("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",lambda v:{"x-goog-api-key":v})),
    "nexus":("Nexus Mods personal API key",r"[A-Za-z0-9+/=_\-]{20,400}",("https://api.nexusmods.com/v1/users/validate.json",lambda v:{"apikey":v,"Application-Name":"ReverseForge AI"})),
    "github":("GitHub fine-grained token",r"github_pat_[A-Za-z0-9_]{20,300}",("https://api.github.com/rate_limit",lambda v:{"Authorization":"Bearer "+v,"X-GitHub-Api-Version":"2022-11-28"})),
    "curseforge":("CurseForge API key",r"[\x21-\x7e]{20,200}",("https://api.curseforge.com/v1/games?pageSize=1",lambda v:{"x-api-key":v,"Accept":"application/json"})),
    "modio":("mod.io API key",r"[0-9a-f]{32}",("https://api.mod.io/v1/games?_limit=1",lambda v:{"Accept":"application/json"},lambda v:{"api_key":v})),
    "steam":("Steam Web API key",r"[0-9A-F]{32}",("https://api.steampowered.com/IPublishedFileService/QueryFiles/v1/?query_type=1&appid=4000&numperpage=1&page=1",lambda v:{"x-webapi-key":v})),
}

class NoStore(ValueError):pass

class Mounted:
    """Secrets that a cloud environment provides as files, one per name."""
    type="mounted files"
    def __init__(self,folder):self.folder=Path(folder)
    def get(self,name):
        p=self.folder/name
        if not p.is_file():return None
        with p.open("rb") as f:b=f.read(MAX+1)
        if len(b)>MAX:raise ValueError("The mounted secret is too long")
        return b.decode("utf-8").strip()
    def set(self,name,value):raise NoStore("Secrets of this environment are only read here. Change them in the environment")
    delete=lambda self,name:self.set(name,None)

class SecretTool:
    type="desktop keyring"
    def _run(self,*args,value=None):
        try:p=subprocess.run(["secret-tool",*args],input=value,capture_output=True,timeout=120,encoding="utf-8")
        except (OSError,subprocess.TimeoutExpired):raise NoStore("The desktop keyring did not answer") from None
        if p.returncode and p.stderr.strip():raise NoStore("The desktop keyring cannot be used: is it unlocked, and is a desktop session running?")
        return p
    def get(self,name):p=self._run("lookup","service",SERVICE,"name",name);return p.stdout if p.returncode==0 and p.stdout else None
    def set(self,name,value):
        if self._run("store","--label=ReverseForge: "+name,"service",SERVICE,"name",name,value=value).returncode:raise NoStore("The desktop keyring refused to save")
    def delete(self,name):self._run("clear","service",SERVICE,"name",name)

class CredentialManager:
    type="Windows Credential Manager"
    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        class Credential(ctypes.Structure):
            _fields_=[("Flags",w.DWORD),("Type",w.DWORD),("TargetName",w.LPWSTR),("Comment",w.LPWSTR),("LastWritten",w.FILETIME),("CredentialBlobSize",w.DWORD),("CredentialBlob",ctypes.POINTER(ctypes.c_ubyte)),("Persist",w.DWORD),("AttributeCount",w.DWORD),("Attributes",ctypes.c_void_p),("TargetAlias",w.LPWSTR),("UserName",w.LPWSTR)]
        self.c=ctypes;self.kind=Credential;self.api=a=ctypes.WinDLL("advapi32",use_last_error=True);P=ctypes.POINTER(Credential)
        a.CredWriteW.argtypes=[P,w.DWORD];a.CredWriteW.restype=w.BOOL;a.CredReadW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,ctypes.POINTER(P)];a.CredReadW.restype=w.BOOL
        a.CredDeleteW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD];a.CredDeleteW.restype=w.BOOL;a.CredFree.argtypes=[ctypes.c_void_p];a.CredFree.restype=None;self.P=P
    def _fail(self):
        code=self.c.get_last_error()
        if code==1168:return None  # not found
        raise NoStore(f"Windows Credential Manager reported error {code}")
    def get(self,name):
        p=self.P()
        if not self.api.CredReadW(f"{SERVICE}/{name}",1,0,self.c.byref(p)):return self._fail()
        try:return self.c.string_at(p.contents.CredentialBlob,p.contents.CredentialBlobSize).decode("utf-8")
        finally:self.api.CredFree(p)
    def set(self,name,value):
        # Kept for this user on this computer; not copied to other computers of a domain.
        b=value.encode();blob=(self.c.c_ubyte*len(b)).from_buffer_copy(b);c=self.kind(Type=1,TargetName=f"{SERVICE}/{name}",CredentialBlobSize=len(b),CredentialBlob=blob,Persist=2,UserName=SERVICE)
        if not self.api.CredWriteW(self.c.byref(c),0):self._fail()
    def delete(self,name):
        if not self.api.CredDeleteW(f"{SERVICE}/{name}",1,0):self._fail()

def backend():
    folder=os.environ.get(FOLDER)
    if folder:
        if is_link(folder) or not Path(folder).is_dir():raise NoStore(FOLDER+" is not a folder")
        return Mounted(folder)
    if sys.platform=="win32":return CredentialManager()
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):return SecretTool()
    raise NoStore("No credential store was found. On Linux, install secret-tool (package libsecret-tools) and use a desktop session. Nothing is saved as plain text")

def _name(name):
    if name not in KNOWN:raise ValueError("Unknown credential. Known names: "+", ".join(KNOWN))
    return name

def get(name):return backend().get(_name(name))

def find(name):
    """The value, or None if it is not set or this computer has no store."""
    try:return get(name)
    except NoStore:return None

_kept={}
def saved(name):
    """find() for requests that also work without a key: asked at most once a minute, and rarely while the store does not answer."""
    at,value=_kept.get(name,(0.0,None))
    if at>time.monotonic():return value
    try:value,seconds=get(name),60
    except (NoStore,OSError,ValueError):value,seconds=None,600
    _kept[name]=(time.monotonic()+seconds,value);return value

def put(name,value):
    """Save a value and read it back."""
    form=KNOWN[_name(name)][1]
    if not isinstance(value,str) or not 0<len(value.encode())<=MAX or not value.isprintable() or form and not re.fullmatch(form,value):raise ValueError(f"This does not look like a {KNOWN[name][0]}. Nothing was saved")
    b=backend();_kept.pop(name,None);b.set(name,value)
    if b.get(name)!=value:raise NoStore("The credential store did not keep the value")
    return b.type

def delete(name):
    b=backend();there=b.get(_name(name)) is not None
    _kept.pop(name,None)
    if there:b.delete(name)
    return there

def pipe(name,command):
    """Give a value to another program on its standard input, for example to a cloud secret store. Its output is shown without the value."""
    value=get(name)
    if value is None:raise ValueError("This credential is not set")
    exe=shutil.which(command[0]) if command else None
    if not exe:raise ValueError("Program not found")
    try:p=subprocess.run([exe,*command[1:]],input=value.encode(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300)
    except (OSError,subprocess.TimeoutExpired) as e:raise ValueError("The program could not be used: "+type(e).__name__) from None
    text=p.stdout[:65536].decode(errors="replace");parts=[value]
    try:parts+=[v for v in json.loads(value).values() if isinstance(v,str) and len(v)>7]
    except (ValueError,AttributeError):pass
    for v in parts:text=text.replace(v,"[hidden]")
    return p.returncode,text

def overview():
    """Which credentials exist, without any part of their values."""
    try:b=backend()
    except NoStore as e:return {"store":None,"reason":str(e),"credentials":{}}
    return {"store":b.type,"credentials":{k:{"about":v[0],"set":b.get(k) is not None} for k,v in KNOWN.items()}}

def check(name):return probe(name)["status"]
def _limits(name,a):
    """What the service itself says about its limits: how many requests in all, how many are left, and when they come back."""
    num=lambda v:int(v) if isinstance(v,int) and not isinstance(v,bool) or isinstance(v,str) and re.fullmatch(r"\d{1,9}",v) else None;out=[];more={}
    if name=="github":
        d=(json.loads(a.body).get("resources") or {});out=[{"what":k,"limit":num(d[k].get("limit")),"left":num(d[k].get("remaining")),"reset":num(str(d[k].get("reset"))) if len(str(d[k].get("reset")))<10 else d[k].get("reset")} for k in ("search","core") if isinstance(d.get(k),dict)]
    elif name=="nexus":
        out=[{"what":k,"limit":num(a.headers.get(f"x-rl-{k}-limit")),"left":num(a.headers.get(f"x-rl-{k}-remaining")),"reset":str(a.headers.get(f"x-rl-{k}-reset") or "")[:40] or None} for k in ("daily","hourly")];premium=json.loads(a.body).get("is_premium");more={"premium":premium} if type(premium) is bool else {}
    return {"limits":[x for x in out if x["limit"] is not None and x["left"] is not None],**more}
def probe(name):
    """Ask the service whether it accepts the credential, with a free request that changes nothing."""
    ask=KNOWN[_name(name)][2]
    if ask is None:raise ValueError("Use drive-status for the Google Drive connection")
    value=get(name)
    if value is None:raise ValueError("This credential is not set")
    a=net.request("GET",ask[0],headers=ask[1](value),params=ask[2](value) if len(ask)>2 else None);r={"status":"accepted" if a.status==200 else "refused" if a.status in (400,401,403) else f"no clear answer (HTTP {a.status})","limits":[]}
    if a.status==200:
        try:r.update(_limits(name,a))
        except (ValueError,AttributeError,TypeError):pass  # the key works; only the numbers are missing
    return r
