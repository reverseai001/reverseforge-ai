"""The files of a found mod, their download where the site allows it, and the library of mods of a project.

Only the official ways of each site are used: a public file address, or one that the site gives to the saved key of the person. Where a
site or an author wants the browser or its own program, this says so and opens the page; the person can add the file afterwards.
A download is checked against the size and the hash that the site tells, recorded with its origin, and never run, unpacked or installed.
"""
import hashlib
import json
import re
import shutil
import time
import uuid
import zipfile
import zlib
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import quote,urljoin,urlsplit
from urllib.request import HTTPSHandler,Request,build_opener
from . import artifacts,credentials,diagnostics,filecare,mod_scout as ms,modsearch,net
from .artifacts import _inside,_load,_root,_write
from .evidence import is_link,load_object
from .largefiles import stream_hash
from .moves import Runner
from .projects import _lock

MIB=1024*1024
LIBRARY="private/mods/library.json"
MOST_FILES=60;MOST_MODS=2000;MOST_HISTORY=500;LARGEST=8*1024**3;SPARE=512*MIB
# Where a download may start, and where the site may send it. A name with a dot in front means all below it.
HOSTS={"modrinth":("cdn.modrinth.com",),"thunderstore":("thunderstore.io",".thunderstore.io"),"github":("github.com",".githubusercontent.com"),"gamebanana":("gamebanana.com",".gamebanana.com"),
    "curseforge":("edge.forgecdn.net","mediafilez.forgecdn.net"),"modio":("mod.io",".mod.io",".modapi.io",".modcdn.io"),"nexus":(".nexusmods.com",".nexus-cdn.com")}
HASHES={"sha512":128,"sha256":64,"sha1":40,"md5":32}  # the strongest one that the site tells is compared
_W=r"[A-Za-z0-9_.-]{1,100}"

def _mod(provider,url,ident=None,game=None):
    """What the address of the page names. Parts that go into a request are checked here."""
    ms._safe_url(url);u=urlsplit(url);host=u.hostname.removeprefix("www.");p=[x for x in u.path.split("/") if x];fail=ValueError("Use the page of a mod on a known site")
    if provider not in modsearch.SOURCES or host!=ms.SOURCES[provider].split("/")[0]:raise fail
    name=lambda x:bool(re.fullmatch(_W,x)) and x not in (".","..")
    if provider=="modrinth" and len(p)>=2 and name(p[1]):return {"key":p[1]}
    if provider=="thunderstore" and len(p)==5 and p[0]=="c" and p[2]=="p" and all(map(name,p[1:])):return {"game":p[1],"path":f"{p[3]}/{p[4]}","key":f"{p[3]}-{p[4]}"}
    if provider=="github" and len(p)==2 and all(map(name,p)):return {"key":"/".join(p)}
    if provider=="gamebanana" and len(p)==2 and p[0]=="mods" and p[1].isdigit():return {"key":p[1]}
    if provider=="nexus" and len(p)==3 and p[1]=="mods" and p[2].isdigit() and re.fullmatch(modsearch.GAME["nexus"],p[0]):return {"game":p[0],"key":p[2]}
    if provider=="steam" and u.query:return {"key":u.query[3:]}
    if provider in ("curseforge","modio") and re.fullmatch(r"[1-9]\d{0,11}",str(ident or "")) and (provider=="curseforge" or re.fullmatch(modsearch.GAME["modio"],str(game or ""))):return {"game":game,"key":str(ident)}
    raise fail
def _file(ident,name,url,*,size=None,date=None,version=None,game_versions=(),loaders=(),channel=None,hashes=(),scan=None,needs=()):
    good={k:v.lower() for k,v in dict(hashes).items() if k in HASHES and isinstance(v,str) and re.fullmatch("[0-9a-fA-F]{%d}"%HASHES[k],v)};best=next(([k,good[k]] for k in HASHES if k in good),None)
    return {"id":str(ident),"name":ms._clean(name,200) or "file","url":url if isinstance(url,str) else None,"size":modsearch._int(size),"date":modsearch._time(date),"version":ms._clean(str(version) if version is not None else None,60),"game_versions":modsearch._list(list(game_versions),200)[-40:],"loaders":modsearch._list(list(loaders)),"channel":channel,"hash":best,"scan":scan,"needs":list(needs)[:60]}
def _dicts(v):return [x for x in v if isinstance(x,dict)] if isinstance(v,list) else []

