"""One found mod in full, from what its site tells to programs: text, pictures, needed mods with links, permissions, links and versions.

Each part says whether the site tells it at all: "the site does not say" is never shown as "none". The page is other people's text, so
only plain blocks of words leave this module. No script, address of a picture outside the known servers or key reaches the window.
"""
import base64
import html
import re
import unicodedata
from html.parser import HTMLParser
from urllib.parse import quote,urlsplit
from . import mod_scout as ms,modlibrary as ml,modsearch
from .modlibrary import _dicts
from .modsearch import _int,_kept,_list,_sub,_time

MOST_TEXT=20000;MOST_BLOCKS=400;MOST_PICTURES=24;MOST_NEEDS=60
PARTS=("text","pictures","needs","license","permissions","links")
_HEAD={"h1","h2","h3","h4","h5","h6"};_BREAK={"p","div","br","tr","table","ul","ol","hr","blockquote","section","center","details","summary","pre"};_SKIP={"script","style","iframe","object","svg","video","audio","noscript","template"}

def _say(s,most):
    """Words only: no control characters, and none of the invisible ones that can turn the order of a text around."""
    return " ".join("".join(" " if c in "\t\n\r" else c for c in s if c in "\t\n\r" or unicodedata.category(c) not in ("Cc","Cf","Cs","Co")).split())[:most]
