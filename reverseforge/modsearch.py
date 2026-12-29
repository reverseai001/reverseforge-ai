"""Search of mods in several sources with filters: what the source filters itself, what is filtered here, and what it cannot tell.

    games(name)            the game in each source, with the ID that the source uses
    options(source,game)   categories, tags, languages and loaders that the source names for this game
    search(request)        one page of each chosen source, asked at the same time

Every answer says for each filter that was set: "server" (the source looked through all its mods), "local" (only the mods of this page
were checked here, so more pages can have more) or "none" (the source does not tell this, so nothing was filtered). Facts that a source
does not give are None. Nothing is downloaded but small pictures, and no page of a site is read, only its programming interface.

CurseForge, mod.io and Steam Workshop need a key of the person, saved with credentials.py. Their parts are written after the documentation
of each service and tested with stand-ins; nobody has tried them here with a real key.

Nexus Mods: GraphQL v2, https://graphql.nexusmods.com. Public queries need no key. It is in development and may change without warning."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from itertools import zip_longest
import io
import json
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import urlsplit
from urllib.request import Request,build_opener
from . import __version__,credentials,diagnostics,mod_scout as ms
from .evidence import load_object
from .largefiles import MIB

SOURCES=("nexus","thunderstore","modrinth","github","gamebanana","curseforge","modio","steam")
KEYED={"curseforge":"CurseForge","modio":"mod.io","steam":"Steam Workshop"}  # asked only with a key that the person saved
SORTS=("relevance","downloads","unique","likes","created","updated","name")
KINDS=("mod","textures","shaders")
GAME={"nexus":r"[a-z0-9-]{1,64}","thunderstore":r"[a-z0-9-]{1,64}","modrinth":"minecraft","github":r"[^\x00-\x1f\"]{1,120}","gamebanana":r"[1-9][0-9]{0,8}","curseforge":r"[1-9][0-9]{0,8}","modio":r"[1-9][0-9]{0,8}","steam":r"[1-9][0-9]{0,9}"}
MOST_PAGES=50
_cache={};_lock=threading.Lock()

def _post(query,variables):
    """One question to Nexus Mods."""
    req=Request("https://api.nexusmods.com/v2/graphql",data=json.dumps({"query":query,"variables":variables}).encode(),method="POST",
        headers={"Content-Type":"application/json","Accept":"application/json","Application-Name":"ReverseForge AI","Application-Version":__version__,"User-Agent":f"ReverseForge-AI/{__version__} (manual mod metadata research)"})
    try:
        with diagnostics.web("api.nexusmods.com","POST") as seen,build_opener(ms._NoRedirect()).open(req,timeout=20) as f:b=f.read(4*MIB+1);seen["bytes"]=len(b)
    except HTTPError as e:
        if e.code==429:raise ms.RateLimited(ms._pause(e.headers)) from None
        raise ValueError(f"HTTP {e.code}; no automatic retries or access bypass") from None
    except (URLError,TimeoutError):raise ValueError("Network unavailable or timed out") from None
    if len(b)>4*MIB:raise ValueError("Response exceeds 4 MiB")
    d=json.loads(b)
    if not isinstance(d,dict) or d.get("errors") or not isinstance(d.get("data"),dict):raise ValueError("Unexpected answer: Nexus Mods refused this question. Its interface may have changed")
    return d["data"]

def _kept(key,seconds,f):
    """The same question again within a short time is not sent again."""
    key=json.dumps(key,sort_keys=True);now=time.monotonic()
    with _lock:
        old=_cache.get(key)
        if old and old[0]>now:return old[1]
    v=f()
    with _lock:
        for k in [k for k,(t,_) in _cache.items() if t<=now]:del _cache[k]
        if len(_cache)>=300:_cache.clear()
        _cache[key]=(now+seconds,v)
    return v

# ---- what was asked

FIELDS={"sources","kind","text","fields","author","categories","without_categories","tags","without_tags","period","game_version","loader","language","license","min_downloads","min_likes","min_size","max_size","dependencies","adult","deprecated","sort","page","per_page"}
def _word(v,name,most=120):
    if not isinstance(v,str) or len(v)>most or any(ord(c)<32 for c in v):raise ValueError("Invalid "+name)
    return " ".join(v.split()) or None
def check(d):
    """A whole request from some of it. ValueError if a part is wrong, before anything is sent."""
    if not isinstance(d,dict) or set(d)-FIELDS:raise ValueError("Unknown filter")
    s=d.get("sources")
    if not isinstance(s,dict) or not s or set(s)-set(SOURCES):raise ValueError("Choose at least one source")
    if any(not isinstance(g,str) or not re.fullmatch(GAME[p],g) for p,g in s.items()):raise ValueError("Choose the game for each source")
    out={"sources":dict(s),"kind":d.get("kind","mod"),"sort":d.get("sort","relevance"),"page":d.get("page",1),"per_page":d.get("per_page",20),"adult":d.get("adult",False),"deprecated":d.get("deprecated",False),"dependencies":d.get("dependencies")}
    if out["kind"] not in KINDS or out["sort"] not in SORTS or type(out["adult"]) is not bool or type(out["deprecated"]) is not bool or out["dependencies"] not in (None,"with","without"):raise ValueError("Invalid filter")
    if type(out["page"]) is not int or not 1<=out["page"]<=MOST_PAGES or out["per_page"] not in (10,20,30,50):raise ValueError("Invalid page")
    for k,most in (("text",120),("author",80),("game_version",64),("loader",40),("language",60),("license",60)):out[k]=_word(d[k],k,most) if d.get(k) is not None else None
    f=d.get("fields",["name"])
    if not isinstance(f,list) or not f or set(map(str,f))-{"name","description"}:raise ValueError("Invalid filter")
    out["fields"]=sorted(set(f))
    for k in ("categories","without_categories"):  # each source has its own
        v=d.get(k) or {}
        if not isinstance(v,dict) or set(v)-set(SOURCES) or any(not isinstance(x,list) or len(x)>30 for x in v.values()):raise ValueError("Invalid categories")
        out[k]={p:[w for w in (_word(x,"category") for x in xs) if w] for p,xs in v.items() if p in s and xs}
    for k in ("tags","without_tags"):
        v=d.get(k) or []
        if not isinstance(v,list) or len(v)>20:raise ValueError("Invalid tags")
        out[k]=[w for w in (_word(x,"tag") for x in v) if w]
    for k in ("min_downloads","min_likes","min_size","max_size"):
        v=d.get(k)
        if v is not None and (type(v) is not int or not 0<=v<=10**12):raise ValueError("Invalid number")
        out[k]=v or None
    v=d.get("period")  # the last days, or two moments in seconds since 1970
    if v is not None and (not isinstance(v,dict) or set(v)-{"of","days","from","to"} or v.get("of") not in ("updated","created") or any(x is not None and (type(x) is not int or not 0<=x<=10**11) for x in (v.get("days"),v.get("from"),v.get("to"))) or v.get("days") and (v.get("from") or v.get("to") or v["days"]>36500)):raise ValueError("Invalid period")
    out["period"]=({"of":v["of"],"days":v["days"]} if v.get("days") else {"of":v["of"],"from":v.get("from"),"to":v.get("to")} if v.get("from") or v.get("to") else None) if v else None
    return out

def _time(v):
    """Seconds since 1970, from what a source wrote."""
    if type(v) is int:return v if v>0 else None
    try:return int(datetime.fromisoformat(v.replace("Z","+00:00")).timestamp()) if isinstance(v,str) else None
    except (ValueError,OverflowError,OSError):return None
def _int(v):return v if type(v) is int and v>=0 else None
def _list(v,most=40):return [c for c in (ms._clean(x,80) for x in v[:most]) if c] if isinstance(v,list) else []
def _image(v):
    try:u=urlsplit(v) if isinstance(v,str) and len(v)<600 else None
    except ValueError:return None
    return v if u and u.scheme=="https" and u.hostname in PICTURES and not u.username and u.port is None else None
def _row(provider,ident,title,url,**kw):
    r={"provider":provider,"id":str(ident),"title":ms._clean(title),"url":ms._safe_url(url),"author":None,"summary":None,"image":None,"categories":[],"tags":[],"downloads":None,"likes":None,"created":None,"updated":None,"version":None,"game_versions":[],"loaders":[],"license":None,"size":None,"dependencies":None,"adult":None,"deprecated":None,"subscribers":None};r.update(kw);return r

LOCAL={  # filters that can be checked here: row → keep it?
    "loader":lambda r,q:q["loader"].casefold() in {x.casefold() for x in r["loaders"]},
    "without_categories":lambda r,q:not {c.casefold() for c in q["without_categories"].get(r["provider"],[])}&{x.casefold() for x in r["categories"]},
    "license":lambda r,q:q["license"].casefold() in (r["license"] or "").casefold(),
    "author":lambda r,q:q["author"].casefold() in (r["author"] or "").casefold(),
    "tags":lambda r,q:all(t.casefold() in {x.casefold() for x in r["tags"]} for t in q["tags"]),
    "without_tags":lambda r,q:not {t.casefold() for t in q["without_tags"]}&{x.casefold() for x in r["tags"]},
    "period":lambda r,q:r[q["period"]["of"]] is not None and (q["period"]["from"] or 0)<=r[q["period"]["of"]]<=(q["period"]["to"] or 10**12),
    "min_downloads":lambda r,q:r["downloads"] is not None and r["downloads"]>=q["min_downloads"],
    "min_likes":lambda r,q:r["likes"] is not None and r["likes"]>=q["min_likes"],
    "size":lambda r,q:r["size"] is not None and (q["min_size"] or 0)<=r["size"]<=(q["max_size"] or 10**15),
    "dependencies":lambda r,q:r["dependencies"] is not None and (r["dependencies"]>0)==(q["dependencies"]=="with"),
    "adult":lambda r,q:r["adult"] is not True,"deprecated":lambda r,q:r["deprecated"] is not True}
def _set(q,p):
    """The filters that the person set and that matter for this source."""
    out={k for k in ("text","author","tags","without_tags","period","game_version","loader","language","license","min_downloads","min_likes","dependencies") if q[k]}
    if q["min_size"] or q["max_size"]:out.add("size")
    if q["categories"].get(p):out.add("categories")
    if q["without_categories"].get(p):out.add("without_categories")
    if not q["adult"]:out.add("adult")
    if not q["deprecated"]:out.add("deprecated")
    if q["kind"]!="mod":out.add("kind")
    if "description" in q["fields"] and q["text"]:out.add("description")
    return out

# What each source does with a filter, and the orders that it knows. What is not here, a source does not tell.
CAN={
    "nexus":{"server":("text","description","author","categories","without_categories","tags","without_tags","period","language","min_downloads","min_likes","size","adult"),"local":("dependencies",),"sorts":SORTS},
    "thunderstore":{"server":("text","description","categories","without_categories","tags","without_tags","adult","deprecated"),"local":("author","period","min_downloads","min_likes","size"),"sorts":("downloads","likes","created","updated")},
    "modrinth":{"server":("text","description","author","categories","without_categories","tags","without_tags","period","game_version","loader","license","min_downloads","min_likes","kind"),"local":(),"sorts":("relevance","downloads","likes","created","updated")},
    "github":{"server":("text","description","author","tags","without_tags","period","license","min_likes","deprecated"),"local":(),"sorts":("relevance","likes","updated")},
    "gamebanana":{"server":("text",),"local":("author","period","adult","tags","without_tags","min_likes"),"sorts":("relevance","likes","created","updated")},
    "curseforge":{"server":("text","categories","game_version"),"local":("author","period","loader","license","without_categories","min_downloads","min_likes"),"sorts":("relevance","downloads","created","updated","name")},
    "modio":{"server":("text","period"),"local":("author","tags","without_tags","adult","min_downloads","min_likes","size"),"sorts":("downloads","likes","created","updated","name")},
    "steam":{"server":("text","description"),"local":("tags","without_tags","period","min_likes","size"),"sorts":("relevance","likes","created","updated")}}

# ---- the sources. Each gives: rows, how many there are in all, whether more follow

_DOWN=lambda k:[{k:{"direction":"DESC"}}]
_NEXUS_SORT={"relevance":_DOWN("relevance"),"downloads":_DOWN("downloads"),"unique":_DOWN("uniqueDownloads"),"likes":_DOWN("endorsements"),"created":_DOWN("createdAt"),"updated":_DOWN("updatedAt"),"name":[{"name":{"direction":"ASC"}}]}
def nexus_filter(q,game):
    f=[];one=lambda k,v,op="EQUALS":{k:[{"value":v,"op":op}]};some=lambda rows:rows[0] if len(rows)==1 else {"op":"OR","filter":rows}
    # nameStemmed finds words, WILDCARD parts of words: TrueHUD is only found by the second. An asterisk would be read as a letter.
    if q["text"] and (t:=q["text"].replace("*"," ").strip()):f.append(some([one("nameStemmed",t),one("name",t,"WILDCARD"),*([one("description",t,"MATCHES")] if "description" in q["fields"] else [])]))
    if q["author"]:f.append(some([one("author",q["author"],"WILDCARD"),one("uploader",q["author"],"WILDCARD")]))
    if c:=q["categories"].get("nexus"):f.append(some([one("categoryName",x) for x in c]))
    f+=[one("categoryName",x,"NOT_EQUALS") for x in q["without_categories"].get("nexus",[])]+[one("tag",x) for x in q["tags"]]+[one("tag",x,"NOT_EQUALS") for x in q["without_tags"]]
    if p:=q["period"]:f+=[one(p["of"]+"At",str(p[k]),op) for k,op in (("from","GTE"),("to","LTE")) if p[k]]  # seconds: with an ISO date it finds nothing, without an error
    if q["language"]:f.append(one("languageName",q["language"]))
    f+=[one(k,v,op) for k,v,op in (("downloads",q["min_downloads"],"GTE"),("endorsements",q["min_likes"],"GTE"),("fileSize",q["min_size"] and q["min_size"]//1024,"GTE"),("fileSize",q["max_size"] and max(1,q["max_size"]//1024),"LTE")) if v]
    if not q["adult"]:f.append({"adultContent":[{"value":False,"op":"EQUALS"}]})
    return {"op":"AND","gameDomainName":[{"value":game,"op":"EQUALS"}],"filter":f}
TOP=80  # the most that Nexus Mods gives in one answer
def _nexus_nodes(q,game):
    """One page as the site wrote it, and how many there are in all."""
    f=nexus_filter(q,game);n=q["per_page"];first=(q["page"]-1)*n
    def ask(sort,count,offset):
        d=_post("query($f:ModsFilter,$s:[ModsSort!],$c:Int,$o:Int){mods(filter:$f,sort:$s,count:$c,offset:$o){totalCount nodes{modId name summary author version downloads endorsements fileSize createdAt updatedAt status adultContent thumbnailUrl modCategory{name} uploader{name} tags{name} modRequirements{nexusRequirements{totalCount}}}}}",{"f":f,"s":_NEXUS_SORT[sort],"c":count,"o":offset})["mods"]
        return d["nodes"][:count],_int(d["totalCount"]) or 0
    if q["sort"]!="relevance":return ask(q["sort"],n,first)
    # By relevance, two equal questions can get two orders, so pages asked one by one repeat mods and lose others (measured: 288 of 322).
    # The first 80 are therefore one answer, and the others follow by downloads, an order that stays.
    keep=lambda sort,offset:_kept(["nexus-part",f,sort,offset],1800,lambda:ask(sort,TOP,offset))
    nodes,total=keep("relevance",0);nodes=list(nodes);seen={x.get("modId") for x in nodes};offset=0
    while len(nodes)<first+n and offset<total>TOP:
        for x in keep("downloads",offset)[0]:
            if x.get("modId") not in seen:seen.add(x.get("modId"));nodes.append(x)
        offset+=TOP
    return nodes[first:first+n],total
def _nexus(q,game):
    n=q["per_page"];nodes,total=_nexus_nodes(q,game);rows=[]
    for x in nodes:
        if type(x.get("modId")) is not int or x.get("status")!="published" or not ms._clean(x.get("name")):continue
        size=_int(x.get("fileSize"));need=((x.get("modRequirements") or {}).get("nexusRequirements") or {}).get("totalCount")
        rows.append(_row("nexus",x["modId"],x["name"],f"https://www.nexusmods.com/{game}/mods/{x['modId']}",author=ms._clean(x.get("author")) or ms._clean((x.get("uploader") or {}).get("name")),summary=ms._clean(x.get("summary"),300),image=_image(x.get("thumbnailUrl")),categories=_list([(x.get("modCategory") or {}).get("name")]),
            tags=_list([(t or {}).get("name") for t in x.get("tags") or []]),downloads=_int(x.get("downloads")),likes=_int(x.get("endorsements")),created=_time(x.get("createdAt")),updated=_time(x.get("updatedAt")),version=ms._clean(x.get("version"),60),size=size*1024 if size is not None else None,dependencies=_int(need),adult=x.get("adultContent") if type(x.get("adultContent")) is bool else None))
    return rows,total,q["page"]*n<total

def _thunderstore(q,game):
    sort={"downloads":"most-downloaded","updated":"last-updated","created":"newest","likes":"top-rated"};cats={x["name"]:x["id"] for x in _filters_ts(game)};pick=lambda v:[cats[x] for x in v if x in cats];yes=pick([*q["categories"].get("thunderstore",[]),*q["tags"]]);no=pick([*q["without_categories"].get("thunderstore",[]),*q["without_tags"]])
    missing=[x for x in q["tags"] if x not in cats];pairs=[("ordering",sort.get(q["sort"],"most-downloaded")),("page",q["page"]),("nsfw",str(q["adult"]).lower()),("deprecated",str(q["deprecated"]).lower()),*([("q",q["text"])] if q["text"] else []),*(("included_categories",x) for x in yes),*(("excluded_categories",x) for x in no)]
    if missing:return [],0,False  # a tag that this community does not have: no mod has it
    d=ms._get("thunderstore",f"/api/cyberstorm/listing/{game}/",pairs);rows=[]
    for x in d["results"][:100]:
        team,name=x.get("namespace"),x.get("name")
        if not all(isinstance(v,str) and ms._TS_NAME.fullmatch(v) for v in (team,name)):continue
        c=_list([(c or {}).get("name") for c in x.get("categories") or []]);flag=lambda k:x.get(k) if type(x.get(k)) is bool else None
        rows.append(_row("thunderstore",f"{team}-{name}",name.replace("_"," "),f"https://thunderstore.io/c/{game}/p/{team}/{name}/",author=team,summary=ms._clean(x.get("description"),300),image=_image(x.get("icon_url")),categories=c,tags=c,downloads=_int(x.get("download_count")),likes=_int(x.get("rating_count")),created=_time(x.get("datetime_created")),updated=_time(x.get("last_updated")),size=_int(x.get("size")),adult=flag("is_nsfw"),deprecated=flag("is_deprecated")))
    return rows,_int(d.get("count")),bool(d.get("next"))

_MR={"mod":"mod","textures":"resourcepack","shaders":"shader"}
def _modrinth(q,game):
    sort={"relevance":"relevance","downloads":"downloads","likes":"follows","created":"newest","updated":"updated"};n=q["per_page"];f=[["project_type:"+_MR[q["kind"]]]];safe=lambda v:re.sub(r"[\"\\\[\]]","",v)
    if c:=[*q["categories"].get("modrinth",[])]:f.append(["categories:"+safe(x) for x in c])
    f+=[["categories:"+safe(x.lower())] for x in q["tags"]]+[["categories!="+safe(x.lower())] for x in [*q["without_tags"],*q["without_categories"].get("modrinth",[])]]
    f+=[[k+safe(v)] for k,v in (("author:",q["author"]),("versions:",q["game_version"]),("categories:",q["loader"] and q["loader"].lower()),("license:",q["license"])) if v]
    if p:=q["period"]:f+=[[f"{'modified' if p['of']=='updated' else 'created'}_timestamp{op}{p[k]}"] for k,op in (("from",">="),("to","<=")) if p[k]]
    f+=[[f"{k}>={v}"] for k,v in (("downloads",q["min_downloads"]),("follows",q["min_likes"])) if v]
    d=ms._get("modrinth","/v2/search",{"query":q["text"] or "","facets":json.dumps(f),"limit":n,"index":sort.get(q["sort"],"relevance"),"offset":(q["page"]-1)*n});rows=[]
    for x in d["hits"][:n]:
        slug=x.get("slug","");kind=x.get("project_type")
        if not re.fullmatch(r"[A-Za-z0-9_-]+",slug) or kind not in _MR.values():continue
        c=_list(x.get("categories"));loaders=[v for v in c if v in _LOADERS]
        rows.append(_row("modrinth",x.get("project_id",slug),x.get("title"),f"https://modrinth.com/{kind}/{slug}",author=ms._clean(x.get("author")),summary=ms._clean(x.get("description"),300),image=_image(x.get("icon_url")),categories=[v for v in c if v not in loaders],tags=c,downloads=_int(x.get("downloads")),likes=_int(x.get("follows")),created=_time(x.get("date_created")),updated=_time(x.get("date_modified")),game_versions=_list(x.get("versions"),200),loaders=loaders,license=ms._clean(x.get("license"),60)))
    total=_int(d.get("total_hits")) or 0;return rows,total,q["page"]*n<total
_LOADERS=("fabric","forge","neoforge","quilt","liteloader","modloader","rift","bukkit","paper","spigot","purpur","folia","sponge","velocity","waterfall","bungeecord","datapack")

def _github(q,game):
    """Repositories with these words. A repository is not always a mod, and the game is only a word here."""
    word=lambda v:re.sub(r"[^\w.+-]"," ",v).strip();quote=lambda v:'"'+re.sub(r"[\"\\]","",v)+'"';n=q["per_page"];sort={"likes":"stars","updated":"updated"}
    parts=[word(game),word(q["text"] or ""),"in:name,description,topics"]+["topic:"+re.sub(r"[^a-z0-9-]","-",t.lower()) for t in q["tags"]]+["-topic:"+re.sub(r"[^a-z0-9-]","-",t.lower()) for t in q["without_tags"]]
    if q["author"]:parts.append("user:"+re.sub(r"[^A-Za-z0-9-]","",q["author"]))
    if q["license"]:parts.append("license:"+quote(q["license"].lower()))
    if q["min_likes"]:parts.append(f"stars:>={q['min_likes']}")
    if not q["deprecated"]:parts.append("archived:false")
    if p:=q["period"]:
        day=lambda v,d:time.strftime("%Y-%m-%d",time.gmtime(v)) if v else d;parts.append(f"{'pushed' if p['of']=='updated' else 'created'}:{day(p['from'],'*')}..{day(p['to'],'*')}")
    d=ms._get("github","/search/repositories",{"q":" ".join(x for x in parts if x)[:250],"per_page":n,"page":q["page"],**({"sort":sort[q["sort"]]} if q["sort"] in sort else {})});rows=[]
    for x in d["items"][:n]:
        name=x.get("full_name","")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",name):continue
        lic=(x.get("license") or {}).get("spdx_id");rows.append(_row("github",name,x.get("name"),"https://github.com/"+name,author=name.split("/")[0],summary=ms._clean(x.get("description"),300),tags=_list(x.get("topics")),likes=_int(x.get("stargazers_count")),created=_time(x.get("created_at")),updated=_time(x.get("pushed_at")),license=ms._clean(lic,60) if lic!="NOASSERTION" else None,deprecated=x.get("archived") if type(x.get("archived")) is bool else None))
    total=_int(d.get("total_count")) or 0;return rows,total,q["page"]*n<min(total,1000)

def _gamebanana(q,game):
    if not q["text"] or len(q["text"])<2:raise ValueError("Supply at least two letters to look for; GameBanana needs them")
    sort={"relevance":"best_match","likes":"popularity","created":"date","updated":"udate"};d=ms._get("gamebanana","/apiv11/Util/Search/Results",{"_sSearchString":q["text"],"_idGameRow":game,"_sModelName":"Mod","_sOrder":sort.get(q["sort"],"best_match"),"_nPage":q["page"]});rows=[];meta=d.get("_aMetadata") or {}
    for x in d["_aRecords"][:50]:
        i=x.get("_idRow")
        if type(i) is not int or i<=0 or x.get("_sModelName","Mod")!="Mod" or (x.get("_aGame") or {}).get("_idRow") not in (None,int(game)):continue
        img=next(iter((x.get("_aPreviewMedia") or {}).get("_aImages") or []),{});src=f"{img.get('_sBaseUrl')}/{img.get('_sFile220') or img.get('_sFile100') or img.get('_sFile')}" if img else None;hide=x.get("_sInitialVisibility")
        rows.append(_row("gamebanana",i,x.get("_sName"),f"https://gamebanana.com/mods/{i}",author=ms._clean((x.get("_aSubmitter") or {}).get("_sName")),image=_image(src),categories=_list([(x.get("_aRootCategory") or {}).get("_sName")]),tags=_list(x.get("_aTags")),likes=_int(x.get("_nLikeCount")),created=_time(x.get("_tsDateAdded")),updated=_time(x.get("_tsDateModified")),version=ms._clean(x.get("_sVersion"),60),adult=hide!="show" if hide in ("show","warn","hide") else None))
    total=_int(meta.get("_nRecordCount"));size=_int(meta.get("_nPerpage")) or 15;return rows,total,bool(rows) and total is not None and q["page"]*size<total

# These three need a key. A row is built only from fields that are there and have the right type.

class NeedsKey(ValueError):
    def __init__(self,p):super().__init__(f"A key for {KEYED[p]} is needed. Save it under integrations")
def key(p):return credentials.saved(p)
def _keyed(p,path,params):
    k=key(p)
    if not k:raise NeedsKey(p)
    return ms._get(p,path,{**params,"api_key":k} if p=="modio" else params,{} if p=="modio" else {"x-api-key" if p=="curseforge" else "x-webapi-key":k})
def _sub(v,*path):
    for k in path:v=v.get(k) if isinstance(v,dict) else None
    return v
_CF_LOADER={1:"forge",3:"liteloader",4:"fabric",5:"quilt",6:"neoforge"}
def _cats_cf(game):return _kept(["filters","curseforge",game],3600,lambda:[{"id":c["id"],"name":ms._clean(c.get("name"),80),"class":c.get("isClass") is True} for c in _keyed("curseforge","/v1/categories",{"gameId":game})["data"][:1000] if type(c.get("id")) is int and ms._clean(c.get("name"),80)])
def _curseforge(q,game):
    n=q["per_page"];ask={"gameId":game,"index":(q["page"]-1)*n,"pageSize":n,"sortField":{"relevance":13 if q["text"] else 2,"downloads":6,"created":11,"updated":3,"name":4}.get(q["sort"],2),"sortOrder":"asc" if q["sort"]=="name" else "desc"}
    if q["text"]:ask["searchFilter"]=q["text"]
    if q["game_version"]:ask["gameVersion"]=q["game_version"]
    if c:=q["categories"].get("curseforge"):
        ids=[x["id"] for x in _cats_cf(game) if x["name"] in c and not x["class"]][:10]
        if not ids:return [],0,False
        ask["categoryIds"]=json.dumps(ids,separators=(",",":"))
    d=_keyed("curseforge","/v1/mods/search",ask);rows=[]
    for x in d["data"][:n]:
        if type(x.get("id")) is not int or x.get("isAvailable") is False or not (url:=_page(_sub(x,"links","websiteUrl"))):continue
        files=[f for f in x.get("latestFilesIndexes") or [] if isinstance(f,dict)]
        rows.append(_row("curseforge",x["id"],x.get("name"),url,author=ms._clean(_sub(next(iter(x.get("authors") or []),None),"name")),summary=ms._clean(x.get("summary"),300),image=_image(_sub(x,"logo","thumbnailUrl")),categories=_list([_sub(c,"name") for c in x.get("categories") or []]),downloads=_int(x.get("downloadCount")),likes=_int(x.get("thumbsUpCount")),
            created=_time(x.get("dateCreated")),updated=_time(x.get("dateModified")),game_versions=list(dict.fromkeys(_list([f.get("gameVersion") for f in files],200))),loaders=list(dict.fromkeys(_CF_LOADER[f["modLoader"]] for f in files if f.get("modLoader") in _CF_LOADER)),license=ms._clean(x.get("licenseType"),60)))
    total=_int(_sub(d,"pagination","totalCount")) or 0;return rows,total,q["page"]*n<min(total,10000)
def _page(v):
    try:return ms._safe_url(v)
    except ValueError:return None
def _modio(q,game):
    n=q["per_page"];ask={"_limit":n,"_offset":(q["page"]-1)*n,"_sort":{"downloads":"-downloads_total","likes":"-ratings_weighted_aggregate","created":"-date_live","updated":"-date_updated","name":"name"}.get(q["sort"],"-downloads_total")}
    if q["text"]:ask["_q"]=q["text"]
    if p:=q["period"]:ask.update({("date_updated" if p["of"]=="updated" else "date_live")+op:p[k] for k,op in (("from","-min"),("to","-max")) if p[k]})
    d=_keyed("modio",f"/v1/games/{game}/mods",ask);rows=[]
    for x in d["data"][:n]:
        if type(x.get("id")) is not int or not (url:=_page(x.get("profile_url"))):continue
        rows.append(_row("modio",x["id"],x.get("name"),url,author=ms._clean(_sub(x,"submitted_by","username")),summary=ms._clean(x.get("summary"),300),image=_image(_sub(x,"logo","thumb_320x180")),tags=_list([_sub(t,"name") for t in x.get("tags") or []]),downloads=_int(_sub(x,"stats","downloads_total")),likes=_int(_sub(x,"stats","ratings_positive")),subscribers=_int(_sub(x,"stats","subscribers_total")),
            created=_time(x.get("date_live")),updated=_time(x.get("date_updated")),version=ms._clean(_sub(x,"modfile","version"),60),size=_int(_sub(x,"modfile","filesize")),dependencies=None,adult=x["maturity_option"]>0 if type(x.get("maturity_option")) is int else None))
    total=_int(d.get("result_total")) or 0;return rows,total,q["page"]*n<total
def _steam(q,game):
    n=q["per_page"];ask={"appid":game,"page":q["page"],"numperpage":n,"query_type":{"relevance":12 if q["text"] else 0,"created":1,"updated":21,"likes":0}.get(q["sort"],12 if q["text"] else 0),"return_tags":"true","return_vote_data":"true","return_short_description":"true"}
    if q["text"]:ask["search_text"]=q["text"]
    r=_keyed("steam","/IPublishedFileService/QueryFiles/v1/",ask)["response"];rows=[];num=lambda v:int(v) if isinstance(v,str) and v.isdigit() else _int(v)
    for x in (r.get("publishedfiledetails") or [])[:n]:
        i=str(x.get("publishedfileid",""))
        if not re.fullmatch(r"\d{1,20}",i) or x.get("banned") is True or not ms._clean(x.get("title")):continue
        # Steam counts who subscribes, not downloads.
        rows.append(_row("steam",i,x["title"],"https://steamcommunity.com/sharedfiles/filedetails/?id="+i,summary=ms._clean(x.get("short_description"),300),image=_image(x.get("preview_url")),tags=_list([_sub(t,"display_name") or _sub(t,"tag") for t in x.get("tags") or []]),subscribers=_int(x.get("subscriptions")),likes=_int(_sub(x,"vote_data","votes_up")),created=_time(x.get("time_created")),updated=_time(x.get("time_updated")),size=num(x.get("file_size"))))
    total=_int(r.get("total")) or 0;return rows,total,q["page"]*n<total

_ASK={"curseforge":_curseforge,"modio":_modio,"steam":_steam,"nexus":_nexus,"thunderstore":_thunderstore,"modrinth":_modrinth,"github":_github,"gamebanana":_gamebanana}
_KNOWN=("HTTP ","A key ","Network ","Response ","Supply ","Unexpected answer")
def _failed(p,e):
    said=isinstance(e,ValueError) and str(e).startswith(_KNOWN)
    return {"provider":p,"status":"rate_limited" if isinstance(e,ms.RateLimited) else "needs_key" if isinstance(e,NeedsKey) else "key_refused" if isinstance(e,ms.KeyRefused) else "unavailable","reason":str(e) if said else "Unexpected response schema or invalid metadata",**ms._retry(e)}
def _one(q,p):
    if (t:=q["period"]) and t.get("days"):q={**q,"period":{"of":t["of"],"from":int(time.time())//3600*3600-t["days"]*86400,"to":None}}
    game=q["sources"][p];ask={k:v for k,v in q.items() if k!="sources"}
    try:rows,total,more=_kept([p,game,ask],300,lambda:_ASK[p](q,game))
    except (ValueError,KeyError,TypeError,AttributeError) as e:return [],_failed(p,e)
    wanted=_set(q,p);server,local=set(CAN[p]["server"]),set(CAN[p]["local"]);here=sorted(wanted&local);got=len(rows);keep=[r for r in rows if all(LOCAL[k](r,q) for k in here)]
    return keep,{"provider":p,"status":"ok","count":len(keep),"received":got,"total":total,"page":q["page"],"more":more and q["page"]<MOST_PAGES,"filters":{k:"server" if k in server else "local" if k in local else "none" for k in sorted(wanted)},"sorted":q["sort"] in CAN[p]["sorts"],
        # Only so many are in the order of relevance; the others follow by downloads.
        "relevant":TOP if p=="nexus" and q["sort"]=="relevance" and total>TOP else None,
        # A filter that was checked here has seen only this page, unless the page is all there is.
        "coverage":"page" if here and (more or q["page"]>1) else "all"}
def _plain(s):return re.sub(r"[\W_]","","".join(c for c in unicodedata.normalize("NFD",s.casefold()) if not unicodedata.combining(c)))
_KEY={"downloads":"downloads","likes":"likes","created":"created","updated":"updated"}
def _merged(q,lists):
    """All sources in one list: by the number if they give it, else in turns, since the order of one source says nothing about another."""
    turns=[r for group in zip_longest(*lists) for r in group if r]
    if k:=_KEY.get(q["sort"]):turns.sort(key=lambda r:(r[k] is None,-(r[k] or 0)))
    elif q["sort"]=="name":turns.sort(key=lambda r:(r["title"] or "").casefold())
    # An equal title in another source is a hint and no proof that it is the same mod.
    known={}
    for r in turns:known.setdefault(_plain(r["title"] or ""),[]).append(r)
    return [{**r,"same_title":[{"provider":x["provider"],"url":x["url"]} for x in known[_plain(r["title"] or "")] if x["provider"]!=r["provider"]][:5] if _plain(r["title"] or "") else []} for r in turns]
def search(request,*,allow_network=False):
    q=check(request)
    if not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
    with ThreadPoolExecutor(len(SOURCES)) as pool:found=list(pool.map(lambda p:_one(q,p),q["sources"]))
    return {"results":_merged(q,[rows for rows,_ in found]),"sources":[s for _,s in found],"observed_at":int(time.time()),"note":"Metadata from the sources, not tested. No result is no proof that no mod exists."}

# ---- the game in each source, and what can be chosen there

_BUNDLE=re.compile(r"(?i)[\s:,\u2013\u2014-]+(?:game of the year|goty|(?:digital )?(?:complete|ultimate|deluxe|gold|premium|standard))(?:\s+edition)$|[\s:,\u2013\u2014-]+goty$")
def forms(name):
    """Other ways to write the same game. Stores write the whole title, sites with mods often only a part of it.

    [the name, without marks and without an edition that is only a bundle, its part after a colon]. Whether a site means the same game
    is then compared again; a part alone can be another game."""
    whole=" ".join(re.sub(r"[\u2122\u00ae\u00a9]|\((?:TM|R)\)","",name).split());base=_BUNDLE.sub("",whole) or whole;out=[whole,base]
    short=re.sub(r"(?i)^(?:marvel|sid meier|tom clancy)['\u2019]s\s+","",base);tail=re.split(r":\s+|\s+[\u2013\u2014-]\s+",short,maxsplit=1)
    if short!=base:out.append(short)
    if len(tail)==2 and len(_plain(tail[1]))>=6:out.append(tail[1])
    return list(dict.fromkeys(out))
def same_game(wanted,rows):
    """(row, how) when exactly one row is the game: "same" name, or the same without an "edition", or by a "part" of the title. Else (None,None)."""
    def keys(n):f=[_plain(x) for x in forms(n)];return f[0],_plain(_BUNDLE.sub("",forms(n)[0])),set(f)
    a=keys(wanted);got=[(r,keys(r["name"])) for r in rows]
    for how,fits in (("same",lambda b:b[0]==a[0]),("edition",lambda b:b[1]==a[1]),("part",lambda b:b[1] in a[2] or a[1] in b[2])):
        hit=[r for r,b in got if b[0] and fits(b)]
        if hit:return (hit[0],how) if len(hit)==1 else (None,None)
    return None,None

def _words_of(name):
    """What to write for a search by words, the best guess first: the part of the title that says most."""
    v=forms(name);base=v[1] if len(v)>1 and v[1]==_BUNDLE.sub("",v[0]) else v[0];tail=v[-1] if len(v[-1].split())>2 else None;head=base.split(": ",1)[0];best=tail or (head if head!=base and re.search(r"\d$",head) else base);return list(dict.fromkeys([best,*v]))

def games(name,*,installed=False,allow_network=False):
    """installed: look also through the games of Steam on this computer, for the number that the Workshop needs.

    how tells why the game of a source was taken: same, edition, part, only (the source knows no other with these words), or words
    (GitHub has no list of games). Everything but same is an inference that the window names, and the person can choose another one."""
    name=ms._text(name,120)
    if not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
    def nexus(name):return [{"id":g["domainName"],"name":ms._clean(g["name"]),"mods":_int(g.get("modCount"))} for g in _post("query($v:String!){games(filter:{name:[{value:$v,op:WILDCARD}]},count:8,sort:[{downloads:{direction:DESC}}]){nodes{name domainName modCount}}}",{"v":name.replace("*"," ").strip()})["games"]["nodes"]]
    def thunderstore(name):return [{"id":g["identifier"],"name":ms._clean(g["name"]),"mods":_int(g.get("total_package_count"))} for g in ms._get("thunderstore","/api/cyberstorm/community/",{"page":1,"search":name})["results"][:8]]
    def gamebanana(name):return [{"id":str(g["_idRow"]),"name":ms._clean(g["_sName"]),"mods":None} for g in ms._get("gamebanana","/apiv11/Util/Game/NameMatch",{"_sName":name,"_nPerpage":8,"_nPage":1})["_aRecords"][:8]]
    def modrinth(name):return [{"id":"minecraft","name":"Minecraft","mods":None}] if _plain(name) in ("minecraft","minecraftjavaedition") else []
    def curseforge(name):
        def ask():
            out=[]
            for page in range(20):
                d=_keyed("curseforge","/v1/games",{"index":page*50,"pageSize":50})["data"];out+=[{"id":str(g.get("id")),"name":ms._clean(g.get("name"))} for g in d if ms._clean(g.get("name"))]
                if len(d)<50:break
            return out
        want=_plain(name);return [{**g,"mods":None} for g in _kept(["games","curseforge"],86400,ask) if want and want in _plain(g["name"])][:8]
    def modio(name):return [{"id":str(g.get("id")),"name":ms._clean(g.get("name")),"mods":_int(_sub(g,"stats","mods_count_total"))} for g in _keyed("modio","/v1/games",{"_q":name,"_limit":8})["data"][:8]]
    def steam(name):
        # The Workshop has no search of games. The number comes from the games of Steam on this computer; the person can also write it.
        from . import gamefind
        if not installed:return []
        want=_plain(name);return [{"id":g["store_id"],"name":g["title"],"mods":None} for g in gamefind.installed(authorized=True)["games"] if g["store"]=="steam" and g["store_id"] and want and want in _plain(g["title"])][:8]
    def one(p,f):
        # GitHub has no games: the name is only words there, and few projects write the whole title of a store.
        if p=="github":return {"provider":p,"status":"ok","games":[{"id":x,"name":x,"mods":None} for x in _words_of(name)],"match":_words_of(name)[0],"how":"words"}
        try:
            rows=[];only=None
            for n,x in enumerate(forms(name)):
                got=[g for g in _kept(["game",p,x.casefold()],3600,lambda x=x:f(x)) if g["name"] and re.fullmatch(GAME[p],g["id"])];both=rows+[g for g in got if g["id"] not in {r["id"] for r in rows}]
                if not n and len(got)==1:only=got[0]
                hit,how=same_game(name,both)
                if hit or not n or " " in x:rows=both  # other games with one word of the title are no choice worth showing
                if hit:return {"provider":p,"status":"ok","games":rows,"match":hit["id"],"how":how}
        except (ValueError,KeyError,TypeError,AttributeError) as e:return {**_failed(p,e),"games":[],"match":None,"how":None}
        return {"provider":p,"status":"ok","games":rows,"match":only["id"] if only else None,"how":"only" if only else None}
    jobs={"nexus":nexus,"thunderstore":thunderstore,"modrinth":modrinth,"github":None,"gamebanana":gamebanana};more={"curseforge":curseforge,"modio":modio,"steam":steam};none=[p for p in KEYED if not key(p)];jobs.update({p:f for p,f in more.items() if p not in none})
    with ThreadPoolExecutor(len(jobs)) as pool:return {"sources":list(pool.map(lambda x:one(*x),jobs.items())),"needs_key":none}

def _filters_ts(game):return _kept(["filters","thunderstore",game],3600,lambda:[{"id":c["id"],"name":ms._clean(c["name"],80)} for c in ms._get("thunderstore",f"/api/cyberstorm/community/{game}/filters/",{})["package_categories"][:300] if re.fullmatch(r"\d{1,9}",str(c["id"])) and ms._clean(c["name"],80)])
def options(source,game,kind="mod",*,allow_network=False):
    """What can be chosen: only names that the source itself gives for this game, with the number of mods if it tells."""
    if source not in SOURCES or not isinstance(game,str) or not re.fullmatch(GAME[source],game) or kind not in KINDS:raise ValueError("Choose the game for each source")
    if not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
    out={"categories":[],"tags":[],"languages":[],"loaders":[],"game_versions":[],"can":{k:list(v) for k,v in CAN[source].items()}}
    if source=="nexus":
        def ask():
            d=_post("query($f:ModsFilter,$a:ModsFacet){mods(filter:$f,facets:$a,sort:[{downloads:{direction:DESC}}],count:1){facetsData}}",{"f":{"gameDomainName":[{"value":game,"op":"EQUALS"}]},"a":{"categoryName":[],"tag":[],"languageName":[]}})["mods"]["facetsData"]
            return {k:[{"name":n,"count":c} for n,c in list(d.get(f,{}).items())[:400] if ms._clean(n,120)==n and type(c) is int] for k,f in (("categories","categoryName"),("tags","tag"),("languages","languageName"))}
        out.update(_kept(["filters","nexus",game],3600,ask))
    elif source=="curseforge":out["categories"]=[{"name":n,"count":None} for n in dict.fromkeys(c["name"] for c in _cats_cf(game) if not c["class"])][:400];out["loaders"]=[{"name":n,"count":None} for n in _CF_LOADER.values()] if game=="432" else []  # 432 is Minecraft, the only game with loaders here
    elif source=="thunderstore":out["categories"]=[{"name":c["name"],"count":None} for c in _filters_ts(game)]
    elif source=="modrinth":
        def ask():
            get=lambda k:ms._get("modrinth","/v2/tag/"+k,{});t=_MR[kind];rows=[x for x in get("category") if x.get("project_type")==t];name=lambda v:{"name":v,"count":None}
            return {"categories":[{**name(x["name"]),"group":ms._clean(x.get("header"),40)} for x in rows],"loaders":[name(x["name"]) for x in get("loader") if t in x.get("supported_project_types",[]) and re.fullmatch("[a-z0-9-]{1,40}",x["name"])],"game_versions":[name(x["version"]) for x in get("game_version") if x.get("version_type")=="release"][:120]}
        out.update(_kept(["filters","modrinth",kind],3600,ask))
    return out

# ---- small pictures

PICTURES=("media.forgecdn.net","thumb.modcdn.io","images.steamusercontent.com","steamuserimages-a.akamaihd.net","staticdelivery.nexusmods.com","ccdn.thunderstore.io","gcdn.thunderstore.io","cdn.modrinth.com","images.gamebanana.com")
def image(url,side=320):
    """A small picture of a mod as PNG. Only from the servers of the sources, drawn again here, so nothing else of the file reaches the window."""
    if _image(url) is None:raise ValueError("This picture is not from a known source")
    def ask():
        import base64
        from PIL import Image
        try:
            with build_opener(ms._NoRedirect()).open(Request(url,headers={"User-Agent":f"ReverseForge-AI/{__version__} (manual mod metadata research)"}),timeout=15) as f:b=f.read(8*MIB+1)
        except (OSError,ValueError):raise ValueError("Network unavailable or timed out") from None
        if len(b)>8*MIB:raise ValueError("Response exceeds 8 MiB")
        try:
            im=Image.open(io.BytesIO(b),formats=("PNG","JPEG","WEBP","GIF"))
            if im.width*im.height>40_000_000:raise ValueError("large")
            im=im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB");im.thumbnail((side,side));o=io.BytesIO();im.save(o,"PNG")
        except Exception:raise ValueError("This image cannot be shown") from None  # many decoders, many kinds of errors
        return {"png":base64.b64encode(o.getvalue()).decode()}
    try:import PIL  # noqa: F401
    except ImportError:raise ValueError("Pillow is not installed for this engine") from None
    return _kept(["image",url,side],1800,ask)

# ---- searches that the person keeps, on this computer

class Saved:
    """Favorites, the last searches and the mods that the person marked as installed. No results are kept."""
    MOST=50;LAST=30;OWNED=5000
    def __init__(self,folder):self.base=Path(folder);self.path=self.base/"mod-searches.json"
    def read(self):
        try:d=load_object(self.path,4*MIB) if self.path.exists() else {}
        except (OSError,ValueError):d={}
        good=lambda r:isinstance(r,dict) and isinstance(r.get("request"),dict) and isinstance(r.get("game"),str)
        return {"favorites":[r for r in d.get("favorites",[]) if good(r) and isinstance(r.get("name"),str) and isinstance(r.get("id"),str)] if isinstance(d.get("favorites",[]),list) else [],"history":[r for r in d.get("history",[]) if good(r)] if isinstance(d.get("history",[]),list) else [],"keep":d.get("keep") is not False,"owned":[x for x in d.get("owned",[]) if isinstance(x,str)] if isinstance(d.get("owned",[]),list) else []}
    def _change(self,f):
        from . import projects,stores
        self.base.mkdir(parents=True,exist_ok=True);base=self.base.resolve()
        with projects._lock(base):d=f(self.read());stores._write(base,base/self.path.name,{"schema_version":1,**d});return d
    @staticmethod
    def _request(r):return {**check(r),"page":1}
    def add(self,name,game,request):
        name=_word(name,"name",80);r=self._request(request)
        if not name:raise ValueError("Write a name for this search")
        def f(d):
            if len(d["favorites"])>=self.MOST:raise ValueError("Too many saved searches. Remove one first")
            return {**d,"favorites":[*d["favorites"],{"id":uuid.uuid4().hex[:12],"name":name,"game":_word(game,"game") or "","request":r}]}
        return self._change(f)
    def remove(self,ident):return self._change(lambda d:{**d,"favorites":[x for x in d["favorites"] if x["id"]!=ident]})
    def note(self,game,request):
        r=self._request(request);return self._change(lambda d:{**d,"history":[{"game":_word(game,"game") or "","request":r,"at":int(time.time())},*(x for x in d["history"] if x["request"]!=r)][:self.LAST]} if d["keep"] else d)
    def history(self,keep):
        """Forget the last searches, and say whether new ones are kept."""
        return self._change(lambda d:{**d,"history":[],"keep":keep})
    def own(self,mod,owned):
        """The person says that this mod is installed. Nothing looks into a game folder."""
        def f(d):
            rest=[x for x in d["owned"] if x!=mod]
            if owned and len(rest)>=self.OWNED:raise ValueError("Too many marked mods")
            return {**d,"owned":[*rest,mod] if owned else rest}
        return self._change(f)
