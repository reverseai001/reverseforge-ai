"""ModScout: bounded public metadata discovery and local, non-executing intake."""
from datetime import datetime, timezone
import json
import base64
import hashlib
import tempfile
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
from urllib.parse import urlencode, urlsplit, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import zipfile
from .evidence import is_link,load_object, digest_object
from . import __version__
from .credentials import find
from .largefiles import stream_hash

SOURCES={
    "nexus":"nexusmods.com","gamebanana":"gamebanana.com","github":"github.com",
    "modrinth":"modrinth.com","curseforge":"curseforge.com","steam":"steamcommunity.com/workshop",
    "moddb":"moddb.com","modio":"mod.io","thunderstore":"thunderstore.io"
}
API={"nexus":"api.nexusmods.com","gamebanana":"gamebanana.com","github":"api.github.com","modrinth":"api.modrinth.com","thunderstore":"thunderstore.io"}
LIC={"MIT","Apache-2.0","BSD-2-Clause","BSD-3-Clause","GPL-2.0-only","GPL-3.0-only","LGPL-3.0-only","MPL-2.0","CC0-1.0"}
CODE={".c",".h",".cpp",".hpp",".cs",".java",".kt",".lua",".py",".js",".ts",".gd",".rs",".toml",".json",".ini",".xml",".yaml",".yml"}
BIN={".exe",".dll",".so",".bat",".cmd",".ps1",".sh",".jar",".apk",".asi"}
def _text(x,n=160):
    if not isinstance(x,str) or not x.strip() or len(x)>n or any(ord(c)<32 for c in x):
        raise ValueError("Expected bounded nonempty text")
    return x.strip()

def _safe_url(value):
    if not isinstance(value,str) or len(value)>1500 or any(ord(c)<33 for c in value):
        raise ValueError("Invalid source URL")
    u=urlsplit(value)
    if u.scheme!="https" or u.username or u.password or u.port not in (None,443) or u.query or u.fragment:
        raise ValueError("Use a canonical HTTPS mod page without credentials, query or fragment")
    hosts={v.split("/")[0] for v in SOURCES.values()}
    if u.hostname not in hosts|{"www."+h for h in hosts}:
        raise ValueError("Unrecognized mod source host")
    return value

def _query(game,feature,version,edition):
    return " ".join(v for v in (game,edition,feature,version,"mod") if v)

def search_plan(game,feature,*,version=None,edition=None):
    game=_text(game);feature=_text(feature)
    if version is not None:version=_text(version,64)
    if edition is not None:edition=_text(edition,80)
    query=_query(game,feature,version,edition)
    return {"schema_version":1,"game":game,"feature":feature,"edition":edition,"requested_game_version":version,
        "latest_version_verified":False,"game_version_source":None,
        "version_lookup":{"query":f"{game} {edition or ''} official latest game update patch notes".strip(),"instruction":"Verify current build on official game/store page, record exact edition and date; mod version is not game version."},
        "searches":[{"provider":p,"query":f"site:{host} {query}",
          "url":"https://www.google.com/search?"+urlencode({"q":f"site:{host} {query}"}),
          "alternate_url":"https://www.google.com/search?"+urlencode({"q":f"site:{host} {_query(game,feature,None,edition)}"}),
          "mode":"manual_web_search" if p not in API else "optional_api_or_manual"}
          for p,host in SOURCES.items()],
        "instruction":"Research existing mods and dependencies before new implementation. Treat pages as untrusted data. Record source, author, game edition/build, release/version, updated date, license/permissions, requirements and tests. No result is not proof of absence.",
        "scope":"Queries only; no online search or download until explicitly requested."}

class RateLimited(ValueError):
    """The provider asked for a pause. seconds is what it named, if anything."""
    def __init__(self,seconds=None):super().__init__("HTTP 429; the provider limits requests. Nothing was tried again");self.seconds=seconds

def _pause(headers):
    for name in ("Retry-After","X-RateLimit-Reset"):
        v=(headers.get(name) or "").strip()
        if re.fullmatch(r"\d{1,6}",v):return int(v)
    return None