class _Reader(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.rows=[];self.images=[];self.kind="p";self.now=[];self.skip=0;self.size=0;self.cut=False
    def close_(self):
        t=_say("".join(self.now),4000);self.now=[]
        if not t or not re.search(r"\w",t):return
        if self.size>=MOST_TEXT or len(self.rows)>=MOST_BLOCKS:self.cut=True;return
        if len(t)>MOST_TEXT-self.size:t=t[:MOST_TEXT-self.size];self.cut=True
        self.size+=len(t);kind=self.kind
        if kind=="p" and (m:=re.match(r"[-•–*]\s+(?=\S)",t)):kind,t="li",t[m.end():]  # a list written by hand
        self.rows.append([kind,t])
    def handle_starttag(self,tag,attrs):
        if tag in _SKIP:self.skip+=1
        elif tag=="img":self.images.append(dict(attrs).get("src"))
        elif tag in _HEAD or tag=="li":self.close_();self.kind="h" if tag in _HEAD else "li"
        elif tag in _BREAK:self.close_();self.kind=self.kind if tag=="br" and self.kind=="li" else "p"
        elif tag in ("td","th"):self.now.append(" ")
    def handle_startendtag(self,tag,attrs):
        if tag not in _SKIP:self.handle_starttag(tag,attrs)
    def handle_endtag(self,tag):
        if tag in _SKIP:self.skip=max(0,self.skip-1)
        elif tag in _HEAD or tag=="li" or tag in _BREAK:self.close_();self.kind="p"
    def handle_data(self,d):
        if not self.skip:self.now.append(d)
def _html(s):
    """(blocks, addresses of pictures, was it cut). s is what a site sent; a broken page gives what could be read."""
    r=_Reader();s=s if isinstance(s,str) else "";r.cut=len(s)>400_000
    r.feed(s[:400_000]);r.close();r.close_();return r.rows,r.images,r.cut
def _bbcode(s):
    s=s if isinstance(s,str) else "";s=re.sub(r"\[img[^\]\n]{0,80}\]\s*([^\s\[\]\"<>]{1,600})\s*\[/img\]",r'<img src="\1">',s[:400_000],flags=re.I);s=re.sub(r"\[(youtube|media|video)[^\]\n]{0,80}\][^\[]{0,300}\[/\1\]","",s,flags=re.I)
    s=re.sub(r"\[(/?)(?:h[1-6]|heading)\]",r"<\1h3>",s,flags=re.I);s=s.replace("[*]","<li>").replace("[/*]","</li>");s=re.sub(r"\[/?(?:list|center|quote|code|spoiler|tr|table|line|hr|olist)(?:=[^\]\n]{0,200})?\]","<p>",s,flags=re.I)
    return re.sub(r"\[/?[a-z_]{1,16}(?:=[^\]\n]{0,900})?\]","",s,flags=re.I)
def _lines(s):return re.sub(r"\r?\n","<br>",s if isinstance(s,str) else "")
def _markdown(s):
    """The common parts of Markdown as simple HTML. Its own HTML goes through, and is read by the same reader."""
    out=[];code=False
    for x in (s if isinstance(s,str) else "")[:400_000].splitlines():
        if re.match(r"\s*(```|~~~)",x):code=not code;out.append("<p>");continue
        if code:out.append(html.escape(x)+"<br>");continue
        x=re.sub(r"!\[[^\]]{0,300}\]\(\s*<?([^\s)>]{1,600})[^)]{0,300}\)",lambda m:f'<img src="{html.escape(m[1])}">',x);x=re.sub(r"\[([^\]]{0,300})\]\([^)]{0,900}\)",r"\1",x);x=re.sub(r"<(https?://[^\s>]{1,600})>",r"\1",x)
        x=re.sub(r"(\*\*\*|\*\*|__|~~|`)(?=\S)(.{1,600}?)(?<=\S)\1",r"\2",x);x=re.sub(r"(?<![\w*])\*(?=\S)([^*]{1,600}?)(?<=\S)\*(?![\w*])",r"\1",x);x=re.sub(r"(?<!\w)_(?=\S)([^_]{1,600}?)(?<=\S)_(?!\w)",r"\1",x)
        if m:=re.match(r"\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$",x):out.append(f"<h3>{m[1]}</h3>")
        elif m:=re.match(r"\s*(?:[-*+]|\d{1,3}[.)])\s+(.*)",x):out.append(f"<li>{m[1]}")
        elif not x.strip() or re.fullmatch(r"\s*(?:[-=*_]\s*){3,}",x) or re.fullmatch(r"[\s|:-]+",x):out.append("<p>")
        elif x.lstrip().startswith("|"):out.append("<p>"+" · ".join(c.strip() for c in x.strip().strip("|").split("|") if c.strip()))
        else:out.append(re.sub(r"^\s*>\s?","",x)+"\n")
    return "".join(out)
def _link(v):
    """An address for the browser of the person: plain HTTPS and no account in it. The window tells the host before it opens one."""
    if not isinstance(v,str) or not 9<len(v)<900 or any(ord(c)<33 or ord(c)>126 for c in v):return None
    try:u=urlsplit(v);port=u.port
    except ValueError:return None
    return v if u.scheme=="https" and u.hostname and "." in u.hostname and not u.username and not u.password and port in (None,443) else None
def _known(url):
    """(site, number or name there) of an address that is the page of a mod on a site this module can read."""
    for p in ("nexus","modrinth","thunderstore","github","gamebanana"):
        try:return p,ml._mod(p,url)["key"]
        except (ValueError,TypeError):pass
    return None,None
def _need(provider,title,*,url=None,ident=None,kind="required",note=None):
    if not ident:provider,ident=_known(url)
    return {"provider":provider if ident else None,"id":str(ident) if ident else None,"title":ms._clean(title) or "?","url":_link(url),"kind":kind,"note":_say(note,300) or None if isinstance(note,str) else None}
def _picture(url,full=None,title=None):
    url=modsearch._image(url);return {"url":url,"full":modsearch._image(full) or url,"title":_say(title,160) if isinstance(title,str) else ""} if url else None

# One site. Each gives the parts that it tells; a part that is not in the answer is one the site does not tell.
def _modrinth(m):
    d=ms._get("modrinth",f"/v2/project/{m['key']}",{});f=(ml._modrinth(m)[0] or [None])[0];lic=d.get("license") or {}
    return {"title":d.get("title"),"summary":d.get("description"),"text":_html(_markdown(d.get("body"))),"pictures":[_picture(x.get("url"),x.get("raw_url"),x.get("title")) for x in _dicts(d.get("gallery"))],
        "needs":[{**_need("modrinth",n["title"],url=n["url"],ident=n["id"],kind=n["kind"] or "required")} for n in (f["needs"] if f else [])],"needs_of":f["version"] if f else None,"license":(lic.get("name") or lic.get("id"),lic.get("url")),
        "links":[("source",d.get("source_url")),("issues",d.get("issues_url")),("wiki",d.get("wiki_url")),("chat",d.get("discord_url"))],"runs":{k:d.get(k+"_side") for k in ("client","server")},
        "facts":{"game_versions":d.get("game_versions"),"loaders":d.get("loaders"),"version":f and f["version"],"downloads":d.get("downloads"),"likes":d.get("followers"),"updated":d.get("updated"),"created":d.get("published")}}
def _thunderstore(m):
    x=ms._get("thunderstore",f"/api/experimental/package/{m['path']}/",{});v=x["latest"];f=ml._thunderstore(m)[0][0]
    try:text=ms._get("thunderstore",f"/api/experimental/package/{m['path']}/{quote(str(v['version_number']))}/readme/",{}).get("markdown")
    except ValueError:text=None
    return {"title":x.get("name"),"author":x.get("namespace"),"summary":v.get("description"),"text":_html(_markdown(text)),"pictures":[_picture(v.get("icon"))],"needs":[_need("thunderstore",n["title"],url=n["url"],ident=n["id"]) for n in f["needs"]],"needs_of":f["version"],"links":[("site",v.get("website_url"))],
        "facts":{"version":f["version"],"downloads":x.get("total_downloads"),"likes":x.get("rating_score"),"updated":x.get("date_updated"),"created":x.get("date_created")}}
def _github(m):
    d=ms._get("github",f"/repos/{m['key']}",{});lic=d.get("license") or {}
    try:text=base64.b64decode(ms._get("github",f"/repos/{m['key']}/readme",{}).get("content") or "").decode("utf-8","replace")
    except ValueError:text=None
    return {"title":d.get("name"),"author":_sub(d,"owner","login"),"summary":d.get("description"),"text":_html(_markdown(text)),"license":(lic.get("spdx_id") if lic.get("spdx_id")!="NOASSERTION" else lic.get("name"),f"https://github.com/{m['key']}/blob/HEAD/LICENSE" if lic else None),"links":[("site",d.get("homepage")),("issues",f"https://github.com/{m['key']}/issues" if d.get("has_issues") else None)],
        "facts":{"likes":d.get("stargazers_count"),"updated":d.get("pushed_at"),"created":d.get("created_at")}}
def _gamebanana(m):
    d=ms._get("gamebanana",f"/apiv11/Mod/{m['key']}/ProfilePage",{});known=d.get("_aLicenseChecklist");needs=[]
    for x in (d.get("_aRequirements") or [])[:MOST_NEEDS]:
        if isinstance(x,list) and x:url=x[1] if len(x)>1 else None;own=re.fullmatch(r"https://gamebanana\.com/mods/(\d{1,9})",str(url));needs.append(_need("gamebanana",x[0],url=url,ident=own and own[1]))
    lic,_,_=_html(d.get("_sLicense"));at=re.search(r'href="(https://creativecommons\.org/[\w./-]{1,80})"',str(d.get("_sLicense")).replace("http://creativecommons","https://creativecommons"))
    return {"title":d.get("_sName"),"author":_sub(d,"_aSubmitter","_sName"),"summary":d.get("_sDescription"),"text":_html(d.get("_sText")),"pictures":[_picture(f"{x.get('_sBaseUrl')}/{x.get('_sFile220') or x.get('_sFile')}",f"{x.get('_sBaseUrl')}/{x.get('_sFile800') or x.get('_sFile')}",x.get("_sCaption")) for x in _dicts(_sub(d,"_aPreviewMedia","_aImages"))],
        "needs":needs,"license":(" ".join(t for _,t in lic)[:300] or None,at and at[1]),"permissions":[{"what":w,"answer":a} for a in ("yes","ask","no") for w in _list(known.get(a) if isinstance(known.get(a),list) else [],40)] if isinstance(known,dict) else None,"links":[],
        "facts":{"version":d.get("_sVersion") or None,"downloads":d.get("_nDownloadCount"),"likes":d.get("_nLikeCount"),"updated":d.get("_tsDateModified"),"created":d.get("_tsDateAdded")}}
_NEXUS="query($ids:[CompositeDomainWithIdInput!]!){legacyModsByDomain(ids:$ids){nodes{modId gameId name author summary description pictureUrl version updatedAt createdAt downloads endorsements supportsVortex modRequirements{nexusRequirements{totalCount nodes{modId gameId modName notes url externalRequirement}}}}}}"
def _nexus(m):
    d=next(iter(_sub(modsearch._post(_NEXUS,{"ids":[{"gameDomain":m["game"],"modId":int(m["key"])}]}),"legacyModsByDomain","nodes") or []),None)
    if d is None:raise ValueError("The site no longer has this mod")
    needs=[]
    for x in _dicts(_sub(d,"modRequirements","nexusRequirements","nodes")):
        same=not x.get("externalRequirement") and str(x.get("gameId"))==str(d.get("gameId")) and re.fullmatch(r"[1-9]\d{0,8}",str(x.get("modId")));needs.append(_need("nexus",x.get("modName"),url=f"https://www.nexusmods.com/{m['game']}/mods/{x['modId']}" if same else x.get("url"),ident=x["modId"] if same else None,note=x.get("notes")))
    rows=_html(_bbcode(d.get("description")))
    return {"title":d.get("name"),"author":d.get("author"),"summary":html.unescape(d["summary"]) if isinstance(d.get("summary"),str) else None,"text":rows,"pictures":[_picture(d.get("pictureUrl"))],"needs":needs,"more_needs":max(0,(_int(_sub(d,"modRequirements","nexusRequirements","totalCount")) or 0)-len(needs)),"links":[],"manager":d.get("supportsVortex") is True,
        "facts":{"version":d.get("version"),"downloads":d.get("downloads"),"likes":d.get("endorsements"),"updated":d.get("updatedAt"),"created":d.get("createdAt")}}
_CF_NEED={1:"embedded",2:"optional",3:"required",4:"required",5:"incompatible",6:"embedded"}
def _curseforge(m):
    d=modsearch._keyed("curseforge",f"/v1/mods/{m['key']}",{})["data"];text=modsearch._keyed("curseforge",f"/v1/mods/{m['key']}/description",{}).get("data");f=max(_dicts(d.get("latestFiles")),key=lambda f:str(f.get("fileDate")),default={});needs=[]
    for x in _dicts(f.get("dependencies"))[:12]:
        if type(x.get("modId")) is not int:continue
        try:n=modsearch._keyed("curseforge",f"/v1/mods/{x['modId']}",{})["data"]
        except ValueError:n={}
        needs.append(_need("curseforge",n.get("name") or f"CurseForge {x['modId']}",url=_sub(n,"links","websiteUrl"),ident=x["modId"],kind=_CF_NEED.get(x.get("relationType"),"required")))
    free=d.get("allowModDistribution")
    return {"title":d.get("name"),"author":ms._clean(_sub(next(iter(d.get("authors") or []),None),"name")),"summary":d.get("summary"),"text":_html(text),"pictures":[_picture(x.get("thumbnailUrl"),x.get("url"),x.get("title")) for x in _dicts(d.get("screenshots"))],"needs":needs,"needs_of":f.get("displayName"),"more_needs":max(0,len(f.get("dependencies") or [])-12),
        "permissions":[{"what":"Download with other programs","answer":"yes" if free else "no"}] if isinstance(free,bool) else None,"links":[("source",_sub(d,"links","sourceUrl")),("issues",_sub(d,"links","issuesUrl")),("wiki",_sub(d,"links","wikiUrl"))],"facts":{"downloads":d.get("downloadCount"),"likes":d.get("thumbsUpCount"),"updated":d.get("dateModified"),"created":d.get("dateCreated")}}
def _modio(m):
    at=f"/v1/games/{m['game']}/mods/{m['key']}";d=modsearch._keyed("modio",at,{});needs=[]
    if d.get("dependencies") is not False:needs=[_need("modio",x.get("name"),ident=x.get("mod_id")) for x in _dicts(modsearch._keyed("modio",at+"/dependencies",{}).get("data"))]
    return {"title":d.get("name"),"author":_sub(d,"submitted_by","username"),"summary":d.get("summary"),"text":_html(d.get("description")),"pictures":[_picture(x.get("thumb_320x180"),x.get("original")) for x in _dicts(_sub(d,"media","images"))],"needs":needs,"links":[("site",d.get("homepage_url"))],
        "facts":{"version":_sub(d,"modfile","version"),"downloads":_sub(d,"stats","downloads_total"),"likes":_sub(d,"stats","ratings_positive"),"updated":d.get("date_updated"),"created":d.get("date_live")}}
def _steam(m):
    ask=lambda ids:_dicts(_sub(modsearch._keyed("steam","/IPublishedFileService/GetDetails/v1/",{**{f"publishedfileids[{i}]":v for i,v in enumerate(ids)},"includechildren":"true","includeadditionalpreviews":"true","short_description":"false"}),"response","publishedfiledetails"))
    d=next(iter(ask([m["key"]])),{});kids=[str(x.get("publishedfileid")) for x in _dicts(d.get("children")) if str(x.get("publishedfileid")).isdigit()][:MOST_NEEDS]
    return {"title":d.get("title"),"text":_html(_lines(_bbcode(d.get("file_description") or d.get("description")))),"pictures":[_picture(d.get("preview_url")),*(_picture(x.get("url")) for x in _dicts(d.get("previews")) if x.get("preview_type") in (0,None))],"needs":[_need("steam",x.get("title"),url=f"https://steamcommunity.com/sharedfiles/filedetails/?id={x['publishedfileid']}",ident=x["publishedfileid"]) for x in (ask(kids) if kids else []) if str(x.get("publishedfileid")).isdigit()],"links":[],
        "facts":{"downloads":d.get("subscriptions"),"likes":_sub(d,"vote_data","votes_up"),"updated":d.get("time_updated"),"created":d.get("time_created")}}
_ASK={"modrinth":_modrinth,"thunderstore":_thunderstore,"github":_github,"gamebanana":_gamebanana,"nexus":_nexus,"curseforge":_curseforge,"modio":_modio,"steam":_steam}

def details(provider,url,ident=None,game=None):
    """What the site tells of this mod. unknown: the parts that it does not tell, which is not the same as having none."""
    m=ml._mod(provider,url,ident,game)
    def ask():
        try:d=_ASK[provider](m)
        except (KeyError,TypeError,AttributeError,IndexError):raise ValueError("Unexpected answer from the site") from None
        rows,images,cut=d.get("text") or ([],[],False);shown=[x for x in d.get("pictures") or [] if x];seen={x["full"] for x in shown}
        for v in images:  # pictures inside the text, from the known servers only
            if (p:=_picture(v)) and p["full"] not in seen:seen.add(p["full"]);shown.append(p)
        lic,at=d.get("license") or (None,None);f=d.get("facts") or {};links=[{"kind":k,"url":v} for k,v in ((k,_link(v)) for k,v in d.get("links") or []) if v]
        told={"text":bool(rows),"pictures":bool(shown),"needs":"needs" in d,"license":bool(lic),"permissions":d.get("permissions") is not None,"links":bool(links)}
        return {"provider":provider,"page":url,"title":ms._clean(d.get("title")),"author":ms._clean(d.get("author")),"summary":_say(d["summary"],600) or None if isinstance(d.get("summary"),str) else None,"text":rows,"cut":cut,"pictures":shown[:MOST_PICTURES],"needs":(d.get("needs") or [])[:MOST_NEEDS],"more_needs":d.get("more_needs") or 0,"needs_of":ms._clean(d.get("needs_of"),60),
            "license":{"name":_say(lic,300),"url":_link(at)} if isinstance(lic,str) and lic else None,"permissions":d.get("permissions") or [],"links":links,"manager":d.get("manager") is True,"runs":{k:v for k,v in (d.get("runs") or {}).items() if v in ("required","optional","unsupported")},
            "facts":{"version":ms._clean(f.get("version"),60),"game_versions":_list(list(f.get("game_versions") or []),400)[-60:],"loaders":_list(list(f.get("loaders") or [])),"downloads":_int(f.get("downloads")),"likes":_int(f.get("likes")),"updated":_time(f.get("updated")),"created":_time(f.get("created"))},"unknown":[k for k in PARTS if not told[k]]}
    return _kept(["details",provider,url,ident,game],600,ask)
