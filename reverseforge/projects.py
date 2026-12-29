"""Local, per-project collaboration ledger. No API requests or Git writes."""
from contextlib import contextmanager
from pathlib import Path
import errno
import json
import os
import re
import tempfile
import time
import uuid
from .evidence import is_link,load_object, digest_bytes, patient, read_bounded

AGENTS = ("gpt", "claude", "gemini")
MAX_ROUNDS = 3
MAX_EVENTS = 2000
STATE = "project.json"

def _text(value, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError("Expected nonempty single-line metadata within size limit")
    return value.strip()

def _slug(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value):
        raise ValueError("Use a lowercase slug (letters, digits, hyphen)")
    return value

def _root(root):
    root = Path(root)
    if is_link(root) or not root.is_dir():
        raise ValueError("Expected a real project directory")
    return root.resolve()

def _below(root, path):
    """An absolute path relative to the project, also when Windows spells the project folder differently."""
    path = Path(os.path.normpath(path))
    try:
        return path.relative_to(root)
    except ValueError:
        # From the outside in, so that a link inside the project stays in the result and is refused later.
        for p in reversed(path.parents):
            if p.exists() and os.path.samefile(p, root):
                return path.relative_to(p)
        raise

def _write(root, doc):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=root, prefix=".rf-", delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(doc, f, ensure_ascii=False, indent=2)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        patient(os.replace, temp, root / STATE)
    finally:
        temp.unlink(missing_ok=True)

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

def lock_file(fd, wait=True):
    """Lock an open file until it is closed. Returns False if another holder has it and wait is off."""
    while True:
        try:
            if fcntl:
                fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return True
        except OSError as e:
            if e.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            if not wait:
                return False
            time.sleep(0.05)

def take_lock(fd,tries=15):
    """lock_file, a few times. Looking whether a lock is free takes it for an instant, so one refusal does not mean that somebody has it."""
    for n in range(tries):
        if n:time.sleep(0.02)
        if lock_file(fd,wait=False):return True
    return False

def unlock_file(fd):
    """Give it back now, also for a program that got the same open file."""
    if fcntl:
        fcntl.flock(fd, fcntl.LOCK_UN)

def open_lock(path):
    if is_link(path):
        raise ValueError("Symlinks are not allowed for lock files")
    return os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)

@contextmanager
def _lock(root):
    # Lock on one computer; never coordinates separate Git clones.
    fd = open_lock(root / ".rf.lock")
    try:
        lock_file(fd)
        yield
    finally:
        os.close(fd)

def init(root, slug, title, *, authorized):
    return restore(root, uuid.uuid4().hex, slug, title, authorized=authorized)

def restore(root, project_id, slug, title, *, authorized):
    """A new project folder with a known ID, for a project that already exists on another computer."""
    if not authorized:
        raise ValueError("Explicit permission for the project is required")
    if not re.fullmatch(r"[0-9a-f]{32}", project_id):
        raise ValueError("Invalid project ID")
    slug = _slug(slug)
    title = _text(title, 150)
    root = Path(root)
    if not root.parent.is_dir():
        raise ValueError("Parent directory must exist")
    root.mkdir(mode=0o700)
    doc = {"schema_version": 1, "project_id": project_id, "slug": slug, "title": title, "events": []}
    for d in ("inputs", "runs", "private"):
        (root / d).mkdir(mode=0o700)
    (root / ".gitignore").write_text("inputs/\nruns/\nprivate/\n.rf.lock\n.rf-*\n.env\n.env.*\n*.pyc\n__pycache__/\n", encoding="utf-8",newline="\n")
    (root / "AGENTS.md").write_text(
        "# ReverseForge project\n\n"
        "Use this project's project.json as the task ledger. Confirm its project_id and revision before every change.\n"
        "Only approved software and original/public-safe code. Keep binaries, evidence, secrets and proprietary code in ignored directories.\n"
        "Never publish project metadata publicly without explicit permission; a private repository is recommended.\n"
        "For shared Git work, sync main, claim via PR, merge the claim before doing work, and use separate branches.\n"
        "Never resolve competing claims by blindly choosing one side; reload main and reapply valid actions.\n"
        "Independent reviewer records pass or changes; human approval closes the task. Do not claim tested results without evidence.\n",
        encoding="utf-8",newline="\n")
    _write(root, doc)
    return summarize(doc)