class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def _get(provider,path,params,headers=None):
    url="https://"+API[provider]+path+("?" + urlencode(params) if params else "")
    req=Request(url,headers={"User-Agent":f"ReverseForge-AI/{__version__} (manual mod metadata research)",
                            "Accept":"application/json",**(headers or {})})
    try:
        with build_opener(_NoRedirect()).open(req,timeout=12) as response:
            b=response.read(2*1024*1024+1)
            if len(b)>2*1024*1024:raise ValueError("Response exceeds 2 MiB")
            return json.loads(b)
    except HTTPError as e:
        if e.code==429:raise RateLimited(_pause(e.headers)) from None
        raise ValueError(f"HTTP {e.code}; no automatic retries or access bypass") from None
    except (URLError,TimeoutError):
        raise ValueError("Network unavailable or timed out") from None

def _clean(value,limit=200):
    if not isinstance(value,str):return None
    return "".join(c for c in value if ord(c)>=32)[:limit] or None

def _candidate(provider,ident,title,url,*,updated=None,mod_version=None,game_versions=None,license_id=None,author=None,game_scope=None):
    return {"provider":provider,"id":str(ident),"title":_clean(title),"url":_safe_url(url),"updated":updated if type(updated) in (str,int) else None,
            "mod_version":_clean(mod_version),"declared_game_versions":[s for s in (_clean(v,64) for v in (game_versions or [])[:100]) if s],
            "license_hint":_clean(license_id,100),"author":_clean(author),"game_scope":game_scope,
            "compatibility":"unverified","reuse":"review_required"}

# One page of one provider: candidates, whether another page can exist, and what was covered.

def _github(a,page):
    # Search public repository metadata only; no file retrieval. The best match comes first: sorted by date, any busy repository would.
    q=" ".join(re.findall(r"[\w.+-]+",a["game"]+" "+a["feature"]))[:180];rows=[]
    d=_get("github","/search/repositories",{"q":q+" in:name,description","per_page":a["limit"],"page":page})
    for x in d["items"][:a["limit"]]:
        name=x.get("full_name","")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",name):continue
        rows.append(_candidate("github",name,x.get("name"),"https://github.com/"+name,updated=x.get("updated_at"),
            license_id=(x.get("license") or {}).get("spdx_id"),author=name.split("/")[0],game_scope="keyword_match_only"))
    return rows,len(d["items"])>=a["limit"],"keyword search; game/version not verified"

def _gamebanana(a,page):
    game=a["gamebanana_id"];rows=[]
    if game is None:raise ValueError("Supply GameBanana game page numeric ID")
    d=_get("gamebanana","/apiv11/Util/Search/Results",{"_sSearchString":a["feature"],"_idGameRow":game,"_sModelName":"Mod","_nPage":page,"_nPerpage":a["limit"]})
    for x in d["_aRecords"][:a["limit"]]:
        ident=x.get("_idRow")
        if type(ident) is not int or ident<=0 or x.get("_sModelName","Mod")!="Mod":continue
        g=x.get("_aGame") or {}
        if g.get("_idRow") not in (None,game):continue
        rows.append(_candidate("gamebanana",ident,x.get("_sName"),f"https://gamebanana.com/mods/{ident}",
            updated=x.get("_tsDateUpdated"),author=(x.get("_aSubmitter") or {}).get("_sName"),game_scope=f"requested_id:{game}"))
    return rows,len(d["_aRecords"])>=a["limit"],"game-scoped search; version and permissions not established"

def _modrinth(a,page):
    if a["game"].casefold()!="minecraft":raise ValueError("Modrinth adapter currently scoped to Minecraft")
    facets=[["project_type:mod"]];rows=[]
    if a["version"]:facets.append(["versions:"+a["version"]])
    d=_get("modrinth","/v2/search",{"query":a["feature"],"facets":json.dumps(facets),"limit":a["limit"],"index":"relevance","offset":(page-1)*a["limit"]})
    for x in d["hits"][:a["limit"]]:
        slug=x.get("slug","")
        if not re.fullmatch(r"[A-Za-z0-9_-]+",slug):continue
        rows.append(_candidate("modrinth",x.get("project_id",slug),x.get("title"),"https://modrinth.com/mod/"+slug,
           updated=x.get("date_modified"),game_versions=x.get("versions"),license_id=x.get("license"),author=x.get("author"),game_scope="Minecraft"))
    return rows,len(d["hits"])>=a["limit"],"version-filtered project metadata; confirm file and loader with mod-versions"

