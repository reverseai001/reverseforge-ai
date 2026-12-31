"""Which tool reads a program, how deep, and when the next one is asked.

There is no best tool here, only questions of different depth. A map says where functions are and who calls whom, in seconds. Ghidra writes code, in
minutes. The two are never measured against each other for that (docs/BENCHMARK.md, "Cinco medidas"). This module holds what each reader was measured
for, picks the readers for a program and a goal with the reasons, and says which functions of a map need the deeper reading. These are rules and no model:
they start nothing by themselves. What a reader is, its license and whether it is here stay in registry.py; the jobs that run them stay in worker.py.
"""
from .largefiles import MIB

DEPTH={"map":1,"code":2,"behavior":3}  # where things are; what they do, as code; whether the code really does the same (scripts/bench-engine.py, swap)
def _reader(tool,job,depth,reads,engine,gives,measured):return {"tool":tool,"job":job,"depth":depth,"reads":reads,"engine":engine,"gives":gives,"measured":measured}
_JAVA=("JAR","APK","DEX")
# reads: format → architectures that were measured with it, or None for every one that the tool knows. engine: two readers on the same engine are one witness.
READERS={
    "outline":_reader(None,"outline",1,{".NET":None,"JAR":None,"APK":None,"DEX":None,"PE":None,"ELF":None},"ReverseForge headers",("dependencies","classes","texts"),"docs/KNOWLEDGE.md"),
    "map":_reader("capstone","map",1,{"PE":("x86_64","x86"),"ELF":("x86_64","AArch64")},"program tables and Capstone",("starts","calls","texts"),"docs/BENCHMARK.md 13"),
    "source":_reader("ilspycmd","source",2,{".NET":None,**{f:None for f in _JAVA}},"ILSpy or JADX",("code","classes","calls"),"docs/JOBS.md"),
    "ghidra":_reader("ghidra","decompile",2,{"PE":None,"ELF":None,"Mach-O":None},"Ghidra",("starts","calls","code","types","assembly","data flow"),"docs/BENCHMARK.md 1-12"),
}
GOALS={"map":("map","outline"),"understand":("map","outline","source","ghidra"),"code":("source","ghidra"),"check":("map","ghidra")}
AT_ONCE=40        # functions that a map hands to Ghidra by itself
SMALL=3000        # functions. Up to here the whole analysis takes minutes and its code is better than that of chosen functions (docs/BENCHMARK.md 15)
DOUBTFUL=.25      # share of guessed starts from which the whole analysis is worth its minutes

def _format(facts):return ".NET" if facts.get("managed") else facts.get("format")
def reads(reader,facts):
    """yes, no, or unmeasured: the tool may read this processor, but nobody measured how well."""
    m=READERS[reader]["reads"];f=_format(facts)
    if f not in m:return "no"
    if m[f] is None or facts.get("architecture") in m[f]:return "yes"
    return "unmeasured"

def route(facts,goal="understand",have=()):
    """The readers for one program, the fast one first: [{reader, job, depth, state, why}]. facts: format, architecture, managed, size as identify says them.
    have: kinds of runs that the index holds already."""
    if goal not in GOALS:raise ValueError("Use one of these goals: "+", ".join(GOALS))
    out=[];done={"ghidra":"ghidra","map":"map","outline":"outline","source":"code"}
    for r in GOALS[goal]:
        can=reads(r,facts);x=READERS[r]
        if can=="no":continue
        why=[{"what":"depth_"+("map" if x["depth"]==1 else "code")}]
        if can=="unmeasured":out.append({"reader":r,"job":x["job"],"depth":x["depth"],"state":"not_measured","why":[{"what":"not_measured","format":_format(facts),"architecture":facts.get("architecture")}]});continue
        if r=="ghidra":
            if any(o["reader"]=="map" and o["state"]=="not_measured" for o in out):why.append({"what":"map_cannot"})
            if goal=="check":why.append({"what":"second_witness"})
            if facts.get("size",0)>64*MIB:why.append({"what":"large"})
        out.append({"reader":r,"job":x["job"],"depth":x["depth"],"state":"done" if done[r] in have else "open","why":why})
    return out

