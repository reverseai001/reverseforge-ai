"""Which tools fit a wish, for which files, and why.

The person says what they want in their own words. This module looks at the words, the files, the engine of the game, what this
computer has and what is known already, and names jobs of the engine in the order in which they help. Every row carries its reasons.
What the engine cannot do itself becomes a search, so an existing program can be found instead of being written again. These are
rules and no model: they start nothing, cost no tokens, and can be wrong about a wish. The person or an agent decides.
"""
import re
import unicodedata
from pathlib import Path
from . import engine_profile,jobs,needs,readers,survey
from .artifacts import _inside,_load
from .largefiles import MIB

# area → words in a wish, in Portuguese and English, without accents. A star stands for any ending.
WORDS={
    "textures":"textur* skin* retextur* upscal* imagens",
    "graphics":"grafic* graphic* visual* remaster* modeliza* modern* 4k hd",
    "qol":"qol conveni* pratic* atalho* automatiz* shortcut* aviso* avise* avisa* alert* notific* notif* warning* lembrete* reminder* inventario* inventory",
    "shaders":"shader* sombreador* hlsl glsl reshade enb",
    "lighting":"ilumina* luz luzes lighting lights sombra* shadow* hdr bloom",
    "technology":"dlss fsr xess ray-tracing raytracing rtx upscaler* frame-gen* framegen*",
    "performance":"desempenho performance otimiza* optimi* fps lent* slow* travamento* stutter* engasg* memoria memory",
    "bugs":"bug* corrig* correc* conserta* consert* fix* erro* error* crash* falha* quebra* broken fecha* trava",
    "gameplay":"gameplay jogabilidade mecanica* mechanic* inimig* enem* arma armas armamento* weapon* dano damage item* itens personagem* character* velocidade speed pulo jump* vida health dificuldade difficulty",
    "interface":"interface hud menu* ui aviso* avise* avisa* alert* notific* notif* warning* icone* icon icons tooltip* indicador* indicator* fontes font fonts legenda* subtitle* traduc* traduz* translat* idioma* language*",
    "compatibility":"compativel compatibilidade compatib* atualiza* update* versao versoes version* portar porte port porting migra* controle controller gamepad ultrawide widescreen resolucao resolution* windows linux android",
    "reverse":"engenharia-reversa reverse* decompil* desmont* disassembl* analis* analy* formato* format* protocolo protocol* codigo-fonte source-code"}
_CODE={"qol","performance","bugs","gameplay","interface","compatibility","reverse","technology","shaders","lighting","graphics"}  # need to know how the program works
_NATIVE={"reverse","bugs","compatibility","performance","gameplay"}
# Libraries that come with many programs. Reading them says nothing about this one.
_COMMON=re.compile(r"(?i)^(system(\..*)?|microsoft\..*|mscorlib|netstandard|windowsbase|unityengine(\..*)?|unity\..*|mono\..*|newtonsoft\.json|0harmony.*|harmonyx|bepinex.*|monomod.*|unityplayer|unitycrashhandler\d*|vcruntime.*|msvcp.*|ucrtbase|api-ms-.*|steam_api.*|steamworks.*|d3dcompiler.*|nvngx.*|sl\..*|dxcompiler|dxil|openvr_api|discord.*|libcef|chrome_elf|libegl|libglesv2|ffmpeg|fmod.*|galaxy.*)$")
_NORMAL=re.compile(r"(?i)(_n|_nrm|_normal|_nor)\.\w+$");_DATA=re.compile(r"(?i)(_r|_m|_s|_ao|_rma|_orm|_mask|_rough\w*|_metal\w*|_spec\w*|_height)\.\w+$")
AT_ONCE=3      # programs of one job that takes long
MOST=400       # files that are looked at when nobody named some
JAVA=("JAR","APK","DEX")