# One site: its files, newest first, and why none can be loaded from here (None if they can)
def _modrinth(m):
    out=[];d=_dicts(ms._get("modrinth",f"/v2/project/{m['key']}/version",{"include_changelog":"false"}))[:MOST_FILES];wanted=list(dict.fromkeys(y["project_id"] for x in d for y in _dicts(x.get("dependencies")) if isinstance(y.get("project_id"),str) and re.fullmatch(r"\w{1,20}",y["project_id"])))[:80]
    names={x["id"]:x for x in _dicts(ms._get("modrinth","/v2/projects",{"ids":json.dumps(wanted)})) if isinstance(x.get("id"),str)} if wanted else {}
    for x in d:
        files=_dicts(x.get("files"));f=next((f for f in files if f.get("primary")),files[0] if files else None)
        if f is None:continue
        needs=[{"kind":ms._clean(y.get("dependency_type"),20),"title":ms._clean(names[y["project_id"]].get("title")),"url":f"https://modrinth.com/mod/{names[y['project_id']].get('slug')}","id":y["project_id"],"provider":"modrinth"} for y in _dicts(x.get("dependencies")) if y.get("project_id") in names]
        out.append(_file(x.get("id"),f.get("filename"),f.get("url"),size=f.get("size"),date=x.get("date_published"),version=x.get("version_number"),game_versions=x.get("game_versions") or [],loaders=x.get("loaders") or [],channel=ms._clean(x.get("version_type"),20),hashes=f.get("hashes") or {},needs=needs))
    return out,None
def _thunderstore(m):
    x=ms._get("thunderstore",f"/api/experimental/package/{m['path']}/",{});v=x["latest"];needs=[]
    for y in v.get("dependencies") or []:
        if t:=re.fullmatch(r"([A-Za-z0-9_]{1,100})-([A-Za-z0-9_]{1,100})-(\d[\d.]{0,30})",str(y)):needs.append({"kind":"required","title":f"{t[2]} {t[3]}","url":f"https://thunderstore.io/c/{m['game']}/p/{t[1]}/{t[2]}/","id":f"{t[1]}-{t[2]}","provider":"thunderstore"})
    n=str(v["version_number"]);return [_file(n,f"{m['key']}-{n}.zip",f"https://thunderstore.io/package/download/{m['path']}/{quote(n)}/",date=v.get("date_created"),version=n,channel="deprecated" if x.get("is_deprecated") is True else "release",needs=needs)],None
def _github(m):
    out=[]
    for x in _dicts(ms._get("github",f"/repos/{m['key']}/releases",{"per_page":15})):
        for a in _dicts(x.get("assets")):
            out.append(_file(a.get("id"),a.get("name"),a.get("browser_download_url"),size=a.get("size"),date=x.get("published_at"),version=x.get("tag_name"),channel="prerelease" if x.get("prerelease") else "release",hashes=[str(a.get("digest")).split(":",1)] if ":" in str(a.get("digest")) else []))
    return out[:MOST_FILES],None
def _gamebanana(m):
    d=ms._get("gamebanana",f"/apiv11/Mod/{m['key']}/DownloadPage",{});out=[]
    if d.get("_bIsTrashed") or d.get("_bIsWithheld"):return [],"withdrawn"
    for x in _dicts(d.get("_aFiles")):
        # The site's own checks of the file, in its words: ok/clean, or something else that the person should see.
        said=[str(x.get(k) or "unknown")[:30] for k in ("_sAnalysisResult","_sAvResult")];out.append(_file(x.get("_idRow"),x.get("_sFile"),x.get("_sDownloadUrl"),size=x.get("_nFilesize"),date=x.get("_tsDateAdded"),version=x.get("_sVersion"),hashes={"md5":x.get("_sMd5Checksum")},scan="clean" if said==["ok","clean"] else "pending" if "unknown" in said or x.get("_sAvState")!="done" else "warned"))
    return sorted(out,key=lambda f:-(f["date"] or 0))[:MOST_FILES],None