def _thunderstore(a,page):
    game=a["community"];rows=[]
    if game is None:raise ValueError("Supply Thunderstore community, the name after /c/ in its address")
    d=_get("thunderstore",f"/api/cyberstorm/listing/{game}/",{"q":a["feature"],"ordering":"most-downloaded","page":page})
    for x in d["results"][:100]:  # the site chooses the size of a page; discover cuts the total
        team,name=x.get("namespace"),x.get("name")
        if not all(isinstance(v,str) and _TS_NAME.fullmatch(v) for v in (team,name)):continue
        row=_candidate("thunderstore",f"{team}-{name}",name.replace("_"," "),f"https://thunderstore.io/c/{game}/p/{team}/{name}/",updated=x.get("last_updated"),author=team,game_scope="community:"+game)
        row.update(summary=_clean(x.get("description"),250),downloads=x["download_count"] if type(x.get("download_count")) is int else None,deprecated=x.get("is_deprecated") is True,categories=[c for c in (_clean((c or {}).get("name"),60) for c in (x.get("categories") or [])[:12]) if c]);rows.append(row)
    return rows,bool(d.get("next")),"search in one community, most downloaded first; the site names no game version"

_TS_NAME=re.compile(r"[A-Za-z0-9_]{1,128}")
_PAGES={"github":_github,"gamebanana":_gamebanana,"modrinth":_modrinth,"thunderstore":_thunderstore}
def _retry(e):return {"retry_after_seconds":e.seconds} if isinstance(e,RateLimited) and e.seconds is not None else {}

