"""A local stand-in for the parts of Google's sign-in and Drive API that the engine uses.

It is written from Google's documentation and is stricter than convenient: with drive.file, the app sees only what it
created or what was picked. It does not prove how the real service behaves.
"""
import base64
import hashlib
import json
import re
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from reverseforge.drive import Loopback

FOLDER="application/vnd.google-apps.folder"
SCOPE="https://www.googleapis.com/auth/drive.file"
CLIENT={"client_id":"1234567890-test.apps.googleusercontent.com","client_secret":"original-test-secret"}

class Google:
    def __init__(self):
        self.lock=threading.RLock();self.files={};self.uploads={};self.codes={};self.refresh={};self.access={};self.n=0;self.log=[];self.faults=[];self.scope=SCOPE;self.limit=10**12;self.writable=True;self.keep=None;self.checksum_delay=0;self.wrong_checksum=False;self.damage=None;self.shift=0;self.used=set()
        fake=self
        class H(BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1";disable_nagle_algorithm=True  # a kept connection would wait 40 ms for each answer
            def date_time_string(self,timestamp=None):return super().date_time_string(time.time()+fake.shift)
            def log_message(self,*a):pass
            def handle_one(self):fake.handle(self)
            do_GET=do_POST=do_PUT=do_PATCH=do_DELETE=handle_one
        class Quiet(ThreadingMixIn,Loopback):
            daemon_threads=True
            def handle_error(self,*a):pass
        self.server=Quiet(("127.0.0.1",0),H);self.url=f"http://127.0.0.1:{self.server.server_port}";threading.Thread(target=self.server.serve_forever,args=(0.02,),daemon=True).start()
    def close(self):self.server.shutdown();self.server.server_close()
    def new(self,prefix):self.n+=1;return f"{prefix}{self.n:06d}{'x'*20}"
    def add(self,name,parent=None,data=None,mine=False,**kw):
        """A file. Without mine, it belongs to the user and is invisible to the app until it is picked."""
        i=self.new("F");self.files[i]={"id":i,"name":name,"parents":[parent or "root"],"mimeType":FOLDER if data is None else "application/octet-stream","data":data,"mine":mine,"picked":False,"trashed":False,"appProperties":{},"asked":0,**kw};return i
    def fault(self,match,*what):
        """The next request whose 'METHOD path' matches gets an error: (status, reason), 'drop' before it, 'lose' the answer after it, or ('half', n)."""
        self.faults.append([match,list(what)])
    def seen(self,f):return f["mine"] or f["picked"]
    # ---- sign-in, as the browser would do it
    def browse(self,url,*,pick=(),deny=False,change=None):
        q={k:v[0] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()};self.asked=q
        if deny:a={"error":"access_denied","state":q["state"]}
        else:
            code=self.new("code");self.codes[code]={"challenge":q["code_challenge"],"redirect":q["redirect_uri"],"client":q["client_id"]};a={"code":code,"state":q["state"],"scope":q["scope"]}
            if pick:
                for i in pick:
                    if i in self.files:self.files[i]["picked"]=True
                a["picked_file_ids"]=",".join(pick)
        a.update(change or {});return q["redirect_uri"]+"?"+urllib.parse.urlencode(a)
    # ---- requests
    def handle(self,h):
        n=int(h.headers.get("Content-Length") or 0);body=h.rfile.read(n);u=urllib.parse.urlsplit(h.path);q={k:v[0] for k,v in urllib.parse.parse_qs(u.query,keep_blank_values=True).items()};key=f"{h.command} {u.path}"
        with self.lock:
            self.log.append((key,q,dict(h.headers),body if len(body)<4096 else b""));what=None
            for f in self.faults:
                if re.search(f[0],key+("?"+u.query if u.query else "")) and f[1]:what=f[1].pop(0);break
            if what=="drop":h.close_connection=True;h.connection.close();return
            if isinstance(what,tuple) and what[0]!="half":status,headers,out=what[0],{},self.err(*what)
            else:
                if what and what[0]=="half":body=body[:what[1]]
                status,headers,out=self.route(h,u.path,q,body)
        if what=="lose" or what and what[0]=="half":h.close_connection=True;h.connection.close();return
        out=out if isinstance(out,bytes) else json.dumps(out).encode() if out is not None else b"";h.send_response(status)
        for k,v in headers.items():h.send_header(k,v)
        h.send_header("Content-Length",str(len(out)));h.end_headers();h.wfile.write(out)
    @staticmethod
    def err(status,reason):return {"error":{"code":status,"message":"original test message","errors":[{"reason":reason}]}}
    def fail(self,status,reason):return status,{},self.err(status,reason)
    def route(self,h,path,q,body):
        if path in ("/token","/revoke"):
            f={k:v[0] for k,v in urllib.parse.parse_qs(body.decode()).items()}
            if path=="/revoke":ok=self.refresh.pop(f.get("token"),None);return (200,{},{}) if ok else (400,{},{"error":"invalid_token"})
            if {k:f.get(k) for k in CLIENT}!=CLIENT:return 401,{},{"error":"invalid_client"}
            if f["grant_type"]=="authorization_code":
                c=self.codes.pop(f["code"],None);have=base64.urlsafe_b64encode(hashlib.sha256(f["code_verifier"].encode()).digest()).rstrip(b"=").decode()
                if not c or c["challenge"]!=have or c["redirect"]!=f["redirect_uri"]:return 400,{},{"error":"invalid_grant"}
                r=self.new("refresh-secret-");self.refresh[r]=True;t=self.new("access-secret-");self.access[t]=True;return 200,{},{"access_token":t,"refresh_token":r,"expires_in":3600,"scope":self.scope,"token_type":"Bearer"}
            if f["refresh_token"] not in self.refresh:return 400,{},{"error":"invalid_grant"}
            t=self.new("access-secret-");self.access[t]=True;return 200,{},{"access_token":t,"expires_in":3600,"scope":self.scope,"token_type":"Bearer"}
        if not self.access.get((h.headers.get("Authorization") or "").removeprefix("Bearer ")):return self.fail(401,"authError")
        if path=="/drive/v3/about":return (200,{},{"storageQuota":{"usage":str(sum(len(f["data"] or b"") for f in self.files.values())),**({"limit":str(self.limit)} if self.limit else {})}}) if "fields" in q else self.fail(400,"required")
        if path=="/drive/v3/files/generateIds":return 200,{},{"ids":[self.new("G") for _ in range(int(q["count"]))]}
        if path=="/drive/v3/files" and h.command=="GET":return self.search(q)
        if path=="/drive/v3/files" and h.command=="POST":return self.create(json.loads(body),None)
        if path.startswith("/drive/v3/files/"):
            f=self.files.get(path.rsplit("/",1)[1])
            if not f or not self.seen(f):return self.fail(404,"notFound")
            if h.command=="DELETE":
                if not f["mine"]:return self.fail(403,"insufficientFilePermissions")
                del self.files[f["id"]];return 204,{},None
            if h.command=="PATCH":return self.patch(f,json.loads(body))
            if q.get("alt")!="media":return 200,{},self.show(f)
            m=re.fullmatch(r"bytes=(\d+)-(\d+)",h.headers.get("Range") or "")
            if not m:return 200,{},f["data"]
            a,b=int(m[1]),min(int(m[2]),len(f["data"])-1);return 206,{"Content-Range":f"bytes {a}-{b}/{len(f['data'])}"},f["data"][a:b+1]
        if path.startswith("/upload/drive/v3/files"):
            if q.get("upload_id"):return self.chunk(h,q["upload_id"],body)
            if q.get("uploadType")=="media":
                f=self.files.get(path.rsplit("/",1)[1]);assert h.command=="PATCH" and f and f["appProperties"].get("rfKind")=="board","only the progress page is written again"
                f["data"]=body;return 200,{},self.show(f)
            if q.get("uploadType")=="multipart":
                b=re.search("boundary=(.+)",h.headers["Content-Type"])[1].encode();_,m,d,_=body.split(b"--"+b);meta=json.loads(m.split(b"\r\n\r\n",1)[1]);data=d.split(b"\r\n\r\n",1)[1][:-2]
                assert h.command=="POST","the engine never replaces content"
                if self.damage and re.search(self.damage,meta["name"]):data=b"?"+data[1:]
                return self.create(meta,data)
            if q.get("uploadType")=="resumable":
                bad=self.parent(json.loads(body))
                if bad:return bad
                i=self.new("up");self.uploads[i]={"meta":json.loads(body),"size":int(h.headers["X-Upload-Content-Length"]),"data":b"","done":None};return 200,{"Location":f"{self.url}/upload/drive/v3/files?uploadType=resumable&upload_id={i}"},None
        return self.fail(400,"badRequest")
    def patch(self,f,d):
        assert set(d)<={"trashed","name","appProperties"};props={**f["appProperties"],**d.pop("appProperties",{})}
        if self.long(props):return self.fail(400,"badRequest")
        f.update(d,appProperties=props);return 200,{},self.show(f)
    @staticmethod
    def long(props):return any(len((k+v).encode())>124 for k,v in props.items()) or len(props)>30
    def parent(self,meta):
        for p in meta.get("parents",["root"]):
            if p=="root":continue
            f=self.files.get(p)
            if not f or not self.seen(f):return self.fail(404,"notFound")
            if not f["mine"] and not self.writable:return self.fail(403,"insufficientFilePermissions")
    def create(self,meta,data):
        bad=self.parent(meta)
        if bad:return bad
        if self.long(meta.get("appProperties",{})):return self.fail(400,"badRequest")
        if meta.get("id") in self.used:return self.fail(409,"fileIdInUse")
        i=self.add(meta["name"],meta.get("parents",["root"])[0],None if meta.get("mimeType")==FOLDER else data or b"",True,appProperties=meta.get("appProperties",{}))
        if meta.get("id"):self.used.add(meta["id"]);f=self.files.pop(i);i=f["id"]=meta["id"];self.files[i]=f
        return 200,{},self.show(self.files[i])
    def show(self,f):
        r={k:f[k] for k in ("id","name","mimeType","trashed","appProperties","parents")}
        if f["data"] is not None:
            r["size"]=str(len(f["data"]));f["asked"]+=1
            if f["asked"]>self.checksum_delay:r["sha256Checksum"]=hashlib.sha256(f["data"]+(b"x" if self.wrong_checksum else b"")).hexdigest()
        return r
    def search(self,q):
        rows=[f for f in self.files.values() if self.seen(f)]
        for t in re.split(r" and (?![^{]*\})",q["q"]):
            if m:=re.fullmatch(r"'([^']+)' in parents",t):rows=[f for f in rows if m[1] in f["parents"]]
            elif t=="trashed=false":rows=[f for f in rows if not f["trashed"]]
            elif m:=re.fullmatch(r"mimeType='([^']+)'",t):rows=[f for f in rows if f["mimeType"]==m[1]]
            elif m:=re.fullmatch(r"appProperties has \{ key='(\w+)' and value='(\w+)' \}",t):rows=[f for f in rows if f["appProperties"].get(m[1])==m[2]]
            else:return self.fail(400,"invalid")
        a=int(q.get("pageToken") or 0);n=min(int(q["pageSize"]),getattr(self,"page",1000));return 200,{},{"files":[self.show(f) for f in rows[a:a+n]],**({"nextPageToken":str(a+n)} if a+n<len(rows) else {})}
    def chunk(self,h,i,body):
        u=self.uploads.get(i)
        if h.command=="DELETE":self.uploads.pop(i,None);return 499,{},None
        if u is None:return self.fail(404,"notFound")
        if u["done"]:return 200,{},u["done"]
        r=h.headers["Content-Range"];have=len(u["data"]);m=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",r)
        if m:
            a,b,size=map(int,m.groups())
            if size!=u["size"] or a!=have or (b+1<size and (b+1-a)%(256*1024)):return self.fail(400,"badRequest")
            body=body[:len(body) if b+1==size and len(body)==b+1-a else len(body)//(256*1024)*(256*1024)]
            if self.keep is not None:body=body[:self.keep]
            u["data"]+=body
        elif r!=f"bytes */{u['size']}":return self.fail(400,"badRequest")
        have=len(u["data"])
        if have==u["size"]:
            if have+sum(len(f["data"] or b"") for f in self.files.values())>(self.limit or 1e18):return self.fail(403,"storageQuotaExceeded")
            _,_,f=self.create(u["meta"],u["data"]);u["done"]=f;return 200,{},f
        return 308,({"Range":f"bytes=0-{have-1}"} if have else {}),None