def _curseforge(m):
    d=modsearch._keyed("curseforge",f"/v1/mods/{m['key']}/files",{"pageSize":50});out=[]
    for x in _dicts(d.get("data")):
        if x.get("isAvailable") is False:continue
        said=[v for v in x.get("gameVersions") or [] if isinstance(v,str)];known={v.casefold() for v in modsearch._CF_LOADER.values()}
        out.append(_file(x.get("id"),x.get("fileName"),x.get("downloadUrl"),size=x.get("fileLength"),date=x.get("fileDate"),version=x.get("displayName"),game_versions=[v for v in said if re.match(r"\d",v)],loaders=[v.lower() for v in said if v.casefold() in known],channel={1:"release",2:"beta",3:"alpha"}.get(x.get("releaseType")),hashes={{1:"sha1",2:"md5"}.get(h.get("algo")):h.get("value") for h in _dicts(x.get("hashes"))}))
    return out,"author" if out and not any(f["url"] for f in out) else None
def _modio(m):
    d=modsearch._keyed("modio",f"/v1/games/{m['game']}/mods/{m['key']}/files",{"_limit":50,"_sort":"-date_added"});out=[]
    for x in _dicts(d.get("data")):
        scan={0:"pending",1:"clean" if x.get("virus_positive")==0 else "warned"}.get(x.get("virus_status"),"pending");out.append(_file(x.get("id"),x.get("filename"),(x.get("download") or {}).get("binary_url"),size=x.get("filesize"),date=x.get("date_added"),version=x.get("version"),hashes={"md5":(x.get("filehash") or {}).get("md5")},scan=scan))
    return out,"author" if out and not any(f["url"] for f in out) else None
def _nexus_ask(path):
    k=credentials.saved("nexus")
    if not k:raise modsearch.NeedsKey("nexus") if "nexus" in modsearch.KEYED else ValueError("A key for Nexus Mods is needed. Save it under integrations")
    return ms._get("nexus",path,{},{"apikey":k,"Application-Name":"ReverseForge","Application-Version":"1"})
_NEXUS_ID="query($ids:[CompositeDomainWithIdInput!]!){legacyModsByDomain(ids:$ids){nodes{gameId}}}";_NEXUS_FILES="query($mod:ID!,$game:ID!){modFiles(modId:$mod,gameId:$game){fileId name version category date sizeInBytes uri scannedV2}}"
def _nexus_open(m):
    """The same list without a key, from the public questions. A file still comes only from its page."""
    d=modsearch._post(_NEXUS_ID,{"ids":[{"gameDomain":m["game"],"modId":int(m["key"])}]});game=next((x.get("gameId") for x in _dicts((d.get("legacyModsByDomain") or {}).get("nodes"))),None);out=[]
    if game is None:raise ValueError("The site no longer has this mod")
    for x in _dicts(modsearch._post(_NEXUS_FILES,{"mod":m["key"],"game":str(game)}).get("modFiles")):
        kind=str(x.get("category") or "").upper();size=x.get("sizeInBytes")
        if kind not in ("ARCHIVED","REMOVED","DELETED"):out.append(_file(x.get("fileId"),x["uri"] if "/" not in str(x.get("uri") or "/") else x.get("name"),None,size=int(size) if str(size).isdigit() else None,date=x.get("date"),version=x.get("version"),channel={"MAIN":"release","OLD_VERSION":"old"}.get(kind,kind.lower() or None),scan="warned" if x.get("scannedV2")=="QUARANTINED" else "clean" if str(x.get("scannedV2")).endswith("VERIFIED") else "pending"))
    return sorted(out,key=lambda f:(f["channel"]!="release",-(f["date"] or 0)))[:MOST_FILES]
def _nexus(m):
    if not credentials.saved("nexus"):return _nexus_open(m),"key"
    out=[]
    for x in _dicts(_nexus_ask(f"/v1/games/{m['game']}/mods/{m['key']}/files.json").get("files")):
        kind=str(x.get("category_name") or "").upper()
        if kind in ("ARCHIVED","REMOVED","DELETED"):continue
        size=x.get("size_in_bytes");out.append(_file(x.get("file_id"),x.get("file_name"),None,size=size,date=x.get("uploaded_timestamp"),version=x.get("version"),channel={"MAIN":"release","OLD_VERSION":"old"}.get(kind,kind.lower() or None)))
    # Nexus gives an address for a file only to premium members; the others use the button on its page.
    return sorted(out,key=lambda f:(f["channel"]!="release",-(f["date"] or 0)))[:MOST_FILES],None if out and credentials.probe("nexus").get("premium") is True else "premium"
def _steam(m):return [],"steam"
_ASK={"modrinth":_modrinth,"thunderstore":_thunderstore,"github":_github,"gamebanana":_gamebanana,"curseforge":_curseforge,"modio":_modio,"nexus":_nexus,"steam":_steam}

