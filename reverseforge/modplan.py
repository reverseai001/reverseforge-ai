"""The plan of a mod in words, made without an agent: what it does, its limits, what can be changed, tests, needs, files, the way back.

It is a text for a person, in Portuguese, who may change every line; a team of agents gets the same lines. Rules look at words of the wish:
they repeat it and add what such a mod usually needs. They do not understand it, so what the wish leaves open is asked, never filled in.
"""
import re
import shutil
import tempfile
import textwrap
import unicodedata
from pathlib import Path
from . import modding

SECTIONS={"behaviour":"O que o mod faz","limits":"O que ele não pode fazer","settings":"O que dá para mudar ou desligar","tests":"Como saber se está pronto","needs":"O que é preciso ter","files":"Arquivos","undo":"Como desfazer","open":"O que falta decidir"}
OF_TEMPLATE=("needs","files","undo")  # these follow the template, not the wish
MOST_LINES=15;MOST_CHARS=400;NAME="PLANO.md"
# Words of the wish, without accents, in Portuguese or English.
_SAYS={"warn":r"\bavis\w*|\balert\w*|\bnotific\w*|\bwarn\w*|\bnotif\w*","limit":r"\blimite\w*|\blimiar\w*|\bpert[oi]n?h?o? d\w+|\bproxim\w+ d\w+|\bacima\b|\babaixo\b|\bmaxim\w*|\bminim\w*|\bthreshold|\bclose to\b|\bnear\b|\bmore than\b|\bless than\b|\bmaximum\b",
    "off":r"\bdeslig\w*|\bdesativ\w*|\bdesabilit\w*|\bligar e\b|\bopca?o\b|\bopcoes\b|\bconfigur\w*|\bturn(?:ed)? off\b|\btoggle\w*|\bdisable\w*|\boption\w*|\bsettings?\b","shown":r"\btela\b|\btexto\b|\bmensage\w*|\bsom\b|\bsonor\w*|\bicone\w*|\bcor\b|\bscreen\b|\btext\b|\bmessage\w*|\bsound\w*|\bicon\w*",
    "key":r"\btecla\w*|\bbotao\b|\batalho\w*|\bhotkey\w*|\bkey\b|\bbutton\b","look":r"\btextur\w*|\bretextur\w*|\bhud\b|\binterface\b|\bmenus?\b|\bicone\w*|\bfonte\b|\bicons?\b|\bfonts?\b|\bcolou?rs?\b|\bcores\b","change":r"\baument\w*|\bdiminu\w*|\breduz\w*|\bdobr\w*|\bmetade\b|\bmais rapid\w*|\bincrease\w*|\breduce\w*|\bdouble\w*|\bfaster\b|\bslower\b",
    "add":r"\badicion\w*|\bacrescent\w*|\bnov[oa]s?\b|\badd\w*\b|\bnew\b","fix":r"\bcorrig\w*|\bconsert\w*|\bcrash\w*|\btrava\w*|\bbugs?\b|\bfix\w*|\berros?\b"}
