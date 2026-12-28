"""What may leave this computer, for each project. Where a job runs is a separate choice.

local-only        nothing of this project goes to Google Drive or is read from it, not even the queue (default)
manual            files are sent only after their exact list was shown and approved
sync-keep-local   finished results are also copied to the store by themselves; the files here stay

Nothing is ever removed because of a policy, neither here nor in the store.
"""
import os
from . import projects,stores
from .artifacts import _inside
from .evidence import digest_object,load_object
from .jobs import MODES

GIB=1024**3
POLICIES=("local-only","manual","sync-keep-local")
SETTINGS="private/settings.json"
DEFAULT={"mode":"local","storage":"local-only","store":None,"cache_bytes":20*GIB,"share_private":False}
_OLD=("mode","store","cache_bytes","share_private")
CHOOSE="Choose another storage policy first: project-mode --storage manual, or sync-keep-local"

def _read(root):
    """(settings, what an older version had set and is off now)"""
    p=_inside(root,SETTINGS)[1]
    if not p.exists():return dict(DEFAULT),None
    d=load_object(p,65536);old=d.get("schema_version")==1;keys=_OLD if old else tuple(DEFAULT)
    if set(d)!={"schema_version","project_id",*keys} or type(d["schema_version"]) is not int or d["schema_version"] not in (1,2) or d["project_id"]!=projects.status(root)["project_id"]:raise ValueError("Invalid project settings; set them again")
    s={k:d[k] for k in keys}
    if not old:return _check(s),None
    # Settings from before there was a policy never said that files may leave by themselves, so they start local.
    was={k:s[k] for k in ("mode","store","share_private")};s={**DEFAULT,"cache_bytes":s["cache_bytes"],"store":None if s["store"]=="gdrive:" else s["store"]};_check(s)
    return s,was if was!={k:DEFAULT[k] for k in was} else None

def settings(root):return _read(projects._root(root))[0]

def notice(root):
    """Text for a project whose older settings are off now, or None."""
    was=_read(projects._root(root))[1]
    return None if was is None else {"before":was,"text":"This project was set up before there was a storage policy. It is local-only now: nothing is sent and nothing is removed. Files, receipts and copies in the store are unchanged. Choose a policy with project-mode --storage to continue as before"}

def _check(s):
    if s["mode"] not in MODES:raise ValueError("Unknown mode. Known: "+", ".join(MODES))
    if s["storage"] not in POLICIES:raise ValueError("Unknown storage policy. Known: "+", ".join(POLICIES))
    if type(s["cache_bytes"]) is not int or not 0<=s["cache_bytes"]<=1<<50 or type(s["share_private"]) is not bool:raise ValueError("Invalid project settings")
    if s["store"] is not None:
        if not isinstance(s["store"],str):raise ValueError("Invalid project settings")
        if s["store"]!="gdrive:" and not os.path.isabs(s["store"]):raise ValueError("Use gdrive: or the full path of a private folder as store")
    if s["storage"]=="local-only" and (s["mode"]!="local" or s["store"]=="gdrive:"):raise ValueError("This project is local-only, and this setting needs Google Drive. "+CHOOSE)
    if s["storage"]=="sync-keep-local" and s["store"] is None:raise ValueError("sync-keep-local needs a store: gdrive: or the full path of a private folder")
    if s["mode"]=="cloud" and s["store"]!="gdrive:":raise ValueError("Cloud workers get files through Google Drive. Set the store to gdrive: as well")
    return s

def configure(root,**changes):
    """Change some settings. Nothing is uploaded or removed by this."""
    if set(changes)-set(DEFAULT):raise ValueError("Unknown setting")
    root=projects._root(root)
    with projects._lock(root):return _configure(root,changes)  # two choices at once must not undo each other

def _configure(root,changes):
    try:old=settings(root)
    except ValueError:old=dict(DEFAULT)
    s={**old,**changes}
    if changes.get("storage")=="local-only":  # going back needs no other choice
        s={**s,"mode":changes.get("mode","local"),"share_private":changes.get("share_private",False),"store":changes["store"] if "store" in changes else None if old["store"]=="gdrive:" else old["store"]}
    elif s["storage"]!="local-only" and s["store"] is None and "store" not in changes and (s["mode"]!="local" or s["storage"]=="sync-keep-local"):s["store"]="gdrive:"
    _check(s);stores._write(root,_inside(root,SETTINGS)[1],{"schema_version":2,"project_id":projects.status(root)["project_id"],**s});return s

def allow(root,place):
    """Stop before the first request if this project may not use Google Drive. Returns the place."""
    if stores.provider(place.get("type")).remote and settings(root)["storage"]=="local-only":raise ValueError("This project is local-only: nothing goes to Google Drive or comes from it. "+CHOOSE)
    return place

def ticket(*what):
    """A short code for exactly this list. Approving it approves nothing else."""
    return digest_object(list(what))[:12]
