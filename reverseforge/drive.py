"""Google Drive as a private store, with the narrow scope drive.file.

That scope reaches only what the app created and what the user selected in Google's picker. Each project gets one folder
of its own below the connected folder. Other content is never listed, moved or deleted. See docs/DRIVE.md.
"""
import contextlib
import base64
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import time
import urllib.parse
import uuid
from email.utils import parsedate_to_datetime
import webbrowser
from http.server import BaseHTTPRequestHandler,HTTPServer
from socketserver import TCPServer
from pathlib import Path
from . import credentials,net,stores
from .evidence import digest_bytes,digest_object,load_object
from .projects import _lock

API="https://www.googleapis.com"
AUTH="https://accounts.google.com/o/oauth2/v2/auth"
TOKEN="https://oauth2.googleapis.com/token"
REVOKE="https://oauth2.googleapis.com/revoke"
SCOPE="https://www.googleapis.com/auth/drive.file"
FOLDER="application/vnd.google-apps.folder"
TRIES=6
SMALL=5*1024*1024  # up to here Google takes a file in one request; a larger one goes in parts that can go on after a break
FACTS="id,name,mimeType,size,sha256Checksum,trashed,parents,appProperties"
FREE={"estimate":0,"limit":0,"basis":"Uses space of the connected Google Drive. The standard tier of the Drive API does not charge"}
_FID=re.compile(r"[A-Za-z0-9_\-]{10,200}")
_sleep=time.sleep

class NotReachable(ValueError):"""Google does not show this file to the app, or does not let the app write there."""

def folder_id(text):
    """The ID in a Drive folder link, or an ID as it is."""
    m=re.search(r"/folders/([A-Za-z0-9_\-]+)",text);v=m[1] if m else text
    if not _FID.fullmatch(v):raise ValueError("This is not a Drive folder link or ID")
    return v

def _reason(a):
    try:e=json.loads(a.body)["error"];rows=e.get("errors") if isinstance(e,dict) else None;r=rows[0]["reason"] if rows else e if isinstance(e,str) else e.get("status")
    except (ValueError,KeyError,TypeError,IndexError,AttributeError):r=None
    return r if isinstance(r,str) and re.fullmatch(r"[A-Za-z0-9_]{1,60}",r) else None

def _failure(a):
    """An exception that says what to do, without anything secret."""
    r=_reason(a)
    if r in ("storageQuotaExceeded","teamDriveFileLimitExceeded"):return ValueError("Google Drive is full")
    if r=="accessNotConfigured":return ValueError("The Google Drive API is not enabled in the Google Cloud project of this OAuth client")
    if a.status in (403,404):return NotReachable(f"Google Drive refused access ({a.status}{', '+r if r else ''})")
    return ValueError(f"Google Drive answered with an error ({a.status}{', '+r if r else ''})")

