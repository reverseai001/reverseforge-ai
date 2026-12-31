"""The way from one file to what is known about it: what it is, which analysis fits and why, what was found, and a report.

    steps(root, file, caps)   the facts of the file, every analysis with its tool, its reason and its state
    note(root, ...)           what a person says about one entry of the index, tied to that entry
    report(root, file)        a Markdown file with facts, analyses and notes; observations and guesses apart

Nothing here starts a program or a job, and nothing is sent. It joins identify, android_apk, choice, registry, knowledge and notes.
"""
import re
import time
from pathlib import Path
from . import artifacts,choice,knowledge,notes,registry,stores
from .artifacts import _inside,_load

TOOL={"inspect":None,"outline":None,"decompile":"ghidra","map":"capstone"}  # None: a reader of our own
GOAL="reverse engineering"
APK=re.compile(r"(?i)\.(apk|apks|xapk|aab)$")

def _item(root,file):
    r=next((x for x in _load(root)["items"] if x["id"]==file),None)
    if r is None:raise ValueError("Unknown file of this project")
    p=_inside(root,r["path"])[1]
    if not p.is_file():raise ValueError("This file is not here now")
    return r,p
def facts(path):
    """What the headers say. A package of Android tells more."""
    from .identify import identify
    if APK.search(path.name):
        from .android_apk import intake
        try:return {"apk":intake(path,authorized=True),"name":path.name,"size":path.stat().st_size}
        except ValueError:pass  # only the name says Android; the header decides
    return identify(path)
def _runs(root,sha):
    try:return [r for r in knowledge.overview(root)["runs"] if r["binary"]==sha]
    except (OSError,ValueError):return []
def steps(root,file,caps):
    r,p=_item(root,file);plan=choice.look(root,GOAL,files=[file],caps=caps);have={x["id"]:x for x in registry.look(caps)["tools"]};out=[]
    from .outline import tool_for
    for t in plan["tools"]:
        ident=tool_for(p.name) if t["job"]=="source" else TOOL.get(t["job"]);tool=have.get(ident)
        out.append({**{k:t[k] for k in ("job","why","on","status","reasons","params")},"task":t.get("task"),"task_id":t.get("task_id"),"last":t.get("last"),"tool":tool and {k:tool[k] for k in ("id","name","state","version")}})
    for t in out:t["why"]=[w for w in t["why"] if w["what"]!="area"]  # the goal is ours here, not a wish of the person
    return {"file":file,"name":p.name,"facts":facts(p),"analyses":out,"others":plan["others"],"runs":[{k:x[k] for k in ("kind","tool","tool_version","partial","entries","run")} for x in _runs(root,r["sha256"])],"binary":r["sha256"][:16]}

def note(root,kind,text,entry,binary=None,run=None):
    """A note that names the entry of the index it is about, so that everybody can look it up."""
    e=knowledge.show(root,entry,max_chars=100,binary=binary,run=run);return notes.add(root,kind,text,source={"index":e["binary"],"run":e["run"],"entry":e["id"],"name":e["name"][:200]})
def _about(n,sha):return isinstance(n.get("source"),dict) and n["source"].get("index")==sha[:16]

def carry(root,since,binary,*,write=False):
    """What was noted about functions of an earlier version of a program, for a new one.

    A note goes along only when the function is the same: the same machine code that leads to the same places. A note about a changed function is told, with the
    reason, for somebody to look at again; it is never taken over. Without write nothing is changed."""
    said=[n for n in notes.show(root,"accepted")["notes"] if isinstance(n.get("source"),dict) and {"index","entry"}<=set(n["source"])];d=knowledge.partners(root,since,binary);out={"same":[],"changed":[],"removed":[],"other":[]};moves=[]
    for n in said:
        s=n["source"]
        if s["index"]!=d["was"][:16]:continue
        state,to,name,why=d["entries"].get(s["entry"],("other",None,None,None)) if s.get("run")==d["was_run"] else ("other",None,None,"the note belongs to another analysis of that program")
        out[state].append({"note":n["id"],"kind":n["kind"],"text":n["text"],"entry":s["entry"],"name":s.get("name"),**({"to":to,"to_name":name} if to else {}),**({"why":why} if why else {})})
        if state=="same":moves.append((n["id"],{"index":d["now"][:16],"run":d["now_run"],"entry":to,"name":name[:200],"from":{k:s[k] for k in ("index","entry")}}))
    return {"since":d["was"][:16],"binary":d["now"][:16],"written":len(notes.carry(root,moves)) if write and moves else 0,**out,"note":"same: the machine code is the same, so the note still holds for the function itself; functions that it calls can have changed. changed: look again before you trust it. other: the note is not about a function of the analysis that was compared."}

