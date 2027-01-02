"""Finished textures as mods that can be installed one by one: a ZIP for each kind of object, map, material or scale, a whole one, or any mixture.

    take(package, folder)            the textures of a package of a game as .dds files, with their folders: the folder that texture-set reads
    plan(root, set, ...)             which packs there would be, what is missing in each, and where its files go. Nothing is written
    build(root, set, out, ...)       the ZIPs, each with a manifest, sums, models and licenses, and how to take it out again
    check(zips, game=None)           each ZIP held against its manifest, then against the others and the folder of the game

The place of each file comes from the knowledge pack of the game (texture_packs, install). A file of PhyreEngine is the original of the person with new pixels, so
it needs the package it came from. Packs never hold the same file, except alternatives (2x or 4x of one thing), which say so. Nothing is sent anywhere, and a pack
that is not complete says that in its name. That the game shows it is known only when somebody sees it."""
import hashlib
import json
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path,PurePosixPath
from xml.etree import ElementTree as ET
from . import inside,rework,texture_kinds as kinds,texture_runs as runs,texture_sets as sets
from .artifacts import _inside
from .evidence import is_link,load_object
from .largefiles import MIB

BY=("theme","category","object","map","stuff","group","scale","all");SOURCE="textures-out.json";MOST_PACKS=200;MOST_BYTES=1536*MIB;MOST_FILES=9000  # what modinstall and mod_scout take in one ZIP
NAMES={"ground":"Chão e terrenos","sky":"Céu e nuvens","architecture":"Arquitetura","walls":"Paredes","vegetation":"Vegetação","water":"Água","characters":"Personagens","skin":"Pele, rostos e cabelos","clothes":"Roupas e armaduras","weapons":"Armas","creatures":"Criaturas","objects":"Objetos","interface":"Interface","effects":"Efeitos visuais","other":"Outros","unknown":"Não identificados",
    "color":"Cores","normal":"Normal maps","roughness":"Roughness","metallic":"Metalness","ao":"Ambient occlusion","height":"Altura","specular":"Specular","emissive":"Emissive","opacity":"Opacidade","subsurface":"Subsurface","packed":"Mapas multicanal","mask":"Máscaras",
    "stone":"Pedra","wood":"Madeira","fabric":"Tecido","metal":"Metal","hair":"Cabelo","leather":"Couro","glass":"Vidro","sand":"Areia","earth":"Terra","plant":"Plantas"}
SCOPE="The files are whole and lie where this game looks for them, as far as is known here. Whether the game shows them is only known from the running game."
# What a player chooses together. Every kind of object is in exactly one, so these packs never hold the same file.
CATEGORIES={"chao-e-terreno":("Chão e terreno",["ground"]),"arquitetura":("Arquitetura",["architecture","walls"]),"ceu-e-nuvens":("Céu e nuvens",["sky"]),"vegetacao":("Vegetação",["vegetation"]),"personagens-pele-e-cabelo":("Personagens, pele e cabelo",["characters","skin"]),"roupas-armas-e-equipamentos":("Roupas, armas e equipamentos",["clothes","weapons"]),"interface-e-efeitos":("Interface e efeitos",["interface","effects"]),
    "criaturas":("Criaturas",["creatures"]),"objetos":("Objetos",["objects"]),"agua":("Água",["water"]),"outros":("Outros",["other"]),"nao-identificados":("Não identificados",["unknown"])}
slug=lambda t:re.sub(r"[^a-z0-9]+","-",t.casefold().translate(str.maketrans("áàâãéêíóôõúüç","aaaaeeiooouuc"))).strip("-")[:50]
sha=lambda b:hashlib.sha256(b).hexdigest()

# ---- out of a package

def _textures(pack,find):
    """(row, path as .dds) of every texture that a pattern takes. The pattern may name it as the package does (.dds.phyre) or as every list of the engine does (.dds)."""
    for r in pack.rows:
        p,odd=inside._clean(r["path"]);low=p.lower();end=next((e for e in (".dds.phyre",".xbm",".dds") if low.endswith(e)),None)
        if end and not odd and not r["problem"] and (not find or any(kinds.fits(p,g) or kinds.fits(p[:-len(end)]+".dds",g) for g in find)):yield r,p[:-len(end)]+".dds"