class Session:
    """Authorized requests. The access token lives only in memory."""
    def __init__(self,record):self.record=record;self.token=None;self.until=0;self.clock=None
    def _access(self):
        if self.token is None or time.monotonic()>self.until:
            a=self._tries(lambda:_form(TOKEN,{"client_id":self.record["client_id"],"client_secret":self.record["client_secret"],"refresh_token":self.record["refresh_token"],"grant_type":"refresh_token"}))
            if a.status!=200:raise ValueError("Google no longer accepts this sign-in. Run drive-connect again. While the OAuth app has the status Testing, a sign-in ends after 7 days" if _reason(a)=="invalid_grant" else f"Google refused the sign-in ({a.status}{', '+_reason(a) if _reason(a) else ''})")
            d=a.json();self.token=d.get("access_token")
            if not isinstance(self.token,str) or not self.token:raise ValueError("Google sent no access token")
            life=d.get("expires_in");self.until=time.monotonic()+(life if type(life) is int else 600)-60
        return self.token
    def _tries(self,send,again=True):
        """Repeat after rate limits, server errors and lost connections, with growing pauses."""
        for n in range(TRIES):
            last=n==TRIES-1 or not again
            try:a=send()
            except net.Unreachable:
                if last:raise
            else:
                if not (a.status in (429,500,502,503,504) or a.status==403 and _reason(a) in ("rateLimitExceeded","userRateLimitExceeded")):return a
                if last:
                    if a.status==403 or a.status==429:raise OSError("Google Drive limits the number of requests; try again later")
                    raise OSError(f"Google Drive has a problem ({a.status}); try again later")
            _sleep(min(2**n,32)+random.random())
    def raw(self,method,url,*,again=True,headers=None,**kw):
        def send():return net.request(method,url,headers={**(headers or {}),"Authorization":"Bearer "+self._access()},**kw)
        a=self._tries(send,again)
        if a.status==401:self.token=None;a=self._tries(send,again)
        try:self.clock=(parsedate_to_datetime(a.headers.get("Date")).timestamp(),time.monotonic())
        except (TypeError,ValueError):pass
        return a
    def now(self):
        """Google's time, from its last answer."""
        if self.clock is None:self.call("GET","/drive/v3/about",{"fields":"kind"})
        if self.clock is None:raise ValueError("Google Drive sent no time")
        return self.clock[0]+time.monotonic()-self.clock[1]
    def ids(self,n):
        """New IDs. Google creates a file with each of them at most once."""
        d=self.call("GET","/drive/v3/files/generateIds",{"count":n,"space":"drive","type":"files"}).json().get("ids")
        if not isinstance(d,list) or len(set(map(str,d)))!=n or any(not isinstance(x,str) or not _FID.fullmatch(x) for x in d):raise ValueError("Google Drive sent unexpected IDs")
        return d
    def once(self,ident,name,parent,props):
        """Create an empty file with this ID. False if the ID is already used. Safe to repeat after a lost answer."""
        a=self.raw("POST",API+"/drive/v3/files",params={"fields":"id"},headers={"Content-Type":"application/json; charset=UTF-8"},body=json.dumps({"id":ident,"name":name,"parents":[parent],"mimeType":"application/octet-stream","appProperties":props}).encode())
        if a.status==409:return False
        if a.status!=200:raise _failure(a)
        if a.json().get("id")!=ident:raise ValueError("Google Drive sent an unexpected answer")
        return True
    def maybe(self,ident):
        """A file by ID, or None if there is none."""
        if not isinstance(ident,str) or not _FID.fullmatch(ident):return None
        a=self.raw("GET",API+"/drive/v3/files/"+ident,params={"fields":FACTS})
        if a.status==404:return None
        if a.status!=200:raise _failure(a)
        return a.json()
    def props(self,ident,props):
        """Change private properties of a file that the engine made. Content stays."""
        return self.call("PATCH","/drive/v3/files/"+ident,{"fields":"id"},{"appProperties":props})
    def call(self,method,path,params=None,body=None,*,again=True,**kw):
        headers={}
        if body is not None:body=json.dumps(body).encode();headers["Content-Type"]="application/json; charset=UTF-8"
        a=self.raw(method,API+path,params=params,body=body,headers=headers,again=again,**kw)
        if a.status not in (200,204):raise _failure(a)
        return a
    def meta(self,ident,fields=FACTS):return self.call("GET","/drive/v3/files/"+ident,{"fields":fields}).json()
    def list(self,q,fields="id,name,size,sha256Checksum,appProperties"):
        out=[];page=None
        for _ in range(1000):
            d=self.call("GET","/drive/v3/files",{"q":q+" and trashed=false","pageSize":1000,"fields":f"nextPageToken,files({fields})",**({"pageToken":page} if page else {})}).json();rows=d.get("files")
            if not isinstance(rows,list) or any(not isinstance(r,dict) or not isinstance(r.get("id"),str) or not _FID.fullmatch(r["id"]) for r in rows):raise ValueError("Google Drive sent an unexpected list")
            out+=rows;page=d.get("nextPageToken")
            if not page:return out
        raise ValueError("The Drive folder has too many files")
    def folder(self,name,parent,props):
        # Not repeated after a lost answer: the folder may exist, and the next run finds it by its properties.
        return self.call("POST","/drive/v3/files",{"fields":"id"},{"name":name,"mimeType":FOLDER,"appProperties":props,**({"parents":[parent]} if parent else {})},again=False).json()["id"]
    def small(self,name,parent,data,props=None):
        """Create a small file. Nothing is ever replaced: a damaged answer must not cost an older version."""
        b=uuid.uuid4().hex;nonce=uuid.uuid4().hex;meta={"name":name,"parents":[parent],"appProperties":{**(props or {}),"rfNonce":nonce}}
        body=(f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n--{b}\r\nContent-Type: application/octet-stream\r\n\r\n").encode()+data+f"\r\n--{b}--\r\n".encode()
        a=self.raw("POST",API+"/upload/drive/v3/files",params={"uploadType":"multipart","fields":FACTS},headers={"Content-Type":"multipart/related; boundary="+b},body=body,again=False)
        if a.status!=200:raise _failure(a)
        return self.checked(a.json(),name,parent,nonce,digest_bytes(data),len(data))
    def page(self,ident,data):
        """New text for the one page that the engine writes again and again (rfKind board). No other file is ever replaced."""
        if ((self.maybe(ident) or {}).get("appProperties") or {}).get("rfKind")!="board":raise ValueError("Only the progress page can be written again")
        a=self.raw("PATCH",API+"/upload/drive/v3/files/"+ident,params={"uploadType":"media","fields":"id"},headers={"Content-Type":"text/plain; charset=utf-8"},body=data)
        if a.status!=200:raise _failure(a)
    @staticmethod
    def ours(meta,name,parent,nonce):
        """Is this really the file that the engine just made, and still in its place?"""
        p=meta.get("appProperties");return meta.get("name")==name and meta.get("parents")==[parent] and isinstance(p,dict) and p.get("rfNonce")==nonce and not meta.get("trashed")
    def checked(self,answer,name,parent,nonce,sha,size):
        """Compare the place of the finished file and the checksum that Google calculated. Asks for them if the answer to the upload does not have all."""
        ident=answer.get("id")
        if not isinstance(ident,str) or not _FID.fullmatch(ident):raise ValueError("Google Drive sent an unexpected answer")
        for n in range(4):
            meta=answer if n==0 and all(k in answer for k in FACTS.split(",")) else self.meta(ident)
            if not self.ours(meta,name,parent,nonce):raise ValueError("Google Drive named another file than the one that was uploaded. Nothing was removed")
            if meta.get("sha256Checksum"):break
            _sleep(n+1)  # the checksum can appear a moment later than the file
        else:raise OSError("Google Drive has the file but no checksum yet. Run the transfer again later")
        if (meta["sha256Checksum"],str(meta.get("size")))!=(sha,str(size)):
            # Nothing in Drive is removed by itself. A copy with another checksum is never read.
            raise ValueError(f"The uploaded copy does not have the recorded hash, so it does not count. Remove it by hand if you like: {name[:20]}, file {ident}")
        return meta
    def read(self,ident,start,end):
        a=self.raw("GET",API+"/drive/v3/files/"+ident,params={"alt":"media"},headers={"Range":f"bytes={start}-{end}"},cap=end-start+1)
        if a.status!=206 and not (a.status==200 and start==0):raise _failure(a)
        return a.body

def _form(url,fields):return net.request("POST",url,headers={"Content-Type":"application/x-www-form-urlencoded"},body=urllib.parse.urlencode(fields).encode())

def _record():
    v=credentials.get("google-drive")
    if v is None:raise ValueError("Google Drive is not connected. See docs/DRIVE.md")
    try:d=json.loads(v)
    except ValueError:d=None
    if not isinstance(d,dict) or set(d)!={"client_id","client_secret","refresh_token","folder","own"} or any(not isinstance(d[k],str) for k in ("client_id","client_secret","refresh_token","folder")) or not _FID.fullmatch(d["folder"]) or type(d["own"]) is not bool:raise ValueError("The saved Google Drive connection is damaged. Run drive-connect again")
    return d

def connected():return _record()["folder"]

# ---- sign-in
class Loopback(HTTPServer):
    def server_bind(self):
        # HTTPServer would look up the name of this computer, which can take seconds on Windows.
        TCPServer.server_bind(self);self.server_name,self.server_port=self.server_address[:2]

def client(path):
    """The OAuth client for desktop apps, as Google Cloud offers it for download. Addresses in the file are ignored."""
    d=load_object(path,65536).get("installed")
    if not isinstance(d,dict) or not isinstance(d.get("client_id"),str) or not re.fullmatch(r"[A-Za-z0-9.\-]{10,200}\.apps\.googleusercontent\.com",d["client_id"]) or not isinstance(d.get("client_secret"),str) or not re.fullmatch(r"[\x21-\x7e]{10,200}",d["client_secret"]):raise ValueError("Use the JSON file of an OAuth client of the type Desktop app")
    return {k:d[k] for k in ("client_id","client_secret")}

def authorize(app,*,pick,folder=None,show,timeout=300,stop=None):
    """Sign in with the system browser, PKCE and a loopback address. Returns (refresh token, IDs chosen in the picker)."""
    state=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(64);got={}
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            u=urllib.parse.urlsplit(self.path);q={k:v[0] for k,v in urllib.parse.parse_qs(u.query).items()}
            ok=u.path=="/" and hmac.compare_digest(q.get("state","").encode(),state.encode())
            if ok and not got:got.update(q)
            body=b"You can close this page and return to ReverseForge." if ok else b"Not found"
            self.send_response(200 if ok else 404);self.send_header("Content-Type","text/plain");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def log_message(self,*a):pass  # the address contains the code
    with Loopback(("127.0.0.1",0),Page) as server:
        back=f"http://127.0.0.1:{server.server_port}/";server.timeout=1
        q={"client_id":app["client_id"],"redirect_uri":back,"response_type":"code","scope":SCOPE,"access_type":"offline","prompt":"consent","state":state,"code_challenge":base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode(),"code_challenge_method":"S256"}
        if pick:q.update(trigger_onepick="true",allow_folder_selection="true",mimetypes=FOLDER,**({"file_ids":folder} if folder else {}))
        show(AUTH+"?"+urllib.parse.urlencode(q));end=time.monotonic()+timeout
        while not got and time.monotonic()<end and not (stop and stop.is_set()):server.handle_request()
    if not got and stop and stop.is_set():raise ValueError("The sign-in was cancelled or refused. Nothing was saved")
    if not got:raise ValueError("No sign-in arrived in time. Nothing was saved")
    if "code" not in got:raise ValueError("The sign-in was cancelled or refused. Nothing was saved")
    a=_form(TOKEN,{**app,"code":got["code"],"code_verifier":verifier,"grant_type":"authorization_code","redirect_uri":back})
    if a.status!=200:raise ValueError("Google refused the sign-in"+(f" ({_reason(a)})" if _reason(a) else "")+". Nothing was saved")
    d=a.json()
    if d.get("scope")!=SCOPE:raise ValueError("Google granted other permissions than drive.file. Nothing was saved")
    if not isinstance(d.get("refresh_token"),str) or not d["refresh_token"]:raise ValueError("Google sent no permanent sign-in. Nothing was saved")
    return d["refresh_token"],[x for x in got.get("picked_file_ids","").split(",") if x]

def probe(s,folder):
    """Write, read and remove one small file, to show that the app can work in this folder."""
    m=s.meta(folder)
    if m.get("mimeType")!=FOLDER or m.get("trashed"):raise ValueError("The selected item is not a folder, or is in the trash")
    data=os.urandom(64);f=s.small("reverseforge-check.tmp",folder,data,{"rfKind":"check"})
    try:
        if s.read(f["id"],0,63)!=data:raise ValueError("Google Drive returned other content than was written")
    finally:s.call("DELETE","/drive/v3/files/"+f["id"])
    return m.get("name")

def connect(client_file,*,folder=None,own=False,show=webbrowser.open,timeout=300,stop=None,step=lambda s:None):
    """Connect the folder that the user selects, or with own a new folder that the app makes. Never changes between the two by itself."""
    if own and folder:raise ValueError("Choose either an existing folder or an own one")
    app=client(client_file);credentials.backend();want=folder_id(folder) if folder else None;token,picked=authorize(app,pick=not own,folder=want,show=show,timeout=timeout,stop=stop);step("check");s=Session({**app,"refresh_token":token})
    if own:
        rows=s.list(f"mimeType='{FOLDER}' and appProperties has {{ key='rfKind' and value='root' }}")
        if len(rows)>1:raise ValueError("Drive has more than one ReverseForge folder of this app. Select one with --folder")
        chosen=rows[0]["id"] if rows else s.folder("ReverseForge",None,{"rfKind":"root"})
    else:
        if len(picked)!=1 or not _FID.fullmatch(picked[0]) or want and picked[0]!=want:raise ValueError("Select exactly the folder that you want to use. Nothing was saved")
        chosen=picked[0]
    try:name=probe(s,chosen)
    except NotReachable as e:raise NotReachable(f"{e}. Selecting the folder was not enough to work in it. Nothing was saved. To use a new folder that the app makes, run drive-connect with --own-folder") from None
    where=credentials.put("google-drive",json.dumps({**app,"refresh_token":token,"folder":chosen,"own":own}))
    return {"status":"connected","folder":name,"made_by_app":own,"scope":"drive.file","saved_in":where}

def _space(s):
    q=s.call("GET","/drive/v3/about",{"fields":"storageQuota"}).json().get("storageQuota") or {}
    return int(q.get("usage",0)),int(q["limit"]) if q.get("limit") else None

def status():
    r=_record();s=Session(r);m=s.meta(r["folder"]);used,limit=_space(s);mine=[f for f in s.list("trashed=false") if (f.get("appProperties") or {}).get("rfKind")];rows=s.list(f"'{r['folder']}' in parents and mimeType='{FOLDER}' and appProperties has {{ key='rfKind' and value='store' }}")
    return {"status":"ok" if not m.get("trashed") else "in_trash","folder":m.get("name"),"made_by_app":r["own"],"project_folders":[x.get("name") for x in rows],"own_bytes":sum(int(f["size"]) for f in mine if str(f.get("size","")).isdigit()),"own_files":sum(str(f.get("size","")).isdigit() for f in mine),"used_bytes":used,"limit_bytes":limit}

def place(project=None):
    """Where a person finds it in the browser: the folder of a project, or the connected one if the project has none there. Google is asked first, so that nobody lands on a page that says nothing."""
    r=_record();s=Session(r);m=s.meta(r["folder"]);out={"kind":"folder","name":m.get("name"),"id":r["folder"]}
    if m.get("trashed"):raise ValueError("The connected Drive folder is in the trash")
    if project:
        d=DriveStore(r["folder"],project).open()
        if d.id is not None:out={"kind":"project","name":s.meta(d.home).get("name"),"id":d.home}
    return {**out,"url":"https://drive.google.com/drive/folders/"+out["id"]}

def disconnect():
    """End the permission and forget it. Files in Drive stay."""
    try:token=_record()["refresh_token"]
    except credentials.NoStore:raise
    except ValueError:token=None
    ended=token is not None and _form(REVOKE,{"token":token}).status==200;removed=credentials.delete("google-drive")
    return {"status":"disconnected" if removed else "not_connected","permission_ended":ended,"note":"Files in Drive were not changed." if ended or not removed else "Google did not confirm. Remove the app at myaccount.google.com/connections."}

# ---- store
def state_home():
    """Upload addresses are kept outside the project: who has one could complete that upload."""
    if os.name=="nt":base=Path(os.environ.get("LOCALAPPDATA") or Path.home()/"AppData/Local")/"ReverseForge"
    else:base=Path(os.environ.get("XDG_STATE_HOME") or Path.home()/".local/state")/"reverseforge"
    p=base/"drive";p.mkdir(parents=True,exist_ok=True,mode=0o700);return p.resolve()

class _Remote:
    """A stored file that is read in ranges, for the same resumable copy that folders use."""
    def __init__(self,session,ident,size):self.s=session;self.id=ident;self.size=size
    def open(self,_mode):self.at=0;self.part=b"";return self
    def __enter__(self):return self
    def __exit__(self,*a):self.part=b""
    def seek(self,at):self.at=at;self.part=b""
    def read(self,n):
        if not self.part and self.at<self.size:self.part=self.s.read(self.id,self.at,min(self.at+stores.PART,self.size)-1)
        out,self.part=self.part[:n],self.part[n:];self.at+=len(out);return out

class DriveStore:
    type="drive"
    cost=FREE
    remote=True
    def __init__(self,path,project,avoid=None):self.path=path;self.project=project;self.avoid=avoid;self.id=None;self.s=None
    @staticmethod
    def valid(path):return bool(_FID.fullmatch(path))
    def open(self):
        r=_record()
        if r["folder"]!=self.path:raise ValueError("Google Drive is connected to another folder than this plan names")
        if self.s is None:self.s=Session(r)
        if self.s.meta(self.path).get("trashed"):raise ValueError("The connected Drive folder is in the trash")
        rows=self._mine(self.path,"store",f" and appProperties has {{ key='rfProject' and value='{self.project}' }}");self.id=self.home=None;self.places={};self.objects={}
        if rows:
            p=rows[0]["appProperties"];ident=p.get("rfStore")
            if not isinstance(ident,str) or not stores._ID.fullmatch(ident) or p.get("rfProject")!=self.project:raise ValueError("Invalid store marker")
            self.id=ident;self.home=rows[0]["id"]
            for k in ("objects","receipts"):
                found=self._mine(self.home,k)
                if found:self.places[k]=found[0]["id"]
            if "objects" in self.places:
                for f in self._listed():self.objects.setdefault(f.get("name"),[]).append(f)
        return self
    def _listed(self):return self.s.list(f"'{self.places['objects']}' in parents and appProperties has {{ key='rfKind' and value='object' }}")
    def _projects(self):return self.s.list(f"'{self.path}' in parents and mimeType='{FOLDER}' and appProperties has {{ key='rfKind' and value='store' }}")
    def _mine(self,parent,kind,more=""):
        rows=self.s.list(f"'{parent}' in parents and appProperties has {{ key='rfKind' and value='{kind}' }}"+more)
        if len(rows)>1:raise ValueError(f"Drive has more than one folder or file of the kind {kind} for this project. Keep one of them")
        return rows
    def _state(self,sha):return state_home()/(digest_object([self.path,self.project,self.id,self.places.get("objects"),sha])[:40]+".json")
    def lock(self):
        """One writer on this computer. Writers on two computers cannot damage a file, because files are named by their hash."""
        p=state_home()/("lock-"+digest_object([self.path,self.project])[:24]);p.mkdir(exist_ok=True,mode=0o700);return _lock(p)
    def describe(self):return {"type":self.type,"path":self.path}
    @staticmethod
    def _good(f,sha,size):return f.get("sha256Checksum")==sha and str(f.get("size"))==str(size) and not f.get("trashed")
    def has(self,sha,size):return any(self._good(f,sha,size) for f in self.objects.get(sha,()))
    def _bin(self,ident):self.s.call("PATCH","/drive/v3/files/"+ident,{"fields":"id"},{"trashed":True})
    def forget(self,ident):
        """The record of one version goes to the trash of the Drive, where the person can still take it out."""
        for x in self._versions(self.home,"backup","backup"):
            size=int(x[3].get("size") or 0)
            if not x[2] or not 0<size<=stores.MIB:continue
            with contextlib.suppress(ValueError):
                if json.loads(self.s.read(x[1],0,size-1)).get("id")==ident:self._bin(x[1]);return True
        return False
    def take(self,sha):
        rows=self.objects.pop(sha,());[self._bin(f["id"]) for f in rows];return bool(rows)
    def verify(self,sha,size):
        """Ask Google again: is the content whole, and is it still where a later listing finds it?"""
        for f in self.objects.get(sha,()):
            try:
                m=self.s.meta(f["id"]);p=m.get("appProperties")
                if self._good(m,sha,size) and m.get("name")==sha and m.get("parents")==[self.places.get("objects")] and isinstance(p,dict) and p.get("rfKind")=="object":return True
            except NotReachable:pass
        return False
    def _upload(self,sha,size):
        """The saved state of an unfinished upload, only if it belongs to this file and this folder of this store."""
        try:d=load_object(self._state(sha),65536)
        except (OSError,ValueError):return None
        ok=set(d)=={"uri","size","sha","store","folder","nonce","sent"} and d["size"]==size and d["sha"]==sha and self.id is not None and d["store"]==self.id and d["folder"]==self.places.get("objects") and isinstance(d["nonce"],str) and type(d["sent"]) is int and 0<=d["sent"]<=size and isinstance(d["uri"],str) and d["uri"].startswith(API+"/upload/")
        return d if ok else None
    def _save(self,d):p=self._state(d["sha"]);stores._write(p.parent,p,d)
    def _resume(self,sha,size):
        """(state, position, finished file) of an upload that can go on, or None. Nothing is taken on trust: Google cannot
        have more than was sent, and a finished file must still be the one of this upload, in its place."""
        d=self._upload(sha,size)
        if d is None or not size:return None
        r=self._ask(d["uri"],size)
        if r is None or r[0]>d["sent"]:return None
        if r[1] is not None:
            ident=r[1].get("id")
            try:good=isinstance(ident,str) and _FID.fullmatch(ident) and self.s.ours(self.s.meta(ident),sha,d["folder"],d["nonce"])
            except NotReachable:good=False
            if not good:return None
        return d,*r
    def _progress(self,a,low,high):
        """Bytes that Google has, from a 308 answer."""
        m=re.fullmatch(r"bytes=0-([0-9]{1,16})",a.headers.get("Range") or "bytes=0--1");at=int(m[1])+1 if m else 0
        if not low<=at<=high:raise ValueError("Google Drive reported an impossible upload position")
        return at
    def _ask(self,uri,size):
        """(position, finished file) of an upload, or None if Google has forgotten it."""
        a=self.s.raw("PUT",uri,headers={"Content-Range":f"bytes */{size}"},body=b"")
        if a.status==308:return self._progress(a,0,size),None
        if a.status in (200,201):return size,a.json()
        if a.status in (404,410):return None
        raise _failure(a)
    def pending(self,sha,size):
        r=self._resume(sha,size);return r[1] if r else 0
    def room(self,need):
        if need:
            used,limit=_space(self.s)
            if limit is not None and used+need+stores.RESERVE>limit:raise ValueError("Not enough free space in Google Drive")
    def begin(self):
        if self.id is None:
            title="project"
            if self.avoid is not None:  # the project folder
                from .projects import status as ledger
                title=str(ledger(self.avoid)["slug"])[:60]
            ident=uuid.uuid4().hex;self.home=self.s.folder(f"{title} ({self.project[:8]})",self.path,{"rfKind":"store","rfProject":self.project,"rfStore":ident});self.id=ident
        for k in ("objects","receipts"):
            if k not in self.places:self.places[k]=self.s.folder(k,self.home,{"rfKind":k})
        return self.id
    def _start(self,sha,size):
        nonce=uuid.uuid4().hex;a=self.s.raw("POST",API+"/upload/drive/v3/files",params={"uploadType":"resumable","fields":FACTS},headers={"Content-Type":"application/json; charset=UTF-8","X-Upload-Content-Type":"application/octet-stream","X-Upload-Content-Length":str(size)},body=json.dumps({"name":sha,"parents":[self.places["objects"]],"appProperties":{"rfKind":"object","rfNonce":nonce}}).encode())
        if a.status!=200:raise _failure(a)
        uri=a.headers.get("Location") or ""
        if not uri.startswith(API+"/upload/"):raise ValueError("Google Drive sent an unexpected upload address")
        d={"uri":uri,"size":size,"sha":sha,"store":self.id,"folder":self.places["objects"],"nonce":nonce,"sent":0};self._save(d);return d
    def put(self,source,sha,size,budget):
        """Upload in parts. The last part is sent only if the whole source has the recorded hash, so a wrong file is never finished."""
        part=stores.PART
        if part%(256*1024):raise ValueError("Google Drive needs parts in multiples of 256 KiB")
        if size==0:
            if source.stat().st_size or digest_bytes(b"")!=sha:raise ValueError("The source does not match the recorded hash")
            self._add(sha,self.s.small(sha,self.places["objects"],b"",{"rfKind":"object"}));return True,0,0
        if size<=min(SMALL,part) and not self._state(sha).exists():
            if budget[0] is not None and budget[0]<=0:return False,0,0
            stores._tell(budget,sha,0)
            if self._whole(source,sha,size):
                if budget[0] is not None:budget[0]-=1
                stores._tell(budget,sha,size);return True,1,0
        state=self._state(sha);d,at,done=self._resume(sha,size) or (self._start(sha,size),0,None);uri=d["uri"];kept=at//part;copied=stuck=0;h=hashlib.sha256();stores._tell(budget,sha,at)
        def wrong():
            state.unlink(missing_ok=True)
            try:self.s.raw("DELETE",uri,again=False)
            except OSError:pass  # Google forgets an unfinished upload after a week
            raise ValueError("The copy does not match the recorded hash. The source changed or a read failed; the unfinished upload was dropped")
        with source.open("rb") as f:
            left=0 if done else at
            while left:
                b=f.read(min(stores.MIB,left))
                if not b:wrong()
                h.update(b);left-=len(b)
            while done is None:
                if budget[0] is not None:
                    if budget[0]<=0:return False,copied,kept
                    budget[0]-=1
                f.seek(at);b=stores._read_part(f,min(part,size-at));whole=h.copy();whole.update(b);end=at+len(b)
                if len(b)!=min(part,size-at) or end==size and whole.hexdigest()!=sha:wrong()
                # Saved first, so that a later run knows how much Google can have at most.
                d["sent"]=max(d["sent"],end);self._save(d)
                try:a=self.s.raw("PUT",uri,headers={"Content-Range":f"bytes {at}-{end-1}/{size}"},body=b,again=False,timeout=300);r=(self._progress(a,at,end),None) if a.status==308 else (size,a.json()) if a.status in (200,201) else None if a.status in (404,410) else _failure(a)
                except OSError:
                    # Unknown how much arrived: wait and ask.
                    _sleep(min(2**stuck,32)+random.random());r=self._ask(uri,size)
                if isinstance(r,Exception):raise r
                if r is None:state.unlink(missing_ok=True);raise OSError("Google Drive has dropped the unfinished upload. Run the transfer again; it starts from the beginning of this file")
                new,done=r
                if not at<=new<=end or done is not None and end!=size:raise ValueError("Google Drive reported an impossible upload position")
                stuck=stuck+1 if done is None and new==at else 0
                if stuck>=TRIES:raise OSError("The upload makes no progress; try again later")
                if new>at:h.update(b[:new-at]);copied+=1
                at=new;stores._tell(budget,sha,at)
        # From here on the upload is finished at Google, so its address is of no use any more.
        state.unlink(missing_ok=True)
        self._add(sha,self.s.checked(done,sha,d["folder"],d["nonce"],sha,size));return True,copied,kept
    def _whole(self,source,sha,size):
        """A small file in one request. False if no answer arrived and Google does not have it: then it goes the longer way, which can ask how much arrived."""
        with source.open("rb") as f:data=f.read(size+1)
        if len(data)!=size or digest_bytes(data)!=sha:raise ValueError("The copy does not match the recorded hash. The source changed or a read failed; nothing was sent")
        try:self._add(sha,self.s.small(sha,self.places["objects"],data,{"rfKind":"object"}));return True
        except OSError:
            _sleep(1+random.random());rows=self.objects[sha]=[f for f in self._listed() if f.get("name")==sha]
            if self.has(sha,size):return True
            if any(not f.get("sha256Checksum") and str(f.get("size"))==str(size) for f in rows):raise  # it arrived, and only its checksum is missing: no second copy
            return False
    def _add(self,sha,meta):self.objects.setdefault(sha,[]).append(meta)
    def get(self,sha,size,base,final,partial,budget):
        f=next((f for f in self.objects.get(sha,()) if self._good(f,sha,size)),None)
        if f is None:raise ValueError("Google Drive has no copy with the recorded hash")
        return stores._copy(base,_Remote(self.s,f["id"],size),final,partial,size,sha,budget)
    def _versions(self,parent,kind,stem):
        """Versions of a record that arrived whole, newest first. Each one names its own hash, so a damaged one is not counted."""
        rows=self.s.list(f"'{parent}' in parents and appProperties has {{ key='rfKind' and value='{kind}' }} and appProperties has {{ key='rfName' and value='{stem}' }}");out=[]
        for f in rows:
            p=f.get("appProperties") or {}
            if re.fullmatch(r"[0-9]{1,9}",p.get("rfVersion","")):out.append((int(p["rfVersion"]),f["id"],f.get("sha256Checksum") is not None and f["sha256Checksum"]==p.get("rfSha"),f))
        return sorted(out,key=lambda x:x[:2],reverse=True)
    def _json(self,stem,parent,kind,doc):
        """Add a version. Older ones stay as they are."""
        data=(json.dumps(doc,indent=1,ensure_ascii=False)+"\n").encode();sha=digest_bytes(data);rows=self._versions(parent,kind,stem);good=next((x for x in rows if x[2]),None)
        if good and good[3]["sha256Checksum"]==sha:return
        n=rows[0][0]+1 if rows else 1;self.s.small(f"{stem}-{n:04d}.json",parent,data,{"rfKind":kind,"rfName":stem,"rfVersion":str(n),"rfSha":sha})
    def current(self,kind,stem="manifest"):
        """The newest whole version of a record, or None."""
        row=next((x for x in self._versions(self.home if kind=="manifest" else self.places["receipts"],kind,stem) if x[2]),None)
        if row is None:return None
        size=int(row[3]["size"])
        if size>16*stores.MIB:raise ValueError("The record is too large")
        data=self.s.read(row[1],0,size-1)
        if digest_bytes(data)!=row[3]["sha256Checksum"]:raise ValueError("The record arrived damaged")
        return json.loads(data)
    def receipt(self,name,doc):
        if not re.fullmatch(r"[0-9a-f]{16,64}",name):raise ValueError("Invalid receipt name")
        self._json(name,self.places["receipts"],"receipt",doc)
    def manifest(self,doc):self._json("manifest",self.home,"manifest",doc)
    def snapshot(self,doc):self._json("backup",self.home,"backup",doc)
    def snapshots(self,n):
        def read(x):
            size=int(x[3].get("size") or 0)
            if not x[2] or not 0<size<=stores.MIB:return {}
            data=self.s.read(x[1],0,size-1)
            try:return json.loads(data) if digest_bytes(data)==x[3]["sha256Checksum"] else {}
            except ValueError:return {}
        rows=self._versions(self.home,"backup","backup");return [read(x) for x in rows[:n]],len(rows)>n
