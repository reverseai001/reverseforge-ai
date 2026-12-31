"""From a goal in plain words to findings: which local analyses it takes, what they found, what that means and what is still not known.

    look(root, file, goal, subject, caps)   the plan, the findings, their meaning, the gaps and the one next step
    coverage(root, binary, run)             how far one analysis went, in words: did it end, was there a limit, what is not whole

These are rules over the index: they start nothing, send nothing and use no model. Everything says how sure it is. Observed is in the
data, inferred follows from it, and a hypothesis is a guess that somebody has to read. The texts are for the person, in Portuguese.
"""
import contextlib
import json
import re
from collections import Counter
from pathlib import Path
from . import artifacts,capabilities,choice,guide,knowledge
from .evidence import MAX_FUNCTIONS,load_object
from .largefiles import MIB

GOALS=("understand","logic","depend","feature")
WORDY=("logic","feature")  # these need words to look for
MOST_ROWS=8

# What a program can do, seen in what it calls. id: (name, libraries, functions or classes, what that means)
_C=lambda p:re.compile(p,re.I)
THEMES={
    "net":("Rede e internet",_C(r"^(ws2_32|wsock32|winhttp|wininet|urlmon|libcurl.*|libssl.*)(\.|$|-)"),_C(r"^(wsa\w+|connect|send|sendto|recv|recvfrom|socket|listen|bind|accept|getaddrinfo|gethostbyname|inet_\w+|htons|closesocket|internet(open|connect|read)\w*|http(open|send)\w*|winhttp\w+|curl_\w+|urldownload\w+)$|^(system\.net\.|java\.net\.|okhttp|org\.apache\.http|android\.net\.|unityengine\.networking)"),"tem código para falar pela rede. Isso não diz com quem fala, nem quando"),
    "files":("Arquivos",None,_C(r"^(createfile\w*|writefile\w*|readfile\w*|deletefile\w*|copyfile\w*|movefile\w*|findfirstfile\w*|createdirectory\w*|_?w?fopen(_s|64)?|open(at)?(64)?|_w?open|unlink|rename)$|^(system\.io\.(file|directory|stream(reader|writer)|binary(reader|writer))|java\.io\.file|java\.nio\.file)"),"abre, lê ou grava arquivos. Quais, só a leitura do código diz"),
    "registry":("Registro do Windows",None,_C(r"^(reg(open|create|query|set|delete|enum|get|close)\w+|sh(get|set)value\w*)$|^microsoft\.win32\.registry"),"consulta ou grava configurações no Registro do Windows"),
    "process":("Abrir outros programas",None,_C(r"^(createprocess\w*|shellexecute\w*|winexec|_?w?system|_?popen|exec[lv]p?e?|posix_spawnp?|fork)$|^(system\.diagnostics\.process\.start|java\.lang\.(runtime\.exec|processbuilder))"),"pode iniciar outros programas. Vale ler quais e com que condição"),
    "crypto":("Criptografia",_C(r"^(bcrypt|ncrypt|libcrypto.*)(\.|$|-)"),_C(r"^(b?crypt(open|acquire|encrypt|decrypt|hash|create|gen|derive|import)\w*|evp_\w+|aes_\w+|sha\d+_\w+|md5_\w+)$|^(system\.security\.cryptography|javax\.crypto|java\.security)"),"usa funções de cifra ou de resumo. Isso é comum e não prova que esconde algo"),
    "graphics":("Gráficos",_C(r"^(d3d\w+|dxgi|ddraw|d2d1|opengl32|vulkan-1|lib(gl|glx|glesv\w*|gldispatch|opengl|glu|glew|glfw|egl)|libvulkan.*)(\.|$|-)"),_C(r"^(d3d\w*create\w+|createdxgi\w+|direct3dcreate\w+|(?-i:(vk|gl|wgl|glX|egl)[A-Z]\w+))$|^unityengine\.(graphics(buffer|fence)?|material(propertyblock)?|shader|mesh(renderer|filter)?|camera)\b"),"tem código para desenhar imagens. Se a placa de vídeo faz esse trabalho, só o programa em uso mostra"),
    "system":("Memória e sistema",None,_C(r"^(k32)?(globalmemorystatus(ex)?|getphysicallyinstalledsystemmemory|getperformanceinfo|getprocessmemoryinfo|getsysteminfo|getnativesysteminfo|getlogicalprocessorinformation(ex)?|getversion(ex[aw]?)?|rtlgetversion|sysinfo|sysconf|uname)$"),"consulta dados do computador, como a memória, o processador ou a versão do sistema"),
    "audio":("Som",_C(r"^(xaudio2.*|dsound|openal32|x3daudio.*|fmod.*|libopenal.*)(\.|$|-)"),_C(r"^(playsound\w*|waveout\w+|directsoundcreate\w*|al(source|buffer)\w+)$|^unityengine\.audio"),"toca ou mistura som"),
    "input":("Teclado, mouse e controle",_C(r"^(xinput.*|dinput8?)(\.|$|-)"),_C(r"^(getasynckeystate|getkeystate|getkeyboardstate|registerrawinputdevices|getrawinputdata|xinput\w+|directinput\w*create\w*|setwindowshookex\w*)$|^unityengine\.input"),"lê teclas, mouse ou controle. Todo programa com janela faz isso"),
    "window":("Janelas e mensagens",None,_C(r"^(createwindowex\w*|dialogbox\w*|createdialog\w*|messagebox\w*|registerclass\w*)$|^(system\.windows\.forms|javax\.swing|android\.app\.(activity|dialog))"),"mostra janelas ou mensagens próprias"),
    "loading":("Carregar código enquanto funciona",None,_C(r"^(loadlibrary\w*|dlopen|dlsym)$|^(system\.reflection\.assembly\.load|java\.lang\.classloader|dalvik\.system\.dexclassloader)"),"pode carregar bibliotecas que não aparecem na lista de dependências"),
    "database":("Banco de dados",_C(r"^(sqlite3?|libsqlite3.*|odbc32|libpq|libmysql.*)(\.|$|-)"),_C(r"^(sqlite3_\w+|sql(connect|execdirect|driverconnect)\w*|pq(connect|exec)\w*)$|^(system\.data\.|java\.sql\.|android\.database)"),"guarda ou consulta dados em um banco"),
}
# What the best known libraries are for. The name is all that was looked at.
LIBS=[(_C(p),t,w) for p,t,w in (
    (r"^(kernel32|kernelbase|ntdll|libc\.so.*|libc|ld-linux.*|linux-vdso.*)(\.|$)","Base do sistema","system"),(r"^(user32|gdi32|comctl32|comdlg32|uxtheme|dwmapi)(\.|$)","Janelas e desenho do Windows","system"),(r"^(advapi32)(\.|$)","Registro, serviços e permissões do Windows","system"),
    (r"^(shell32|shlwapi|ole32|oleaut32|version|psapi|setupapi|userenv|propsys)(\.|$)","Serviços do Windows","system"),(r"^(ws2_32|wsock32|winhttp|wininet|urlmon|iphlpapi)(\.|$)","Rede do Windows","system"),(r"^(bcrypt|ncrypt|crypt32|secur32)(\.|$)","Criptografia do Windows","system"),
    (r"^(winmm|mmdevapi|avrt|dsound|xaudio2.*)(\.|$)","Som do Windows","system"),(r"^(d3d\w+|dxgi|ddraw|d2d1|dwrite|opengl32|xinput.*|dinput8?)(\.|$)","DirectX ou OpenGL","system"),(r"^(msvcrt|ucrtbase|api-ms-win-crt.*|vcruntime.*|msvcp.*|libm\.so.*|libstdc\+\+.*|libgcc.*|libpthread.*|libdl.*|libwinpthread.*)","Biblioteca da linguagem C ou C++","runtime"),
    (r"^(mscorlib|netstandard|system(\..*)?|microsoft\..*|windowsbase|presentation\w+)( |,|$|\.)","Base do .NET","runtime"),(r"^(unityengine|unity\.)","Motor Unity","engine"),(r"^(bepinex|0harmony|melonloader|monomod)","Carregador de mods","mod"),(r"^(steam_api|steamworks)","Steam","other"))]

