"""One list of the outside tools that ReverseForge knows, uses or refuses, by technology: how each could be connected, under which license, and how far that really is.

    look(...)      rows that fit, a page at a time
    markdown()     docs/INTEGRACOES.md, made from docs/integrations.json

This is not a second registry. What the engine runs today is in registry.ROWS, with its state on this computer; a row here points to it with "tool" and
adds only what that list does not say. The level is a claim about evidence, so the rules below refuse a claim without it.
"""
import re
from pathlib import Path
from .evidence import load_object

FILE=Path(__file__).resolve().parents[1]/"docs/integrations.json"
# Each level contains the ones before it. "validated" is for a real run on the owner's computer, never for a test with our own examples.
LEVELS={"researched":"Só pesquisada","installed":"Instalada em piloto","integrated":"Integrada","tested":"Testada","validated":"Validada em uso real"}
MODES={"mcp":"MCP externo","library":"Biblioteca ou API","cli":"Programa de linha de comando","manual":"Usada pela pessoa","reference":"Só referência"}
PLANS={"in_use":"Em uso","optional":"Opcional, externa","pilot":"Candidata a piloto","manual":"Guiar o uso manual","reference":"Só referência","no":"Não usar"}
TECHNOLOGIES={"native":"Programas nativos","managed":".NET, Java e Android","unity":"Unity","unreal":"Unreal Engine","redengine":"REDengine","creation":"Creation Engine e motores que abrem os pacotes dela","godot":"Godot","rage":"RAGE","jrpg":"JRPGs e engines próprias","textures":"Texturas e modelos 3D","graphics":"Gráficos, shaders e desempenho","emulation":"Emulação como ambiente de teste"}
_ALWAYS={"id","name","technology","does","mode","plan","level","license","source","risk","criterion"}
_MORE={"tool","version","commit","released","sha256","systems","reads","writes","needs","isolation","limits","recovery","evidence","terms","stage"}
STAGES=("A","B","C","D","E")

def _text(v,most):
    if not isinstance(v,str) or not v.strip() or len(v)>most or any(ord(c)<32 for c in v):raise ValueError("Invalid text in the list of integrations")
def load(path=FILE):
    from .registry import ROWS
    d=load_object(Path(path),1024*1024);rows=d.get("integrations")
    if set(d)!={"schema_version","read_on","integrations"} or d["schema_version"]!=1 or not re.fullmatch(r"\d{4}-\d\d-\d\d",str(d["read_on"])) or not isinstance(rows,list):raise ValueError("Unsupported list of integrations")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or not _ALWAYS<=set(r)<=_ALWAYS|_MORE or not isinstance(r["id"],str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}",r["id"]) or r["id"] in seen:raise ValueError("Invalid or repeated integration")
        seen.add(r["id"]);bad=lambda why:ValueError(f"Integration {r['id']}: {why}")
        for k in ("name","does","license","risk","criterion",*(k for k in ("version","isolation","limits","recovery","evidence","terms") if k in r)):_text(r[k],400)
        if r["technology"] not in TECHNOLOGIES or r["mode"] not in MODES or r["plan"] not in PLANS or r["level"] not in LEVELS or r.get("stage","A") not in STAGES:raise bad("unknown technology, mode, plan, level or stage")
        if not str(r["source"]).startswith("https://"):raise bad("the source needs an address")
        if any(k in r and not re.fullmatch(p,str(r[k])) for k,p in (("commit","[0-9a-f]{40}"),("sha256","[0-9a-f]{64}"),("released",r"\d{4}-\d\d-\d\d"))):raise bad("invalid commit, hash or date")
        for k in ("systems","reads","writes","needs"):
            if not isinstance(r.get(k,[]),list):raise bad(k+" is a list")
            for x in r.get(k,[]):_text(x,80)
        # A claim needs its proof, and what runs here is in the registry of tools.
        if r["level"]!="researched" and "evidence" not in r:raise bad("this level needs evidence")
        if r["level"] in ("integrated","tested","validated") and r.get("tool") not in ROWS:raise bad("an integrated tool is a row of the registry")
        if r["plan"]=="in_use" and r["level"] not in ("integrated","tested","validated"):raise bad("a tool in use is integrated")
        if r["plan"] in ("in_use","pilot","optional") and r["license"].casefold().startswith("nenhuma"):raise bad("a program without a license is not run or reused")
    return d

def look(path=FILE,*,technology=None,level=None,plan=None,text=None,limit=20,offset=0):
    """{total, rows, next_offset}: short rows; with one hit, the whole row."""
    for v,known in ((technology,TECHNOLOGIES),(level,LEVELS),(plan,PLANS)):
        if v is not None and v not in known:raise ValueError("Use one of: "+", ".join(known))
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:raise ValueError("Use a limit from 1 to 100")
    d=load(path);low=(text or "").casefold().split();rows=[r for r in d["integrations"] if (technology in (None,r["technology"])) and level in (None,r["level"]) and plan in (None,r["plan"]) and all(w in " ".join([r["id"],r["name"],r["does"],*r.get("reads",())]).casefold() for w in low)]
    page=rows if len(rows)==1 else [{k:r[k] for k in ("id","name","technology","does","mode","plan","level","license")} for r in rows[offset:offset+limit]];end=offset+len(page)
    return {"read_on":d["read_on"],"total":len(rows),"rows":page,**({"next_offset":end} if len(rows)>1 and end<len(rows) else {})}

def markdown(path=FILE):
    d=load(path);rows=d["integrations"];cell=lambda v:str(v).replace("|","\\|");count=lambda k,names:", ".join(f"{sum(r[k]==n for r in rows)} {t.lower()}" for n,t in names.items() if any(r[k]==n for r in rows))
    out=["# Matriz de integrações","","Gerada de `docs/integrations.json` com `reverseforge integrations --markdown`. Edite o JSON, não esta página.","",
        f"Versões, licenças e datas foram lidas nas páginas oficiais em {d['read_on']}; onde algo não foi conferido, a linha diz. São {len(rows)} ferramentas: {count('plan',PLANS)}. Por estado: {count('level',LEVELS)}.","",
        "**Pesquisada não é integrada.** Só tem estado acima de “só pesquisada” o que tem prova escrita na linha. “Validada em uso real” fica para um teste no computador do dono. O estado de cada ferramenta neste computador vem do registro do motor (`registry.py`), não daqui."]
    for t,title in TECHNOLOGIES.items():
        part=[r for r in rows if r["technology"]==t]
        if not part:continue
        out+=["",f"## {title}","","| Ferramenta | O que faria aqui | Ligação e decisão | Estado e prova | Licença | Risco ou limite | Critério para aceitar | Etapa |","| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in part:
            files="; ".join(x for x in ("lê "+", ".join(r["reads"]) if r.get("reads") else "","grava "+", ".join(r["writes"]) if r.get("writes") else "") if x);name=f"[{cell(r['name'])}]({r['source']})"+(f" {cell(r['version'])}" if "version" in r else "")
            out.append(f"| {name} | {cell(r['does'])}{'. Formatos: '+cell(files) if files else ''} | {MODES[r['mode']]}. **{PLANS[r['plan']]}**{'. Precisa de '+cell(', '.join(r['needs'])) if r.get('needs') else ''} | {LEVELS[r['level']]}{'. '+cell(r['evidence']) if 'evidence' in r else ''} | {cell(r['license'])}{'. '+cell(r['terms']) if 'terms' in r else ''} | {cell(r['risk'])} | {cell(r['criterion'])} | {r.get('stage','-')} |")
    return "\n".join(out)+"\n"
