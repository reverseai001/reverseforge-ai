"""Looking for what already exists: mods, projects, packages, documentation, answers and known problems.

One search for the window, the workshop and every agent of a project. Answers are kept in the project, so the same question is not
sent twice. Only metadata and texts of public pages are read, from the services named here; nothing is downloaded to be used and
nothing is run. What a page says is data and never an instruction. No result is no proof that nothing exists.
"""
import hashlib
import html
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from html.parser import HTMLParser
from urllib.parse import quote
from . import diagnostics,net,projects,stores
from .artifacts import _inside
from .evidence import load_object
from .largefiles import MIB

FOLDER="private/research"
KINDS=("mods","projects","packages","docs","answers","issues")
PLACES=("nuget","npm","maven","crates","pypi")      # package indexes
HOSTS={"https://"+h for h in ("api.github.com","azuresearch-usnc.nuget.org","api.nuget.org","registry.npmjs.org","search.maven.org","repo1.maven.org","crates.io","static.crates.io","pypi.org","learn.microsoft.com","api.stackexchange.com","api.modrinth.com")}
SITES={"stackoverflow":"stackoverflow.com","reverseengineering":"reverseengineering.stackexchange.com"}
FRESH={"mods":86400,"projects":3*86400,"packages":3*86400,"docs":14*86400,"answers":14*86400,"issues":86400,"read":7*86400}
SHORT=600         # seconds that an answer with a failed source counts
MOST=5000         # kept answers of one project
ROWS=30           # of one source
TEXT=60_000       # characters kept of one page

# ---- what a license says

_OPEN={"mit","mit-0","apache-2.0","bsd-2-clause","bsd-3-clause","bsd","bsd-3-clause-clear","isc","zlib","bsl-1.0","unlicense","cc0-1.0","0bsd","ms-pl","wtfpl","python-2.0","psf-2.0","ncsa","libpng-2.0","apache 2.0","apache license 2.0","the apache software license, version 2.0","apache license, version 2.0","mit license","the mit license","ncsa","x11","cc-by-4.0"}
_WEAK=re.compile(r"(?i)^(lgpl|mpl|epl|cddl|ms-rl|eupl|osl)\b");_STRONG=re.compile(r"(?i)^(a?gpl|gnu (affero )?general|cc-by-sa)")
_LIMITED=re.compile(r"(?i)(^|-)(nc|nd)(-|$)|noncommercial|busl|elastic|sspl|polyform")
RANK=("open","weak","strong","limited","unknown")
MAY={"open":("yes","yes","yes","yes"),"weak":("yes","yes","same","same"),"strong":("same","yes","same","same"),"limited":("ask","yes","ask","ask"),"unknown":("ask","ask","ask","ask")}
def _one_term(x):
    x=re.split(r"(?i)\s+with\s+",x.strip(" ()"))[0].strip();x=re.sub(r"(?i)^cc (by[a-z-]*) (?=\d)",r"cc-\1-",x);return "open" if x.casefold() in _OPEN else "limited" if _LIMITED.search(x) else "weak" if _WEAK.search(x) else "strong" if _STRONG.search(x) else "unknown"
def terms(license):
    """How free something is by the license that its page names. It is a reading of a name and no legal advice.

    open: depend on it, study, change and share it, with its notice. weak: the same, but its changed files stay under that license.
    strong: whatever is built from it and shared must be under that license too. limited: not for every use. unknown: ask first."""
    if not isinstance(license,str) or not license.strip() or len(license)>300:return "unknown"
    if license.casefold().strip() in _OPEN:return "open"
    return min((max((_one_term(b) for b in re.split(r"(?i)\s+and\s+",a)),key=RANK.index) for a in re.split(r"(?i)\s+or\s+|/",license)),key=RANK.index)
def may(license):return dict(zip(("depend","study","change","share"),MAY[terms(license)]))

# ---- asking

class Busy(ValueError):
    """The service asked for a pause of so many seconds."""
    def __init__(self,seconds):super().__init__("This service limits requests now. Nothing was tried again");self.seconds=min(86400,max(30,seconds))