# What the wish rules out. The first list is a prohibition in any sentence; "nao" alone can also tell of a defect ("o jogo nao abre"), so that is asked.
_FORBID=re.compile(r"\b(?:sem|nunca|jamais|nem|evit(?:e|em|ar|ando)|proibid[oa]s?|without|never|avoid|do not|don'?t|must not|should not|no (?:changes?|edits?|modifications?|downloads?|installs?)|nao (?:se )?(?:quero|quer|deve\w*|pode\w*|precis\w*|e para|(?:alter|mud|us|instal|execut|envi|baix|toc|modific|apag|public|troc)ar|(?:alter|mud|us|instal|execut|envi|baix|toqu|modifiqu|apagu|publiqu|troqu)em?|(?:mex|remov|sobrescrev|exclu|substitu)(?:er|ir|a|am)))\b")
_MAYBE=re.compile(r"\b(?:nao|exceto|menos|does not|doesn'?t|cannot|can'?t|except)\b");_LEAD=re.compile(r"(?:mas|e|porem|but|and)\s+$")
_REAL=re.compile(r"\b(?:jogos? rea(?:l|is)|nenhum jogo|qualquer jogo|real games?|any (?:real )?game)\b")  # the wish keeps every real game out of it
_NUMBER=re.compile(r"\d+(?:[.,]\d+)?\s*(?:%|por cento|percent|kg|fps|segundos?|minutos?|seconds?|minutes?|x\b)?",re.I)
# template → (needs, product, undo, file with the own code)
_KIT={
    "skse":(["Visual Studio ou Build Tools, com “Desenvolvimento para desktop com C++” (x64)","CMake 3.21 ou mais novo","SKSE64 instalado, da versão que serve ao seu jogo","As interfaces do SKSE64, ou uma biblioteca feita sobre elas, para ler dados do jogo e mostrar algo na tela. O modelo não traz nenhuma: confira a licença da que escolher"],"build/Release/{slug}.dll: sai da compilação no Visual Studio. O Studio ainda não compila C++","Apague Data/SKSE/Plugins/{slug}.dll. Feche o jogo antes."),
    "bepinex":(["SDK do .NET: o Studio compila com ele","O jogo vinculado, com o BepInEx 5 instalado"],"{slug}.dll: sai do passo Compilar","Apague BepInEx/plugins/{slug}.dll e BepInEx/config/{slug}.cfg, se existir."),
    "bepinex6-il2cpp":(["SDK do .NET: o Studio compila com ele","O jogo vinculado, com o BepInEx 6 para IL2CPP instalado e aberto uma vez"],"{slug}.dll: sai do passo Compilar","Apague BepInEx/plugins/{slug}.dll e a configuração dele em BepInEx/config, se existir."),
    "melonloader":(["SDK do .NET: o Studio compila com ele","O jogo vinculado, com o MelonLoader instalado e aberto uma vez"],"{slug}.dll: sai do passo Compilar","Apague Mods/{slug}.dll."),
    "fabric":(["JDK e Gradle","As versões do Minecraft, do Fabric Loader e dos mapeamentos, em gradle.properties"],"build/libs/{slug}-0.1.0.jar: sai do gradle build. O Studio não compila este modelo","Apague o JAR da pasta mods."),
    "ue4ss-lua":(["UE4SS instalado no jogo"],None,"Ponha “{slug} : 0” no mods.txt, ou apague a pasta Mods/{slug}."),
    "godot-mod":(["Godot Mod Loader no jogo","Seu nome no lugar de local_author, na pasta e no manifest.json"],"Um ZIP com a pasta mods-unpacked: você o monta e põe na pasta mods do jogo","Apague o ZIP da pasta mods do jogo."),
    "reshade":(["ReShade instalado no jogo"],None,"Desligue o efeito no menu do ReShade, ou apague Shaders/{slug}.fx."),
    "godot":(["Um projeto Godot 4 seu"],None,"Desligue a extensão em Project Settings > Plugins e apague a pasta dela."),
    "unity":(["Um projeto Unity seu"],None,"Remova o pacote no Package Manager."),
    "unreal":(["Um projeto Unreal seu, com o compilador da mesma versão do motor"],None,"Remova a pasta do plugin de Plugins/."),
    "rules-demo":([],None,"Apague rules.json.")}
_PARTS=((("README.md",),"como compilar, instalar e desfazer"),(("mod-manifest.json",),"lista dos arquivos, com o SHA-256 de cada um"),((NAME,),"este plano, para acompanhar os arquivos"),(("CMakeLists.txt",".csproj","build.gradle"),"receita da compilação"),(("gradle.properties",),"versões que você preenche"),((".cs",".cpp",".lua",".gd",".java",".fx","rules.json"),"o código: é aqui que o comportamento entra"))
_TOOLS={"skse":(("CMake","cmake"),("Compilador C++ da Microsoft",None)),"bepinex":(("SDK do .NET","dotnet"),),"bepinex6-il2cpp":(("SDK do .NET","dotnet"),),"melonloader":(("SDK do .NET","dotnet"),),"fabric":(("JDK","javac"),("Gradle","gradle"))}

