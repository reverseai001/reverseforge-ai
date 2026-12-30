"""What a question wants, read by plain rules, and the answer of the project itself where no model is needed.

A wish such as "list the evidence that is already noted, with file and function" is a look into records that lie on this computer.
Here it is told apart from a question that needs thinking, from a broad investigation and from work that changes something. The rules
are careful: a wish that they do not understand whole is never called a look into the records. Nothing here asks a model or the internet.
"""
import json
import re
import unicodedata
from contextlib import closing
from pathlib import Path
from . import knowledge,notes,projectview

SUBJECTS={"notes":r"evidencias?|anotac(?:ao|oes)|notas?|memoria|decis(?:ao|oes)|hipoteses?|pendencias?|observac(?:ao|oes)|evidences?|notes?|decisions?|hypothes[ei]s|findings?|to-?dos?",
    "jobs":r"tarefas?|fila|jobs?|queue","files":r"arquivos?|files?"}
KINDS={"decision":r"decis\w+|decided","hypothesis":r"hipotes\w+|hypothes\w+|palpites?","todo":r"pendencias?|to-?dos?|em aberto","inferred":r"inferid\w+|inferred","observed":r"observad\w+|observed|fatos?|facts?"}
EVIDENCE=("observed","inferred","hypothesis")  # what "evidence" means without another word
STATES={"proposed":r"propost\w+|sugerid\w+|a aceitar|esperando|proposed","dropped":r"descartad\w+|dropped"}
JOB_STATES={"failed":r"falh\w+|erros?|failed","done":r"conclui\w+|pront[ao]s?|terminad\w+|terminaram|done|finished","running":r"rodando|em execucao|em andamento|running","queued":r"na fila|esperando|aguardando|queued|waiting"}
ASK=r"list(?:e|ar|em)|mostr(?:e|ar|em)|exib(?:a|ir)|quais|qual|quant[oa]s|o que|diga|informe|existe|existem|temos|ha|onde|quando|quem|lista|list|show|which|what|how many|tell me|where|when|who"
THINK=r"analis\w+|analy[sz]\w+|investig\w+|descubr\w+|descobrir|expli\w+|por ?que|why|como|how(?! many)|compar\w+|avali\w+|resum\w+|summar\w+|recomend\w+|suger(?:e|ir)|deveria\w*|should|melhor\w*|best|prioriz\w+|relacion\w+|conclu(?:a|ir|sao|sion)|signific\w+|means?|contradi\w+|contradict\w*|verifi\w+|confir\w+|check|estud(?:e|ar)|entend(?:a|er)|procur(?:e|ar)|localiz(?:e|ar)|encontr(?:e|ar)|find|ainda|not|nao"
DO=r"cri(?:e|ar|em)|fac(?:a|am)|fazer|implement\w*|corri[gj]\w+|consert\w+|escrev(?:a|er|am)|desenvolv\w+|compil\w+|ger(?:e|ar|em)|alter(?:e|ar|em)|modifi(?:que|car)|mud(?:e|ar)|edit(?:e|ar)?|adicion(?:e|ar)|remov(?:a|er|e)|apag(?:ue|ar)|exclu(?:a|ir)|convert(?:a|er)?|instal(?:e|ar|l)|otimiz(?:e|ar)|traduz(?:a|ir)|refat\w+|refactor|port(?:e|ar)|migr(?:e|ar|ate)|atualiz(?:e|ar)|mont(?:e|ar)|reconstru\w+|decompil(?:e|ar)|execut(?:e|ar)|rod(?:e|ar)|test(?:e|ar)|baix(?:e|ar)|pesquis(?:e|ar)|anot(?:e|ar)|aceit(?:e|ar)|descart(?:e|ar)|envi(?:e|ar)|abr(?:a|ir)|renome\w+|write|create|build|make|fix|add|delete|change|generate|run|rename|update|download|search"
# "without …": each clause that says one of these is a limit of the person and never a wish.
_NOT=r"(?:sem|nao|nem|without|do not|don't|no)\b";LIMITS={"internet":r"\binternet\b|\bweb\b|\bonline\b|\brede\b|\bsites?\b",
    "files":r"\b(?:consult|abr|ler|leia|leitura|us[ae]|olh|acess|read|open|touch)\w*\b.*\b(?:arquivos?|files?)\b|^(?:sem|no|nem) (?:os )?(?:arquivos?|files?)$","run":r"\b(?:execut|rod(?:e|ar)|run)\w*|\bcomandos?\b|\bcommands?\b",
    "change":r"\b(?:alter|mud|modific|modifiq|edit|grav|apag|chang|modify|write|escrev|cri(?:e|ar)|mex)\w*","ai":r"\b(?:ia|ai|agentes?|agents?|modelos?|models?|tokens?)\b"}
