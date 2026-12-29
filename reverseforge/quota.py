"""When a subscription is near its limit: what the person wants to know, and when a team stops by itself.

    HOME/agents/alerts.json     {"warn": 80, "stop": 95}, in percent of any window; null switches one off

Only numbers that the programs told anyway are used (see chats.Usage). No question is sent for them, so looking costs nothing.
Quota of a subscription, tokens and money are three different things and are never turned into each other.
"""
import time
from . import projects,stores
from .evidence import load_object
from .largefiles import MIB

USUAL={"warn":80,"stop":95}
def _path(base):return base/"alerts.json"
def _good(v):return v is None or type(v) is int and 10<=v<=100
def settings(base):
    try:d=load_object(_path(base),MIB) if _path(base).is_file() else {}
    except (OSError,ValueError):d={}
    return {k:d[k] if k in d and _good(d[k]) else v for k,v in USUAL.items()}
def change(base,warn,stop):
    if not _good(warn) or not _good(stop):raise ValueError("Choose 10 to 100 percent, or none")
    if warn is not None and stop is not None and warn>stop:raise ValueError("The warning has to come before the stop")
    base.mkdir(parents=True,exist_ok=True);base=base.resolve()
    with projects._lock(base):stores._write(base,_path(base),{"warn":warn,"stop":stop})
    return settings(base)

OLD=1800  # after this many seconds a number is shown as one of an earlier time
def told(u,now=None):
    """The same numbers, each with what it is worth now: now, old (it can only have grown since), over (the window has started again, so the use is unknown) or unknown. missing: windows that the program has and did not tell."""
    now=time.time() if now is None else now;rows=[]
    for w in u.get("windows",[]):
        at=w.get("observed_at") or u.get("observed_at");state="over" if at and not _open(w,at,now) and (w.get("resets_at") or w.get("minutes")) else "unknown" if w.get("used_percent") is None and w.get("reached") is not True else "old" if not at or now-at>OLD else "now"
        rows.append({**w,"observed_at":at,"source":w.get("source") or u.get("source"),"state":state})
    whole=u.get("source") not in ("last_turn","none")
    return {**u,"windows":rows,"missing":[] if whole or u.get("provider")!="claude" else [m for m in (300,10080) if not any(w.get("minutes")==m and not w.get("name") for w in rows)]}
def _open(w,seen,now):
    """Whether this number still says something: its window has not started again since then."""
    if w.get("resets_at"):return w["resets_at"]>now
    at=w.get("observed_at") or seen;return bool(at and w.get("minutes") and at+60*w["minutes"]>now)
def near(usage,limits,now=None):
    """The fullest window that is over a limit: {level: reached|stop|warn, …}, or None. Unknown numbers are no limit."""
    now=time.time() if now is None else now;best=None
    for w in (usage or {}).get("windows",[]):
        if not _open(w,usage.get("observed_at"),now):continue
        v=w.get("used_percent");level="reached" if w.get("reached") is True or v is not None and v>=100 else "stop" if v is not None and limits["stop"] is not None and v>=limits["stop"] else "warn" if v is not None and limits["warn"] is not None and v>=limits["warn"] else None
        if level is None:continue
        row={"level":level,"window":w.get("name"),"minutes":w.get("minutes"),"used_percent":v,"resets_at":w.get("resets_at"),"observed_at":w.get("observed_at") or usage.get("observed_at")}
        order=("warn","stop","reached").index
        if best is None or (order(level),v or 0)>(order(best["level"]),best["used_percent"] or 0):best=row
    return best