def _plain(s):return "".join(c for c in unicodedata.normalize("NFD",s.casefold()) if not unicodedata.combining(c))
def _line(s):s=" ".join(s.split());return s if len(s)<=MOST_CHARS else s[:MOST_CHARS-1]+"…"
def _whole(s):
    """A sentence of the person in lines that fit, with every word of it."""
    return textwrap.wrap(" ".join(s.split()),MOST_CHARS)
def _fit(lines,most):
    """At most so many lines. What does not fit is counted, never dropped in silence."""
    return lines if len(lines)<=most else [*lines[:most-1],f"E mais {len(lines)-most+1} linhas do pedido. Vale o texto inteiro dele."]
def says(goal):t=_plain(goal);return {k for k,r in _SAYS.items() if re.search(r,t)}
def _wishes(goal):
    """(what to do, what is ruled out, what may be ruled out). The words stay as they are. A sentence that says both stays whole in the first list."""
    do=[];never=[];ask=[]
    for s in re.split(r"(?<=[.!?;])\s+|\n+",goal):
        s=re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+","",s).strip()
        if not s:continue
        s=" ".join(s.split());low="".join(_plain(c)[:1] or " " for c in s);m=_FORBID.search(low);maybe=None if m else _MAYBE.search(low)
        at=lambda m:m.start() if not (lead:=_LEAD.search(low[:m.start()])) else lead.start()
        if m and at(m)==0:never.append(s);continue
        do.append(s)
        if m:never.append(s[m.start():])
        elif maybe:ask.append(s[maybe.start():])
    return do,never,ask
def restrictions(goal):
    """What the wish rules out, word for word: {sure, maybe}. For the page that asks for the approval."""
    _,never,ask=_wishes(goal);return {"sure":never,"maybe":ask}
def layout(kind,slug):
    """The files that a template writes, by name."""
    with tempfile.TemporaryDirectory(prefix="rf-layout-") as t:
        at=Path(t)/"out";modding.SCAFFOLDS[kind](at,slug,authorized=True);return sorted(p.relative_to(at).as_posix() for p in at.rglob("*") if p.is_file())
def _purpose(path):
    name=path.rsplit("/",1)[-1];return next((say for ends,say in _PARTS if name.endswith(ends)),"parte do modelo")
def found(template):
    """Whether the tools for this template are on this computer, by their names on the PATH. None: that cannot be told from here."""
    return [{"name":n,"found":None if c is None else shutil.which(c) is not None} for n,c in _TOOLS.get(template,())]