SAID={"observed":"Observado","inferred":"Inferido","hypothesis":"Hipóteses, ainda sem confirmação","decision":"Decisões","todo":"Pendências"}
MADE={"ghidra":"Decompilação com Ghidra","outline":"Mapa do programa","map":"Mapa de funções e chamadas","spot":"Funções escolhidas, lidas pelo Ghidra","code":"Código-fonte","android":"Classes do APK"}
WHAT={"function":"funções","class":"classes","type":"estruturas","fact":"fatos"}
def _md(v):return re.sub(r"([\\`*_\[\]<>|#])",r"\\\1"," ".join(str(v).split()))
_ORIGIN=((r"^Chosen by the user: ?","Escolhido por você: "),(r"^chosen by the person: ?","Escolhido por você: "),(r"^Downloaded from ","Baixado de "),(r"^Loaded by the user from ","Baixado por você de "),(r"^written by (.+) in conversation .*$",r"Escrito por \1 em uma conversa"),(r"^made by a team of agents.*$","Feito pela equipe de IA"),(r"^compiled by the engine.*$","Compilado pelo Studio"),(r"^written by the workshop.*$","Criado a partir de um modelo da oficina"),(r"^Result of ","Resultado da tarefa "),(r"^report of the analysis of ","Relatório da análise de "),(r"^Plan of the texture folder ","Plano da pasta de texturas "),(r"^The content of (.+) as a ZIP$",r"Conteúdo de \1 em um ZIP"),(r"^From a copy of a mod library: ?","De uma cópia da biblioteca de mods: "),(r"^DLLs of the linked game for builds$","DLLs do jogo vinculado, para compilar"),(r"^Recorded with PresentMon$","Gravado com o PresentMon"),(r"^original app ","Aplicativo original "),(r"^(.+) inside (.+)$",r"\1, de dentro de \2"),(r"^inside ","De dentro de "))
def origin(text):
    """Where a file came from, in the language of the person. What is not known stays as it was written."""
    for a,b in _ORIGIN:
        if re.search(a,text):return re.sub(a,b,text)
    return text
_TYPE={"MSI":"instalador do Windows (MSI)","CFB":"arquivo composto do Windows (CFB/OLE)","ZIP":"pacote ZIP","VBF":"pacote de jogo VBF (FFX/X-2 HD, FFXII)","PAK":"pacote da Unreal Engine (PAK)","UTOC":"pacote da Unreal Engine (UTOC)","RDAR":"pacote da REDengine (.archive)","BSA":"pacote da Bethesda (BSA)","BA2":"pacote da Bethesda (BA2)","UNITYFS":"pacote da Unity (UnityFS)"}
def _android(a):
    m=a.get("manifest") or {};yield "Pacote",m.get("package");yield "Versão",m.get("version_name");yield "Android mínimo e alvo (API)",f"{m.get('min_sdk') or '?'} e {m.get('target_sdk') or '?'}"
    yield "Bibliotecas nativas para",", ".join(a.get("native_libraries") or {}) or "nenhuma";yield "Permissões pedidas",", ".join(x if isinstance(x,str) else str(x.get("name")) for x in (m.get("permissions") or [])[:80]) or "nenhuma"
