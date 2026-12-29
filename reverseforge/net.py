"""Small HTTPS client for the few services that the engine talks to with a credential.

It reaches only the listed origins, never follows a redirect, limits the size of an answer, and keeps addresses and
headers out of error messages, because they can contain secrets.
"""
import base64
import functools
import http.client
import json
import select
import ssl
import threading
import time
import urllib.parse
import urllib.request

from . import diagnostics

ORIGINS={"https://www.googleapis.com","https://oauth2.googleapis.com","https://generativelanguage.googleapis.com","https://api.nexusmods.com","https://api.github.com","https://api.curseforge.com","https://api.mod.io","https://api.steampowered.com"}
CAP=16*1024*1024

class Unreachable(OSError):"""No complete answer arrived. It is unknown whether the request had an effect."""

IDLE=20  # seconds that a connection is kept for the next request; the services close theirs much later
SPARE=4  # and how many for one place

# Loading the certificates of the system takes a noticeable time, above all on Windows.
_trust=functools.lru_cache(maxsize=1)(ssl.create_default_context)

class Answer:
    def __init__(self,status,headers,body):self.status=status;self.headers=headers;self.body=body
    def json(self):
        try:d=json.loads(self.body)
        except ValueError:raise ValueError("The service sent an answer that is not JSON") from None
        if not isinstance(d,dict):raise ValueError("The service sent an unexpected answer")
        return d

def request(method,url,*,params=None,headers=None,body=None,timeout=60,cap=CAP,origins=None):
    """One request. origins: for public pages without a credential, a list of their own. Every status comes back as an answer; only a lost connection raises."""
    u=urllib.parse.urlsplit(url)
    if f"{u.scheme}://{u.netloc}" not in (ORIGINS if origins is None else origins):raise ValueError("This address is not on the list of allowed services")
    with diagnostics.web(u.netloc,method,sent=len(body or b"")) as seen:
        a=_request(method,url,u,params,headers,body,timeout,cap);seen.update(status=a.status,bytes=len(a.body));return a

class _Connections:
    """Open connections for the next request. A new one costs several round trips, which is most of the time of a small file."""
    def __init__(self):self.lock=threading.Lock();self.free={}
    @staticmethod
    def _proxy(u):
        """The proxy of the system for this address, as urllib finds it."""
        if u.scheme!="https" or urllib.request.proxy_bypass(u.hostname):return None
        return urllib.request.getproxies().get("https") or None
    def take(self,u,timeout):
        """(key, connection, was it used before)."""
        key=(u.scheme,u.netloc,self._proxy(u));now=time.monotonic();old=[];found=None
        with self.lock:
            rows=self.free.get(key,[])
            while rows and found is None:
                c,since=rows.pop()
                # Something to read on a connection at rest is its end.
                if c.sock is not None and now-since<IDLE and not _readable(c.sock):found=c
                else:old.append(c)
        for c in old:c.close()
        if found is None:return key,self._new(u,key[2],timeout),False
        found.timeout=timeout;found.sock.settimeout(timeout);return key,found,True
    @staticmethod
    def _new(u,proxy,timeout):
        if u.scheme!="https":return http.client.HTTPConnection(u.hostname,u.port,timeout=timeout)
        if not proxy:return http.client.HTTPSConnection(u.hostname,u.port,timeout=timeout,context=_trust())
        p=urllib.parse.urlsplit(proxy if "://" in proxy else "http://"+proxy);c=http.client.HTTPSConnection(p.hostname,p.port or 80,timeout=timeout,context=_trust());head={}
        if p.username:head["Proxy-Authorization"]="Basic "+base64.b64encode(f"{urllib.parse.unquote(p.username)}:{urllib.parse.unquote(p.password or '')}".encode()).decode()
        c.set_tunnel(u.hostname,u.port or 443,head);return c
    def give(self,key,c):
        with self.lock:
            rows=self.free.setdefault(key,[])
            if len(rows)<SPARE:rows.append((c,time.monotonic()));return
        c.close()
    def close(self):
        with self.lock:rows=[c for v in self.free.values() for c,_ in v];self.free={}
        for c in rows:c.close()
def _readable(sock):
    try:return bool(select.select([sock],[],[],0)[0])
    except (OSError,ValueError):return True
_open=_Connections()

def _request(method,url,u,params,headers,body,timeout,cap):
    if params:url+=("&" if u.query else "?")+urllib.parse.urlencode(params)
    v=urllib.parse.urlsplit(url);path=(v.path or "/")+("?"+v.query if v.query else "");head={"User-Agent":"reverseforge",**(headers or {})}
    if body and not any(k.lower()=="content-type" for k in head):head["Content-Type"]="application/octet-stream"
    try:
        while True:
            key,c,used=_open.take(u,timeout);keep=False
            try:
                c.request(method,path,body=body,headers=head);f=c.getresponse();data=f.read(cap+1);length=f.headers.get("Content-Length")
                if len(data)>cap:raise ValueError("The answer is larger than allowed")
                if length and length.isdigit() and method!="HEAD" and len(data)<int(length):raise Unreachable("The answer was cut off")
                keep=f.isclosed() and not f.will_close;return Answer(f.status,f.headers,data)
            except (http.client.BadStatusLine,ConnectionError):
                # The other side ended a connection at rest at this moment. Only a request that changes nothing goes out a second time.
                if not used or method not in ("GET","HEAD"):raise
            finally:_open.give(key,c) if keep else c.close()
    except (Unreachable,ValueError):raise
    except Exception as e:raise Unreachable("The service could not be reached: "+type(e).__name__) from None