def _look(provider,url,ident,game):
    m=_mod(provider,url,ident,game)
    try:out,why=_ASK[provider](m)
    except (KeyError,TypeError,AttributeError):raise ValueError("Unexpected answer from the site") from None
    return m,[f for f in out if re.fullmatch(r"[A-Za-z0-9_.+-]{1,100}",f["id"])],why
def files(provider,url,ident=None,game=None):
    """The files of one mod. why: none can be loaded from here, because of key, premium, author, steam or withdrawn. No address of a file is told."""
    _,rows,why=_look(provider,url,ident,game)
    return {"provider":provider,"page":url,"why":why,"files":[{**{k:v for k,v in f.items() if k not in ("url","hash")},"checked":f["hash"][0] if f["hash"] else None,"direct":why is None and (provider=="nexus" or _allowed(provider,f["url"]))} for f in rows]}

# ---- the download

def _allowed(provider,url):
    if not isinstance(url,str) or len(url)>4000 or any(ord(c)<33 for c in url):return False
    try:u=urlsplit(url);port=u.port
    except ValueError:return False
    return u.scheme=="https" and not u.username and not u.password and port in (None,443) and any(u.hostname==h or h[0]=="." and (u.hostname or "").endswith(h) for h in HOSTS.get(provider,()))
def _open(provider,url):
    """The file itself, after at most four steps that the site makes. No key is sent, and each step must stay with the site."""
    for _ in range(5):
        if not _allowed(provider,url):raise ValueError("The site sends this file from an unknown address. Use its page")
        try:return build_opener(ms._NoRedirect(),HTTPSHandler(context=net._trust())).open(Request(quote(url,safe="%/:=&?~#+!$,;'@()*[]"),headers={"User-Agent":"reverseforge"}),timeout=60)
        except HTTPError as e:
            if e.code not in (301,302,303,307,308):raise ValueError(f"HTTP {e.code} for this file") from None
            url=urljoin(url,e.headers.get("Location") or "")
        except (URLError,TimeoutError):raise ValueError("Network unavailable or timed out") from None
    raise ValueError("The site sends this file in circles")

class Downloads(Runner):
    PART="workshop";BUSY="Another download or installation is running. Wait for it, or stop it first"
    def start(self,root,project,mod,file):
        """mod: provider, url, id, game and title as the search told them. file: an id from files()."""
        root=_root(root);m,rows,why=_look(mod["provider"],mod["url"],mod.get("id"),mod.get("game"));f=next((f for f in rows if f["id"]==file),None)
        if f is None:raise ValueError("The site no longer lists this file. Look again")
        if why or mod["provider"]!="nexus" and not _allowed(mod["provider"],f["url"]):raise ValueError("This file can only be loaded on its page")
        size=f["size"]
        if size and size>LARGEST:raise ValueError("The file is larger than 8 GiB")
        if shutil.disk_usage(root).free<(size or 0)+SPARE:raise ValueError("Not enough free disk space for this file")
        def work(tell):
            url=f["url"]
            if mod["provider"]=="nexus":
                links=_nexus_ask(f"/v1/games/{m['game']}/mods/{m['key']}/files/{f['id']}/download_link.json");url=next((x.get("URI") for x in _dicts(links)),None)
            part=_inside(root,f"private/partial/mod-{uuid.uuid4().hex}.part")[1];artifacts._make(root,part.parent);h=hashlib.new(f["hash"][0]) if f["hash"] else None;n=0
            try:
                with diagnostics.web(urlsplit(url or "").hostname or "?") as seen,_open(mod["provider"],url) as r,part.open("xb") as out:
                    told=r.headers.get("Content-Length");total=size or (int(told) if told and told.isdigit() else None);tell(bytes_total=total)
                    if (total or 0)>LARGEST:raise ValueError("The file is larger than 8 GiB")
                    while b:=r.read(256*1024):
                        if self.end.is_set():return {"state":"stopped"}
                        n+=len(b)
                        if n>(total or LARGEST):raise ValueError("The file is larger than the site says")
                        if not total and shutil.disk_usage(root).free<SPARE:raise ValueError("Not enough free disk space for this file")
                        out.write(b);h and h.update(b);self._count(n)
                    seen["bytes"]=n
                if total and n!=total:raise ValueError("The download was cut off. Try again")
                if h and h.hexdigest()!=f["hash"][1]:raise ValueError("The file does not have the checksum that the site tells. It was not kept")
                a=artifacts.take(root,part,f["name"],authorized=True,origin=f"Downloaded from {mod['url']}"[:300])
            finally:part.unlink(missing_ok=True)
            _record(root,mod,f,a,"downloaded",f["hash"][0] if h else None);return {"file":a["id"],"path":a["path"],"bytes_done":n,"bytes_total":n,"checked":f["hash"][0] if h else None}
        return self._start("download",work,project=project,mod=f"{mod['provider']}:{m['key']}",title=ms._clean(mod.get("title")) or m["key"],name=f["name"],bytes_total=size,bytes_done=0)
    # A copy can be large, so it runs here too.
    def export(self,root,project,folder,with_files):
        return self._start("export",lambda tell:export(root,folder,authorized=True,with_files=with_files,stop=self.end.is_set),project=project,bytes_total=None,bytes_done=0)
    def bring_in(self,root,project,path):
        _copy(Path(path));return self._start("import",lambda tell:bring_in(root,path,authorized=True,stop=self.end.is_set),project=project,bytes_total=None,bytes_done=0)