def text(root,file):
    """The report as Markdown, in the language of the person."""
    from . import explore
    r,p=_item(root,file);sha=r["sha256"];f=facts(p);runs=_runs(root,sha);said=[n for n in notes.show(root,"accepted")["notes"]][::-1];mine=[n for n in said if _about(n,sha)];rest=[n for n in said if not isinstance(n.get("source"),dict)];out=[f"# Relatório: {_md(p.name)}","",f"Feito pelo ReverseForge em {time.strftime('%d/%m/%Y %H:%M')}. Análise estática: o programa não foi executado.","","## O arquivo","",f"- Tamanho: {p.stat().st_size} bytes",f"- SHA-256: `{sha}`",f"- Origem informada: {_md(origin(r['origin']))}"]
    if "apk" in f:out+=[f"- {k}: {_md(v)}" for k,v in _android(f["apk"]) if v];guess=[str(x if isinstance(x,str) else x.get("name") or x.get("framework")) for x in f["apk"].get("frameworks") or []]
    else:out+=[f"- Formato: {'não reconhecido' if f['format']=='unknown' else _md(f['format'])}",*(["- Tipo, pelo cabeçalho PE: "+("biblioteca (DLL)" if f["library"] else "programa (EXE)")] if "library" in f else []),"- Arquitetura: "+(f"não se aplica a um {_TYPE[f['format']]}" if f["format"] in _TYPE else "não informada pelo cabeçalho" if f["architecture"] in (None,"unknown") else _md(f["architecture"]))+(f", {f['bits']} bits" if f["bits"] else ""),*([] if f["format"] in _TYPE else ["- Código gerenciado (.NET ou Java): "+{True:"sim",False:"não"}.get(f["managed"],"não se sabe")])];guess=[]
    out+=["","## Análises feitas",""]+([f"- {MADE.get(x['kind'],x['kind'])}, com {_md(x['tool'])} {_md(x['tool_version'] or '')}: ".replace(" :",":")+", ".join(f"{n} {WHAT[knowledge._called(k,x['kind'])]}" for k,n in x["entries"].items())+"".join("\n  - "+_md(l["text"]) for l in explore.coverage(root,sha,x["run"])["lines"]) for x in runs] or ["Nenhuma ainda."])
    if uses:=explore.uses(root,sha):
        out+=["","## O que o programa usa","","Observado no que as análises leram. O que isso significa é inferência.",""]
        for u in uses:out+=[f"- {_md(u['title'])}: {_md(u['text'])}. {_md(u['means'])}",*(f"  - `{x['name'].replace('`','')}` (entrada {x['entry']})" for x in u["refs"] if x.get("why"))]
    def section(title,kinds):
        rows=[n for n in mine if n["kind"] in kinds]
        if rows:out.extend(["",f"### {title}","",*(f"- {_md(n['text'])} (em `{n['source']['name'].replace('`','')}`, entrada {n['source']['entry']}"+("" if n["by"]=="person" else ", proposta por um agente e aceita")+")" for n in rows)])
    out+=["","## Evidências anotadas"];n=len(out)
    for k in ("observed","inferred","hypothesis","decision","todo"):section(SAID[k],(k,))
    if len(out)==n:out+=["","Nenhuma ainda. No Studio, abra um item do índice e use Guardar como evidência."]
    if guess:out+=["","## Pistas pelo nome dos arquivos","","São hipóteses, não prova: "+", ".join(map(_md,guess))+"."]
    if rest:out+=["","## Outras anotações do projeto","",*(f"- {SAID[n['kind']].split(',')[0]}: {_md(n['text'])}" for n in rest[-40:])]
    return "\n".join(out+["","## Limites","","Observado está nos dados lidos. Inferido decorre deles. Hipótese falta confirmar. O código gerado por ferramentas é uma aproximação do original. Este relatório não dá direito de copiar ou redistribuir o programa.",""])
def report(root,file):
    """Write the report into the project as a new file. An older one stays."""
    body=text(root,file);r,_=_item(root,file);name=re.sub(r"[^A-Za-z0-9._-]+","_",Path(r["path"]).name).strip("._")[:60] or "arquivo";base=f"inputs/relatorios/{name}-{time.strftime('%Y%m%d-%H%M')}";n=1
    while _inside(root,rel:=f"{base}{'' if n==1 else f'-{n}'}.md")[1].exists():n+=1
    to=_inside(root,rel)[1];stores._make(root,to.parent);to.write_text(body,encoding="utf-8",newline="\n");a=artifacts.add(root,rel,authorized=True,kind="derived",origin="report of the analysis of "+r["id"]);return {"id":a["id"],"path":rel,"text":body}