# Words of the person → words that programs use. The left side is the start of a word, without accents.
_SAID={k:v.split() for k,v in {"prec":"price cost","descont":"discount","salv":"save","grav":"save write record","carreg":"load","abr":"open","fech":"close","apag":"delete remove erase","envi":"send upload post","receb":"receive recv get","baix":"download fetch","conect":"connect","conex":"connect connection","servidor":"server host","rede":"network net socket","internet":"http internet","senh":"password pass","usuari":"user","entrar":"login signin","licenc":"license licence","chave":"key","volume":"volume","som":"sound audio","sons":"sound audio","music":"music","idiom":"language lang locale","lingu":"language lang","traduc":"translate language","mapa":"map level","fase":"level stage","nivel":"level","vida":"health hp life","saude":"health hp","dano":"damage hit","ataque":"attack","arma":"weapon gun","inimig":"enemy","jogador":"player","personag":"character player","pul":"jump","veloc":"speed velocity","dinheir":"money gold coin cash","moeda":"coin currency gold","ouro":"gold","compr":"buy purchase","vend":"sell","loja":"shop store","item":"item","itens":"item","inventari":"inventory","mochil":"inventory bag","missa":"quest mission","misso":"quest mission","pont":"score points","tempo":"time timer","hora":"time clock","dat":"date","err":"error fail","falh":"error fail","janel":"window","tela":"screen display","resoluc":"resolution width","botao":"button","tecl":"key keyboard","mouse":"mouse cursor","controle":"gamepad controller","camera":"camera","luz":"light","sombr":"shadow","imag":"image picture","textur":"texture","model":"model mesh","fonte":"font","text":"text string","config":"config settings option","opc":"option settings","ajust":"settings option","atualiz":"update version","versa":"version","registr":"registry reg log","imprim":"print","calcul":"calc compute","sort":"random rand","aleat":"random rand","comec":"start init begin","inici":"start init begin","termin":"end finish exit","sair":"exit quit","comprim":"compress","descomprim":"decompress inflate","criptog":"encrypt crypt cipher","cifr":"encrypt cipher","protoc":"protocol packet","mensag":"message","menu":"menu","legend":"subtitle","dialog":"dialog"}.items()}
_THEME_SAID={k:choice._matcher(v) for k,v in {"net":"rede internet servidor* conexao conect* online http* site download* baixa* network server*","files":"arquivo* salva* grava* save* file* pasta*","registry":"registro registry configura* settings preferenc*","process":"abrir-programa* processo* process* executa*","crypto":"criptogra* cifra* senha* encrypt* crypt* password*","graphics":"grafic* desenh* render* tela shader* graphic*","system":"memoria memory ram processador cpu","audio":"som sons musica* audio volume sound*","input":"tecla* teclado mouse controle gamepad keyboard input atalho*","window":"janela* mensag* menu* dialogo* window*","database":"banco-de-dados sqlite database"}.items()}
_SMALL=set("a o os as um uma uns umas de do da dos das em no na nos nas por para pra com sem que quem qual quais como onde quando quanto se e ou ao aos pelo pela esse essa este esta isso isto ele ela eles elas seu sua meu minha the of to in for and or with how where what which is are an on".split())
_ASIDE=set("funcao funcoes logica codigo programa jogo parte trecho encontrar achar procurar descobrir entender investigar saber quero ver mostra mostrar faz fazer feito usa usado usar function code program logic find recurso".split())