# ---- the library of a project

def _read(root):
    p=_inside(root,LIBRARY)[1]
    if not p.exists():return {"schema_version":1,"mods":[],"history":[]}
    d=load_object(p,16*MIB)
    if d.get("schema_version")!=1 or not isinstance(d.get("mods"),list) or not isinstance(d.get("history"),list):raise ValueError("The library of mods is damaged. A copy of the project folder can bring it back")
    return d
def _change(root,f):
    root=_root(root);artifacts._make(root,(root/LIBRARY).parent)
    with _lock(root):d=f(_read(root));d["history"]=d["history"][-MOST_HISTORY:];_write(root,root/LIBRARY,d);return d
def _event(d,what,m,detail=None):d["history"].append({"at":int(time.time()),"what":what,"mod":m["key"],"title":m["title"],"detail":detail})
def _put(d,mod,m):
    key=f"{mod['provider']}:{m['key']}";row=next((x for x in d["mods"] if x["key"]==key),None)
    if row is None:
        if len(d["mods"])>=MOST_MODS:raise ValueError("The library has too many mods")
        row={"key":key,"provider":mod["provider"],"id":str(mod.get("id") or m["key"])[:120],"title":ms._clean(mod.get("title")) or m["key"],"url":mod["url"],"game":str(mod["game"])[:120] if mod.get("game") else None,"note":"","added":int(time.time()),"files":[]};d["mods"].append(row)
    return row
def _record(root,mod,f,a,what,checked):
    m=_mod(mod["provider"],mod["url"],mod.get("id"),mod.get("game"))
    def change(d):
        row=_put(d,mod,m);row["files"]=[x for x in row["files"] if x["artifact"]!=a["id"]]+[{"artifact":a["id"],"name":f["name"],"size":a["size"],"version":f["version"],"date":f["date"],"site_file":f["id"],"checked":checked,"at":int(time.time())}];_event(d,what,row,f["name"]);return d
    return _change(root,change)
def attach(root,mod,path):
    """A file that the person loaded in the browser joins the library. It is compared with what the site tells, if the site tells anything."""
    root=_root(root);path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a regular file, not a link")
    _mod(mod["provider"],mod["url"],mod.get("id"),mod.get("game"));rows=[]
    try:rows=_look(mod["provider"],mod["url"],mod.get("id"),mod.get("game"))[1]
    except (ValueError,OSError):pass  # without the site, the file is only recorded
    size=path.stat().st_size;same=[f for f in rows if f["size"]==size];hit=None;checked=None
    for f in same:
        if f["hash"]:
            with path.open("rb") as s:got=hashlib.file_digest(s,f["hash"][0]).hexdigest()
            if got==f["hash"][1]:hit,checked=f,f["hash"][0];break
        elif f["name"].casefold()==path.name.casefold():hit=f;break
    a=artifacts.bring(root,path,authorized=True,origin=f"Loaded by the user from {mod['url']}"[:300])
    _record(root,mod,hit or _file("own",path.name,None),a,"attached",checked);return {"file":a["id"],"matched":hit is not None,"checked":checked}