def _plain(s):return "".join(c for c in unicodedata.normalize("NFKD",s) if not unicodedata.combining(c)).casefold()
def _matcher(words):return re.compile(r"(?<![a-z0-9])(?:"+"|".join(re.escape(w).replace(r"\*","[a-z]*").replace(r"\-","[ -]") for w in words.split())+r")(?![a-z0-9])")
_AREA={k:_matcher(v) for k,v in WORDS.items()}
# To understand is a wish about the program only next to a thing of a program. "First I want to understand the options" is not.
_LEARN=re.compile(r"\b(?:entend|compreend|descobr|understand|find out|figure out)\w*\W+(?:\w+\W+){0,3}?(?:jogos?|game|mods?|programas?|program|funciona\w*|works?|calcul\w*|codigo|code|classes?|class|funcao|funcoes|functions?|logica|logic|arquivos?|files?|saves?|dll|exe)\b")
# What the wish rules out names no area: "without changing the textures", "don't touch the menu, nor the lighting".
_CHANGE=r"(?:(?:quero|quer|deve\w*|pode\w*|precis\w*|preciso|want|should|need|must)\s+(?:\w+\s+)?)?(?:mud|alter|mex|toc|toqu|modific|modifiqu|troc|troqu|afet|usar|use\b|precis|chang|touch|affect|modify|alter|using|need|engenharia|decompil|reverse)"
_OUT=re.compile(r"\b(?:sem|nao|nunca|without|do not|don'?t|does not|doesn'?t|should not|must not|never|not|no)\s+(?:se\s+|o\s+|a\s+)?"+_CHANGE);_REFUSE=re.compile(r"\b(?:nao quero|nao precis\w+ de|do not want|don'?t want|not want)\b")
_BREAK=re.compile(r"[.;:,!?\n]+|\b(?:mas|porem|apenas|somente|but|only)\b|\be (?=quero\b)|\band (?=i want\b)");_ALSO=re.compile(r"\s*(?:nem|nor)\b")
def _wanted(text,out):
    """The wish without the parts that say what must not be touched."""
    keep=[];cut=False
    for part in _BREAK.split(text):
        cut=cut and bool(_ALSO.match(part))
        if not cut and (m:=next((m for r in out if (m:=r.search(part))),None)):keep.append(part[:m.start()]);cut=True
        elif not cut:keep.append(part)
    return " . ".join(keep)
def areas(goal):
    """Areas that the wish names, each with the word that says so."""
    text=_plain(goal[:8000]);wish=_wanted(text,(_OUT,_REFUSE));rest=_wanted(text,(_OUT,))
    # Who does not want stutter wants performance, and who only says "I don't want the HUD" speaks of the interface.
    see=lambda text,keys:{k:m[0] for k in keys if (m:=_AREA[k].search(text) or (_LEARN.search(text) if k=="reverse" else None))}
    out={**see(wish,_AREA),**see(rest,("bugs","performance"))} or see(rest,_AREA);return {k:out[k] for k in _AREA if k in out}

# What only another program can do: when it matters, and the words to find one. Nothing here names a product as the right one.
def _others(names,engines,loaders,want):
    low=[(n,n.casefold()) for n in names];has=lambda *ends:[n for n,l in low if l.endswith(ends)][:3];code=not want or bool(want&_CODE);look=not want or bool(want&{"textures","graphics","interface","shaders","lighting","reverse"});out=[]
    def add(why,about,text):out.append({"why":why,"about":about,"find":{"kind":"projects","text":text}})
    unity={v for e,v in engines if e=="unity"};unreal=any(e=="unreal" for e,_ in engines) or bool(has(".ucas",".utoc"));bethesda=has(".bsa",".ba2")
    if code and unity&{"il2cpp-candidate","native-candidate"}:add("il2cpp",has("global-metadata.dat","gameassembly.dll"),"il2cpp dumper")
    if look and (f:=has(".assets",".bundle")):add("unity_assets",f,"unity asset extractor")
    if look and unreal and (f:=has(".pak",".ucas")):add("unreal_pak",f,"unreal engine pak unpack")
    if look and (f:=has(".pck")):add("godot_pck",f,"godot pck extractor decompiler")
    if look and bethesda:add("bethesda_archive",bethesda,"bsa ba2 archive extractor")
    if f:=has(".wasm"):add("wasm",f,"wasm decompiler")
    if code and not loaders and want-{"reverse"}:
        if unity&{"mono-candidate","managed-candidate","il2cpp-candidate"}:add("no_loader",[],"unity mod loader")
        elif unreal:add("no_loader",[],"unreal engine lua mod loader")
    if "technology" in want:add("technology",[],"dlss fsr upscaler mod")
    return out

def _stem(name):return Path(name.replace("\\","/")).stem
def _first(r):
    """The code of the game first, then plugins, then the rest; the largest of a kind first."""
    s=_stem(r["name"]).casefold();return (0 if s.startswith("assembly-csharp") or s=="gameassembly" else 1 if r.get("plugin") else 2 if r["name"].casefold().endswith((".exe",".apk")) else 3,-r["size"],r["name"])