def wanted(subject):
    """The words of the person, each with what a program would call it: [(word, [terms])]."""
    out=[]
    for w in dict.fromkeys(re.findall(r"\w+",subject)):
        p=choice._plain(w)
        if p in _SMALL or p in _ASIDE or len(p)<2:continue
        more=next((v for k,v in sorted(_SAID.items(),key=lambda x:-len(x[0])) if p.startswith(k)),[]);out.append((w,list(dict.fromkeys([w,*more]))[:5]))
    return out[:6]

# ---- what is in the index

def _facts(root,sha,run):
    """{name of the fact: (id, lines)} of a map."""
    out={};at=0
    while at is not None and at<400:
        page=knowledge.browse(root,kind="fact",limit=100,offset=at,binary=sha,run=run)
        for x in page["results"]:out.setdefault(x["name"],(x["id"],[]))[1].extend(knowledge.show(root,x["id"],max_chars=100000,binary=sha,run=run)["text"].split("\n"))
        at=page.get("next_offset")
    return out
class Seen:
    """Everything about one program that the rules need, read once."""
    def __init__(self,root,sha):
        self.root=root;self.sha=sha;self.runs=guide._runs(root,sha);last={x["kind"]:x["run"] for x in self.runs};self.map=last.get("outline") or last.get("code");self.code=last.get("ghidra") or last.get("code") or last.get("android") or last.get("outline")
        self.kind=next((k for k in ("ghidra","code","android","outline") if k in last),None);self.facts=_facts(root,sha,self.map) if self.map else {};self.calls=knowledge.outside(root,sha,self.code) if self.code else {}
        self.imports=[(n[13:],i,v) for n,(i,v) in self.facts.items() if n.startswith("imports from ")]
    def ref(self,entry,name,run=None,**more):return {"entry":entry,"binary":self.sha[:16],"run":run or self.code,"name":name,**more}
    def theme(self,t):
        """What the program calls for one theme, where the map says so, and the functions that do it."""
        _,lib,fun,_=THEMES[t];names=[];places=[]
        for of,i,v in self.imports:
            hit=[x for x in v if not x.startswith("#") and (lib and lib.search(of) or fun.search(x))]
            if hit:names+=hit;places.append((of,i))
        names=list(dict.fromkeys([*names,*(n for n in self.calls if fun.search(n))]));who={}
        for n in names:
            for i,f in self.calls.get(n,()):who.setdefault((i,f),[]).append(n)
        return names,places,who