def listing(root):
    """The library, with what is really here."""
    root=_root(root);d=_read(root);items={r["id"]:r for r in _load(root)["items"]}
    def there(i):return i in items and _inside(root,items[i]["path"])[1].is_file()
    return {"mods":[{**m,"files":[{**f,"here":there(f["artifact"]),"stored":bool(i:=items.get(f["artifact"])) and bool(i["stored"])} for f in m["files"]][::-1]} for m in sorted(d["mods"],key=lambda m:m["title"].casefold())],"history":d["history"][::-1][:100]}
def note(root,key,text):
    def change(d):next(m for m in d["mods"] if m["key"]==key)["note"]=text;return d
    if not any(m["key"]==key for m in _read(_root(root))["mods"]):raise ValueError("This mod is not in the library")
    _change(root,change)
def forget(root,key):
    """Take a mod off the list. Its files stay in the project; they are removed on the page of the files, with an own question."""
    row=next((m for m in _read(_root(root))["mods"] if m["key"]==key),None)
    if row is None:raise ValueError("This mod is not in the library")
    def change(d):d["mods"]=[m for m in d["mods"] if m["key"]!=key];_event(d,"forgotten",row);return d
    _change(root,change);return {"files":len(row["files"])}
def updates(root,keys=None):
    """Ask the sites for newer files of the mods in the library. Nothing is loaded. A newer date says nothing about the game."""
    out=[]
    for m in _read(_root(root))["mods"][:200]:
        if keys and m["key"] not in keys:continue
        r={"key":m["key"],"state":"unknown","newest":None};last=max(m["files"],key=lambda f:(f["date"] or 0,f["at"]),default=None)
        try:
            _,rows,why=_look(m["provider"],m["url"],m["id"],m["game"]);rows=[f for f in rows if f["channel"] in (None,"release")] or rows
            if rows:
                new=max(rows,key=lambda f:f["date"] or 0);r["newest"]={k:new[k] for k in ("id","name","version","date")}
                if last and last["site_file"]!="own":r["state"]="current" if new["id"]==last["site_file"] or (new["date"] or 0)<=(last["date"] or 0) else "newer"
            elif why:r["state"]=why
        except (ValueError,OSError) as e:r.update(state="failed",reason=str(e)[:200])
        out.append(r)
    return {"mods":out}

# ---- a copy of the library for another project or a backup