def choose(root,goal,rows,*,areas_=(),names=(),engines=(),loaders=(),anticheat=(),caps=None):
    """rows: files as survey.facts describes them, with id and name. names: everything that lies around them, for clues."""
    said=areas(goal);want=set(areas_)|set(said);out=[];once=lambda v:list(dict.fromkeys(v));rows=[r for r in rows if r.get("problem")!="not here"]
    known=_known(root);queue,active=_queue(root)
    def add(job,files,params,why,*,on=True,left=0,**more):
        if not files:return
        ids=once(f["id"] for f in files);row={"job":job,"files":ids,"names":once(f["name"] for f in files)[:20],"count":len(ids),"params":params,"why":why,"on":on,"left_out":left,"status":"unknown","reasons":[],**more}
        try:spec=jobs.describe(root,job,ids,params=params,mode="local")
        except ValueError as e:row.update(status="not_possible",reasons=[str(e)[:200]],on=False);out.append(row);return
        row.update(params=spec["params"] if caps is None else params,task=needs.for_job(job,spec["params"],spec["needs"]["tools"]))
        own=queue.get(spec["job_id"]);now=[j for j in active if j["job_id"]==spec["job_id"] or job in _READS and j["type"]==job and set(ids)<=j["files"]]
        if now:row.update(status=now[0]["state"],task_id=now[0]["job_id"])  # the same reading with another mode or limit would be done twice
        elif own=="done":row.update(status=own,task_id=spec["job_id"])
        elif job in _MAKES and all(known.get(i,set())&_MAKES[job] for i in ids):row.update(status="done")
        elif caps is not None:reasons=jobs.why_not(spec,caps,"local");row.update(status="missing" if reasons else "ready",reasons=reasons)
        if row["status"] in ("ready","missing") and own in ("cancelled","failed"):row.update(last=own,task_id=spec["job_id"])
        if row["status"]=="done":row["on"]=False
        out.append(row)
    area=lambda of:[{"what":"area","area":a,**({"word":said[a]} if a in said else {})} for a in WORDS if a in want&of][:3]
    programs=[r for r in rows if r["kind"] in ("program","archive") and r.get("format","unknown")!="unknown"]
    coded=[r for r in programs if r.get("format")=="PE" and r.get("managed") or r["format"] in JAVA];own=sorted((r for r in coded if not _COMMON.match(_stem(r["name"]))),key=_first) or sorted(coded,key=_first)
    native=[r for r in programs if r["format"] in ("PE","ELF") and not r.get("managed")];mine=sorted((r for r in native if not _COMMON.match(_stem(r["name"]))),key=_first)
    what=lambda v:[{"what":w,"count":len(f)} for w,f in (("managed",[r for r in v if r["format"]=="PE" and r.get("managed")]),("java",[r for r in v if r["format"] in JAVA]),("native",[r for r in v if r["format"] in ("PE","ELF") and not r.get("managed")])) if f]
    if programs:add("inspect",programs[:200],{},[{"what":"formats","count":len(programs)}],left=max(0,len(programs)-200))
    if v:=[*own,*mine]:add("outline",v[:20],{},[*what(v[:20]),{"what":"map"}],on=not want or bool(want&_CODE),left=len(coded)+len(native)-len(v[:20]))
    if want&_CODE or not want:
        add("source",own[:AT_ONCE],{},[*what(own[:AT_ONCE]),*area(_CODE)],on=bool(want&_CODE),left=len(coded)-len(own[:AT_ONCE]))
    if want&_NATIVE or not want:
        for r in mine[:AT_ONCE]:
            # The fast reader first, and Ghidra behind it for what the map leaves open. A program that the map does not read goes to Ghidra at once.
            way=readers.route(r,"understand");fast=any(x["reader"]=="map" and x["state"]!="not_measured" for x in way);whole="reverse" in want;deep=not whole and (caps is None or "ghidra" in caps["tools"])
            if fast:add("map",[r],{"deepen":"auto"} if deep else {},[*what([r]),*area(_NATIVE),{"what":"triage"},*([{"what":"deepen"}] if deep else [])],on=bool(want&_NATIVE) and not own)
            add("decompile",[r],{},[*what([r]),*area(_NATIVE),*([] if fast else [{"what":"no_map"}]),{"what":"slow"}],on=whole and not own)
    if want&{"textures","graphics"}:
        from .texture_batch import EXT
        groups={"color":[],"normal":[],"data":[]}
        for r in rows:
            if r["kind"]=="image" and Path(r["name"]).suffix.lower() in EXT:groups["normal" if _NORMAL.search(r["name"]) else "data" if _DATA.search(r["name"]) else "color"].append(r)
        for k,v in groups.items():
            if not v:continue
            # Colors go to a model, the first of the preferred ones that is here. Without one the step stays and says what is missing; no other method takes its place.
            net=next((m for m in needs.NETS if caps and m in caps["tools"]),needs.NETS[0]) if k=="color" else None
            params={"class":k,"scale":2,"format":"png",**({"backend":"model","model":net,"device":"auto"} if net else {})};fits=net and caps and not jobs.why_not(jobs.describe(root,"texture-upscale",once(r["id"] for r in v[:200]),params=params,mode="local"),caps,"local")
            add("texture-upscale",v[:200],params,[{"what":"textures","count":len(v),"kind":k},*area({"textures","graphics"}),*([{"what":"gpu"}] if fits else [])],on="textures" in want,left=max(0,len(v)-200),guess="names")
    return {"areas":[{"area":a,**({"word":said[a]} if a in said else {})} for a in WORDS if a in want],"tools":out,"others":_others([*names,*(r["name"] for r in rows)],set(engines),loaders,want),"notes":["anticheat"] if anticheat else [],"scope":"Rules over names, headers and the words of the wish. Nothing was started."}