def _list(v,most=5):v=list(dict.fromkeys(v));return ", ".join(v[:most])+(f" e mais {len(v)-most}" if len(v)>most else "")
def _low(t):return t[:1].lower()+t[1:]
def _many(n,one,many):return f"{n:,}".replace(",",".")+" "+(one if n==1 else many)

FORMAT={"PE":"Windows (PE)","ELF":"Linux ou Android (ELF)","Mach-O":"macOS (Mach-O)","JAR":"Java (JAR)","APK":"Android (APK)","DEX":"Android (DEX)"}
_CUT={"MZ signature found but no complete PE header":"O arquivo começa como um programa do Windows ou do DOS, mas não tem um cabeçalho PE completo. Pode estar incompleto, danificado ou ser de outro tipo","Compound file signature found but its structure could not be read":"O Studio não reconhece o formato deste arquivo. Ele começa como um arquivo composto do Windows (CFB/OLE), o tipo de um instalador MSI, mas a estrutura não pôde ser lida: pode estar incompleto ou danificado","ELF signature found but the header is not valid":"O arquivo começa como um programa ELF, mas o cabeçalho não é válido. Pode estar incompleto ou danificado"}
_RUNS=("PE","ELF","JAR","DEX","APK")  # what an analysis reads
def _nothing(f):
    """Why no analysis is offered for this file."""
    if "apk" not in f and f["format"]=="unknown":return "O Studio não reconhece este formato, então não há uma análise pronta para ele."
    if "apk" not in f and f["format"] in _RUNS:return "O conteúdo é de um programa, mas o nome do arquivo não termina como o de um. Adicione uma cópia com o nome certo, como .exe ou .dll, para analisar."
    if f.get("format") in ("ZIP","MSI","VBF","PAK","UTOC","RDAR","BSA","BA2","UNITYFS") and not f.get("warning"):return "Um pacote não é um programa para analisar. Veja o que há dentro e adicione ao projeto só o arquivo que interessa."
    return "O Studio não tem uma análise pronta para este formato."
def _what(f):
    """What the header proves. A name or an ending proves nothing, so it is never the reason for a word here."""
    if "apk" in f:
        if f["apk"].get("status")=="not_an_android_package":return "É um pacote ZIP sem o manifesto do Android. O nome termina como o de um aplicativo, mas o conteúdo não mostra um"
        return "É um pacote do Android"+(f", {f['apk']['manifest']['package']}" if (f["apk"].get("manifest") or {}).get("package") else "")
    if f["format"]=="unknown":return _CUT.get(f.get("warning"),"O Studio não reconhece o formato deste arquivo")
    if f["format"] in ("ZIP","7Z","RAR"):return f"É um pacote compactado ({f['format']}), e não um programa"+(". O índice dele não pôde ser lido: pode estar incompleto" if f.get("warning") else "")
    if f["format"]=="MSI":return "É um instalador do Windows (MSI). O Studio só lê as tabelas dele: nada é instalado nem executado"
    if f["format"] in ("MSP","MST"):return "É um arquivo do Windows Installer que muda outro instalador"+(" (correção, MSP)" if f["format"]=="MSP" else " (transformação, MST)")
    if f["format"]=="CFB":return "É um arquivo composto do Windows (CFB/OLE), e não um instalador: não tem as tabelas de um MSI"
    if f["format"]=="WebAssembly":return "É um módulo WebAssembly"
    if f["format"]=="Mach-O-or-Java-class":return "Pode ser um programa do macOS ou uma classe Java: os dois começam com os mesmos bytes"
    kind="feito em .NET, com nomes de classes" if f["format"]=="PE" and f.get("managed") else "feito em Java, com nomes de classes" if f["format"] in ("JAR","DEX","APK") else "sem dizer se é nativo ou .NET" if f["format"]=="PE" and f.get("managed") is None else "nativo: os nomes das funções em geral não estão no arquivo"
    if f.get("library"):return "É uma biblioteca do Windows (DLL), pelo cabeçalho PE"+(f", {f['bits']} bits" if f.get("bits") else "")+f", {kind}"
    return f"É um programa de {FORMAT.get(f['format'],f['format'])}"+(f", {f['bits']} bits" if f.get("bits") else "")+f", {kind}"

def _uses(seen,only=None):
    """One finding for each thing that the program is able to do."""
    out=[]
    for t in only or THEMES:
        names,places,who=seen.theme(t)
        if not names:continue
        name,_,_,means=THEMES[t];who=sorted(who.items(),key=lambda x:(-len(x[1]),x[0][0]));say=lambda v:f"Chama {_list(v)} ({_low(name)})."
        refs=[seen.ref(i,f,why="chama "+_list(v),say=say(v)) for (i,f),v in who if f not in names][:MOST_ROWS] or [seen.ref(i,"Importações de "+of,seen.map) for of,i in places]
        out.append({"theme":t,"title":name,"text":f"{'Chama' if who else 'Importa'} {_list(names)}"+(f", de {_list([p[0] for p in places],3)}" if places else ""),"certainty":"observed","refs":refs[:MOST_ROWS],"means":f"O programa {means}." if who else f"Talvez: o programa {means}. É o que as importações sugerem, e importar não prova usar: nenhuma análise mostrou ainda um trecho que as use.","sure":"inferred" if who else "hypothesis","functions":len(refs) if who else 0})
    return out