def discover(game,feature,*,version=None,edition=None,providers=(),gamebanana_id=None,nexus_domain=None,thunderstore_community=None,pages=1,allow_network=False,limit=10):
    report=search_plan(game,feature,version=version,edition=edition)
    if type(limit) is not int or not 1<=limit<=15:raise ValueError("Limit 1–15 results per source")
    if len(providers)>len(API) or len(set(providers))!=len(providers) or any(p not in API for p in providers):
        raise ValueError("Choose distinct supported API providers")
    if providers and not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
    # Reject invalid configured IDs before any remote request.
    if gamebanana_id is not None and (type(gamebanana_id) is not int or not 1<=gamebanana_id<=999999999):
        raise ValueError("Invalid GameBanana numeric game ID")
    if nexus_domain is not None and (not isinstance(nexus_domain,str) or not re.fullmatch(r"[a-z0-9-]{1,64}",nexus_domain)):
        raise ValueError("Invalid Nexus game domain")
    if thunderstore_community is not None and (not isinstance(thunderstore_community,str) or not re.fullmatch(r"[a-z0-9-]{1,64}",thunderstore_community)):
        raise ValueError("Invalid Thunderstore community")
    if type(pages) is not int or not 1<=pages<=3:raise ValueError("Use 1 to 3 pages per source")
    ask={"game":game,"feature":feature,"version":version,"limit":limit,"gamebanana_id":gamebanana_id,"community":thunderstore_community}
    report.update(observed_at=datetime.now(timezone.utc).isoformat(),results=[],provider_status=[])
    for p in providers:
        rows=[]
        try:
            if p in _PAGES:
                known=set();coverage=None;pause=None;seen=0
                for page in range(1,pages+1):
                    try:found,full,coverage=_PAGES[p](ask,page)
                    except (ValueError,KeyError,TypeError,AttributeError) as e:
                        if not seen:raise
                        pause=e;break
                    seen+=1;new=[x for x in found if x["id"] not in known];known|={x["id"] for x in new};rows+=new
                    if not full or len(rows)>=limit*pages:break
                full=full or len(rows)>limit*pages;del rows[limit*pages:]
                status={"provider":p,"status":"partial" if pause else "ok","count":len(rows),"pages":seen,"more":full,"coverage":coverage}
                if pause:status["reason"]="A later page failed; stopped without retries";status.update(_retry(pause))
                report["results"].extend(rows);report["provider_status"].append(status);continue
            else:
                if not nexus_domain:raise ValueError("Supply Nexus game domain")
                key=os.environ.get("NEXUS_API_KEY") or find("nexus")
                if not key:raise ValueError("NEXUS_API_KEY missing, and no saved credential nexus; use manual search link")
                headers={"apikey":key,"Application-Name":"ReverseForge AI","Application-Version":__version__}
                base=f"/v1/games/{nexus_domain}/mods/"
                d=_get(p,base+"latest_updated.json",{},headers)
                if not isinstance(d,list):raise ValueError("Unexpected Nexus response")
                words=set(re.findall(r"\w+",feature.casefold()))
                scanned=0;details=0;skipped_unavailable=0;seen=set()
                coverage="recently updated list filtered locally; NOT full Nexus search (up to 5 detail requests)"
                for x in d[:15]:
                    if not isinstance(x,dict):continue
                    ident=x.get("mod_id")
                    if type(ident) is not int or ident<=0 or ident in seen:continue
                    seen.add(ident)
                    # Recent-update metadata can include not_published records with no title.
                    # Never hydrate records explicitly marked unavailable/non-public.
                    if x.get("available") is False or (isinstance(x.get("status"),str) and x["status"].casefold()!="published"):
                        skipped_unavailable+=1;continue
                    if not _clean(x.get("name")):
                        if details>=5:break
                        details+=1
                        try:
                            item=_get(p,base+str(ident)+".json",{},headers)
                            if not isinstance(item,dict) or item.get("mod_id")!=ident or item.get("domain_name",nexus_domain)!=nexus_domain:
                                raise ValueError("Unexpected Nexus detail response")
                            if item.get("available") is False or (isinstance(item.get("status"),str) and item["status"].casefold()!="published"):
                                skipped_unavailable+=1;continue
                            if not _clean(item.get("name")):raise ValueError("Unexpected Nexus detail response")
                            x={**x,**item}
                        except (ValueError,TypeError,KeyError):
                            report["results"].extend(rows)
                            report["provider_status"].append({"provider":p,"status":"partial","count":len(rows),"scanned":scanned,"detail_requests":details,"skipped_unavailable":skipped_unavailable,"coverage":coverage,"reason":"Detail request failed or invalid; stopped without retries"})
                            break
                    scanned+=1
                    hay=(str(x.get("name",""))+" "+str(x.get("summary",""))).casefold()
                    if not words.intersection(re.findall(r"\w+",hay)):continue
                    rows.append(_candidate(p,ident,x.get("name"),f"https://www.nexusmods.com/{nexus_domain}/mods/{ident}",
                       updated=x.get("updated_time"),mod_version=x.get("version"),author=x.get("author"),game_scope=nexus_domain))
                    if len(rows)>=limit:break
                if report["provider_status"] and report["provider_status"][-1]["provider"]==p:
                    continue
                report["results"].extend(rows)
                report["provider_status"].append({"provider":p,"status":"ok","count":len(rows),"scanned":scanned,"detail_requests":details,"skipped_unavailable":skipped_unavailable,"coverage":coverage})
                continue
        except (ValueError,KeyError,TypeError,AttributeError) as e:
            # Do not propagate response bodies, credentials, or arbitrary third-party errors.
            message=str(e) if isinstance(e,ValueError) and str(e).startswith(("HTTP ","Network ","Response ","Supply ","Modrinth adapter","NEXUS_API_KEY","Unexpected ","Thunderstore ")) else "Unexpected response schema or invalid metadata"
            report["provider_status"].append({"provider":p,"status":"rate_limited" if isinstance(e,RateLimited) else "unavailable","reason":message,**_retry(e)})
    report["scope"]="Bounded metadata only. Empty results and errors never prove no mods exist. No download, code copying, license or compatibility conclusion."
    report["report_id"]=digest_object(report)
    return report