_ONLY=re.compile(r"\b(?:apenas|somente|so|only|just)\b[^,.;]{0,30}\b(?:memoria|anotac(?:ao|oes)|notas|evidencias?|registros?|notes|memory|records)\b")
_NUMBER={w:n for n,v in enumerate((("um","uma","one"),("dois","duas","two"),("tres","three"),("quatro","four"),("cinco","five"),("seis","six"),("sete","seven"),("oito","eight"),("nove","nine"),("dez","ten")),1) for w in v}
_MOST=re.compile(r"\b(?:ate|no maximo|at most|up to|em|in)\s+(\d{1,2}|"+"|".join(_NUMBER)+r")\s+(?:linhas?|itens|item|lines?|items?|pontos?|points?)\b")
_NAME=re.compile(r"[\"“”`']([^\"“”`'\n]{2,80})[\"“”`']|\b(0x[0-9a-fA-F]{4,16}|[A-Za-z_]\w*(?:(?:\.|::)\w+)+|\w*[a-z]\w*[A-Z]\w*|\w+_\w+)\b|(?<!\S)(\.[A-Za-z0-9]{2,5})\b")
_ABOUT=re.compile(r"\b(?:sobre|about|a respeito de|relativ[ao]s? a)\s+([^,.;:?!\n]{2,80})")
_PLAIN={"o","a","os","as","um","uma","de","do","da","dos","das","e","em","no","na","neste","nesta","este","esta","esse","essa","deste","desta","meu","minha","the","of","this","in","an","my","projeto","project","programa","program","jogo","game","tudo","engenharia","reversa","reverse","engineering","ja","que","com"}
# Words that change nothing in a list of records. Any other word is told as not understood.
_KNOWN=r"registr\w+|existent\w+|existing|guardad\w+|anotad\w+|salv[ao]s?|citad\w+|funcao|funcoes|functions?|classes?|linhas?|lines?|itens|items?|ate|maximo|up|at|most|to|us[ae]|usando|apenas|somente|so|only|just|foi|foram|fo[ir]|esta|estao|sao|tem|sabemos|sabe|aqui|here|tod[ao]s?|all|por|favor|please|me|mim|para|for|cada|each|seus?|suas?|aceit[ao]s?|accepted|nomes?|names?|tipos?|kinds?|origem|source|hash|execuc(?:ao|oes)|runs?|we|have|has|do|does|there|are|is|recorded|noted|with|que|qual|cujo|and|or|ou|se|ao|aos|respeito|relativ\w+|sobre|about|projetos?|numero|total|importad\w+|imported|recentes?|recent|ultim[ao]s?|last|studio"
LONG=600;MOST=50

def _fold(s):return "".join(c for c in unicodedata.normalize("NFD",s.casefold()) if not unicodedata.combining(c))
def _has(words,s):return re.search(rf"\b(?:{words})\b",s) is not None

