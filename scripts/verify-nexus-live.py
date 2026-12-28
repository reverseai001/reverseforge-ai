"""Search of mods against the real sites. Public metadata only, no key, no mod file. Started by hand, never in CI.

    python scripts/verify-nexus-live.py --allow-network              Nexus Mods: about 25 questions, less than a minute
    python scripts/verify-nexus-live.py --allow-network --others     also Thunderstore, Modrinth, GameBanana and GitHub

It checks what a filter does, and not only that a site answers: a wrong filter there often gives no error, only wrong results."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from reverseforge import modsearch as m

p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--game",default="Skyrim Special Edition");p.add_argument("--domain",default="skyrimspecialedition");p.add_argument("--feature",default="hud")
p.add_argument("--others",action="store_true");p.add_argument("--allow-network",action="store_true",required=True)
a=p.parse_args();failed=[]
class Unavailable(Exception):pass
def ask(site,game,**q):
    r=m.search({"sources":{site:game},**q},allow_network=True);s=r["sources"][0];time.sleep(.5)
    if s["status"]!="ok":raise Unavailable(s["reason"])
    return r["results"],s
def check(site,what,ok,seen=""):
    print("ok   " if ok else "FAIL ",site,what,seen,flush=True)
    if not ok:failed.append(f"{site}: {what}")
def down(rows,k):v=[r[k] for r in rows if r[k] is not None];return len(v)>1 and v==sorted(v,reverse=True)

def nexus():
    site,g="nexus",a.domain;found=[x for x in m.games(a.game,allow_network=True)["sources"] if x["provider"]==site][0];check(site,"the game is found by its name",g in [x["id"] for x in found["games"]],str(found["match"]))
    rows,s=ask(site,g,text=a.feature);whole=s["total"];check(site,"finds mods",bool(rows) and whole>=len(rows),f"{whole} in all")
    every=[r["id"] for n in range(1,min(whole,1000)//50+2) for r in ask(site,g,text=a.feature,per_page=50,page=n)[0]];check(site,"all pages together: each mod once",len(every)==len(set(every)) and len(every)>=min(whole,1000)*.97,f"{len(set(every))} of {whole}")
    check(site,"nonsense finds nothing",ask(site,g,text="zzqxjkvwpq")[1]["total"]==0)
    for sort,k in (("downloads","downloads"),("likes","likes"),("updated","updated"),("created","created")):
        r,_=ask(site,g,text=a.feature,sort=sort);check(site,"order by "+sort,down(r,k))
        if sort=="downloads":top=r
    least=top[len(top)//2]["downloads"];r,s=ask(site,g,text=a.feature,min_downloads=least,sort="downloads");check(site,"least downloads",0<s["total"]<whole and all(x["downloads"]>=least for x in r),f"{s['total']} of {whole}")
    o=m.options(site,g,allow_network=True);check(site,"names categories, tags and languages",all(o[k] for k in ("categories","tags","languages")),str([len(o[k]) for k in ("categories","tags","languages")]))
    cat=next(c for r in top for c in r["categories"]);r,yes=ask(site,g,text=a.feature,categories={site:[cat]});check(site,"one category",bool(r) and all(x["categories"]==[cat] for x in r),f"{cat}: {yes['total']}")
    r,no=ask(site,g,text=a.feature,without_categories={site:[cat]});check(site,"without that category",all(cat not in x["categories"] for x in r) and yes["total"]+no["total"]==whole,f"{yes['total']} + {no['total']} = {whole}")
    tag=next((t for r in top for t in r["tags"]),None)
    if tag:r,yes=ask(site,g,text=a.feature,tags=[tag]);_,no=ask(site,g,text=a.feature,without_tags=[tag]);check(site,"with and without a tag",all(tag in x["tags"] for x in r) and yes["total"]+no["total"]==whole,f"{tag}: {yes['total']} + {no['total']}")
    r,s=ask(site,g,period={"of":"updated","days":365},sort="updated");check(site,"last year",0<s["total"] and all(x["updated"]>=time.time()-366*86400 for x in r),str(s["total"]))
    r,s=ask(site,g,text=a.feature,max_size=1024*1024);check(site,"at most 1 MB",0<s["total"]<whole and all(x["size"] is None or x["size"]<=1025*1024 for x in r),str(s["total"]))

def simple(site,game,text,**more):
    def f():
        rows,s=ask(site,game,text=text,**more);check(site,"finds mods",bool(rows) and all(r["title"] and r["url"] for r in rows),f"{s['total']} in all, {len(rows)} here")
        if s["more"]:r,_=ask(site,game,text=text,page=2,**more);check(site,"page 2 repeats nothing",bool(r) and not {x["id"] for x in rows}&{x["id"] for x in r})
        check(site,"nonsense finds nothing",not ask(site,game,text="zzqxjkvwpq",**more)[0])
        r,_=ask(site,game,text=text,sort="likes",**more);check(site,"order by likes",down(r,"likes"))
    return f
jobs={"nexus":nexus}
if a.others:jobs.update(thunderstore=simple("thunderstore","lethal-company","hud"),modrinth=simple("modrinth","minecraft","hud",loader="fabric"),gamebanana=simple("gamebanana","20948","hud"),github=simple("github","Minecraft","hud"))
def run(x):  # the sites at the same time, each one question after the other
    site,f=x
    try:f();return site,"FAILED" if any(v.startswith(site+":") for v in failed) else "ok"
    except Unavailable as e:print("--   ",site,"unavailable:",e,flush=True);return site,"unavailable"
with ThreadPoolExecutor(len(jobs)) as pool:state=dict(pool.map(run,jobs.items()))
print("MOD_SEARCH_LIVE"," ".join(f"{k}={v}" for k,v in state.items()))
if set(state.values())!={"ok"}:raise SystemExit("Not all sites passed. Nothing was tried again.")
print("Metadata of public mods only. No mod was downloaded, and no compatibility was tested.")