def uses(root,sha):
    """The same for the report."""
    s=Seen(root,sha);return _uses(s) if s.runs else []
def _starts(seen,uses):
    """Functions that are a good place to begin: they use the most of what the outside offers."""
    n=Counter();why={}
    for u in uses:
        if u["theme"]=="loading":continue
        for r in u["refs"]:
            if r.get("why"):n[r["entry"]]+=1+r["why"].count(",");why.setdefault(r["entry"],[r,[]])[1].append(_low(u["title"]))
    return [{**why[e][0],"why":"usa "+_list(why[e][1])+": "+why[e][0]["why"]} for e,_ in n.most_common(5)]

def _depend(seen):
    deps=seen.facts.get("dependencies");count={of.casefold():len(v) for of,_,v in seen.imports};at={of.casefold():i for of,i,_ in seen.imports};rows=[]
    if not deps:return [],[],[]
    for d in deps[1]:
        if not d or d=="[]":continue
        key=d.casefold();what,kind=next(((t,w) for p,t,w in LIBS if p.search(d)),("Não reconhecida pelo nome","unknown"));rows.append({"name":d,"what":what,"kind":kind,"functions":count.get(key),"entry":at.get(key,deps[0])})
    texts=seen.facts.get("texts",(None,[]));known={r["name"].casefold() for r in rows};named=[x for x in dict.fromkeys(t.strip() for t in texts[1]) if re.fullmatch(r"[\w .+-]{1,60}\.(dll|so(\.\d+)*)",x,re.I) and x.casefold() not in known]
    return rows,named[:20],texts

def _hits(seen,subject):
    """Entries that say what the person asked for, the ones with the most of the words first."""
    asked=wanted(subject);score={}
    def add(i,name,k,word,line,strong,rare):
        r=score.setdefault(i,{"name":name,"kind":k,"words":{},"lines":[]});r["words"][word]=max(r["words"].get(word,0),strong+1/(1+rare))
        line=(line or "").strip().rstrip(";")
        if line and line not in r["lines"]:r["lines"].append(line)
    for word,terms in asked:
        for n,t in enumerate(terms):
            with contextlib.suppress(ValueError):  # a word of C or of the decompiler is not in the index
                r=knowledge.find(seen.root,t,limit=60,binary=seen.sha,run=seen.code)
                for x in r["results"]:
                    if x["kind"]!="type":add(x["id"],x["name"],x["kind"],word,x.get("line"),(2 if x["in"]=="name" else 1)-(0.2 if n else 0),r["total"])
    plain=choice._plain(subject)
    for t,m in _THEME_SAID.items():
        if m.search(plain):
            names,_,who=seen.theme(t);inside=set(names)
            for (i,f),v in who.items():
                if f not in inside:add(i,f,"function",THEMES[t][0],"chama "+_list(v),1+min(len(v),4)/8,len(who))
    rows=sorted(score.items(),key=lambda x:(-len(x[1]["words"]),-sum(x[1]["words"].values()),x[0]));code=[(i,r) for i,r in rows if r["kind"]!="fact"]
    return asked,[seen.ref(i,r["name"],kind=r["kind"],words=list(r["words"]),why="; ".join(r["lines"][:2])[:240] or "o nome combina",say="Aqui aparece: "+"; ".join(r["lines"][:2])[:300] if r["lines"] else "") for i,r in (code or rows)]
def _texts_with(seen,asked):
    i,lines=seen.facts.get("texts",(None,[]));terms=[choice._plain(t) for _,v in asked for t in v if len(t)>2];return i,[x for x in lines if any(t in choice._plain(x) for t in terms)][:8]

# ---- how far an analysis went