def _apply(tasks, event):
    action = event["action"]
    task_id = _slug(event["task"])
    actor = event["actor"]
    note = _text(event["note"])
    if action == "add":
        if actor != "human" or task_id in tasks:
            raise ValueError("Only human can add a new unique task")
        priority = event["priority"]
        deps = event["depends"]
        if type(priority) is not int or not 1 <= priority <= 5 or not isinstance(deps, list) or len(deps) != len(set(deps)) or any(d not in tasks for d in deps):
            raise ValueError("Invalid priority or dependencies; dependencies must already exist")
        tasks[task_id] = {"id": task_id, "title": note, "priority": priority, "depends": deps,
                          "status": "todo", "owner": None, "round": 0, "last_note": note, "reviewer": None, "artifacts": []}
        return
    if task_id not in tasks:
        raise ValueError("Unknown task in this project")
    task = tasks[task_id]
    status = task["status"]
    if action == "attach":
        if status not in ("working", "changes_requested") or actor != task["owner"]:
            raise ValueError("Only task owner can attach evidence while working")
        artifact=event["artifact"]
        _artifact_path(artifact["path"])
        if not re.fullmatch(r"[0-9a-f]{64}",artifact["sha256"]) or type(artifact["size"]) is not int or not 0<=artifact["size"]<=40*1024*1024:
            raise ValueError("Invalid artifact receipt")
        task["artifacts"].append(artifact)
    elif action == "claim":
        if actor not in AGENTS or status != "todo" or any(tasks[d]["status"] != "done" for d in task["depends"]):
            raise ValueError("Task unavailable or dependencies incomplete")
        task.update(status="working", owner=actor)
    elif action == "submit":
        if status not in ("working", "changes_requested") or actor != task["owner"] or task["round"] >= MAX_ROUNDS:
            raise ValueError("Only the owner may submit an active task within the revision cap")
        task.update(status="review", round=task["round"]+1, reviewer=None)
    elif action in ("review-pass", "review-changes"):
        if status != "review" or actor not in AGENTS or actor == task["owner"]:
            raise ValueError("Only a different agent may review a submitted task")
        task.update(status="awaiting_approval" if action == "review-pass" else
                    ("blocked" if task["round"] >= MAX_ROUNDS else "changes_requested"), reviewer=actor)
    elif action == "approve":
        if actor != "human" or status != "awaiting_approval":
            raise ValueError("Human approval requires an independent passing review")
        task["status"] = "done"
    elif action == "release":
        if actor != "human" or status != "working" or task["round"] != 0:
            raise ValueError("Only human can release an unsubmitted claim")
        task.update(status="todo", owner=None)
    else:
        raise ValueError("Unknown action")
    task["last_note"] = note

def _replay(doc):
    if doc.get("schema_version") != 1 or not re.fullmatch(r"[0-9a-f]{32}", doc.get("project_id", "")):
        raise ValueError("Invalid project schema")
    _slug(doc["slug"])
    _text(doc["title"], 150)
    events = doc["events"]
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise ValueError("Invalid or oversized project history")
    tasks = {}
    for i, event in enumerate(events, 1):
        if event.get("project_id") != doc["project_id"] or event.get("revision") != i:
            raise ValueError("Project identity or revision mismatch")
        _apply(tasks, event)
    return tasks

def summarize(doc):
    tasks = _replay(doc)
    ready = sorted((t for t in tasks.values() if t["status"] == "todo" and
                    all(tasks[d]["status"] == "done" for d in t["depends"])), key=lambda t: (t["priority"], t["id"]))
    return {"project_id": doc["project_id"], "slug": doc["slug"], "title": doc["title"],
            "revision": len(doc["events"]), "tasks": list(tasks.values()),
            "next_available": [t["id"] for t in ready],
            "counts": {s: sum(t["status"] == s for t in tasks.values()) for s in
                       ("todo", "working", "review", "changes_requested", "awaiting_approval", "blocked", "done")}}

def _read(root):
    p = root / STATE
    if is_link(p):
        raise ValueError("Unsafe ledger symlink")
    doc = load_object(p, 8*1024*1024)
    try:
        _replay(doc)
    except (KeyError, TypeError, AttributeError) as e:
        raise ValueError("Malformed project ledger") from e
    return doc

def status(root):
    return summarize(_read(_root(root)))

def _artifact_path(relative):
    if not isinstance(relative,str) or not re.fullmatch(r"runs/[A-Za-z0-9_./-]{1,240}",relative):
        raise ValueError("Artifact must be a relative path under runs/")
    if any(x in ("",".","..") for x in relative.split("/")):
        raise ValueError("Invalid artifact path")
    return relative

def _receipt(root, relative):
    relative=_artifact_path(relative)
    p=root
    for component in relative.split("/"):
        p=p/component
        if is_link(p):
            raise ValueError("Artifact symlinks not allowed")
    if not p.is_file():
        raise ValueError("Artifact must be a regular file")
    raw=read_bounded(p)
    return {"path":relative,"sha256":digest_bytes(raw),"size":len(raw)}

def change(root, project_id, expected_revision, task, action, actor, note, *, priority=3, depends=(), artifact=None):
    root = _root(root)
    with _lock(root):
        doc = _read(root)
        if doc["project_id"] != project_id or len(doc["events"]) != expected_revision:
            raise ValueError("Wrong project or stale revision; reload status before retrying")
        if len(doc["events"]) >= MAX_EVENTS:
            raise ValueError("Project history cap reached; archive with coordinator")
        event = {"project_id": project_id, "revision": expected_revision+1, "task": task,
                 "action": action, "actor": actor, "note": _text(note)}
        if action == "add":
            event.update(priority=priority, depends=list(depends))
        if action == "attach":
            event["artifact"]=_receipt(root,artifact)
        doc["events"].append(event)
        result = summarize(doc)
        _write(root, doc)
        return result

def history(root):
    doc = _read(_root(root))
    return {"project_id": doc["project_id"], "events": doc["events"]}

def verify_artifacts(root):
    root=_root(root)
    result=status(root)
    rows=[]
    for task in result["tasks"]:
        for receipt in task["artifacts"]:
            try:
                actual=_receipt(root,receipt["path"])
                state="match" if actual==receipt else "changed"
            except (ValueError,OSError):
                state="missing_or_unreadable"
            rows.append({"task":task["id"],"path":receipt["path"],"sha256":receipt["sha256"],"status":state})
    return {"project_id":result["project_id"],"artifacts":rows,"limitations":"Checks local bytes, not provenance or correctness; ignored data must be transferred separately."}