def export(root,folder,*,authorized,with_files=True,stop=lambda:False):
    """One ZIP with the list and, if wanted, the files, in a folder of the person. Nothing is replaced. The files belong to their authors: it is a copy for the person."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);folder=Path(folder)
    if is_link(folder) or not folder.is_dir():raise ValueError("Expected a real directory")
    d=_read(root);items={r["id"]:r for r in _load(root)["items"]};want={}
    for m in d["mods"]:
        for f in m["files"]:
            i=items.get(f["artifact"])
            if with_files and i and _inside(root,i["path"])[1].is_file():want[i["sha256"]]=i
    size=sum(i["size"] for i in want.values())
    if shutil.disk_usage(folder).free<size+SPARE:raise ValueError("Not enough free disk space for this copy")
    name=f"mods-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.zip";tmp=folder/f".{name}.part"
    sheet={"schema_version":1,"kind":"mod-library","mods":[{**m,"files":[{**f,"sha256":items[f["artifact"]]["sha256"] if f["artifact"] in items else None} for f in m["files"]]} for m in d["mods"]]}
    try:
        with zipfile.ZipFile(tmp,"x",zipfile.ZIP_STORED) as z:
            z.writestr("library.json",json.dumps(sheet,ensure_ascii=False,indent=1))
            for h,i in want.items():
                if stop():return {"state":"stopped"}
                p=_inside(root,i["path"])[1]
                if stream_hash(p)["sha256"]!=h:raise ValueError(f"{i['id']} is missing or changed; record it again")
                z.write(p,"files/"+h)
        if (folder/name).exists():raise ValueError("A file with this name exists")
        tmp.rename(folder/name)
    finally:tmp.unlink(missing_ok=True)
    _change(root,lambda d:(d["history"].append({"at":int(time.time()),"what":"exported","mod":None,"title":name,"detail":None}),d)[1]);return {"path":str(folder/name),"mods":len(sheet["mods"]),"files":len(want),"bytes":(folder/name).stat().st_size}
def _copy(path):
    """The files of such a copy and their size. Any other file is refused with its name and the reason, before anything is read out of it."""
    from . import modcheck
    name=path.name[-200:]
    if b:=modcheck.broken(path):raise ValueError(f"{name} is not a copy of a mod library ({b['reason']}): {modcheck.WHY[b['reason']]}. Nothing was added")
    rows,total=ms.members(path);names={r["name"]:r["declared_bytes"] for r in rows}
    if "library.json" not in names:raise ValueError(f"{name} is not a copy of a mod library (no_list): it is a ZIP, but the file library.json is not in it. Nothing was added")
    return names,total
def bring_in(root,path,*,authorized,stop=lambda:False):
    """Read such a copy into this project. What is already here stays as it is. Every file must have the hash that the list names."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);path=Path(path);names,total=_copy(path);bad=ValueError(f"The copy of the mod library in {path.name[-200:]} is damaged or was changed. Nothing was added")
    if names["library.json"]>16*MIB or any(n!="library.json" and not re.fullmatch("files/[0-9a-f]{64}",n) for n in names):raise bad
    if shutil.disk_usage(root).free<total+SPARE:raise ValueError("Not enough free disk space for the copy")
    with zipfile.ZipFile(path) as z:
        try:
            sheet=json.loads(z.read("library.json"))
            if sheet["kind"]=="mod-library" and type(sheet["schema_version"]) is int and sheet["schema_version"]>1:raise ValueError(f"{path.name[-200:]} was made by a newer Studio (format {sheet['schema_version']}, this one reads 1). Nothing was added")
            if sheet["kind"]!="mod-library" or sheet["schema_version"]!=1 or len(sheet["mods"])>MOST_MODS:raise bad
            mods=[]
            for m in sheet["mods"]:
                who={k:m[k] for k in ("provider","url","id","title","game")};n=_mod(who["provider"],who["url"],who["id"],who["game"])
                if f"{who['provider']}:{n['key']}"!=m["key"] or not isinstance(m["note"],str) or len(m["files"])>1000:raise bad
                fs=[(_file(f["site_file"],f["name"],None,size=f["size"],date=f["date"],version=f["version"]),f["sha256"],f["checked"] if f["checked"] in HASHES else None) for f in m["files"]]
                if any(h is not None and not re.fullmatch("[0-9a-f]{64}",h) for _,h,_ in fs):raise bad
                mods.append((who,n,m["note"][:2000],fs))
        except (KeyError,TypeError,AttributeError,json.JSONDecodeError,UnicodeDecodeError,zipfile.BadZipFile):raise bad from None
        # Every file is read before the first one goes in, so that a damaged copy leaves the project as it was.
        for h in dict.fromkeys(h for _,_,_,fs in mods for _,h,_ in fs if h and "files/"+h in names):
            if stop():return {"state":"stopped"}
            try:
                with z.open("files/"+h) as s:
                    if hashlib.file_digest(s,"sha256").hexdigest()!=h:raise bad
            except (zipfile.BadZipFile,zlib.error,EOFError):raise bad from None
        have={r["sha256"]:r for r in _load(root)["items"]};got={};added=0
        for _,_,_,fs in mods:
            for f,h,_ in fs:
                if stop():return {"state":"stopped"}
                if h is None or h in got or "files/"+h not in names:continue
                part=_inside(root,f"private/partial/mod-{uuid.uuid4().hex}.part")[1];artifacts._make(root,part.parent)
                try:
                    with z.open("files/"+h) as s,part.open("xb") as o:shutil.copyfileobj(s,o,MIB)
                    if stream_hash(part)["sha256"]!=h:raise bad
                    got[h]=artifacts.take(root,part,f["name"],authorized=True,origin="From a copy of a mod library: "+path.name[-200:]);added+=got[h]["status"]=="added"
                except zipfile.BadZipFile:raise bad from None
                finally:part.unlink(missing_ok=True)
    def change(d):
        for who,n,text,fs in mods:
            row=_put(d,who,n);row["note"]=row["note"] or text;known={f["artifact"] for f in row["files"]}
            for f,h,checked in fs:
                a=got.get(h) or ({"id":have[h]["id"],"size":have[h]["size"]} if h in have else None)
                if a and a["id"] not in known:row["files"].append({"artifact":a["id"],"name":f["name"],"size":a["size"],"version":f["version"],"date":f["date"],"site_file":f["id"],"checked":checked,"at":int(time.time())})
        d["history"].append({"at":int(time.time()),"what":"imported","mod":None,"title":path.name[-120:],"detail":None});return d
    _change(root,change);return {"mods":len(mods),"files":added}