def draft(goal,*,template=None,slug="mod",game="",version="",own=(),team=False,searched=False,base=None,loose=()):
    """The first version of the plan, by rules. Each part has at most MOST_LINES lines.

    base: the structure of a template that the work has already; loose: files of one that is not whole here. Tests in a game are named only
    when there is a game: one that was named, or one that the template is for. The demonstration has its own, and a wish can rule out real games."""
    template=template or (base or {}).get("template");demo=template=="rules-demo";has=says(goal);do,never,maybe=_wishes(goal);spared=bool(_REAL.search(_plain(" ".join(never))));real=not demo and not spared and bool(game or version or template);number=next((m.group().strip() for m in _NUMBER.finditer(goal) if m.group().strip() not in version),None) if "limit" in has else None;title=game or "o jogo";needs,product,undo=_KIT[template] if template else ([],None,None)
    settings=[];ask=[f"Isto proíbe algo, ou só descreve o problema? “{_line(x)[:200]}”. Se proíbe, escreva em O que ele não pode fazer." for x in maybe[:3]]
    tests=[f"Com o mod instalado, {title} abre e chega ao menu.","Um jogo salvo de antes do mod abre. Use uma cópia do save."] if real else ["O arquivo rules.json carrega no jogo de teste do ReverseForge.","Com os mesmos eventos, a pontuação muda como o pedido diz."] if demo else ["O resultado faz o que o pedido diz, na amostra ou no programa que você escolher."]
    if not real and not demo:ask.append("O pedido deixa jogos reais de fora. O que serve de amostra para o teste?" if spared else "Em que jogo ou programa isto vai funcionar? Sem um nome, este plano não inclui testes em um jogo.")
    if "limit" in has:
        settings.append(f"O valor do limite. Começa em {number}." if number else "O valor do limite.")
        tests+=["Um pouco abaixo do limite: nada acontece.","Exatamente no limite: acontece o que o plano diz.","Acima do limite: acontece o que o plano diz.","Com outro valor de limite, os três testes dão o resultado certo."]
        ask.append("No limite exato, já conta ou só acima dele?" if number else "Qual é o limite? O pedido não diz um número. E no valor exato, já conta?")
    if "warn" in has:
        settings.append("O tempo mínimo entre dois avisos iguais.");tests+=["O aviso aparece uma vez, e não se repete sem parar enquanto nada muda.","Depois de sair da situação e voltar a ela, o aviso aparece de novo.",*(["O aviso não cobre algo importante da tela, nem aparece em menus e no carregamento."] if real else [])]
        if "shown" not in has:ask.append("Como o aviso aparece: texto na tela, som, ou os dois?")
    if "key" in has:settings.append("A tecla.");tests.append("A tecla não é uma que o "+("jogo" if real else "programa")+" já usa, e não age enquanto você digita.")
    if "change" in has:
        settings.append("Quanto muda.");tests.append("O valor novo aparece"+(" no jogo" if real else "")+", e só no que o pedido cita.")
        if not _NUMBER.search(goal):ask.append("Quanto deve mudar? O pedido não diz um número.")
    if "look" in has:tests.append("O que mudou na tela se lê bem na sua resolução, com claro e escuro atrás.")
    if "add" in has:tests.append("O que é novo aparece, funciona e continua lá depois de salvar e abrir de novo.")
    if "fix" in has:tests.insert(0,"Antes do mod: os passos que mostram o defeito estão escritos, e o defeito aparece.");tests.append("Com o mod: os mesmos passos não mostram mais o defeito.");ask.append("Quais passos mostram o defeito, sempre?")
    if real:settings.append("Ligar e desligar, sem tirar o mod do jogo.");tests+=["Desligado, o jogo fica como era sem o mod.","Depois de desfazer, o jogo abre como antes."]
    elif demo:settings.append("Os valores de rules.json: pontos por moeda, por inimigo e pelo fim da fase.");tests.append("Sem o arquivo, a pontuação volta à original.")
    else:tests.append("Depois de desfazer, tudo volta a ser como antes.")
    if real and "off" not in has:ask.append("O pedido não fala em desligar. O plano inclui essa opção: apague a linha se não quiser.")
    if real and not version:ask.append("Qual é a versão do seu jogo?")
    if not searched and not demo:ask.append("Já existe um mod que faz isto? Ninguém pesquisou.")
    if template=="skse":ask.append("C++ é preciso? Um script Papyrus pode bastar para algo simples, mas o Studio não tem modelo para ele e não comparou os dois. O SKSE64 aparece aqui porque o jogo o tem.")
    if not team and not demo:ask.append("Quem escreve o código? Nenhuma equipe de IA foi escolhida: sem ela, essa parte é sua.")
    inside={f["path"] for f in base["files"]} if base else set();rest=[f"{_line(n)[:340]}: "+("anexo, de uma estrutura que não está inteira aqui" if n in loose else "o trabalho parte dele") for n in list(own)[:10] if n not in inside]
    if base:files=[f"A estrutura já existe em {base['folder']}, e nada é criado de novo.",*(f"{p}: {_purpose(p)}" for p in sorted(inside)),*rest]
    else:files=[f"{p}: {_purpose(p)}" for p in [*layout(template,slug),NAME]] if template else rest or ["Nenhum modelo foi escolhido. Quem escrever o mod decide os arquivos."]
    if product:files.append(product.format(slug=slug))
    lines=lambda v:[x for s in v for x in _whole(s)];away=["Nenhum jogo é aberto nem alterado: só o jogo de teste do ReverseForge."] if demo else ["Não muda os arquivos originais do jogo.","Não é para modos online e não contorna um anti-cheat."] if real else ["Não muda os arquivos originais."]
    out={"behaviour":_fit(lines(do),MOST_LINES) or ["Descreva em uma frase o que muda."+("" if not real else " No jogo, o que a pessoa vê?")],"limits":[*_fit(lines(never),MOST_LINES-len(away)),*away],"settings":settings,"tests":tests[:MOST_LINES],
        "needs":["Nada além do ReverseForge: o jogo de teste vem com ele, e não há o que compilar"] if demo else [*([f"{title}, versão {version}" if version else f"{title}, na versão exata que você usa"] if real else []),*needs] or ["Ainda não se sabe: depende de onde isto vai funcionar"],"files":files[:MOST_LINES],"undo":[undo.format(slug=slug) if undo else "Escreva como tirar o mod antes de instalar.",*(["O Studio guarda o que uma instalação dele substitui, e volta atrás em Mods no seu jogo."] if real else [])],"open":ask}
    return {k:[_line(x) for x in v][:MOST_LINES] for k,v in out.items()}