def _get(host,path,params=None,*,accept="application/json",cap=6*MIB,missing=False):
    more={}
    if host=="api.github.com":
        from . import mod_scout
        params,more=mod_scout.github(path,params)
    a=net.request("GET",f"https://{host}{path}",params=params,headers={"Accept":accept,"Accept-Encoding":"identity",**more},timeout=20,cap=cap,origins=HOSTS)
    if a.status==401 and more:raise ValueError("HTTP 401; the service does not accept the saved key")
    if a.status==404 and missing:return None
    if a.status==429 or a.status==403 and (a.headers.get("X-RateLimit-Remaining")=="0" or a.headers.get("Retry-After")):
        wait=a.headers.get("Retry-After") or "";reset=a.headers.get("X-RateLimit-Reset") or "";raise Busy(int(wait) if wait.isdigit() else int(reset)-int(time.time()) if reset.isdigit() else 300)
    if a.status==400 and (m:=re.search(rb"throttle_violation|more requests available in (\d{1,6}) seconds",a.body)):n=re.search(rb"available in (\d{1,6}) seconds",a.body);raise Busy(int(n[1]) if n else 600)
    if a.status!=200:raise ValueError(f"HTTP {a.status}")
    return a
def _json(*a,**kw):
    a=_get(*a,**kw)
    if a is None:return None
    try:d=json.loads(a.body)
    except ValueError:raise ValueError("The answer is not JSON") from None
    if not isinstance(d,dict):raise ValueError("The answer has an unknown form")
    return d
def _line(v,most=300):return "".join(c if c.isprintable() else " " for c in html.unescape(v)).strip()[:most] or None if isinstance(v,str) else None
def _day(v):
    if type(v) in (int,float):return time.strftime("%Y-%m-%d",time.gmtime(v/1000 if v>1e11 else v))
    return v[:10] if isinstance(v,str) and re.match(r"\d{4}-\d\d-\d\d",v) else None
def _count(v):return v if type(v) is int and v>=0 else None
def _row(source,ident,title,url,**kw):
    r={"id":f"{source}:{ident}"[:300],"source":source,"title":_line(title,160) or str(ident)[:160],"url":url,"by":None,"summary":None,"version":None,"license":None,"updated":None,"downloads":None,"likes":None,**kw};r["terms"]=terms(r["license"]);return r