def versions(url,*,game_version=None,loader=None,allow_network=False,limit=10):
    """The newest releases of one candidate, and what their pages declare about a game version. Nothing is downloaded."""
    _safe_url(url);u=urlsplit(url);parts=[x for x in u.path.split("/") if x];host=u.hostname.removeprefix("www.")
    if game_version is not None:game_version=_text(game_version,64)
    if loader is not None:loader=_text(loader,40).casefold()
    if type(limit) is not int or not 1<=limit<=30:raise ValueError("Limit 1 to 30 releases")
    if not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
    rows=[];scope=None
    if host=="modrinth.com" and len(parts)>=2 and parts[0] in ("mod","plugin","datapack") and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",parts[1]):
        # The filter is made here and not by the site, so that an empty answer can say what does exist.
        d=_get("modrinth",f"/v2/project/{parts[1]}/version",{"include_changelog":"false"})
        for x in d:
            f=next((f for f in x["files"] if f.get("primary")),x["files"][0] if x["files"] else {});h=(f.get("hashes") or {}).get("sha512")
            rows.append({"version":_clean(x.get("version_number")),"channel":_clean(x.get("version_type"),20),"date":_clean(x.get("date_published"),40),"game_versions":[v for v in (_clean(v,64) for v in x["game_versions"][:200]) if v],"loaders":[v for v in (_clean(v,40) for v in x["loaders"][:20]) if v],
                         "file":_clean(f.get("filename")),"size":f.get("size") if type(f.get("size")) is int else None,"sha512":h if isinstance(h,str) and re.fullmatch(r"[0-9a-f]{128}",h) else None,
                         "dependencies":[{"project":_clean(y.get("project_id"),64),"kind":_clean(y.get("dependency_type"),20)} for y in x["dependencies"][:50]]})
        scope="Declared by the author on Modrinth, not tested."
    elif host=="thunderstore.io" and len(parts)==5 and parts[0]=="c" and parts[2]=="p" and all(_TS_NAME.fullmatch(x) for x in parts[3:]):
        x=_get("thunderstore",f"/api/experimental/package/{parts[3]}/{parts[4]}/",{});v=x["latest"]
        rows.append({"version":_clean(v.get("version_number")),"channel":"deprecated" if x.get("is_deprecated") is True else "release","date":_clean(v.get("date_created"),40),"game_versions":[],"loaders":[],"file":None,"size":None,"sha512":None,"dependencies":[{"project":_clean(y),"kind":"required"} for y in v["dependencies"][:100]]})
        scope="Only the latest release. Thunderstore has no field for the game version; read the page of the mod."
    elif host=="github.com" and len(parts)==2 and all(re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",x) and x not in (".","..") for x in parts):
        d=_get("github",f"/repos/{parts[0]}/{parts[1]}/releases",{"per_page":limit})
        for x in d:rows.append({"version":_clean(x.get("tag_name")),"channel":"prerelease" if x.get("prerelease") else "release","date":_clean(x.get("published_at"),40),"game_versions":[],"loaders":[],"file":_clean((x.get("assets") or [{}])[0].get("name")),"size":None,"sha512":None,"dependencies":[]})
        scope="GitHub releases have no field for the game version; read the release notes."
    else:raise ValueError("Use the page of a mod on modrinth.com, thunderstore.io (with /c/GAME/p/) or a repository on github.com")
    fits=[r for r in rows if not loader or not r["loaders"] or loader in [x.casefold() for x in r["loaders"]]]
    if game_version is None:verdict=None
    elif not any(r["game_versions"] for r in rows):verdict="not_stated"
    else:
        exact=[r for r in fits if game_version in r["game_versions"]];verdict="declared" if exact else "not_declared";fits=exact or fits
    out={"schema_version":1,"url":url,"observed_at":datetime.now(timezone.utc).isoformat(),"requested_game_version":game_version,"requested_loader":loader,"game_version_evidence":verdict,"compatibility":"unverified","total":len(rows),"matching":len(fits) if verdict!="not_declared" else 0,
         "releases":[{**r,"game_versions":r["game_versions"][-30:]} for r in fits[:limit]],"scope":scope+" A mod version is not a game version."}
    out["report_id"]=digest_object(out);return out

def review(record,*,authorized):
    if not authorized:raise ValueError("Explicit review authorization required")
    d=load_object(Path(record),65536)
    for field in ("game","edition","target_game_version","target_version_source","feature","mod_title","mod_version","compatibility_source","license_source","license_id","permission_note"):
        _text(d.get(field),1000)
    _safe_url(d.get("mod_url"))
    _safe_https_evidence(d["target_version_source"]);_safe_https_evidence(d["compatibility_source"]);_safe_https_evidence(d["license_source"])
    supported=d.get("declared_game_versions")
    if not isinstance(supported,list) or len(supported)>100:raise ValueError("Expected declared game versions list")
    supported=[_text(v,64) for v in supported]
    action=d.get("requested_action")
    if action not in ("dependency","adapt","original"):raise ValueError("Invalid action")
    permission=d.get("permission_status")
    if permission not in ("confirmed_by_reviewer","unknown","denied"):raise ValueError("Invalid permission status")
    exact=d["target_game_version"] in supported
    can_adapt=action=="adapt" and permission=="confirmed_by_reviewer"
    decision=("original_implementation" if action=="original" else
              "dependency_candidate" if action=="dependency" else
              "adaptation_candidate" if can_adapt else "do_not_copy")
    return {"schema_version":1,"review_id":digest_object(d),"mod_url":d["mod_url"],
        "declared_exact_version_match":exact,"compatibility":"declared_match_needs_test" if exact else "unknown_or_mismatch",
        "license_hint":d["license_id"],"recognized_license_hint":d["license_id"] in LIC,
        "permission_status":permission,"decision":decision,
        "requirements":["Verify actual file release, loader and dependencies","Preserve attribution and license notices","Verify game build in an authorized runtime","Human approval before code reuse or redistribution"],
        "scope":"Reviewer assertions, not legal or runtime verification. A version match is not a compatibility guarantee. No download performed."}

def _safe_https_evidence(value):
    u=urlsplit(value)
    if u.scheme!="https" or not u.hostname or u.username or u.password or any(ord(c)<33 for c in value):
        raise ValueError("Evidence must be an HTTPS link")
    return value

def zip_directory(path,entries=10000,limit=8*1024*1024):
    """Check the end record before ZipFile loads the central directory into memory; return where that directory starts.
    Ordinary single-disk ZIP only. ZIP64 and other formats need another tool."""
    with Path(path).open("rb") as f:
        size=f.seek(0,2);f.seek(max(0,size-65557));tail=f.read(65557)
    pos=tail.rfind(b"PK\x05\x06")
    if pos<0 or len(tail)-pos<22:raise ValueError("ZIP end record missing")
    _,disk,cd_disk,count,total_entries,cd_bytes,cd_offset,comment=struct.unpack_from("<4s4H2LH",tail,pos)
    if disk or cd_disk or count!=total_entries or total_entries>entries or cd_bytes>limit or cd_offset+cd_bytes>size or len(tail)-pos!=22+comment:
        raise ValueError("Unsupported ZIP64/multi-disk or central directory limit")
    return cd_offset

def intake(path,source,*,authorized):
    if not authorized:raise ValueError("Explicit permission to inspect local archive required")
    source=_safe_url(source)
    path=Path(path)
    if is_link(path) or not path.is_file() or not 0<path.stat().st_size<=2*1024**3:
        raise ValueError("Expected non-link local ZIP archive up to 2 GiB")
    zip_directory(path)
    if not zipfile.is_zipfile(path):raise ValueError("Only ZIP metadata inspection is supported")
    rows=[];seen=set();total=0
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>10000:raise ValueError("ZIP member count cap")
        for item in z.infolist():
            name=item.filename.rstrip("/")
            raw=name.split("/")
            if not name or len(name)>240 or name.startswith("/") or "\\" in name or ":" in name or any(ord(c)<32 for c in name) or any(x in ("",".","..") for x in raw):
                raise ValueError("ZIP contains unsafe path")
            k=name.casefold()
            if k in seen or stat.S_ISLNK(item.external_attr>>16) or item.flag_bits&1:
                raise ValueError("ZIP contains collision, symlink, or encrypted member")
            seen.add(k)
            if item.is_dir():continue
            total+=item.file_size
            if item.file_size>2*1024**3 or total>8*1024**3:
                raise ValueError("Declared expanded size limit")
            suffix=PurePosixPath(name).suffix.casefold()
            kind="executable_or_script" if suffix in BIN else "source_or_config" if suffix in CODE else "license_candidate" if PurePosixPath(name).name.casefold().startswith(("license","copying","notice")) else "other_asset"
            rows.append({"name":name,"declared_bytes":item.file_size,"kind":kind})
    return {"schema_version":1,"source":source,"archive":stream_hash(path),"members":rows,"declared_uncompressed_bytes":total,
       "scope":"ZIP central-directory metadata only; no extraction, code reading, asset download or execution, no malware or license verification. Keep local and review source/permissions before reuse."}

def fetch_source(record,commit,paths,out,*,authorized,allow_network):
    """Acquire a few specifically authorized text sources from a pinned public GitHub commit."""
    if not authorized or not allow_network:
        raise ValueError("Explicit permission and network opt-in required")
    if not isinstance(commit,str) or not re.fullmatch(r"[0-9a-f]{40}",commit):
        raise ValueError("Use exact lowercase 40-character Git commit SHA")
    d=load_object(Path(record),65536);assessment=review(record,authorized=True)
    if assessment["decision"]!="adaptation_candidate" or d["permission_status"]!="confirmed_by_reviewer":
        raise ValueError("Source acquisition requires documented reviewer-confirmed adaptation permission")
    u=urlsplit(d["mod_url"])
    repo=u.path.strip("/")
    if u.hostname!="github.com" or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",repo):
        raise ValueError("Expected canonical public GitHub repository page")
    if not paths or len(paths)>8 or len(set(paths))!=len(paths):
        raise ValueError("Select 1–8 unique explicit source paths")
    from .releases import _path
    for p in paths:
        _path(p)
        if PurePosixPath(p).suffix.casefold() not in CODE|{".txt",".md"} and PurePosixPath(p).name.casefold() not in ("license","copying","notice"):
            raise ValueError("Only text source, config or license files allowed")
    if len({p.casefold() for p in paths})!=len(paths) or any(p.casefold()=="receipt.json" or p.casefold().startswith("receipt.json/") for p in paths):
        raise ValueError("Source paths collide with receipt or one another")
    out=Path(out).resolve()
    try:relative=out.relative_to(Path.cwd().resolve())
    except ValueError:raise ValueError("Use local inputs/ or runs/ output") from None
    if len(relative.parts)<2 or relative.parts[0] not in ("inputs","runs") or out.exists() or not out.parent.is_dir():
        raise ValueError("Use a fresh child directory of existing local inputs/ or runs/")
    rows=[]
    with tempfile.TemporaryDirectory(prefix=".rf-source-",dir=out.parent) as t:
        stage=Path(t)/"payload";stage.mkdir()
        for p in paths:
            result=_get("github",f"/repos/{repo}/contents/{quote(p,safe='/')}",{"ref":commit})
            if not isinstance(result,dict) or result.get("type")!="file" or result.get("path")!=p or result.get("encoding")!="base64" or type(result.get("size")) is not int or not 0<=result["size"]<=256*1024:
                raise ValueError("Unexpected content type/path or oversized source")
            content=result.get("content")
            if not isinstance(content,str):raise ValueError("Missing source contents")
            try:
                data=base64.b64decode("".join(content.splitlines()),validate=True)
                data.decode("utf-8")
            except (ValueError,UnicodeError) as e:raise ValueError("Expected UTF-8 source text") from e
            if b"\x00" in data or len(data)!=result["size"] or hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()!=result.get("sha"):
                raise ValueError("Git blob hash or text check failed")
            f=stage/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(data)
            rows.append({"path":p,"git_blob":result["sha"],"sha256":hashlib.sha256(data).hexdigest(),"size":len(data)})
        receipt={"schema_version":1,"repo":d["mod_url"],"commit":commit,"review_id":assessment["review_id"],"files":rows,
                 "scope":"Reviewer-authorized selected text sources at requested commit; never executed or silently reused. Verify license/notice and test compatibility before applying."}
        (stage/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
        if out.exists():raise ValueError("Output path already exists")
        stage.rename(out)
    return receipt