def look(goal):
    """{"intent": lookup, question, investigate or do; "about"; "limits": what the person forbade; "only": notes; "most": rows; "names"}. Only the text is read."""
    s=_fold(goal);limits=set();left=[]
    for sentence in re.split(r"[.;:!\n]+(?:\s|$)|\n|;",s):
        before=False
        for x in re.split(rf",|\b(?:mas|porem|but)\b|\b(?:e|ou|and|or)\s+(?={_NOT})|\s(?={_NOT})",sentence):
            x=re.sub(r"^\s*(?:(?:e|ou|and|or)\s+)?","",x).strip()
            if not x:continue
            said=[k for k,p in LIMITS.items() if re.search(p,x)] if re.match(_NOT,x) or before and not _has(ASK+"|"+DO+"|"+THINK,x) else []
            before=bool(said);limits.update(said)
            if not said:left.append(x)
    s=" , ".join(left);only="notes" if _ONLY.search(s) else None;parts=len(re.findall(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+\S",goal,re.M))
    m=_MOST.search(s);most=min(MOST,int(_NUMBER.get(m[1],m[1]) if not m[1].isdigit() else m[1])) if m else None
    names=list(dict.fromkeys(a or b or c for a,b,c in _NAME.findall(goal)))[:10];topic=[] if names else [w for w in re.findall(r"[\w-]{2,}",(_ABOUT.search(s) or ("",""))[1]) if w not in _PLAIN][:6]
    do=_has(DO,s);think=_has(THINK,s);ask=_has(ASK,s) or "?" in goal;about=next((k for k,p in SUBJECTS.items() if _has(p,s)),None)
    rest=s
    for x in names:rest=rest.replace(_fold(x)," ")
    skip=re.compile("|".join([ASK,_KNOWN,r"\d+",*_NUMBER,*SUBJECTS.values(),*({"notes":[*KINDS.values(),*STATES.values()],"jobs":[*JOB_STATES.values(),"processamentos?"]}.get(about) or [])]));unread=[x for x in dict.fromkeys(re.findall(r"[\w-]+",re.sub(rf"\b(?:{'|'.join(JOB_STATES.values())})\b"," ",rest) if about=="jobs" else rest)) if x not in _PLAIN and x not in topic and not skip.fullmatch(x)][:8]
    if do:intent="do"
    elif ask and about and not think and parts<2 and len(goal)<=LONG and (about=="notes" or not unread):intent="lookup"
    elif ask and parts<4 and len(goal)<1200 and not re.search(r"\b(?:analis|analy|investig|estud|audit)",s):intent="question"
    elif think:intent="investigate"
    else:intent="do"
    return {"intent":intent,"about":about if intent=="lookup" else None,"limits":sorted(limits),"only":only,"most":max(1,most) if most else None,"names":names or topic,"unread":unread if intent=="lookup" else [],"text":s}

def answer(root,goal):
    """The rows that a look into the records asks for, or {"local":False}. Each row says where it comes from; what is not there is said and never filled in."""
    w=look(goal);out={"local":False,**{k:w[k] for k in ("intent","limits","only")}}
    if w["intent"]!="lookup":return out
    out.update(local=True,about=w["about"],names=w["names"],most=w["most"],unread=w["unread"]);out.update({"notes":_notes,"files":_files,"jobs":_jobs}[w["about"]](root,w));return out

def _notes(root,w):
    s=w["text"];every=notes.show(root)["notes"];state=next((k for k,p in STATES.items() if _has(p,s)),"accepted");kinds=[k for k,p in KINDS.items() if _has(p,s)]
    if not kinds and _has("evidencias?|evidences?|findings?",s):kinds=[*EVIDENCE]
    of=[n for n in every if n["state"]==state and (not kinds or n["kind"] in kinds)];see=_Places(root);rows=[{**n,**see(n)} for n in of];names=[_fold(x) for x in w["names"]]
    if names:rows=[r for r in rows if all(x in _fold(" ".join(str(r.get(k) or "") for k in ("text","name","program"))) for x in names)]
    held={}
    for r in rows:
        if r.get("entry"):held.setdefault((r["index"],r["entry"]),[]).append(r["id"])
    # Several notes about one place can disagree. Rules cannot tell that, so the person is told where to look.
    several=[v for v in held.values() if len(v)>1];keep=("id","kind","text","by","at","program","index","run","entry","name","place")
    return {"state":state,"kinds":kinds,"total":len(rows),"of":len(of),"rows":[{k:r.get(k) for k in keep} for r in rows[:w["most"] or MOST]],"several":several,"waiting":sum(n["state"]=="proposed" for n in every) if state!="proposed" else 0}
def _files(root,w):
    r=projectview.files(root,text=w["names"][0] if w["names"] else None,limit=w["most"] or MOST);return {"total":r["total"],"rows":[{k:x.get(k) for k in ("id","name","kind","bytes","missing")} for x in r["rows"]]}
def _jobs(root,w):
    state=next((k for k,p in JOB_STATES.items() if _has(p,w["text"])),None);r=projectview.job_list(root,state=state,limit=w["most"] or MOST);return {"state":state,"total":r["total"],"rows":[{k:x.get(k) for k in ("job","type","state","files","updated","error")} for x in r["rows"]]}

class _Places:
    """Where a note points to, looked up again in the index: ok, gone (program, analysis or entry is not there any more), or none (the note names no place)."""
    def __init__(self,root):self.root=root;self.files=knowledge._names(root);self.seen={}
    def __call__(self,n):
        s=n.get("source")
        if not isinstance(s,dict) or not {"index","entry"}<=set(s):return {"place":"none"}
        key=(str(s["index"]),str(s.get("run") or ""),str(s["entry"]))
        if key not in self.seen:
            try:
                _,db,_,r=knowledge._open(self.root,key[0],key[1] or None)
                with closing(db):self.seen[key]=db.execute("SELECT 1 FROM entries WHERE run=? AND id=?",(r["run"],key[2])).fetchone() is not None
            except (OSError,ValueError):self.seen[key]=False
        return {"index":key[0],"run":key[1] or None,"entry":key[2],"name":s.get("name"),"program":next((v for k,v in self.files.items() if k.startswith(key[0])),None),"place":"ok" if self.seen[key] else "gone"}

PACK="These are all the records of the project that fit the wish, and no other tool or file is there. Answer in one go from them only. Keep fact and guess apart as each record does, and name file, function, index and run as they stand here. If something is missing, say what is missing and stop; do not guess."
def pack(root,goal,most):
    """The records for one short answer of an agent, instead of a search with tools: (text, how many are in it, how many there are). most: characters."""
    a=answer(root,goal);rows=a["rows"] if a["local"] and a["about"]=="notes" else [{**n,**see(n)} for see in [_Places(root)] for n in notes.show(root,"accepted")["notes"]];out=[];size=0;total=a["total"] if a["local"] and a["about"]=="notes" else len(rows)
    for r in rows:
        t=json.dumps({k:v for k,v in (("kind",r["kind"]),("text",r["text"]),("function",r.get("name")),("file",r.get("program")),("entry",r.get("entry")),("index",r.get("index")),("run",r.get("run")),("place","not in the index any more" if r["place"]=="gone" else "the note names no place" if r["place"]=="none" else None)) if v},ensure_ascii=False).replace("</","<\\/")
        if out and size+len(t)>most:break
        size+=len(t)+1;out.append(t)
    return f"{PACK}\n<records shown=\"{len(out)}\" of=\"{total}\">\n"+"\n".join(out)+"\n</records>",len(out),total