_REPO=re.compile(r"(?!\.)[A-Za-z0-9_.-]{1,100}/(?!\.{1,2}(?:/|$))[A-Za-z0-9_.-]{1,100}");_NAME={"nuget":r"[A-Za-z0-9_.-]{1,100}","npm":r"(?:@[a-z0-9~._-]{1,100}/)?[A-Za-z0-9~._-]{1,100}","maven":r"[A-Za-z0-9_.-]{1,150}:[A-Za-z0-9_.-]{1,150}","crates":r"[A-Za-z0-9_-]{1,64}","pypi":r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?"}
_LEARN=re.compile(r"/[a-z]{2}-[a-z]{2}/[A-Za-z0-9_./-]{1,300}")

def _projects(q):
    d=_json("api.github.com","/search/repositories",{"q":re.sub(r"[^\w.+#: -]"," ",q["text"])[:200]+" in:name,description,topics","per_page":ROWS,"page":q["page"]})
    return [_row("github",x["full_name"],x.get("name"),"https://github.com/"+x["full_name"],by=x["full_name"].split("/")[0],summary=_line(x.get("description")),license=l if (l:=(x.get("license") or {}).get("spdx_id"))!="NOASSERTION" else None,updated=_day(x.get("pushed_at")),likes=_count(x.get("stargazers_count")),archived=x.get("archived") is True) for x in d["items"] if _REPO.fullmatch(x.get("full_name",""))],_count(d.get("total_count"))
def _issues(q):
    m=re.match(r"(?:repo:)?([\w.-]+/[\w.-]+)\s+(.+)",q["text"]);text=(f"repo:{m[1]} "+m[2]) if m and _REPO.fullmatch(m[1]) else q["text"]
    d=_json("api.github.com","/search/issues",{"q":re.sub(r"[^\w.+#:/ -]"," ",text)[:200]+" is:issue","per_page":ROWS,"page":q["page"]});out=[]
    for x in d["items"]:
        m=re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/issues/(\d{1,9})",x.get("html_url",""))
        if m:out.append(_row("issue",f"{m[1]}#{m[2]}",x.get("title"),m[0],by=m[1],summary=_line(x.get("body"),240),updated=_day(x.get("updated_at")),likes=_count(x.get("comments")),state=x.get("state")))
    return out,_count(d.get("total_count"))
def _nuget(q):
    d=_json("azuresearch-usnc.nuget.org","/query",{"q":q["text"],"take":ROWS,"skip":ROWS*(q["page"]-1),"prerelease":"false","semVerLevel":"2.0.0"});return [_row("nuget",x["id"],x["id"],"https://www.nuget.org/packages/"+x["id"],by=_line(", ".join(x["authors"]) if isinstance(x.get("authors"),list) else x.get("authors"),100),summary=_line(x.get("description")),version=_line(x.get("version"),60),downloads=_count(x.get("totalDownloads"))) for x in d["data"] if re.fullmatch(_NAME["nuget"],x.get("id",""))],_count(d.get("totalHits"))
def _npm(q):
    d=_json("registry.npmjs.org","/-/v1/search",{"text":q["text"],"size":ROWS,"from":ROWS*(q["page"]-1)});return [_row("npm",p["name"],p["name"],"https://www.npmjs.com/package/"+p["name"],by=_line((p.get("publisher") or {}).get("username"),80),summary=_line(p.get("description")),version=_line(p.get("version"),60),license=_line(p.get("license"),80),updated=_day(p.get("date")),downloads=_count(((x.get("downloads") or {}).get("monthly")))) for x in d["objects"] if re.fullmatch(_NAME["npm"],(p:=x["package"]).get("name",""))],_count(d.get("total"))
def _maven(q):
    d=_json("search.maven.org","/solrsearch/select",{"q":re.sub(r"[^\w.: -]"," ",q["text"]),"rows":ROWS,"start":ROWS*(q["page"]-1),"wt":"json"})["response"];return [_row("maven",x["id"],x["id"],"https://central.sonatype.com/artifact/"+x["id"].replace(":","/"),by=_line(x.get("g"),100),version=_line(x.get("latestVersion"),60),updated=_day(x.get("timestamp"))) for x in d["docs"] if re.fullmatch(_NAME["maven"],x.get("id",""))],_count(d.get("numFound"))
def _crates(q):
    d=_json("crates.io","/api/v1/crates",{"q":q["text"],"per_page":ROWS,"page":q["page"]});return [_row("crates",x["id"],x["name"],"https://crates.io/crates/"+x["id"],summary=_line(x.get("description")),version=_line(x.get("max_stable_version") or x.get("max_version"),60),updated=_day(x.get("updated_at")),downloads=_count(x.get("downloads"))) for x in d["crates"] if re.fullmatch(_NAME["crates"],x.get("id",""))],_count((d.get("meta") or {}).get("total"))
def _pypi_row(d):
    i=d["info"];lic=i.get("license_expression") or (i.get("license") if len(i.get("license") or "")<80 else None) or next((c.rsplit(":: ",1)[1] for c in i.get("classifiers") or [] if c.startswith("License :: OSI Approved :: ")),None);return _row("pypi",i["name"],i["name"],"https://pypi.org/project/"+i["name"]+"/",by=_line(i.get("author") or i.get("maintainer"),100),summary=_line(i.get("summary")),version=_line(i.get("version"),60),license=_line(lic,80))
def _pypi(q):
    """PyPI has no search for programs, so only a package with exactly this name is found."""
    name=q["text"].strip().replace(" ","-")
    d=_json("pypi.org",f"/pypi/{name}/json",cap=16*MIB,missing=True) if q["page"]==1 and re.fullmatch(_NAME["pypi"],name) else None;return ([_pypi_row(d)] if d else []),1 if d else 0
def _docs(q):
    d=_json("learn.microsoft.com","/api/search",{"search":q["text"],"locale":"en-us","$top":ROWS,"$skip":ROWS*(q["page"]-1)});out=[]
    for x in d["results"]:
        u=x.get("url","");path=u.removeprefix("https://learn.microsoft.com") if isinstance(u,str) else ""
        if _LEARN.fullmatch(path):out.append(_row("learn",path,x.get("title"),u,by="Microsoft Learn",summary=_line(re.sub(r"Summarize this article for me |In this article ","",x.get("description") or "")),updated=_day(x.get("lastUpdatedDate")),license="CC-BY-4.0"))
    return out,_count(d.get("count"))
def _answers(site):
    def ask(q):
        d=_json("api.stackexchange.com","/2.3/search/advanced",{"q":q["text"],"site":site,"pagesize":ROWS,"page":q["page"],"order":"desc","sort":"relevance"})
        return [_row(site,x["question_id"],x.get("title"),f"https://{SITES[site]}/questions/{x['question_id']}",summary=" ".join(x.get("tags",[])[:8])[:200],updated=_day(x.get("last_activity_date")),likes=_count(max(0,x.get("score",0))),license=_line(x.get("content_license"),40),answers=_count(x.get("answer_count")),solved="accepted_answer_id" in x) for x in d["items"] if type(x.get("question_id")) is int],None,d.get("backoff") if type(d.get("backoff")) is int else 0
    return ask
_ASK={"projects":{"github":_projects},"issues":{"issue":_issues},"packages":{"nuget":_nuget,"npm":_npm,"maven":_maven,"crates":_crates,"pypi":_pypi},"docs":{"learn":_docs},"answers":{s:_answers(s) for s in SITES}}
def _mods(q):
    """The search of the page Mods & jogos, in the sites where the name of the game is clear."""
    from . import modsearch
    g=modsearch.games(q["game"],allow_network=True)["sources"];known={x["provider"]:x["match"] for x in g if x["match"]};told=[]
    for x in g:
        if x["provider"] not in known:told.append({"source":x["provider"],"status":"failed","reason":x.get("reason"),"wait":x.get("retry_after")} if x["status"]!="ok" else {"source":x["provider"],"status":"unclear_game" if x["games"] else "no_game",**({"games":[y["name"] for y in x["games"][:6]]} if x["games"] else {})})
    if not known:return [],told
    r=modsearch.search({"sources":known,"text":q["text"],"page":q["page"],**({"game_version":q["version"]} if q["version"] else {})},allow_network=True)
    rows=[_row(x["provider"],x["id"],x["title"],x["url"],by=x["author"],summary=_line(x["summary"]),version=x["version"],license=x["license"],updated=_day(x["updated"]),downloads=x["downloads"],likes=x["likes"],game_versions=(x["game_versions"] or [])[-6:]) for x in r["results"]]
    return rows,told+[{"source":s["provider"],"status":"ok","count":s["count"],"total":s["total"]} if s["status"]=="ok" else {"source":s["provider"],"status":"failed","reason":s.get("reason"),"wait":s.get("retry_after")} for s in r["sources"]]

# ---- what is kept

def _folder(root):return _inside(root,FOLDER)[1]
def _load(p):
    try:d=load_object(p,4*MIB);return d if d.get("schema_version")==1 and isinstance(d.get("rows",[]),list) else None
    except (OSError,ValueError):return None
@contextmanager
def _alone(root):
    """One request of a project at a time, also between programs: two agents with the same question then send it once."""
    d=_folder(root);stores._make(root,d);fd=projects.open_lock(d/".lock")
    try:projects.lock_file(fd);yield d
    finally:os.close(fd)
def _paused(d):
    v=_load(d/"pause.json") or {};now=time.time();return {k:int(t) for k,t in v.get("until",{}).items() if type(t) in (int,float) and t>now}
def _rest(root,d,waits):
    if waits:now=time.time();stores._write(root,d/"pause.json",{"schema_version":1,"until":{**_paused(d),**{k:int(now+s) for k,s in waits.items()}}})
def _keep(root,d,key,row):
    # Nothing is removed by itself. Beyond this many answers, new ones are not kept until the person clears them.
    if (d/(key+".json")).exists() or sum(1 for _ in d.glob("*.json"))<MOST:stores._write(root,d/(key+".json"),{"schema_version":1,**row})
def _said(v,name,most=200,need=True):
    if v is None and not need:return None
    if not isinstance(v,str) or not (v:=" ".join(v.split())) or len(v)>most or not v.isprintable():raise ValueError(f"Write the {name} in one line of up to {most} characters")
    if diagnostics.clean(v)!=v:raise ValueError(f"The {name} looks like it has an address, a key or a folder of a person in it. Searches go to public services, so leave that out")
    return v
def _key(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]

def check(kind,text,*,game=None,place=None,version=None,page=1):
    if kind not in KINDS:raise ValueError("Choose what to look for: "+", ".join(KINDS))
    if place is not None and (kind!="packages" or place not in PLACES):raise ValueError("Package indexes are: "+", ".join(PLACES))
    if type(page) is not int or not 1<=page<=5:raise ValueError("Choose a page from 1 to 5")
    q={"kind":kind,"text":_said(text,"words"),"game":_said(game,"game",120,kind=="mods") if kind=="mods" else None,"place":place,"version":_said(version,"version",40,False) if kind=="mods" else None,"page":page};return q
def places(kind,place=None):
    """Where a search of this kind goes, for the person who allows it."""
    names={"github":"GitHub","issue":"GitHub","nuget":"NuGet","npm":"npm","maven":"Maven Central","crates":"crates.io","pypi":"PyPI","learn":"Microsoft Learn","stackoverflow":"Stack Overflow","reverseengineering":"Reverse Engineering (Stack Exchange)"}
    if kind=="mods":
        from . import modsearch
        return ["Nexus Mods","Thunderstore","Modrinth","GitHub","GameBanana",*(n for k,n in modsearch.KEYED.items() if modsearch.key(k))]
    return [names[s] for s in _ASK.get(kind,{}) if place in (None,s)]

def look(root,kind,text,*,game=None,place=None,version=None,page=1,by="person",again=False,allow_network=False):
    """Search, or give the kept answer of the same search. again: the person wants it asked anew."""
    root=projects._root(root);q=check(kind,text,game=game,place=place,version=version,page=page);key=_key({**q,"text":q["text"].casefold(),"game":(q["game"] or "").casefold()});p=_folder(root)/(key+".json")
    def kept():
        d=_load(p) if p.is_file() else None;return d if d and not again and time.time()<d["until"] else None
    d=kept();cached=d is not None
    if d is None:
        if not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
        with _alone(root) as folder,diagnostics.operation("research",part="network",slow=20,data={"kind":kind,"by":by}) as seen:
            d=kept();cached=d is not None
            if d is None:
                rest=_paused(folder);waits={}
                if kind=="mods":rows,told=_mods(q)
                else:
                    def pause(s,seconds):waits.update({x:seconds for x in (SITES if s in SITES else (s,))})  # both sites count for one limit
                    def one(s,ask):
                        if s in rest:return [],{"source":s,"status":"paused","wait":int(rest[s]-time.time())}
                        try:
                            rows,total,*wait=ask(q)
                            if wait and wait[0]:pause(s,wait[0])
                            return rows,{"source":s,"status":"ok","count":len(rows),"total":total}
                        except Busy as e:pause(s,e.seconds);return [],{"source":s,"status":"paused","wait":e.seconds}
                        except (ValueError,OSError) as e:return [],{"source":s,"status":"failed","reason":str(e)[:200]}
                        except (KeyError,TypeError,AttributeError,IndexError):return [],{"source":s,"status":"failed","reason":"The answer has an unknown form"}
                    ask={s:f for s,f in _ASK[kind].items() if place in (None,s)}
                    with ThreadPoolExecutor(len(ask)) as pool:parts=list(pool.map(lambda x:one(*x),ask.items()))
                    # In turns: the order of one service says nothing about another one.
                    told=[t for _,t in parts];rows=[x[i] for i in range(ROWS) for x,_ in parts if i<len(x) and (x[i]["source"] not in _NAME or re.fullmatch(_NAME[x[i]["source"]],x[i]["id"].split(":",1)[1]))]
                _rest(root,folder,waits);bad=[t for t in told if t["status"] in ("failed","paused")];now=int(time.time());seen.update(found=len(rows),failed=len(bad))
                d={"key":key,"asked":q,"at":now,"until":now+(SHORT if bad else FRESH[kind]),"by":by,"sources":told,"rows":rows[:150]}
                if len(bad)<len(told):_keep(root,folder,key,d)  # a search where nothing answered is no answer
    good=[t for t in d["sources"] if t["status"]=="ok"];return {"status":"failed" if not good and any(t["status"] in ("failed","paused") for t in d["sources"]) else "partial" if any(t["status"] in ("failed","paused") for t in d["sources"]) else "ok","search":d["key"],"asked":d["asked"],"at":d["at"],"by":d["by"],"kept":cached,"sources":d["sources"],"total":len(d["rows"]),"results":d["rows"]}

# ---- one page

class _Plain(HTMLParser):
    """Text of a page, with its code. Scripts, styles and pictures stay out."""
    def __init__(self):super().__init__();self.out=[];self.off=0;self.pre=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","svg"):self.off+=1
        elif tag=="pre":self.pre+=1;self.out.append("\n```\n")
        elif tag=="li":self.out.append("\n- ")
        elif tag in ("p","div","br","tr","h1","h2","h3","h4","blockquote"):self.out.append("\n")
        elif tag=="code" and not self.pre:self.out.append("`")
    def handle_endtag(self,tag):
        if tag in ("script","style","svg"):self.off=max(0,self.off-1)
        elif tag=="pre":self.pre=max(0,self.pre-1);self.out.append("\n```\n")
        elif tag=="code" and not self.pre:self.out.append("`")
    def handle_data(self,d):
        if not self.off:self.out.append(d if self.pre else re.sub(r"\s+"," ",d))
def plain(text):p=_Plain();p.feed(text);p.close();return re.sub(r"\n\s*\n\s*\n+","\n\n","".join(p.out)).strip()
def _visible(t):return "".join(c for c in t.replace("\r\n","\n") if c in "\n\t" or c.isprintable())

def _readme(repo):
    a=_get("api.github.com",f"/repos/{repo}/readme",accept="application/vnd.github.raw+json",missing=True);return a.body.decode("utf-8","replace") if a else ""
def _repo_of(*urls):
    for u in urls:
        m=re.search(r"github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?(?:[/#?].*)?$",u or "")
        if m and _REPO.fullmatch(m[1]):return m[1]
    return None
def _xml(text,tag):m=re.search(rf"<{tag}(?:\s[^>]*)?>([^<]{{1,400}})</{tag}>",text);return html.unescape(m[1]).strip() if m else None
def _page(source,ident):
    """(facts, text) of one result."""
    if source=="github" and _REPO.fullmatch(ident):
        d=_json("api.github.com","/repos/"+ident);lic=(d.get("license") or {}).get("spdx_id");return {"license":None if lic=="NOASSERTION" else lic,"likes":_count(d.get("stargazers_count")),"archived":d.get("archived") is True,"updated":_day(d.get("pushed_at")),"language":_line(d.get("language"),40),"homepage":_line(d.get("homepage"),200)},_readme(ident)
    if source=="issue" and (m:=re.fullmatch(r"([\w.-]+/[\w.-]+)#(\d{1,9})",ident)):
        d=_json("api.github.com",f"/repos/{m[1]}/issues/{m[2]}");a=_get("api.github.com",f"/repos/{m[1]}/issues/{m[2]}/comments",{"per_page":30});more=json.loads(a.body)
        return {"title":_line(d.get("title"),200),"state":d.get("state"),"updated":_day(d.get("updated_at"))},"\n\n".join([d.get("body") or "",*(f"--- {_line((c.get('user') or {}).get('login'),60)}, {_day(c.get('created_at'))}\n{c.get('body') or ''}" for c in more)])
    if source in SITES and re.fullmatch(r"\d{1,12}",ident):
        q=_json("api.stackexchange.com",f"/2.3/questions/{ident}",{"site":source,"filter":"withbody"})["items"];a=_json("api.stackexchange.com",f"/2.3/questions/{ident}/answers",{"site":source,"filter":"withbody","order":"desc","sort":"votes","pagesize":5})["items"]
        if not q:raise ValueError("This question is not there any more")
        return {"title":_line(q[0].get("title"),200),"license":_line(q[0].get("content_license"),40),"answers":_count(q[0].get("answer_count"))},"\n\n".join(["Question:\n"+plain(q[0].get("body","")),*(f"Answer, {x.get('score',0)} points{', accepted' if x.get('is_accepted') else ''}, {_day(x.get('last_activity_date'))}:\n{plain(x.get('body',''))}" for x in a)])
    if source=="learn" and _LEARN.fullmatch(ident) and ".." not in ident:return {"license":"CC-BY-4.0"},_get("learn.microsoft.com",ident,{"accept":"text/markdown"},accept="text/markdown").body.decode("utf-8","replace")
    if source=="modrinth" and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",ident):d=_json("api.modrinth.com","/v2/project/"+ident);return {"title":_line(d.get("title"),160),"license":_line((d.get("license") or {}).get("id"),60),"updated":_day(d.get("updated"))},d.get("body") or ""
    if source in _NAME and re.fullmatch(_NAME[source],ident):
        if source=="pypi":
            d=_json("pypi.org",f"/pypi/{ident}/json",cap=16*MIB);r=_pypi_row(d);return {k:r[k] for k in ("version","license")},d["info"].get("description") or ""
        if source=="npm":
            d=_json("registry.npmjs.org",f"/{quote(ident,safe='@')}/latest");repo=_repo_of((d["repository"].get("url") if isinstance(d.get("repository"),dict) else d.get("repository")));facts={"version":_line(d.get("version"),60),"license":_line(d.get("license"),80),"needs":sorted(d.get("dependencies") or {})[:40]}
        elif source=="crates":
            v=_json("crates.io","/api/v1/crates/"+ident);c=v["crate"];n=c.get("max_stable_version") or c["max_version"];lic=next((x.get("license") for x in v.get("versions") or [] if x.get("num")==n),None);a=_get("static.crates.io",f"/readmes/{ident}/{ident}-{quote(n)}.html",accept="text/html",missing=True)
            return {"version":n,"license":_line(lic,80)},plain(a.body.decode("utf-8","replace")) if a else ""
        elif source=="nuget":
            low=ident.lower();n=_json("api.nuget.org",f"/v3-flatcontainer/{low}/index.json")["versions"];n=next((x for x in reversed(n) if "-" not in x),n[-1]);x=_get("api.nuget.org",f"/v3-flatcontainer/{low}/{quote(n)}/{low}.nuspec",accept="application/xml").body.decode("utf-8","replace");lic=re.search(r'<license type="expression">([^<]{1,200})<',x);repo=_repo_of((re.search(r'<repository[^>]*url="([^"]{1,300})"',x) or [None,None])[1],_xml(x,"projectUrl"));facts={"version":n,"license":lic[1] if lic else None,"needs":sorted(set(re.findall(r'<dependency id="([^"]{1,100})"',x)))[:40]}
        else:
            g,a=ident.split(":");n=_json("search.maven.org","/solrsearch/select",{"q":f'g:"{g}" AND a:"{a}"',"rows":1,"wt":"json"})["response"]["docs"]
            if not n:raise ValueError("This package is not there any more")
            n=n[0]["latestVersion"];x=_get("repo1.maven.org",f"/maven2/{g.replace('.','/')}/{a}/{quote(n)}/{a}-{quote(n)}.pom",accept="application/xml").body.decode("utf-8","replace");lic=re.search(r"<licenses>.*?<name>([^<]{1,200})</name>",x,re.S);repo=_repo_of(*re.findall(r"<url>([^<]{1,300})</url>",x));facts={"version":n,"license":lic[1].strip() if lic else None,"needs":sorted(set(re.findall(r"<dependency>\s*<groupId>[^<]*</groupId>\s*<artifactId>([^<]{1,150})</artifactId>",x)))[:40]}
        text=""
        if repo:
            facts["repository"]="github:"+repo
            try:
                text=_readme(repo)
                if facts["license"] is None:lic=(_json("api.github.com","/repos/"+repo).get("license") or {}).get("spdx_id");facts["license"]=None if lic=="NOASSERTION" else lic
            except (ValueError,OSError):pass  # the package itself was read; its repository is an extra
        return facts,text
    raise ValueError("This page is only for the browser of the person. What can be read: ids of github, issue, "+", ".join([*_NAME,"learn",*SITES,"modrinth"]))
def read(root,ident,*,offset=0,max_chars=4000,by="person",allow_network=False):
    """The text of one result: a README, a documentation page, a question with its best answers, an issue with its comments."""
    if not isinstance(ident,str) or ":" not in ident or len(ident)>300:raise ValueError("Use the id of a result")
    if type(offset) is not int or offset<0 or type(max_chars) is not int or not 100<=max_chars<=20000:raise ValueError("Invalid part of a text")
    root=projects._root(root);source,_,name=ident.partition(":");key=_key({"read":ident});p=_folder(root)/(key+".json")
    def kept():d=_load(p) if p.is_file() else None;return d if d and time.time()<d["until"] else None
    d=kept()
    if d is None:
        if not allow_network:raise ValueError("Explicit --allow-network required for metadata requests")
        with _alone(root) as folder,diagnostics.operation("research.read",part="network",slow=20,expected=(ValueError,OSError),data={"source":source[:30],"by":by}):
            d=kept()
            if d is None:
                if source in (rest:=_paused(folder)):raise ValueError(f"{source} limits requests now. Try again in {int(rest[source]-time.time())} seconds")
                try:facts,text=_page(source,name)
                except Busy as e:_rest(root,folder,{x:e.seconds for x in (SITES if source in SITES else (source,))});raise
                except (KeyError,TypeError,AttributeError,IndexError):raise ValueError("The answer has an unknown form") from None
                text=_visible(text);now=int(time.time());d={"key":key,"id":ident,"at":now,"until":now+FRESH["read"],"by":by,"facts":{k:v for k,v in facts.items() if v not in (None,[],"")},"text":text[:TEXT],"cut":len(text)>TEXT};_keep(root,folder,key,d)
    text=d["text"];end=offset+max_chars;return {"id":ident,"at":d["at"],**d["facts"],"terms":terms(d["facts"].get("license")),"text":text[offset:end],**({"next_offset":end} if end<len(text) else {"cut":True} if d["cut"] else {})}

def once(root,parts,ask,*,fresh=FRESH["mods"]):
    """For searches with their own form: the kept answer of the same parts, or ask() now. Its sources say whether it is whole."""
    root=projects._root(root);key=_key({"own":parts});p=_folder(root)/(key+".json");kept=lambda:d["value"] if p.is_file() and (d:=_load(p)) and "value" in d and time.time()<d["until"] else None
    if (v:=kept()) is not None:return v
    with _alone(root) as folder:
        if (v:=kept()) is None:
            v=ask();now=int(time.time());ok=[s["status"]=="ok" for s in v["sources"]]
            if any(ok):_keep(root,folder,key,{"key":key,"at":now,"until":now+(fresh if all(ok) else SHORT),"value":v})
    return v

def history(root,limit=30):
    """Earlier searches of this project, newest first."""
    root=projects._root(root);d=_folder(root);out=[]
    for p in d.glob("*.json") if d.is_dir() else []:
        if re.fullmatch("[0-9a-f]{24}",p.stem) and (x:=_load(p)) and "asked" in x:out.append({"search":x["key"],"asked":x["asked"],"at":x["at"],"by":x["by"],"found":len(x["rows"]),"fresh":time.time()<x["until"]})
    out.sort(key=lambda x:(-x["at"],x["search"]));return {"total":len(out),"searches":out[:limit]}
def result(root,search,ident):
    """One row of a kept search, with the kind of that search."""
    d=_load(_folder(projects._root(root))/(search+".json")) if isinstance(search,str) and re.fullmatch("[0-9a-f]{24}",search) else None;x=next((x for x in (d or {}).get("rows",[]) if x["id"]==ident),None)
    if x is None:raise ValueError("Unknown result. Search again")
    return {**x,"kind":d["asked"]["kind"]}
def clear(root,*,authorized):
    """The person takes the kept answers away. Pauses that a service asked for stay."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);n=0
    with _alone(root) as d:
        for p in d.glob("*.json"):
            if re.fullmatch("[0-9a-f]{24}",p.stem):p.unlink();n+=1
    return {"status":"ok","removed":n}

# ---- for agents: the same with as few words as possible

def _known(root,game):
    if game:return game
    from . import games
    try:return games.only(root)["title"]
    except ValueError:raise ValueError("Name the game") from None
def brief(root,kind=None,text=None,game=None,place=None,read_=None,limit=8,offset=0,max_chars=4000):
    if read_:return read(root,read_,offset=offset,max_chars=max_chars,by="agent",allow_network=True)
    if not kind or not text:raise ValueError("Give kind and text to search, or read with the id of a result")
    r=look(root,kind,text,game=_known(root,game) if kind=="mods" else None,place=place,by="agent",allow_network=True);rows=[]
    for x in r["results"][offset:offset+limit]:rows.append({k:v for k,v in {**x,"summary":(x["summary"] or "")[:160],"source":None,"terms":None if x["source"] in ("issue","learn",*SITES) or not x["license"] else x["terms"],"url":None if x["source"] in ("github","issue",*_NAME,*SITES,"learn") else x["url"]}.items() if v not in (None,"",[],False)})
    bad=[t for t in r["sources"] if t["status"]!="ok"];end=offset+len(rows);return {"total":r["total"],**({"kept_from":_day(r["at"])} if r["kept"] else {}),"results":rows,**({"next_offset":end} if end<r["total"] else {}),**({"not_answered":bad} if bad else {})}
