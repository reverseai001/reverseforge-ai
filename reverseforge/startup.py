"""Does this program start in this Python? It imports what a worker or the engine imports and says what stopped it.

    python -m reverseforge.startup          what a worker needs
    python -m reverseforge.startup --all    every module

The file is written so that an old Python can read it too and give an answer instead of a syntax error of its own. It runs no job."""
import importlib
import json
import os
import pkgutil
import platform
import sys

WORKER = ("studio", "worker", "flow", "jobs", "filecare")
OLDEST = (3, 11)
SKIP = ("startup",)

def problem(module, e):
    """What went wrong, with the file and the line, and no path outside of this program."""
    row = {"module": module, "type": type(e).__name__, "text": str(getattr(e, "msg", None) or e)[:300], "file": None, "line": None}
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if isinstance(e, SyntaxError) and e.filename:
        name, line = e.filename, e.lineno
    else:
        name = line = None
        t = e.__traceback__
        while t is not None:
            if t.tb_frame.f_code.co_filename.startswith(here + os.sep):
                name, line = t.tb_frame.f_code.co_filename, t.tb_lineno
            t = t.tb_next
    if name:
        full = os.path.abspath(name)
        row["file"] = os.path.relpath(full, here).replace(os.sep, "/") if full.startswith(here + os.sep) else os.path.basename(full)
        row["line"] = line
    return row

def check(every=False):
    here = os.path.dirname(os.path.abspath(__file__))
    names = sorted(m[1] for m in pkgutil.iter_modules([here]) if m[1] not in SKIP) if every else list(WORKER)
    failed = []
    if sys.version_info[:2] < OLDEST:
        failed.append({"module": None, "type": "TooOld", "text": "Python %d.%d or newer is needed" % OLDEST, "file": None, "line": None})
    else:
        for name in names:
            try:
                importlib.import_module("reverseforge." + name)
            except Exception as e:  # the answer is the point; an interrupt still stops this
                failed.append(problem(name, e))
    # One broken file stops every module that uses it. It is told once.
    seen, rows = set(), []
    for r in failed:
        key = (r["type"], r["text"], r["file"], r["line"])
        if key not in seen:
            seen.add(key)
            rows.append(r)
    return {"ok": not failed, "python": platform.python_version(), "executable": sys.executable, "checked": len(names), "stopped": len(failed), "failed": rows}

def main(args):
    out, sys.stdout = sys.stdout, sys.stderr  # an import that prints must not get into the answer
    r = check("--all" in args)
    out.write(json.dumps(r) + "\n")
    out.flush()
    return 0 if r["ok"] else 1

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