_READS=("inspect","outline","map","source","decompile")  # these only read a program: one at a time is enough for a file
_MAKES={"outline":{"outline","code"},"map":{"map"},"source":{"code"},"decompile":{"ghidra"}}  # a reading of chosen functions leaves the whole one open
def _known(root):
    """What the index holds for each recorded file already."""
    from . import knowledge
    try:runs=knowledge.overview(root)["runs"]
    except (ValueError,OSError):return {}
    have={}
    for r in runs:have.setdefault(r["binary"],set()).add(r["kind"])
    return {x["id"]:have[x["sha256"]] for x in _load(root)["items"] if x["sha256"] in have}
def _queue(root):
    """(the state of every job, those that wait or work with their files)"""
    try:q=jobs.Queue(root);return {r["job_id"]:r["state"] for r in q.list()},q.reading()
    except (ValueError,OSError):return {},[]

_FACTS={}  # a recorded file never changes: its SHA-256 stands for what is in it
def rows(root,ids=None):
    """Recorded originals with what their headers say. ids: only these."""
    items=[r for r in _load(root)["items"] if (r["id"] in ids if ids is not None else r["kind"]!="derived")]
    if ids is not None and set(ids)-{r["id"] for r in items}:raise ValueError("Unknown file of this project")
    seen=[r for r in items if survey.kind(r["path"])!="other"] if ids is None else items;out=[];inner=[]
    for r in seen[:MOST]:
        key=(r["sha256"],Path(r["path"]).suffix.lower());name=Path(r["path"]).name
        if key not in _FACTS:
            p=_inside(root,r["path"])[1]
            if not p.is_file():continue
            if len(_FACTS)>5000:_FACTS.clear()
            _FACTS[key]=survey.facts(p,name)
        got,inside=_FACTS[key];out.append({"id":r["id"],"name":name,**got});inner+=inside[:5000] if len(inner)<20000 else []
    return out,inner,max(0,len(seen)-MOST)

def look(root,goal,*,files=None,caps=None):
    """The same for a whole project, or for some of its files. A linked game adds its engine and loaders."""
    from . import games
    if not isinstance(goal,str) or len(goal)>8000 or "\0" in goal:raise ValueError("Describe the goal in at most 8000 characters")
    got,inner,more=rows(root,files);names=[*(r["name"] for r in got),*inner];marks=survey.markers(names);engines={(c["engine"],c["variant"]) for c in engine_profile.clues(names)};loaders={x["name"] for x in marks["loaders"]};guard={x["name"] for x in marks["anticheat"]};linked=[]
    for g in games._all(root)[0]:
        p=g["profile"] or {};linked.append({"id":g["id"],"title":g["title"],"indexed":bool(g["profile"])});engines|={(e["engine"],e["variant"]) for e in p.get("engines",[])};loaders|=set(p.get("loaders",[]));guard|=set(p.get("anticheat",[]))
    r=choose(root,goal,got,names=names,engines=engines,loaders=loaders,anticheat=guard,caps=caps);return {**r,"files":len(got),"more_files":more,"games":linked,"engines":[{"engine":e,"variant":v} for e,v in sorted(engines)],"loaders":sorted(loaders)}

def brief(r):
    """The same for an agent, short: the tool, why, for what."""
    return {"areas":[x["area"] for x in r["areas"]],"engines":[f"{x['engine']} {x['variant']}" for x in r.get("engines",[])],"loaders":r.get("loaders",[]),
        "jobs":[{"type":x["job"],"files":x["files"][:5],"names":x["names"][:5],**({"count":x["count"]} if x["count"]>5 else {}),"status":x["status"],"why":", ".join(w.get("area") or w["what"]+(f" {w['count']}" if w.get("count") else "") for w in x["why"]),**({"params":x["params"]} if x["params"] else {})} for x in r["tools"][:8]],
        **({"not_in_the_engine":[{"why":x["why"],"about":x["about"],"research":x["find"]} for x in r["others"]]} if r["others"] else {}),**({"notes":r["notes"]} if r["notes"] else {})}
