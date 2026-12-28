#!/usr/bin/env python3
"""Pilot for the real Claude Code and Codex with the subscription that they are signed in with.

It sends a few short messages, so it uses a little of the limits of that subscription. It works in a new temporary folder with
nothing of yours, installs nothing, signs nobody in or out, and prints no name, no address and no text of an account.
"""
import argparse
import os
import platform
import sys
import tempfile
import threading
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import __version__,agents  # noqa: E402

TEXTS={"hello":"Reply with exactly this and nothing else: RF_OK","again":"Repeat your last answer exactly.",
    "write":"Create the file rf-note.txt in the current folder with exactly the text: hello. Use your file tool and no command. Then stop.",
    "long":"Write the numbers from 1 to 3000 in words, one on each line, without a file."}

def pilot(provider,texts=TEXTS,log=print,base=None):
    def expect(ok,what):
        if not ok:raise ValueError(f"The pilot failed: {what}")
    profile=agents.Profiles(base).get(provider);log(f"{agents.PROVIDERS[provider]} {agents.program(provider)['version']}");a=agents.account(profile)
    if a["state"]!="subscription":raise ValueError("Sign in with a subscription first, in the program itself or on the page Contas de IA")
    log("signed in with a subscription");seen=[]
    with tempfile.TemporaryDirectory(prefix="rf-agents-pilot-",ignore_cleanup_errors=True) as t:
        work=Path(t).resolve()/"work";work.mkdir()
        def turn(text,session=None,allow=True,stop=False,mode="assisted"):
            events=[];began=[]
            def emit(kind,data):
                events.append({"kind":kind,**data})
                if kind=="limits":seen.append(data)
                if kind=="ask":threading.Thread(target=x.answer,args=(data["id"],allow and data["what"]=="edit")).start()  # nothing but a file in the new folder
                if stop and kind in ("text","message") and not began:began.append(time.monotonic());threading.Thread(target=x.cancel).start()
            x=agents.Turn(profile,{"mode":mode,"commands":False,"model":None,"effort":None,"minutes":3,"steps":10,"project":None},work,work.parent/"private",session,emit);x.run(text)
            return events,events[-1],time.monotonic()-began[0] if began else None
        def ok(r,state="done"):
            end=r[1];expect(end["kind"]=="end" and end["state"]==state,f"the answer ended with {end.get('state')}, {end.get('code')}");return r
        said=lambda r:" ".join(e["text"] for e in r[0] if e["kind"]=="message")
        r=ok(turn(texts["hello"],mode="chat"));expect("RF_OK" in said(r),"the answer has another text");log("an answer came, "+("in parts" if any(e["kind"]=="text" for e in r[0]) else "in one piece"))
        session=[e["id"] for e in r[0] if e["kind"]=="session"][-1];expect("RF_OK" in said(ok(turn(texts["again"],session,mode="chat"))),"the conversation did not go on");log("the conversation went on")
        r=ok(turn(texts["write"],allow=False));expect(any(e["kind"]=="ask" for e in r[0]),"no question came before a change");expect(not (work/"rf-note.txt").exists(),"the file was written after a no");log("a no stops a change")
        ok(turn(texts["write"]));f=work/"rf-note.txt";expect(f.is_file() and f.read_text(encoding="utf-8").strip()=="hello","the file is missing or different after a yes");log("a yes allows it")
        r=ok(turn(texts["long"],stop=True,mode="chat"),"stopped");log(f"stopped, and every program had ended after {r[2]:.1f} s")
    if provider=="codex":seen.append(agents.usage(profile))
    rows={(w["name"],w["minutes"]):w for v in seen for w in v["windows"]}
    for w in rows.values():log(f"official window of {w['minutes'] or '?'} minutes: "+("no percentage told" if w["used_percent"] is None else f"{w['used_percent']:g}% used"))
    if not rows:log("the program told no window of the subscription")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__.split("\n")[0]);p.add_argument("provider",choices=agents.PROVIDERS);p.add_argument("--authorized",action="store_true",help="send the messages, which uses a little of the limits of the subscription");a=p.parse_args()
    if not a.authorized:
        print(f"This would send 5 short messages to {agents.PROVIDERS[a.provider]} with your subscription, in a new temporary folder:");[print("  "+t) for t in TEXTS.values()];print("Nothing was sent. Run again with --authorized.");sys.exit(0)
    print(f"ReverseForge {__version__}, {platform.system()} {platform.release()}, Python {platform.python_version()}")
    try:pilot(a.provider)
    except (OSError,ValueError) as e:print("AGENTS_FAILED "+a.provider+": "+str(e).replace(os.path.expanduser("~"),"~")[:500]);sys.exit(1)
    print("AGENTS_OK "+a.provider)