def take(package,folder,*,find=None,only=None,authorized,most=sets.MOST,say=lambda n,of:None):
    if not authorized:raise ValueError("Explicit authorization required")
    package=Path(package);folder=Path(folder)
    if folder.exists():raise ValueError("Name a new folder")
    pack=inside.PACKS[inside.pack_kind(package)](package);rows=[(r,to) for r,to in _textures(pack,find) if only is None or to in only]
    if not rows:raise ValueError("No texture of this package fits. Patterns look like **/c1004/**")
    if len(rows)>most:raise ValueError(f"{len(rows)} textures are too many for one folder ({most}). Choose some with --find")
    if shutil.disk_usage(folder.parent).free<sum(r["size"] for r,_ in rows)+1024*MIB:raise ValueError("Not enough free disk space for these textures")
    work=folder.with_name(folder.name+".part-"+uuid.uuid4().hex[:8]);work.mkdir(parents=True);said={};bad=[];size=0
    try:
        for i,(r,to) in enumerate(rows):
            if r["size"]>rework.MOST_FILE or to.casefold() in said:bad.append({"path":r["path"],"why":"too large" if r["size"]>rework.MOST_FILE else "named twice"});continue
            try:
                b=rework._dds(b"".join(pack.pieces(r)))
                if b[:4]!=b"DDS ":raise ValueError("Not a texture, whatever its name says")
            except (ValueError,IndexError) as e:bad.append({"path":r["path"],"why":str(e)[:200]});continue
            p=work/to;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);said[to.casefold()]=[to,r["path"]];size+=len(b);say(i+1,len(rows))
        s=package.stat();(work/SOURCE).write_text(json.dumps({"schema_version":1,"kind":"textures-out","package":str(package.resolve()),"size":s.st_size,"mtime":s.st_mtime_ns,"find":find,"files":dict(said.values())},ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");work.rename(folder)
    except BaseException:shutil.rmtree(work,ignore_errors=True);raise  # made here, a moment ago
    return {"status":"written","folder":str(folder),"textures":len(said),"bytes":size,"package_bytes":s.st_size,"stored_bytes_taken":sum(r["size"] for r,_ in rows),"left_out":len(bad),"left_out_examples":bad[:20],"partial":bool(bad)}

# ---- where a file goes

def _layout(d,game):
    """The way of a game to take mods. Without a pack the files keep the places that they have in the chosen folder."""
    if game and game!="none":
        p=kinds.packs().get(game)
        if p is None:raise ValueError("Unknown knowledge pack: "+", ".join(kinds.packs()))
        if p.get("install"):return {"id":p["id"],"name":p["name"],**p["install"]}
    return {"id":"plain","name":None,"from":[],"to":"","files":"any","needs":[],"note":"Unpack it where the game looks for these files. This game is not known here, so look at the folders first."}
def _place(lay,above,rel,base):
    """The path of a texture in the mod, without the end of its name."""
    v=[*above.split("/"),*rel.split("/")] if above else rel.split("/")
    if base is not None:v=[*filter(None,base.replace("\\","/").split("/")),*rel.split("/")]
    elif lay["from"]:
        i=next((i for i,x in enumerate(v) if x.casefold() in {f.casefold() for f in lay["from"]}),None)
        if i is None:return None
        v=v[i:]
    else:v=rel.split("/")
    v[-1]=v[-1].rsplit(".",1)[0];return "/".join([*filter(None,lay["to"].split("/")),*v])
class _Originals:
    """The files of PhyreEngine that the new pixels go into: a package, or a folder with its files."""
    def __init__(self,at,names):
        self.at=Path(at);self.names={k.casefold():v for k,v in (names or {}).items()};self.pack=None
        if not self.at.is_dir():self.pack=inside.PACKS[inside.pack_kind(self.at)](self.at);self.rows={r["path"].replace("\\","/").casefold():r for r in self.pack.rows if not r["problem"]}
    def read(self,rel,inner):
        want=(self.names.get(rel.casefold()) or inner).replace("\\","/")
        if self.pack is None:
            p=self.at/want
            if sets._linked(self.at,want) or not p.is_file():raise ValueError("The original file is not there")
            return p.read_bytes()
        r=self.rows.get(want.casefold())
        if r is None:raise ValueError("The package does not hold the original file")
        return b"".join(self.pack.pieces(r))
def _into(old,new):
    """The original with the pixels of a .dds. One that has a single level gets a single one."""
    from . import phyre
    if old[:4]!=phyre.MAGIC:raise ValueError("The original is no file of PhyreEngine")
    f=phyre.File(old);t=phyre.find(f)
    if t["levels"]==1 and int.from_bytes(new[28:32],"little")>1:
        ten=new[84:88]==b"DX10";n=148 if ten else 128;h,w=(int.from_bytes(new[i:i+4],"little") for i in (12,16));head=bytearray(new[:n]);head[28:32]=(1).to_bytes(4,"little");new=bytes(head)+new[n:n+phyre._chain(t["format"],w,h,1)]
    return bytes(phyre.put(f,new))

# ---- which packs

def _wishes(rows,by,scales,custom,model,maps=None,only=None):
    """maps: these kinds of map and no others. only: ids of packs. [{id, title, parts, scale}] before anything is looked up. parts: [{where, scale, model}]; the first that takes a texture has it."""
    if custom is not None:
        if not isinstance(custom,list) or not 0<len(custom)<=MOST_PACKS:raise ValueError("The list of packs is empty or too long")
        out=[]
        for c in custom:
            if not isinstance(c,dict) or set(c)-{"id","title","parts","instead_of"} or not isinstance(c.get("title"),str) or not 0<len(c["title"])<=120 or not c["title"].isprintable() or not isinstance(c.get("parts"),list) or not c["parts"] or not isinstance(c.get("instead_of",""),str):raise ValueError("A pack has a title and parts")
            for p in c["parts"]:
                if not isinstance(p,dict) or set(p)-{"where","scale","model"} or p.get("scale") not in (None,2,4):raise ValueError("A part has where, scale and model")
                if p.get("where"):kinds.check_choice(p["where"])
                sets.check_rules([{"where":{"path":"**"},"model":p.get("model","auto")}])
            i=slug(c.get("id") or c["title"])
            if not i:raise ValueError("A pack needs an id with letters")
            out.append({"id":i,"title":c["title"],"parts":c["parts"],"group":slug(c.get("instead_of","")) or None})
    else:
        if by not in BY:raise ValueError("Choose by: "+", ".join(BY))
        if maps:sets.check_rules([{"where":{"map":maps},"keep":True}])
        if by=="category":here={r["object"] or "unknown" for r in rows};one=[(i,t,{"object":v}) for i,(t,v) in CATEGORIES.items() if here&set(v)]
        elif by=="theme":here={kinds.theme(r["path"],r["object"],json.loads(r["told"] or "{}")) for r in rows};one=[(i,t,{"theme":i}) for i,t in kinds.THEMES.items() if i in here]
        elif by in ("all","scale"):one=[("completo","Completo",{"path":"**"})]
        else:
            have=sorted({(json.loads(r["told"] or "{}").get("group") if by=="group" else r[by]) or "unknown" for r in rows});one=[(("" if by=="object" else {"map":"mapa-","stuff":"material-","group":"grupo-"}[by])+slug(NAMES.get(v,v)),NAMES.get(v,v),{by:v}) for v in have]
        if maps:one=[(i,t,w) if by=="map" and w["map"] in maps else (i,t,{**w,"map":maps}) for i,t,w in one if by!="map" or w["map"] in maps]
        use=scales or [None];out=[{"id":i+(f"-{k}x" if k else ""),"title":t+(f" {k}x" if k else ""),"parts":[{"where":w,"scale":k,"model":model}],"group":i if len(use)>1 else None} for i,t,w in one for k in use]
    if len({p["id"] for p in out})!=len(out):raise ValueError("Two packs have the same id")
    if only:
        if lost:=set(only)-{p["id"] for p in out}:raise ValueError("No such pack in this plan: "+", ".join(sorted(lost))[:300])
        out=[p for p in out if p["id"] in only]
    return out
def _look(root,ident,*,by,scales,custom,model,game,base,package,ai,maps=None,only=None):
    d=sets.load(root,ident);above=kinds._above(d["folder"]);have=runs.made(root,d)
    if scales and (set(scales)-{2,4} or len(set(scales))!=len(scales)):raise ValueError("Scales are 2 and 4")
    with sets.closing(sets._db(root,ident)) as db:rows=[dict(r) for r in db.execute("SELECT * FROM files WHERE looked=1 AND skip=0 AND problem IS NULL ORDER BY path")]
    if any(r["told"] is None for r in rows):raise ValueError("These textures were not sorted yet: texture-kinds sort")
    lay=_layout(d,game or d.get("game") or next((r["game"] for r in rows if r["game"]),None));packs=[];seen={}
    for w in _wishes(rows,by,scales,custom,model,maps,only):
        files={};left=[];problems=[]
        for part in w["parts"]:
            that=runs.at_scale(d,part.get("scale"),part.get("model"))
            for r,s,why in runs._all(root,that,ai):
                if s is None or s["scale"]==1 and s["format"]=="png" or r["path"] in files or part.get("where") and not kinds.match(r,part["where"]):continue
                got=have.get(runs._key({"sha":r["sha"],**s}))
                if not got:left.append(r["path"]);continue
                job,x=got;to=_place(lay,above,r["path"],base)
                if to is None:problems.append({"path":r["path"],"why":f"Its place in the game is not known: none of its folders is {' or '.join(lay['from'])}. Say it with --base"});continue
                end=PurePosixPath(x["to"][0]).suffix
                if lay["files"]!="any" and end!=".dds":problems.append({"path":r["path"],"why":"This game reads .dds. Make the textures with format dds or same"});continue
                to+={"phyre":".dds.phyre"}.get(lay["files"],end);files[r["path"]]={"to":to,"job":job,"row":x,"is":r}
        again={};[again.setdefault(f["to"].casefold(),[]).append(p) for p,f in files.items()]
        for v in again.values():
            for p in v[1:]:problems.append({"path":p,"why":"Another texture goes to the same place"});files.pop(p)
        if files or left or problems:packs.append({**w,"files":files,"left":left,"problems":problems})
    if not packs:raise ValueError("No texture of this plan fits into a pack")
    # Alternatives share places on purpose. Everything else that shares one is a clash.
    clash=[]
    for p in packs:
        for f in p["files"].values():
            for q in seen.setdefault(f["to"].casefold(),[]):
                if not p["group"] or p["group"]!=q["group"]:clash.append((q["id"],p["id"]))
            seen[f["to"].casefold()].append(p)
    for p in packs:p["clash"]=sorted({a if b==p["id"] else b for a,b in clash if p["id"] in (a,b)})
    source=None
    if lay["files"]=="phyre":
        note=Path(d["folder"])/SOURCE;n=load_object(note,64*MIB) if note.is_file() and not is_link(note) else {};at=package or n.get("package");source=(at,n.get("files"))
    return d,lay,packs,source
def _short(p):
    sets_={}
    for f in p["files"].values():sets_.setdefault(f["is"]["material"],0);sets_[f["is"]["material"]]+=1
    return {"id":p["id"],"title":p["title"],"files":len(p["files"]),"materials":len(sets_),"bytes":sum(f["row"]["size"] for f in p["files"].values()),"missing":len(p["left"]),"missing_examples":p["left"][:3],"problems":len(p["problems"]),"problem_examples":p["problems"][:3],"models":sorted({f["row"].get("model") or "lanczos" for f in p["files"].values()}),"scales":sorted({f["row"]["scale"] for f in p["files"].values()}),"instead_of":p["group"],"clashes_with":p["clash"]}
def plan(root,ident,*,by="object",scales=None,custom=None,model=None,game=None,base=None,package=None,ai=True,maps=None,only=None):
    d,lay,packs,source=_look(root,ident,by=by,scales=scales,custom=custom,model=model,game=game,base=base,package=package,ai=ai,maps=maps,only=only)
    return {"kind":"texture-packs","game":lay["name"],"layout":{k:lay[k] for k in ("id","to","files","needs","note")},"packs":[_short(p) for p in packs],"any_order":not any(p["clash"] for p in packs),**({"originals":bool(source[0]) and Path(source[0]).exists()} if source else {}),"places":[next(iter(p["files"].values()))["to"] for p in packs if p["files"]][:5],"scope":SCOPE}

# ---- the files

def _models(files):
    from .upscale import known
    out={}
    for f in files:
        m=f["row"].get("model") if f["row"]["backend"]!="lanczos" else None
        if m or f["row"]["backend"]!="lanczos":m=m or "x4plus";e=out.setdefault(m,{**{k:known()[m][k] for k in ("name","author","license","page")},"files":0})
        else:e=out.setdefault("lanczos",{"name":"Calculation without AI","author":None,"license":None,"page":None,"files":0,"note":"Vectors for normal maps, bicubic for each channel of data, Lanczos for colors and text"})
        e["files"]+=1
    return out
def _zip(z,name,b):i=zipfile.ZipInfo(name,(1980,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o644<<16;z.writestr(i,b,compresslevel=6)
def _text(m):
    """How to put it in and take it out, for a person. Portuguese first, as the project is, then the lines that a page for mods asks for."""
    ai=[x for k,x in m["methods"].items() if k!="lanczos"];nc=[x["name"] for x in ai if "-NC" in (x["license"] or "")];alt=m["instead_of"]
    v=[f"{m['title']} — versão {m['version']}",""]+(["ATENÇÃO: este pacote está incompleto. Faltam "+str(m["missing"])+" texturas do plano.",""] if m["partial"] else [])+[f"{len(m['files'])} texturas"+(f" para {m['game']}" if m["game"] else "")+".","","INSTALAR"]
    v+=[f"- Precisa de: {x['name']} ({x['url']})" for x in m["needs"]]+(["- Este ZIP é uma parte de "+str(m["part"][1])+": instale todas."] if m["part"][1]>1 else [])+(["- Escolha só um destes, porque trocam os mesmos arquivos: "+", ".join(alt)+"."] if alt else [])+(["- Troca arquivos que também estão em: "+", ".join(m["clashes_with"])+". Vale o que for instalado por último."] if m["clashes_with"] else ["- Não troca nenhum arquivo de outro pacote desta série"+(" além das alternativas" if alt else "")+", então a ordem não importa."])
    v+=["- Pelo ReverseForge ou por um gerenciador de mods: instale o ZIP.","- À mão: copie as pastas do ZIP para "+((m["game_root"]+" na pasta do jogo") if m["game_root"] else "a pasta do jogo")+", menos a pasta reverseforge.","","DESINSTALAR","- Pelo mesmo programa que instalou.","- À mão: apague os arquivos da lista arquivos.sha256. Se a cópia à mão substituiu arquivos que já existiam, guarde-os antes: só um gerenciador os devolve sozinho.","",
        "INTELIGÊNCIA ARTIFICIAL"]+([f"- {x['name']}, de {x['author']}: {x['files']} arquivos. Licença {x['license']}. {x['page']}" for x in ai] or ["- Nenhum modelo foi usado."])+(["- "+", ".join(nc)+": só para uso não comercial, com crédito e a mesma licença."] if nc else [])
    v+=["","DIREITOS","- As imagens vêm de texturas do jogo, que são do dono dele. Este pacote não dá direito de as distribuir: siga as regras do jogo e do site antes de publicar.","","O QUE NÃO FOI VERIFICADO","- Se o jogo mostra estas texturas. Isso só se sabe com o jogo aberto.","",
        "FOR A MOD PAGE",f"AI-assisted: {sum(x['files'] for x in ai)} of {len(m['files'])} textures were enlarged with "+(", ".join(f"{x['name']} by {x['author']} ({x['license']})" for x in ai) or "no AI model")+f", at {' and '.join(str(s)+'x' for s in m['scales'])}, with ReverseForge AI. Nothing here says that a person looked at each of them."]
    return "\n".join(v)+"\n"
def _bytes(root,lay,originals,path,f):
    p=_inside(root,f"runs/jobs/{f['job']}/out/files/{f['row']['to'][0]}")[1];b=p.read_bytes()
    if len(b)!=f["row"]["size"] or sha(b)!=f["row"]["output_sha"]:raise ValueError("A result was changed: "+path[:200])
    return _into(originals.read(path,f["to"][len(lay["to"])+1 if lay["to"] else 0:]),b) if lay["files"]=="phyre" else b
def build(root,ident,out,*,title=None,version="1.0.0",by="object",scales=None,custom=None,model=None,game=None,base=None,package=None,ai=True,partial=False,fomod=False,authorized,say=lambda n,of:None,maps=None,only=None,stop=lambda:False):
    if not authorized:raise ValueError("Explicit authorization required")
    if not isinstance(version,str) or not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}(-[0-9A-Za-z.]{1,20})?",version):raise ValueError("Write the version as 1.0.0")
    out=Path(out);d,lay,packs,source=_look(root,ident,by=by,scales=scales,custom=custom,model=model,game=game,base=base,package=package,ai=ai,maps=maps,only=only);title=title or d["name"];name=slug(title)
    if not name or len(title)>120 or not title.isprintable():raise ValueError("Give the mod a title with letters")
    if out.exists() or not out.parent.is_dir():raise ValueError("Name a new folder in one that is there")
    if out.resolve().is_relative_to(Path(d["folder"]).resolve()) or out.resolve().is_relative_to(Path(root).resolve()):raise ValueError("Choose a folder outside of the project and of the textures")
    short=[f"{p['id']}: {len(p['left'])+len(p['problems'])}" for p in packs if p["left"] or p["problems"]]
    if short and not partial:raise ValueError(("Not everything of this plan is ready ("+", ".join(short)+"). Make the rest, or say --partial, and the packs say that they are not complete")[:600])
    packs=[p for p in packs if p["files"]]
    if not packs:raise ValueError("Nothing of this plan is ready yet")
    originals=None;from .upscale import maker
    if source:
        if not source[0] or not Path(source[0]).exists():raise ValueError("These textures go back into files of the game. Say where those are: --package with the .vbf, or a folder with its files")
        originals=_Originals(*source)
    need=sum(f["row"]["size"] for p in packs for f in p["files"].values())*(2 if fomod else 1)
    if shutil.disk_usage(out.parent).free<need+512*MIB:raise ValueError("Not enough free disk space for the packs")
    work=out.with_name(out.name+".part-"+uuid.uuid4().hex[:8]);work.mkdir();done=[];total=sum(len(p["files"]) for p in packs);n=0;everyone={p["id"]:f"{name}-{p['id']}" for p in packs}
    try:
        for p in packs:
            parts=[[]];size=0
            for path,f in sorted(p["files"].items()):
                if parts[-1] and (size+f["row"]["size"]>MOST_BYTES or len(parts[-1])>=MOST_FILES):parts.append([]);size=0
                parts[-1].append((path,f));size+=f["row"]["size"]
            for i,part in enumerate(parts,1):
                full=everyone[p["id"]]+(f"-parte{i}" if len(parts)>1 else "");temp=work/(full+".zip.part");files=[];bad=list(p["problems"]) if i==1 else []
                with zipfile.ZipFile(temp,"w",allowZip64=True) as z:
                    for path,f in part:
                        if stop():raise ValueError("Stopped")
                        n+=1;r=f["row"];x=f["is"]
                        try:b=_bytes(root,lay,originals,path,f)
                        except ValueError as e:
                            if not partial or "was changed" in str(e):raise ValueError(f"{path[:200]}: {e}") from None
                            bad.append({"path":path,"why":str(e)[:200]});continue
                        _zip(z,f["to"],b);files.append({"path":f["to"],"size":len(b),"sha256":sha(b),"from":[x["width"],x["height"]],"to":[r["width"],r["height"]],"scale":r["scale"],"method":r.get("model") or ("lanczos" if r["backend"]=="lanczos" else "x4plus"),"made_by":maker(r)["name"],**({"program":r["by"],"precision":r.get("precision")} if r.get("by") else {}),"object":x["object"],"map":x["map"],"stuff":x["stuff"],"trust":{a:json.loads(x["told"]).get(a,{}).get("trust") for a in kinds.ASKS},"material":hashlib.sha256((x["material"] or path).encode()).hexdigest()[:12]});say(n,total)
                    if not files:raise ValueError(f"No file of {p['id']} could be made: {bad[0]['why'] if bad else ''}")
                    lost=len(p["left"])+len(bad);m={"schema_version":1,"kind":"reverseforge-texture-pack","id":full,"series":name,"title":f"{title} — {p['title']}","version":version,"made":time.strftime("%Y-%m-%d",time.gmtime()),"game":lay["name"],"layout":lay["id"],"game_root":lay.get("root",""),"needs":lay["needs"],"part":[i,len(parts)],"partial":bool(lost),"missing":lost,"not_made":bad[:50],
                        "instead_of":sorted(everyone[q["id"]] for q in packs if p["group"] and q["group"]==p["group"] and q is not p),"clashes_with":sorted(everyone[c] for c in p["clash"] if c in everyone),"scales":sorted({f["scale"] for f in files}),"methods":_models([f for path,f in part if any(y["path"]==f["to"] for y in files)]) if bad else _models([f for _,f in part]),"files":files,"note":lay["note"],"scope":SCOPE}
                    docs={"manifest.json":(json.dumps(m,ensure_ascii=False,indent=1)+"\n").encode(),"LEIA-ME.txt":_text(m).encode(),"arquivos.sha256":"".join(f"{f['sha256']}  {f['path']}\n" for f in files).encode()}
                    for k,b in docs.items():_zip(z,f"reverseforge/{full}/{k}",b)
                end=work/(full+("-INCOMPLETO" if lost else "")+f"-v{version}.zip");temp.rename(end);held=verify(end)
                if held["problems"]:raise ValueError("A finished pack is not as it should be: "+held["problems"][0])
                done.append({"file":end.name,"size":end.stat().st_size,"sha256":_sum(end),**{k:m[k] for k in ("id","title","partial","missing","instead_of","clashes_with","scales","part")},"files":len(files),"models":sorted(m["methods"])})
        extra=_fomod(work,name,title,version,done) if fomod else None
        (work/"series.json").write_text(json.dumps({"schema_version":1,"kind":"reverseforge-texture-series","id":name,"title":title,"version":version,"packs":done,**({"with_choices":extra} if extra else {})},ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");work.rename(out)
    except BaseException:shutil.rmtree(work,ignore_errors=True);raise  # made here, a moment ago
    return {"status":"built","folder":str(out),"packs":done,**({"with_choices":extra} if extra else {}),"partial":any(x["partial"] for x in done),"scope":SCOPE}
def _sum(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        while b:=f.read(4*MIB):h.update(b)
    return h.hexdigest()
def _fomod(work,name,title,version,done):
    """All packs in one ZIP whose installer asks (Mod Organizer 2, Vortex). Of alternatives it takes one or none."""
    top=ET.Element("config",{"xmlns:xsi":"http://www.w3.org/2001/XMLSchema-instance","xsi:noNamespaceSchemaLocation":"http://qconsulting.ca/fo3/ModConfig5.0.xsd"});ET.SubElement(top,"moduleName").text=title;steps=ET.SubElement(top,"installSteps",order="Explicit");step=ET.SubElement(steps,"installStep",name="Pacotes");groups=ET.SubElement(step,"optionalFileGroups",order="Explicit");todo=list(done);seen=set()
    ours={}
    for x in done:ours.setdefault(re.sub(r"-parte\d+$","",x["id"]),[]).append(x)
    def option(into,v):
        p=ET.SubElement(into,"plugin",name=v[0]["title"]);ET.SubElement(p,"description").text=f"{sum(x['files'] for x in v)} texturas, {' e '.join(str(s)+'x' for s in v[0]['scales'])}. "+", ".join(v[0]["models"])+(" INCOMPLETO." if any(x["partial"] for x in v) else "");f=ET.SubElement(p,"files")
        for x in v:ET.SubElement(f,"folder",source=f"packs\\{x['id']}",destination="",priority="0")
        ET.SubElement(ET.SubElement(p,"typeDescriptor"),"type",name="Optional")
    for i,v in ours.items():
        if i in seen:continue
        other=[i,*[j for j in v[0]["instead_of"] if j in ours]];seen.update(other);g=ET.SubElement(groups,"group",name=v[0]["title"] if len(other)==1 else re.sub(r" \dx$","",v[0]["title"]),type="SelectAny" if len(other)==1 else "SelectExactlyOne");box=ET.SubElement(g,"plugins",order="Explicit")
        for j in other:option(box,ours[j])
        if len(other)>1:
            p=ET.SubElement(box,"plugin",name="Não instalar");ET.SubElement(p,"description").text="Os arquivos do jogo ficam como estão.";ET.SubElement(p,"files");ET.SubElement(ET.SubElement(p,"typeDescriptor"),"type",name="Optional")
    info=ET.Element("fomod")
    for k,t in (("Name",title),("Version",version),("Description","Texturas ampliadas com ReverseForge AI. As licenças dos modelos estão na pasta docs.")):ET.SubElement(info,k).text=t
    xml=lambda e:(ET.indent(e),b'<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(e,encoding="utf-8")+b"\n")[1];end=work/f"{name}-com-escolhas-v{version}.zip"
    with zipfile.ZipFile(end,"w",allowZip64=True) as z:
        _zip(z,"fomod/info.xml",xml(info));_zip(z,"fomod/ModuleConfig.xml",xml(top))
        for x in done:
            with zipfile.ZipFile(work/x["file"]) as a:
                for n in a.namelist():_zip(z,n.replace("reverseforge/","docs/",1) if n.startswith("reverseforge/") else f"packs/{x['id']}/{n}",a.read(n))
    return {"file":end.name,"size":end.stat().st_size,"sha256":_sum(end)}

# ---- held against its own word

def manifest(path):
    """The manifest of a pack, or ValueError."""
    with zipfile.ZipFile(path) as z:
        v=[i for i in z.infolist() if re.fullmatch(r"reverseforge/[^/]+/manifest\.json",i.filename)]
        if len(v)!=1 or v[0].file_size>64*MIB:raise ValueError("This ZIP has no manifest of a texture pack")
        try:m=json.loads(z.read(v[0]))
        except ValueError:raise ValueError("The manifest of this pack is damaged") from None
    if not isinstance(m,dict) or m.get("kind")!="reverseforge-texture-pack" or m.get("schema_version")!=1 or not isinstance(m.get("files"),list) or not all(isinstance(f,dict) and isinstance(f.get("path"),str) and isinstance(f.get("sha256"),str) and isinstance(f.get("size"),int) for f in m["files"]) or v[0].filename.split("/")[1]!=m.get("id"):raise ValueError("The manifest of this pack is damaged")
    return m
def _shape(name,b):
    """(width, height) that the file itself tells."""
    if name.endswith(".phyre"):
        from . import phyre
        t=phyre.find(phyre.File(b));return t["width"],t["height"]
    if b[:4]==b"DDS ":return int.from_bytes(b[16:20],"little"),int.from_bytes(b[12:16],"little")
    return (int.from_bytes(b[16:20],"big"),int.from_bytes(b[20:24],"big")) if b[:8]==b"\x89PNG\r\n\x1a\n" else None
def verify(path):
    """Every file of a pack against its manifest: names, sums, sizes of the pictures, and nothing that the manifest does not name."""
    from . import mod_scout
    path=Path(path);bad=[];mod_scout.members(path);m=manifest(path);own=f"reverseforge/{m['id']}/";told={f["path"]:f for f in m["files"]}
    if len({p.casefold() for p in told})!=len(told):bad.append("The manifest names a file twice")
    with zipfile.ZipFile(path) as z:
        names=[i.filename for i in z.infolist() if not i.is_dir()]
        bad+=[f"Not in the manifest: {n}"[:300] for n in names if n not in told and not n.startswith(own)][:20]+[f"Missing: {n}"[:300] for n in told if n not in names][:20]
        for n,f in told.items():
            if n not in names:continue
            i=z.getinfo(n)
            if i.file_size!=f["size"]:bad.append(f"Another size: {n}"[:300]);continue
            try:b=z.read(n);shape=_shape(n,b)
            except (ValueError,zipfile.BadZipFile,IndexError):bad.append(f"Damaged: {n}"[:300]);continue
            if sha(b)!=f["sha256"]:bad.append(f"Changed: {n}"[:300])
            elif shape is None or list(shape)!=f.get("to"):bad.append(f"Not the picture that the manifest tells: {n}"[:300])
    return {"file":path.name,"id":m["id"],"title":m.get("title"),"version":m.get("version"),"files":len(told),"partial":bool(m.get("partial")),"problems":bad}
def check(paths,*,game=None):
    """Each pack by itself, then what two of them both hold, and what already lies in the folder of the game. Nothing is changed."""
    rows=[];at={};said=[]
    for p in map(Path,paths):
        try:rows.append({**verify(p),"ok":True});said.append(manifest(p))
        except (ValueError,OSError,zipfile.BadZipFile) as e:rows.append({"file":p.name,"problems":[str(e)[:300]],"ok":False})
        rows[-1]["ok"]=not rows[-1]["problems"]
    for m in said:
        for f in m["files"]:at.setdefault(f["path"].casefold(),[]).append((m,f))
    pairs={}
    for v in at.values():
        for i,(a,f) in enumerate(v):
            for b,g in v[i+1:]:
                x=pairs.setdefault((a["id"],b["id"]),{"packs":[a["id"],b["id"]],"files":0,"different":0,"alternatives":b["id"] in a.get("instead_of",[]) or a["id"] in b.get("instead_of",[]),"example":f["path"]});x["files"]+=1;x["different"]+=f["sha256"]!=g["sha256"]
    out=[]
    for x in pairs.values():out.append({**x,"what_to_do":"Install only one of them" if x["alternatives"] else "The same files: any order" if not x["different"] else "The one that is installed last wins. Decide which one"})
    r={"packs":rows,"overlaps":out,"any_order":not any(x["different"] for x in out),"needs":list({n["name"]:n for m in said for n in m.get("needs",[])}.values()),"scope":SCOPE}
    if game is not None:
        game=Path(game)
        if is_link(game) or not game.is_dir():raise ValueError("Expected the folder of a game")
        r["in_game"]=[]
        for m in said:
            base=game/m["game_root"] if m.get("game_root") else game;n=dict.fromkeys(("here","other","absent"),0)
            for f in m["files"]:
                p=base/f["path"];n["absent" if sets._linked(game,str(p.relative_to(game))) or not p.is_file() else "here" if p.stat().st_size==f["size"] and _sum(p)==f["sha256"] else "other"]+=1
            r["in_game"].append({"id":m["id"],**n,"means":"installed" if n["here"]==len(m["files"]) else "not installed" if not n["here"] and not n["other"] else "other files lie in these places: of another mod, of an older version, or of the game itself"})
    return r

def main(args):
    a=args.action
    if a=="take":return take(args.what,args.out,find=args.find,authorized=args.authorized)
    if a=="check":return check([args.what,*(args.more or ())],game=args.game_folder)
    from . import capabilities
    from .upscale import ready
    if not args.set:raise ValueError("Name the ID of the texture folder")
    ai=ready(capabilities.discover(args.what)["packages"])
    o={"by":args.by,"scales":args.scales,"custom":json.loads(args.custom.read_text(encoding="utf-8")) if args.custom else None,"model":args.model,"maps":args.maps,"only":args.only,"game":args.game,"base":args.base,"package":args.package,"ai":ai}
    if a=="plan":return plan(args.what,args.set,**o)
    if not args.out:raise ValueError("Say where: --out with a new folder")
    return build(args.what,args.set,args.out,title=args.title,version=args.version,partial=args.partial,fomod=args.fomod,authorized=args.authorized,**o)