def coverage(root,binary=None,run=None):
    """Three answers apart: did the job end well, was a limit reached, and what is not whole. A connection that is not known is no failure.
    more: the file and the number of functions for a job that reads further, when a limit was reached and the program is still in the project."""
    c=knowledge.coverage(root,binary,run);n=c["counts"];kind=c["kind"];lines=[];add=lambda what,tone,text:lines.append({"what":what,"tone":tone,"text":text});unit=("função","funções") if kind in ("ghidra","map") else ("classe","classes")
    if c["status"]=="ok":add("job","ok",f"A tarefa terminou sem falha. {_many(n['functions'],*unit)} no índice"+(f", {_many(c['types'],'estrutura','estruturas')}" if c["types"] else "")+(f" e {_many(c['facts'],'fato','fatos')}" if c["facts"] else "")+".")
    elif kind=="ghidra":add("job","warn","A análise parou antes do fim. O que foi lido até ali está no índice.")
    else:add("job","warn",f"A tarefa terminou, mas parte dos arquivos não pôde ser lida ou ficou de fora. {_many(n['functions'],*unit)} no índice.")
    if c["limit"]:add("limit","warn",f"O limite pedido foi atingido em {_many(n['functions'],*unit)}, e o programa tem mais. Peça de novo com um limite maior para ler o resto.")
    elif c["status"]=="ok" and kind=="ghidra":add("limit","ok","Nenhum limite foi atingido: o Ghidra não encontrou mais funções além destas.")
    if not n["functions"] and kind=="outline":add("whole","info","O mapa rápido não lista funções de um programa nativo, porque os nomes delas não estão no arquivo. Isso não quer dizer que o programa não tem funções: a decompilação as encontra.")
    if n["without_code"]:add("whole","warn",f"{_many(n['without_code'],unit[0]+' não virou','{} não viraram'.format(unit[1]))} código legível.")
    if n["cut"]:add("whole","info",f"O texto de {_many(n['cut'],*unit)} foi cortado, por ser grande demais.")
    if n["refs_partial"]:add("whole","info",f"Em {_many(n['refs_partial'],*unit)}, parte das ligações não pôde ser seguida: o destino só se decide com o programa em uso. O código está inteiro; só a lista de quem chama quem pode ter falhas ali.")
    if n["refs_missing"] and kind=="ghidra":add("whole","info",f"{_many(n['refs_missing'],unit[0]+' veio',unit[1]+' vieram')} sem a lista de ligações.")
    if n["functions"] and not any((n["without_code"],n["cut"],n["refs_partial"],n["refs_missing"] and kind=="ghidra")):add("whole","ok","O que foi lido está inteiro.")
    more=None
    if c["limit"] and kind=="ghidra" and n["functions"]<MAX_FUNCTIONS:
        file=next((x["id"] for x in artifacts._load(root)["items"] if str(x.get("sha256","")).startswith(c["binary"])),None);more={"file":file,"functions":n["functions"],"to":min(MAX_FUNCTIONS,max(6000,3*n["functions"]))} if file else None
    return {**c,"lines":lines,"more":more}

def _brief(v,most=100):
    """The start of a list of what is inside, for the window. The whole one is in the report."""
    if not isinstance(v,dict):return None
    return {k:x[:most] if isinstance(x,list) else x for k,x in v.items() if k!="input"}
def result(root,job,outputs):
    """What a finished job wrote about itself, to read here instead of in a folder: [{path, about, input, lines, raw}]. A broken or missing report says so."""
    out=[]
    for f in [x for x in outputs if x["path"].rsplit("/",1)[-1] in ("report.json","ghidra-run.json","outline-run.json","code-run.json","android-run.json","graphics.json")][:20]:
        row={"path":f["path"],"about":"inspect" if f["path"].endswith("report.json") else "run","input":None,"lines":[],"raw":None};out.append(row)
        if not f["here"]:row["problem"]="missing";continue
        try:
            d=load_object(Path(f["place"]),4*MIB)
            if f["path"]=="graphics.json":
                if d.get("kind")!="graphics-plan" or not isinstance(d.get("steps"),list):raise ValueError("no plan")
                row["about"]="graphics";row["graphics"]=d;continue
            v=d.get("input");row["input"]={k:v.get(k) for k in ("name","size","sha256","format","architecture","bits","managed","library","abis")} if isinstance(v,dict) else None
            for k in ("stdout","stderr"):
                if isinstance(d.get(k),str) and len(d[k])>2000:d[k]=d[k][:2000]+"…"
            row["raw"]=json.dumps(d,ensure_ascii=False,indent=2)[:60000];row["tool"]=[d.get("tool") and str(d["tool"]).rsplit("/",1)[-1],d.get("tool_version")]
            if row["about"]=="inspect":row["next"]=str(d.get("next_step") or "")[:200];row["inside"]=_brief(d.get("inventory"));row["tools"]=[{k:t.get(k) for k in ("tool","tool_version","status")} for t in d.get("tools") or [] if isinstance(t,dict)][:10]
        except (ValueError,OSError,TypeError):row["problem"]="unreadable";continue
        if row["about"]=="run":
            place="/".join(["runs/jobs",job,"out",*f["path"].split("/")[:-1]])
            with contextlib.suppress(ValueError,OSError):
                mine=next((x for x in knowledge.overview(root)["runs"] if x["path"]==place),None)
                if mine:row["lines"]=coverage(root,mine["binary"],mine["run"])["lines"];row["index"]={"binary":mine["binary"][:16],"run":mine["run"]}
    return out