def check(v):
    """The plan as the person wrote it: every part, lines of text."""
    if not isinstance(v,dict) or set(v)!=set(SECTIONS):raise ValueError("Unknown part of a plan")
    out={}
    for k,rows in v.items():
        if not isinstance(rows,list) or len(rows)>MOST_LINES or any(not isinstance(x,str) or len(x)>MOST_CHARS or any(ord(c)<32 for c in x) for x in rows):raise ValueError(f"A part of the plan has at most {MOST_LINES} lines of {MOST_CHARS} characters")
        out[k]=[x for x in (" ".join(r.split()) for r in rows) if x]
    if not out["behaviour"]:raise ValueError("Say what the mod does")
    return {k:out[k] for k in SECTIONS}
def again(new,old,goal,template):
    """A new draft that keeps what the person changed, as long as it is about the same wish and template."""
    if not old or old["goal"]!=goal:return new,[]
    kept=[k for k in old["edited"] if k not in OF_TEMPLATE or old["template"]==template];return {k:old["sections"][k] if k in kept else new[k] for k in SECTIONS},kept
def brief(o):
    """For agents: what the person agreed to. Needs, files and the way back are in the folder already."""
    return "\n".join(f"{SECTIONS[k]}:\n"+"\n".join("- "+x for x in o["sections"][k]) for k in ("behaviour","limits","settings","tests","open") if o["sections"][k])
def markdown(o,*,name,goal,game,version,day):
    """The plan beside the files that it is about. Its state is the one of the moment when the files were written."""
    demo=o["template"]=="rules-demo";parts=[f"# {name}",f"Plano do mod, escrito pelo ReverseForge Studio em {day}. "+("Você mudou partes dele." if o["edited"] else "Feito por regras simples, sem IA: confira cada linha."),
        "## Situação\n\n- Estrutura inicial: criada\n- "+("Valores do pedido: não conferidos" if demo else "Código do pedido: não escrito")+"\n- Compilação: "+("não precisa" if demo else "não testada")+"\n- Teste no jogo: "+("só no jogo de teste do ReverseForge" if demo else "não feito"),"## Pedido\n\n"+"\n".join("> "+x for x in goal.splitlines())+f"\n\nJogo: {game or 'não informado'}"+(f", versão {version}" if version else "")]
    return "\n\n".join([*parts,*(f"## {SECTIONS[k]}\n\n"+"\n".join("- "+x for x in o["sections"][k]) for k in SECTIONS if o["sections"][k])])+"\n"

def fitting(analysis):
    """Templates for the game of this analysis, the most likely ones first. Empty: nothing points to one."""
    a=analysis or {};loaders={x["name"] for x in a.get("loaders",[])};engines={c["engine"] for c in a.get("engines",[])};title=_plain((a.get("game") or {}).get("title") or "");out=[]
    for ok,kinds in ((loaders&{"SKSE64"} or "skyrim" in title,("skse",)),("Fabric" in loaders or "minecraft" in title,("fabric",)),("unity" in engines or loaders&{"BepInEx","MelonLoader"},("bepinex","bepinex6-il2cpp","melonloader")),("unreal" in engines or "UE4SS" in loaders,("ue4ss-lua",)),("godot" in engines or "Godot Mod Loader" in loaders,("godot-mod",))):
        if ok:out+=kinds
    source={c["engine"] for c in a.get("engines",[]) if c.get("variant")=="source-project"};out+=[k for k in ("unity","unreal","godot") if k in source]
    return [*out,"reshade"] if out else []