def escalate(rows,meta,most=AT_ONCE,small=None):
    """What a finished map leaves open: {decision, why, read}. decision: whole (analyze the whole program), some (read these functions), none.

    A small program is always analyzed as a whole: that costs little more and shows more. Chosen functions are the way into a large one.

    A start that is only a guess, and a function whose calls go through pointers, are doubts of the map itself. What much of the program calls, and what
    names itself by its texts and calls to the system, is where code answers most. Doubts come first; the rest fills the places that are left."""
    n=len(rows);guess=[r for r in rows if r["found_by"]=="gap"];why=[]
    if guess:why.append({"what":"guessed_starts","count":len(guess),"of":n})
    if meta.get("status")!="ok":why.append({"what":"map_not_finished"})
    if n and n<=(SMALL if small is None else small):why.append({"what":"small_program","count":n});return {"decision":"whole","why":why,"read":[]}
    if meta.get("status")!="ok" or n and len(guess)/n>DOUBTFUL:return {"decision":"whole","why":why,"read":[]}
    called={};own={r["address"] for r in rows}
    for r in rows:
        for x in r["xrefs"]:
            if x["kind"]=="call" and x["target"] in own:called[x["target"]]=called.get(x["target"],0)+1
    hidden=lambda r:sum(x["kind"]=="computed_call" and not x["target_name"] for x in r["xrefs"])
    said=lambda r:len(r["strings"])+sum(x["target"] not in own and bool(x["target_name"]) for x in r["xrefs"])
    doubt=sorted(guess,key=lambda r:(-r["size"],r["address"]))[:most//2];key=lambda r:(-(min(called.get(r["address"],0),20)+2*min(said(r),10)+hidden(r)),r["address"])
    taken={r["address"] for r in doubt};rest=[r for r in sorted((r for r in rows if r["address"] not in taken and r["size"]>=24),key=key)][:max(0,most-len(doubt))]
    if rest:why.append({"what":"central_functions","count":len(rest),"of":n})
    read=sorted(taken|{r["address"] for r in rest});return {"decision":"some" if read else "none","why":why,"read":read}

def _central(rows):return escalate(rows,{"status":"ok"},small=0)["read"] or [r["address"] for r in rows][:AT_ONCE]
def within(say,rows,expect,seconds):
    """The same decision, unless earlier analyses on this computer say that a whole one does not fit into the time that is left. Two of them are needed:
    one slow run can have had another reason. expect: memory.expect for Ghidra and programs of about this size."""
    if say["decision"]!="whole" or not rows:return say
    fast=(expect.get("seconds") or [0])[0];lost=expect["runs"]>=2 and expect["failed"]==expect["runs"]
    if not lost and not (expect["runs"]-expect["failed"]>=2 and fast>seconds):return say
    return {"decision":"some","why":[*say["why"],{"what":"failed_before" if lost else "longer_than_the_time","runs":expect["runs"],**({} if lost else {"seconds":fast,"left":round(seconds)})}],"read":_central(rows)}
def instead(say,rows,seconds):
    """What to do when Ghidra did not do what was decided: from the whole program to chosen functions, and then the map alone."""
    if say["decision"]=="whole" and seconds>=150:return {"decision":"some","why":[*say["why"],{"what":"whole_failed"}],"read":_central(rows)}
    return {"decision":"none","why":[*say["why"],{"what":"only_the_map"}],"read":[]}

def near(rows,read):
    """Starts that Ghidra needs beside the chosen ones: what they call, so that a call has a target and an end."""
    want=set(read);own={r["address"] for r in rows};return sorted({x["target"] for r in rows if r["address"] in want for x in r["xrefs"] if x["target"] in own}-want)

# One word for how deep to go. Each depth is a job that exists, with its settings, and nothing else.
DEPTHS={"quick":"where functions are and who calls whom, in seconds","targeted":"a map, and code for what the map leaves open or what much of the program calls","deep":"the whole program with code for its first thousands of functions","complete":"as deep, up to every function that one analysis can hold"}
def plan(depth,facts):
    """(job, settings, why) for one program. Raises when no tool that was measured reads it so."""
    if depth not in DEPTHS:raise ValueError("Use one of these depths: "+", ".join(DEPTHS))
    here={r:reads(r,facts) for r in READERS};f=_format(facts)
    if here["source"]=="yes":return ("outline" if depth=="quick" else "source"),{},[{"what":"managed","format":f}]
    if here["ghidra"]=="no":raise ValueError(f"No tool here reads the code of this file ({f})")
    if depth in ("quick","targeted"):
        if here["map"]=="yes":return "map",{} if depth=="quick" else {"deepen":"auto"},[{"what":"depth","depth":depth}]
        if depth=="quick":return "outline",{},[{"what":"map_cannot","architecture":facts.get("architecture")}]
        return "decompile",{},[{"what":"map_cannot","architecture":facts.get("architecture")}]
    from .evidence import MAX_FUNCTIONS
    return "decompile",{} if depth=="deep" else {"max_functions":MAX_FUNCTIONS},[{"what":"depth","depth":depth}]

def standing(root,binary):
    """How far a program is read, over all its runs: {depth, functions, with_code, without_code, whole, open}. open says why it is not complete.

    functions counts every start that a tool gave, so without_code is what is known to exist and was not read. `complete` needs a whole analysis
    that no limit ended, with code for every function; what no tool saw is still not known."""
    from . import knowledge,versions
    runs=[r for r in knowledge.overview(root)["runs"] if r["binary"].startswith(binary)]
    if not runs:raise ValueError("Nothing is indexed for this program")
    kinds={r["kind"]:r for r in runs}
    if not {"ghidra","map","spot"}&set(kinds):
        k="code" if "code" in kinds else next(iter(kinds));return {"depth":"deep" if k in ("code","android") else "quick","entries":kinds[k]["entries"],"whole":not kinds[k]["partial"],"open":[{"what":"partial"}] if kinds[k]["partial"] else []}
    starts,code=knowledge.starts(root,runs[0]["binary"]);why=[];g=kinds.get("ghidra");c=knowledge.coverage(root,g["binary"],g["run"]) if g else None
    if c and c["status"]!="ok":why.append({"what":"not_finished"})
    if c and c["limit"]:why.append({"what":"limit"})
    if len(code)<len(starts):why.append({"what":"without_code","count":len(starts)-len(code)})
    if c and (n:=sum(c["counts"][k] for k in ("cut","refs_partial"))):why.append({"what":"cut_functions","count":n})
    if not g:why.append({"what":"no_whole_analysis"})
    depth="complete" if g and not why else "deep" if g else "targeted" if "spot" in kinds else "quick"
    return {"depth":depth,"functions":len(starts),"with_code":len(code),"without_code":len(starts)-len(code),"whole":depth=="complete","open":why,**({"since":old} if (old:=versions.before(root,runs[0]["binary"])) else {})}