# ---- the plan and the findings

_GIVES={"outline":("Mapa do programa","Diz de que ele depende e que textos traz. Leva segundos."),"source":("Código-fonte aproximado","Mostra o código de cada classe, com os nomes que o arquivo guarda. Costuma levar um ou poucos minutos."),"decompile":("Decompilação","O Ghidra acha as funções e escreve um código parecido com C, sem os nomes originais. Leva de menos de um minuto a meia hora, conforme o tamanho.")}
_LIMIT={"outline":"Não mostra o que cada função faz.","source":"É uma reconstrução: comentários e alguns nomes não voltam.","decompile":"É uma aproximação do original, e os nomes em geral são números."}
_KIND={"outline":"outline","source":"code","decompile":"ghidra"}
def _steps(goal,s):
    want=("outline",) if goal=="depend" else ("outline","source","decompile");return [{**{k:t[k] for k in ("job","status","reasons","params","task","task_id","last","tool")},"title":_GIVES[t["job"]][0],"gives":_GIVES[t["job"]][1],"limit":_LIMIT[t["job"]]} for w in want for t in s["analyses"] if t["job"]==w and t["status"]!="not_possible"]

def look(root,file,goal,subject="",caps=None):
    """Everything the guided page shows for one file and one goal. Nothing is started."""
    if goal not in GOALS:raise ValueError("Unknown goal; use one of: "+", ".join(GOALS))
    if not isinstance(subject,str) or len(subject)>200 or "\0" in subject:raise ValueError("Describe what to look for in at most 200 characters")
    s=guide.steps(root,file,caps or capabilities.discover());r,_=guide._item(root,file);sha=r["sha256"];steps=_steps(goal,s);left=[t for t in steps if t["status"] in ("ready","missing")];busy=[t for t in steps if t["status"] in ("queued","running","cancelling")];subject=" ".join(subject.split());seen=Seen(root,sha);late=[t for t in steps if t["status"]=="done" and _KIND[t["job"]] not in {x["kind"] for x in seen.runs}];out={"found":[],"means":[],"gaps":[]}
    tell=lambda where,text,certainty,refs=(),**more:out[where].append({"text":text,"certainty":certainty,"refs":list(refs),**more});best=None
    tell("found",_what(s["facts"])+".","observed")
    if seen.runs:
        if goal=="depend":
            rows,named,texts=_depend(seen)
            if rows:
                own=[x for x in rows if x["kind"] in ("unknown","other","mod")];tell("found",f"Ele pede {_many(len(rows),'biblioteca','bibliotecas')} para abrir.","observed",table=[{**x,"binary":sha[:16],"run":seen.map} for x in rows[:200]])
                tell("means","Todas são do sistema, da linguagem ou do motor, pelo nome. Em geral já estão no computador, ou vêm com o programa." if not own else f"{_list([x['name'] for x in own])}: não {'é uma peça conhecida' if len(own)==1 else 'são peças conhecidas'} do sistema. O programa precisa delas ao lado dele, ou instaladas.","inferred");best=next((x for x in seen.imports),None);best=best and seen.ref(best[1],"Importações de "+best[0],seen.map)
            elif seen.map:tell("found","O cabeçalho não lista nenhuma biblioteca.","observed")
            if named:tell("means",f"O texto do programa cita {_list(named)}, que não {'está' if len(named)==1 else 'estão'} na lista. Pode ser algo que ele carrega enquanto funciona.","hypothesis",[seen.ref(texts[0],"Textos do programa",seen.map)])
            tell("gaps","A lista vem do cabeçalho. O que é carregado enquanto o programa funciona pode não aparecer.","observed")
        else:
            uses=_uses(seen)
            if goal=="understand":
                for u in uses:tell("found",f"{u['title']}: {u['text'][0].lower()}{u['text'][1:]}.","observed",u["refs"],theme=u["theme"]);tell("means",u["means"],u["sure"],theme=u["theme"])
                starts=_starts(seen,uses)
                if starts:tell("means","Bons lugares para começar a ler, porque são os que mais usam o que vem de fora:","inferred",starts);best=starts[0]
                native="apk" not in s["facts"] and s["facts"]["format"] in ("PE","ELF") and not s["facts"].get("managed");names=[x for _,_,v in seen.imports for x in v]
                if native and seen.imports and len(names)<12 and any(re.match("LoadLibrary",x) for x in names) and "GetProcAddress" in names:tell("means","Ele pede muito pouco ao sistema e carrega o resto sozinho. Pode estar compactado ou protegido; então a análise vê só a parte de fora.","hypothesis")
            elif subject:
                asked,hits=_hits(seen,subject);tried=_list([t for _,v in asked for t in v],12)
                if not asked:tell("gaps","Estas palavras são comuns demais. Diga o assunto, por exemplo: preço, salvar, conexão.","observed")
                elif hits and hits[0]["kind"]!="fact":
                    best=hits[0];most=len(best["words"]);tell("found",f"{_many(len(hits),'trecho combina','trechos combinam')} com o que você pediu. Procurei: {tried}.","observed",hits[:MOST_ROWS])
                    tell("means",f"O mais provável é {best['name']}: "+(f"reúne {most} das suas palavras" if most>1 else "é o que mais combina com as suas palavras")+". É um palpite até você ler o trecho.","hypothesis",[best])
                    if goal=="feature":
                        e=knowledge.show(root,best["entry"],max_chars=100,binary=sha,run=seen.code)
                        for text,v in (("Quem usa este trecho, ou seja, de onde se chega nele:",e.get("callers")),("O que este trecho usa:",[x for x in e.get("calls") or [] if x["id"]])):
                            if v:tell("found",text,"observed",[seen.ref(x["id"],x["name"]) for x in v[:MOST_ROWS]])
                else:
                    i,lines=_texts_with(seen,asked)
                    if lines:tell("found",f"O programa traz {_many(len(lines),'texto','textos')} sobre isso: "+"; ".join(f"“{x[:80]}”" for x in lines[:5])+".","observed",[seen.ref(i,"Textos do programa",seen.map)])
                    if seen.kind!="outline" or not left and not busy:tell("gaps",f"Nenhum trecho do código cita isso. Procurei: {tried}. Isso não prova que não existe: tente outra palavra, de preferência uma que o programa mostre na tela.","observed",[seen.ref(seen.facts["texts"][0],"Textos do programa",seen.map)] if "texts" in seen.facts else [])
        if seen.kind:
            for x in seen.runs:
                if x["run"] not in (seen.code,seen.map):continue
                if x["run"]==seen.map!=seen.code and seen.code:continue  # what the map cannot do, the code already did
                for l in coverage(root,sha,x["run"])["lines"]:
                    if l["tone"]!="ok" and not (goal=="depend" and l["what"]=="whole"):tell("gaps",l["text"],"observed")
    if not seen.runs and "apk" not in s["facts"] and s["facts"]["format"]=="unknown":tell("gaps","Não se sabe o tipo do arquivo, nem para que sistema ou processador ele é. O nome e a extensão não provam isso. O tamanho e o SHA-256 estão em Detalhes do arquivo.","observed")
    for t in left:tell("gaps",{"outline":"Ainda não se sabe de que ele depende: falta o mapa.","source":"Ainda não se vê o código das classes: falta o código-fonte aproximado.","decompile":"Ainda não se sabe que função faz cada coisa: falta a decompilação."}[t["job"]],"observed")
    if seen.runs:tell("gaps","O programa não foi executado. O que só acontece com ele em uso não aparece aqui.","observed")
    said=[n for n in guide.notes.show(root,"accepted")["notes"] if guide._about(n,sha)];ready=[t for t in left if t["status"]=="ready"]
    step=("inside",_nothing(s["facts"])) if not steps and not seen.runs and s["facts"].get("format") in ("ZIP","MSI","VBF","PAK","UTOC","RDAR","BSA","BA2","UNITYFS") and not s["facts"].get("warning") else ("unknown",_nothing(s["facts"])) if not steps and not seen.runs else ("say","Escreva o que você procura, com as suas palavras.") if goal in WORDY and not subject else ("read","Ler "+best["name"]) if goal in WORDY and best and not said else ("run",("Continuar " if all(t.get("last") for t in ready) else "Fazer ")+(_many(len(ready),"análise","análises"))) if ready else ("wait","As análises estão em andamento. O resultado aparece aqui sozinho.") if busy else ("gather","Levar o resultado ao índice") if late else ("prepare","Preparar o que falta") if left else ("report","Gerar o relatório com o que você guardou") if said else ("read",f"Ler {best['name']}") if best else ("reword","Tentar outra palavra") if goal in WORDY else ("report","Gerar o relatório")
    return {"file":file,"name":s["name"],"binary":sha[:16],"goal":goal,"subject":subject,"facts":s["facts"],"others":s["others"],"steps":steps,**out,"evidence":len(said),"next":{"do":step[0],"text":step[1],**({"ref":best} if step[0] in ("read","report") and best else {}),**({"task":next(t["task"] for t in left)} if step[0]=="prepare" else {})},"scope":"Regras sobre o que as análises leram, sem IA. O programa nunca é executado."}
