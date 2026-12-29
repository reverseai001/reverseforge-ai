"""Small HTTPS client for the few services that the engine talks to with a credential.

It reaches only the listed origins, never follows a redirect, limits the size of an answer, and keeps addresses and
headers out of error messages, because they can contain secrets.
"""
import functools
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request

from . import diagnostics

ORIGINS={"https://www.googleapis.com","https://oauth2.googleapis.com","https://generativelanguage.googleapis.com","https://api.nexusmods.com","https://api.github.com","https://api.curseforge.com","https://api.mod.io","https://api.steampowered.com"}
CAP=16*1024*1024

class Unreachable(OSError):"""No complete answer arrived. It is unknown whether the request had an effect."""

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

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
def _request(method,url,u,params,headers,body,timeout,cap):
    if params:url+=("&" if u.query else "?")+urllib.parse.urlencode(params)
    r=urllib.request.Request(url,data=body,method=method,headers={"User-Agent":"reverseforge",**(headers or {})})
    try:
        try:f=urllib.request.build_opener(_NoRedirect,urllib.request.HTTPSHandler(context=_trust())).open(r,timeout=timeout)
        except urllib.error.HTTPError as e:f=e
        with f:
            data=f.read(cap+1);length=f.headers.get("Content-Length")
            if len(data)>cap:raise ValueError("The answer is larger than allowed")
            if length and length.isdigit() and method!="HEAD" and len(data)<int(length):raise Unreachable("The answer was cut off")
            return Answer(f.status if hasattr(f,"status") else f.code,f.headers,data)
    except (Unreachable,ValueError):raise
    except Exception as e:raise Unreachable("The service could not be reached: "+type(e).__name__) from None
