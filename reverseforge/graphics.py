"""From a wish in plain words to a changed package that was checked: thirteen steps, each done by a part of the engine that also works alone.

    plan(package, wish, folder)   steps 1 to 7. Nothing changes; the plan is a file in a new folder of the person
    run(folder, authorized=True)  steps 8 to 13. Goes on where it stopped. The old package is never touched
    show(folder)                  where it is

A step names the function behind it. What the engine cannot do is said with the reason and with what can be done instead; it is never planned as if it could.
Two things are carried out from end to end in the packages that are written here: larger textures, and files that the person changed in an editor (put): models, movements, pictures. Both land in one new package. The wish is read by fixed words, without a model and without tokens."""
import hashlib,importlib.util,json,re,time
from collections import Counter
from pathlib import Path
from . import inside,memory,nif,phyre,purpose,repack,rework,studies,texture_advice,texture_profiles,uesmall,uetex,upscale
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB,stream_hash

PLAN="plan.json";MOST_SIDE=4096;MOST_MODELS=5000;MOST_NEW=1536*MIB;WRITTEN={"BC1","BC3","BC4","BC5","BC7","R8G8B8A8","R8"}
STEPS=(("technology","inside.pack_kind, studies.study"),("knowledge","memory.look, memory.expect, studies.recall"),("resources","studies.study"),("dependencies","studies.links, nif.shapes, purpose.keep"),("feasible","graphics.plan"),("methods","purpose.tell, upscale.CLASSES, memory.look"),("plan","graphics.plan"),
    ("extract","rework._one"),("change","upscale.enlarge, rework.texture"),("rebuild","rework.edit"),("check","rework.again, defects.look"),("install","graphics.run"),("learn","memory.ran"))
# what a wish may ask for and is not done here: (name, words, why, what can be done instead)
UNABLE=(("light",r"ilumina\w*|sombras?\b|reflexos?|ray ?trac\w*|lighting|shadows?|reflections?|\bhdr\b|global illumination","Light, shadows and reflections come from the shaders and the renderer of the game. Shaders can be looked at here (pack-shaders), and none is changed",["A tool over the picture, such as ReShade","A mod of the engine itself, if its makers allow one"]),
    ("shaders",r"shaders?\b","No shader is changed here. The code of a shader can be taken out and looked at, which does not show how to replace it safely",["pack-shaders shows the stages and materials","A renderer mod of the community of this game"]),
    ("models",r"pol[ií]gonos?|modelos? 3d|malhas?\b|geometria|polygons?|meshes|3d models?","No part of the engine makes a model better by itself",["Change it in Blender (pack-take --as glb), and give it to this plan: it goes into the same new package. pack-edit puts it back alone (.nif of Skyrim SE and Fallout 4, meshes of Unity). A model of Unreal goes back into a small package of its own (--only-changed), with the same vertices"]),
    ("animations",r"anima[cç]\w+|animations?","No part of the engine makes a movement better by itself",["The movements of a .nif, of a .hkx of Skyrim and Fallout 4, of a clip of Unity, of an .anims of Cyberpunk 2077, and of Unreal, can go to an editor (pack-take --as glb) and be given to this plan","For other games, the tools of their community"]),
    ("upscaler",r"\bdlss\b|\bfsr\b|\bxess\b|frame gen\w*|gera[cç][aã]o de quadros","An upscaler while the game runs needs its renderer to hand over motion and depth",["The option of the game itself, if it has one","A mod made for this game"]),
    ("port",r"unreal(?: engine)? ?5|\bue5\b|remaster completo|outra engine|port(?:ar)? para","Another engine means building the game anew. No program does that by itself",["Textures and models can be taken out for a project that you have the right to build"]))

def _save(folder,d):
    d={k:v for k,v in d.items() if k!="sha256"};p=folder/PLAN;t=folder/(PLAN+".new");t.write_text(json.dumps({**d,"sha256":digest_object(d)},indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");t.replace(p)
ENGINE={"BSA":"creation","BA2":"creation","UNITYFS":"unity","RDAR":"redengine"}
def load(folder):
    p=Path(folder)/PLAN
    if is_link(p) or not p.is_file():raise ValueError("There is no plan in this folder")
    d=load_object(p,64*MIB);own=d.pop("sha256",None)
    if d.get("kind")!="graphics-plan" or own!=digest_object(d):raise ValueError("This plan was changed by hand, or is damaged. Make a new one")
    return d
def _step(d,n,state,**found):d["steps"][n-1]|={"state":state,**({"found":found} if found else {})}
def _uses(path,beside):
    """{texture as models write it: (purposes, cut out by its alpha)}, from the materials of the models in this package and in the ones beside it."""
    out={};read=left=0
    for p in (path,*beside):
        pack=inside.PACKS[inside.pack_kind(p)](Path(p))
        if hasattr(pack,"uses"):
            found=pack.uses()
            if p==path:out|={studies.plain(k):[set(v[0]),v[1]] for k,v in found.items()}  # the materials of Unity name textures of their own bundle
            read+=pack.about["objects"].get("Material",0);continue
        if (kind:=inside.pack_kind(p)) in ("RDAR","VBF"):
            far=phyre.finder(r["path"] for r in inside.PACKS[inside.pack_kind(path)](Path(path)).rows) if kind=="VBF" else None
            for b in purpose.red(pack):
                if (worn:=purpose.worn(b)) is None:continue
                if read>=MOST_MODELS:left+=1;continue
                read+=1
                for t,k in worn:
                    if far and not (t:=far(t)):continue
                    out.setdefault(studies.plain(t).removeprefix("textures/"),[set(),False])[0].add(k)
            continue
        for r in pack.rows:
            if not r["path"].lower().endswith(".nif") or r["problem"] or r["size"]>64*MIB:continue
            if read>=MOST_MODELS:left+=1;continue
            read+=1
            try:shapes=nif.shapes(nif.Nif(b"".join(pack.pieces(r))))[0]
            except (ValueError,IndexError):continue
            for s in shapes:
                m=s.material()
                for place,t in m.get("textures",{}).items():
                    x=out.setdefault(studies.plain(t).removeprefix("textures/"),[set(),False]);x[0].add(purpose.NIF.get(place));x[1]|=bool(m.get("alpha",{}).get("test")) and place=="color"
    return out,read,left
SMALL=("PAK","UTOC")  # the game takes a small package beside its own one before that one
def _flat(pack,parts,name):
    """What a texture of Unreal is, once it is sure that it can grow: (format, width, height, levels). Else ValueError with the reason."""
    p=rework._unreal(pack.path,name,pack,parts);end,b,bulk=rework._pixels(p);t=uetex.find(b,len(bulk));form=uetex.FORMATS[t["format"]][1]
    if form is None:raise ValueError(f"its format is not written here ({t['format']})")
    uetex.resize(p[".uasset"][1] if end==".uexp" else None,b,bulk,uetex.dds(b,bulk));return {"format":"R8G8B8A8" if form=="rgba8" else form.upper(),"width":t["width"],"height":t["height"],"mips":len(t["levels"])}
def _head(pack,row):
    b=b""
    for c in pack.pieces(row):
        b+=c
        if len(b)>=148 and b[:4] not in (b"CR2W",b"RYHP"):break
    return rework._dds(b)
_COMMON=set("""para pelo pela como mais menos muito todo toda todos todas este esta esse essa isso dele dela jogo jogos game games this that with from into than them they their make makes more less very every some want would like please change changes mudar mude muda trocar troque alterar altere melhorar melhore
    aumentar aumente ampliar amplie quero queria gostaria fazer faça deixar deixe tudo nova novo novas novos outro outra other better best good great high higher quality qualidade resolution resolução resolucao definição detail details detalhe detalhes larger bigger large small size tamanho alta alto maior maiores melhor
    textura texturas texture textures imagem imagens image images picture pictures material materials material modelo modelos model models mesh meshes malha malhas static skeletal asset assets file files arquivo arquivos folder pasta pastas pacote package animação animações animacao animacoes animation animations movimento
    movimentos movement movements edit editar edite replace paint pintar double twice dobro times vezes without except exceto upscale real esrgan only apenas somente""".split())
_OF=re.compile(r"\b(?:of|from|for|on|d[aeo]s?|n[ao]s?|para)\s+(?:(?:the|this|that|an?|my|[ao]s?|uma?|meus?|minhas?|ess[ae]s?|est[ae]s?)\s+)?([^\W\d_]{4,})")
def _own(text,rows):
    """(words, paths) of a wish that names a thing of this very game: words that are in some of the names and not in all, and the files that hold most of them."""
    from .texture_sets import _NOT,_words
    low=text.lower();cut=_NOT.search(low);want=[w for w in dict.fromkeys(re.findall(r"[^\W\d_]{4,}",low[:cut.start()] if cut else low)) if w not in _COMMON]
    if not want or not rows:return [],set()
    # In Unreal the folder before Content has the name of the game, which says nothing.
    names={r["path"]:_words(re.sub(r"(?i)^.*?/content/","",r["path"])) for r in rows};has={w:{p for p,x in names.items() if x&{w,w+"s",w.removesuffix("s")}} for w in want};has={w:v for w,v in has.items() if v and len(v)<len(names)}
    score=Counter(p for v in has.values() for p in v);most=max(score.values(),default=0);return list(has),{p for p,n in score.items() if n==most}
def _wish(text,rows):
    """(settings, what was understood, rows that belong, what cannot be done)"""
    from .texture_sets import _wish as words
    settings,said,subjects,take,chosen=words(None,rows,text);low=text.lower();no=[{"what":n,"words":m[0],"why":why,"instead":alt} for n,p,why,alt in UNABLE if (m:=re.search(p,low))]
    if not chosen and not (own:=_own(text,rows))[0] and rows and (lost:=[w for w in _OF.findall(low) if w not in _COMMON]):subjects={**subjects,"not_found":lost[:5]}  # a thing was named, and no file is called like it
    elif not chosen and own[0]:subjects={**subjects,"only":own[0]};take=[r["path"] in own[1] for r in rows];chosen=True
    return settings,said,subjects,[r for r,t in zip(rows,take) if t],chosen,no
def _given(path,put,use):
    """What the person changed in an editor, tried now as it will be written later: a file that does not fit is said before any work."""
    at=[];out=[]
    try:new,rows=rework._new(path,put,use,None,at)
    except ValueError as e:rework.learn(path,at=at,why=str(e));raise
    for source,r in zip(put.values(),rows):out.append({"path":r["path"],"what":r["what"] or "file","name":Path(source).name,"from":str(source),"sha256":stream_hash(source)["sha256"],"gives":r["after"]["sha256"],"size":r["after"]["size"],"use":use.get(r["path"]),"changed":r["after"]!=r["before"],"differs_in":r["differs_in"],**({"names_new":r["names_new"][:20]} if r.get("names_new") else {})})
    return out
def plan(path,text,folder,*,beside=(),put=None,authorized=False,most=MOST_SIDE,model=None,goal="detailed",loose=False):
    """Steps 1 to 7. folder must not exist yet: it gets the plan and later everything that is made. put is {path in the package: a file that the person changed}.
    loose: only for a .vbf: no new package of its full size, but the changed files alone, for a loader that reads open files.
    model: one of the list, for every color texture. Without it, each texture gets the one that was measured as nearest for its kind, form and goal, of those on this computer."""
    if not authorized:raise ValueError("Explicit authorization required")
    path=Path(path).absolute();folder=Path(folder).absolute();beside=[Path(p).absolute() for p in beside]
    if folder.exists() or not folder.parent.is_dir():raise ValueError("Name a new folder, in one that exists")
    if type(most) is not int or not 64<=most<=upscale.MAX_OUT:raise ValueError(f"The largest side goes from 64 to {upscale.MAX_OUT}")
    if model is not None and "color" not in upscale.MODELS.get(model,{}).get("for",()) or goal not in texture_advice.GOALS:raise ValueError("Name a model for colors of texture-models, and a goal: "+", ".join(texture_advice.GOALS))
    kind=inside.pack_kind(path)
    if loose and kind!="VBF":raise ValueError("Open files alone are made for a .vbf. For Unreal the result is a small package already")
    s=studies.study(path);d={**({"loose":True} if loose else {}),"schema_version":1,"kind":"graphics-plan","wish":text,"package":{"path":str(path),"kind":kind,"version":s["version"],"size":s["size"],"files":s["files"],"sha256":s["sha256"],"file_sha256":stream_hash(path)["sha256"]},"beside":[str(p) for p in beside],"steps":[{"n":i,"step":n,"by":by,"state":"waiting"} for i,(n,by) in enumerate(STEPS,1)]}
    games=sorted({x["is"].get("game") for x in s["rows"] if x.get("is",{}).get("what")=="model"}-{None});_step(d,1,"done",package=kind,version=s["version"],**({"models_written_for":games[:5]} if games else {}))
    about={"format":kind,"technology":ENGINE.get(kind,"unreal" if kind in ("PAK","UTOC") else "graphics"),"technology_version":s["version"],"size":s["size"]};facts=memory.look(about=about,limit=6)["facts"];before=memory.expect("graphics","enlarge",size=s["size"],format=kind)
    _step(d,2,"done",facts=[{k:f[k] for k in ("id","state","text")} for f in facts],files_known_before=s["from_memory"]["files"],**({"earlier":{k:v for k,v in before.items() if v}} if before["runs"] else {}),**({"earlier_changes":came} if (came:=memory.came("rework",kind)) else {}))
    what={};rows=[]
    for x in s["rows"]:
        w=x.get("is",{}).get("what") or ("not read" if "note" in x else "not recognised");what[w]=what.get(w,0)+1
        if w=="texture" and ("format" in x["is"] if kind not in SMALL else x["is"].get("class")=="Texture2D"):rows.append(x)
    _step(d,3,"done" if not s.get("partial") else "partial",**what);uses,models,left=_uses(path,beside);links=studies.links(s,());taught=[(n.rsplit("/",1)[-1],next(iter(u-{None}))) for n,(u,_) in sorted(uses.items()) if len(u-{None})==1]
    if taught:purpose.keep(path,{ENGINE.get(kind,"creation"):taught})  # words and counts: another package without its models is told by them
    _step(d,4,"done" if not left else "partial",models_read=models,textures_with_a_material=sum(studies.plain(x["path"]).removeprefix("textures/") in uses for x in rows),named_but_elsewhere=len(links["elsewhere"]),names_learned_from=len(taught),**({"models_left_out":left} if left else {}))
    settings,said,subjects,mine,chosen,no=_wish(text,rows);scale=settings.get("scale");own_pak=kind=="UTOC" or kind=="PAK" and rework.small(s["version"]) is not None;writes=kind in repack.WRITES or own_pak;pack=inside.PACKS[kind](path) if writes else None;by={r["path"].replace("\\","/"):r for r in pack.rows} if writes else {};known=purpose.sources();kin=purpose.families(by,known)
    def told(x):
        """What a texture is for: (answer, how it is treated)"""
        is_=x["is"];name=studies.plain(x["path"]);use=uses.get(name.removeprefix("textures/"));said_=use[0]-{None} if use else set();form=is_.get("format","");form="bc4" if form in ("R8","R8_UNORM") else form[:3].lower();a=purpose.tell(x["path"],slot=next(iter(said_)) if len(said_)==1 else None,format=form if form in ("bc4","bc5") else None,engine=ENGINE.get(kind),known=known,family=purpose.plain(x["path"]) in kin)
        if by[x["path"]].get("normals"):a=a|{"purpose":"normal","treat":"data" if rework._swapped(by[x["path"]]) else "normal","trust":"sure","by":["the mark of Unity on a normal map"]}
        treat=a["treat"] or "data";return a,"normal-xy" if treat=="normal" and form=="bc5" else "cutout" if treat=="color" and use and use[1] else treat
    given=[]
    if put and own_pak:raise ValueError("Files that you changed go into a package of Unreal with pack-edit --only-changed")
    if put and writes:
        at={studies.plain(x["path"]):x for x in s["rows"]};lost=[n for n in put if studies.plain(n) not in at]
        if lost:raise ValueError(f"The package holds no file with this path: {lost[0]}"[:300])
        files={at[studies.plain(n)]["path"]:Path(p).absolute() for n,p in put.items()}
        if len(files)!=len(put):raise ValueError("The same file of the package is named twice")
        given=_given(path,files,{x["path"]:told(x)[1] for x in rows if x["path"] in files});d["given"]=given;what={g["what"] for g in given};no=[x for x in no if not (x["what"]=="models" and "model" in what or x["what"]=="animations" and what&{"model","havok","movement"})]
    larger=not given or bool(scale or settings.get("method") or re.search(r"textur",text.lower()));d["understood"]=said;d["subjects"]=subjects;d["not_possible"]=no;why=None
    if not writes:why={"why":f"Packages of this kind ({kind}) are read, but not written here","instead":["pack-take --as png takes a texture out"]+(["pack-edit --only-changed makes a small package with a texture of the same size"] if kind in repack.MAKES else [])}
    elif no and not said and not chosen:why={"why":"Nothing in this wish can be carried out here","instead":[]}
    elif not said and not chosen:why={"why":"Nothing in this wish was understood. Say how large (2x or 4x) and which textures","instead":[]}
    elif scale==1:why={"why":"Only larger textures are carried out here so far","instead":["pack-edit puts single pictures into a package"]}
    elif subjects.get("not_found"):why={"why":"No texture of this package has a name with: "+", ".join(subjects["not_found"]),"instead":["Name other textures, or leave that part out for all of them"]}
    elif not mine:why={"why":"No texture of this package has a name that fits, or it holds none","instead":["Name other textures, or leave that part out for all of them"]}
    if given:larger=larger and not why;why=None  # the files of the person go in, whatever the words are
    todo=[];leave={};own={g["path"] for g in given}
    if not why and larger:
        scale=scale or 2;have=upscale.found() if all(importlib.util.find_spec(x) for x in ("torch","spandrel")) else [];net=model or texture_profiles.pick([*texture_advice.PREFERRED["models"],*(m for m in have if m in upscale.MODELS and m not in upscale.FIRST)],"color",scale,have);ai=bool(model) or settings.get("method")=="best" or settings.get("method")!="classic" and bool(net);told_of={};lacks={}
        if model and (model not in have or upscale.MODELS[model]["scale"]<scale):raise ValueError(f"{model} is not ready on this computer, or cannot reach {scale}x. texture-models shows what is here")
        def pick(cls,form):
            """The model for one kind of texture in one form, and what it rests on. Who asked for AI gets it for colors even where an exact method was nearer, and is told so."""
            k=(cls,texture_advice.stored(form)[0])
            if k not in told_of:
                a=texture_advice.advise(cls,scale=scale,form=form,goal=goal,here=have,only_here=True);m=a["model"];best=texture_advice.advise(cls,scale=scale,form=form,goal=goal,here=have)
                if best["model"] and best["model"]!=m:lacks[best["model"]]={"model":best["model"],"for":cls,"why":best["why"],"state":best["state"]}
                if cls in upscale.WITH_MODEL and (model or not m):m,a=net,{"state":"confirmed" if model else a["state"],"why":"You chose it" if model else "You asked for AI. "+a["why"]}
                told_of[k]=(m,{"class":cls,"stored":k[1],"model":m,"state":a["state"],"why":a["why"],"textures":0})
            told_of[k][1]["textures"]+=1;return told_of[k][0]
        if ai and not net:no.append({"what":"model","words":"ai","why":"The model, or PyTorch that runs it, is not on this computer","instead":["texture-models --download --authorized fetches the model; docs/TEXTURE_UPSCALE.md sets up PyTorch","texture-models --import takes a model that you have","Without it every color keeps its original. Say 'without AI' for the exact method"]})
        room=[(min(MOST_NEW,2**31-1-s["size"]) if kind=="BSA" else MOST_NEW)-sum(g["size"] for g in given)]
        parts=rework.parts_of(pack) if own_pak else None
        def out(x,why):leave.setdefault(why,[]).append(x["path"])
        for x in mine:
            if own_pak:
                try:x={**x,"is":{**x["is"],**_flat(pack,parts,x["path"])}}
                except ValueError as e:out(x,str(e));continue
            is_=x["is"];side=max(is_["width"],is_["height"]);name=studies.plain(x["path"])
            if own_pak and not chosen and x["path"].startswith("Engine/"):out(x,"it comes with the engine and is no part of this game");continue
            if x["path"] in own:out(x,"you gave a new file for it");continue
            if is_.get("cube"):out(x,"a cube map");continue
            if stay:=by[x["path"]].get("fixed") or by[x["path"]].get("same_size"):out(x,stay);continue
            if by[x["path"]].get("form") in (1,63):out(x,"it keeps a single plain channel, which no method here is made for");continue
            if is_["format"].split("_")[0].split(" ")[0] not in WRITTEN or not own_pak and rework._form(_head(pack,by[x["path"]])) is None:out(x,f"its format is not written here ({is_['format']})");continue
            if side*scale>most:out(x,f"it would be larger than {most}");continue
            if min(is_["width"],is_["height"])<4:out(x,"too small for a method");continue
            if "/interface/" in "/"+name or kind in SMALL and re.search(r"/(?:ui|hud|umg|slate|editor\w*)/","/"+name) or kind=="RDAR" and "/gui/" in "/"+name:out(x,"part of the interface, which is drawn for one size");continue
            a,cls=told(x)
            if ai and not net and cls in upscale.WITH_MODEL:out(x,"no model for colors is on this computer, so it keeps its original");continue
            net_=pick(cls,is_["format"]) if ai and net and a["trust"] in ("sure","likely") and cls in (*upscale.WITH_MODEL,"normal","normal-xy") else None
            # All new textures are held in memory once, when the package is written, and a .bsa ends at 2 GiB.
            new=int(is_["width"]*is_["height"]*scale*scale*(.5 if is_["format"][:3] in ("BC1","BC4") else 4 if is_["format"].startswith("R8G8") else 1)*(4/3 if is_["mips"]>1 else 1))+148
            if new>room[0]:out(x,"the new package would become too large. Plan a part of the textures, and then the rest on the result");continue
            room[0]-=new
            todo.append({"path":x["path"],"class":cls,"purpose":a["purpose"],"trust":a["trust"],"by":a["by"],"method":upscale.backend_of(net_) if net_ else "lanczos",**({"model":net_} if net_ else {}),"format":is_["format"],"from":[is_["width"],is_["height"]],"to":[is_["width"]*scale,is_["height"]*scale],"used_by":links["used_by"].get(x["path"],[])[:20]})
        if ai and net:d["models"]=[x for _,x in told_of.values()];d["better_models"]=list(lacks.values())
        if not todo and not given:why={"why":"Every texture that fits had to be left out","instead":["See left_out for the reason of each"]}
    d|={"scale":scale if todo else None,"tones":settings.get("tones") or "source","textures":todo,"left_out":[{"why":k,"files":len(v),"such_as":v[:3]} for k,v in leave.items()]}
    _step(d,5,"no" if why else "part" if no or leave else "done",**(why or {"textures":len(todo),**({"given":len(given)} if given else {}),"left_out":sum(map(len,leave.values())),"not_possible":[x["what"] for x in no]}))
    if why:
        for n in range(6,14):_step(d,n,"not possible")
    else:
        count={}
        for t in todo:k=f"{t['class']}, {t['method']}";count[k]=count.get(k,0)+1
        _step(d,6,"done",**count,**({"given":len(given)} if given else {}),known=[{k:f[k] for k in ("id","state","text")} for f in memory.look("enlarging",topics=True,limit=2)["facts"]]);_step(d,7,"done",pixels=sum(t["to"][0]*t["to"][1] for t in todo),needs="authorization, then graphics-run")
    folder.mkdir();_save(folder,d);return brief(d)
def brief(d):
    """The plan for a person or an agent: counts, reasons and a few examples."""
    done=sum(t.get("state")=="done" for t in d["textures"]);trust={}
    for t in d["textures"]:trust[t["trust"]]=trust.get(t["trust"],0)+1
    return {"kind":"graphics-plan","classification":"observed",**({"given":[{k:g[k] for k in ("path","what","name","changed","differs_in","names_new") if k in g} for g in d["given"]]} if d.get("given") else {}),"wish":d["wish"],"understood":d["understood"],"subjects":d["subjects"],"scale":d["scale"],"feasible":d["steps"][4]["state"],"steps":d["steps"],"textures":len(d["textures"]),"ready":done,"failed":[{"path":t["path"],"problem":t["problem"]} for t in d["textures"] if t.get("problem")][:20],"how_sure":trust,"examples":[{k:t[k] for k in ("path","class","trust","method","model","from","to") if k in t} for t in d["textures"][:5]],**{k:d[k] for k in ("models","better_models") if d.get(k)},"not_possible":d["not_possible"],"left_out":d["left_out"],**({"result":d["result"]} if "result" in d else {})}
def show(folder):return brief(load(folder))
def _read_back(out,good):
    pack=inside.PACKS[inside.pack_kind(out)](out);parts=rework.parts_of(pack);got={}
    for t in good:
        try:got[t["path"]]=_flat(pack,parts,t["path"])
        except ValueError:pass
    return got
def run(folder,*,authorized=False,device="auto",stop=lambda:False,say=lambda done,total:None):
    """Steps 8 to 13. What is finished stays, so that a stopped run goes on. The result is a new package beside the plan."""
    if not authorized:raise ValueError("Explicit authorization required")
    import io
    from PIL import Image
    from . import defects
    folder=Path(folder).absolute();d=load(folder);path=Path(d["package"]["path"]);began=time.monotonic()
    if d["steps"][6]["state"]!="done":raise ValueError("This plan cannot be carried out. Its step 5 says why")
    if "result" in d:return brief(d)
    if not path.is_file() or stream_hash(path)["sha256"]!=d["package"]["file_sha256"]:raise ValueError("The package is not the one of the plan any more. Make a new plan")
    given=d.get("given",[])
    for g in given:
        if not Path(g["from"]).is_file() or stream_hash(g["from"])["sha256"]!=g["sha256"]:raise ValueError(f"A file that you gave is not the one of the plan any more: {g['name']}. Make a new plan"[:300])
    kind=d["package"]["kind"];pack=inside.PACKS[kind](path);by={r["path"].replace("\\","/"):r for r in pack.rows};pak=kind in SMALL;loose=d.get("loose");parts=rework.parts_of(pack) if pak else None;made=folder/"new";made.mkdir(exist_ok=True);nets={};limits={};opens=lambda b:Image.open(io.BytesIO(rework._png(b) if rework._grey(b) else b),formats=("DDS","PNG")).convert("RGBA")
    def model(t):
        k=(t["model"],d["scale"])
        if k not in nets:
            from . import tiles
            nets[k]=upscale.Model(*k,device=device);limits[k]=tiles.budget(nets[k])
        return {"model":nets[k],"limit":limits[k]}
    todo=[t for t in d["textures"] if t.get("state")!="done"];last=time.monotonic();ready=len(d["textures"])-len(todo)
    for i,t in enumerate(todo):
        if stop():_step(d,9,"stopped",ready=ready,of=len(d["textures"]));_save(folder,d);return brief(d)
        to=made/(hashlib.sha256(t["path"].encode()).hexdigest()[:20]+".dds");t.pop("problem",None)
        try:
            old=uetex.dds(*rework._pixels(rework._unreal(path,t["path"],pack,parts))[1:]) if pak else rework._dds(b"".join(pack.pieces(by[t["path"]])));was=opens(old);clear=was.getextrema()[3][0]==255;source=was.convert("RGB") if clear else was
            big,facts=upscale.enlarge(source,kind=t["class"],scale=d["scale"],tones=d["tones"],**(model(t) if t["method"]!="lanczos" else {}));png=to.with_suffix(".png");big.save(png);b,wrote=rework.texture(png,old,t["path"],use=t["class"]);png.unlink();to.write_bytes(b)
            now=opens(b);seen=facts.get("defects",[]);packed=defects.look(source,now.convert(source.mode),t["class"],packed=True) if now.size==tuple(t["to"]) else [{"defect":"size"}]
            if now.size!=tuple(t["to"]):raise ValueError("The new texture has another size than planned")
            t|={"state":"done","file":to.name,"sha256":hashlib.sha256(b).hexdigest(),"mips":wrote["mips"],"mean_error_of_the_format":wrote["mean_error"],"defects":sorted({x["defect"] for x in (*seen,*packed)})};ready+=1
        except (ValueError,OSError,SyntaxError,NotImplementedError,MemoryError) as e:t|={"state":"failed","problem":(str(e) or type(e).__name__)[:300]}
        say(i+1,len(todo))
        if time.monotonic()-last>5:_save(folder,d);last=time.monotonic()
    good=[t for t in d["textures"] if t["state"]=="done"];bad=len(d["textures"])-len(good);ok=good or given and not bad;mine={"given":len(given)} if given else {};_step(d,8,"done" if ok else "failed",textures=len(good));_step(d,9,"done" if ok and not bad else "part" if good else "failed",changed=len(good),**mine,failed=bad,with_defects=sum(bool(t["defects"]) for t in good));_save(folder,d)
    settings={"textures":len(good),"scale":d["scale"],"model":bool(nets),"device":next(iter(nets.values())).device if nets else "cpu"};learned=lambda state,why=None:memory.ran(tool="graphics",job="enlarge",size=d["package"]["size"],settings=settings,state=state,format=kind,seconds=round(time.monotonic()-began,2),why=why)
    if not ok:learned("failed","No texture could be done");raise ValueError("No texture could be done. The first: "+d["textures"][0]["problem"])
    for t in good:
        if stream_hash(made/t["file"])["sha256"]!=t["sha256"]:t["state"]="again";_save(folder,d);raise ValueError("A finished texture was changed. Start again: it will be made anew")
    result=folder/"result";result.mkdir(exist_ok=True);out=result/("ReverseForge_P"+path.suffix.lower() if pak else "ReverseForge.vbf" if loose else path.name)
    try:r=(rework.patch if pak or loose else rework.edit)(path,out,{**{t["path"]:made/t["file"] for t in good},**{g["path"]:Path(g["from"]) for g in given}},use={g["path"]:g["use"] for g in given},authorized=True)
    except (ValueError,OSError) as e:_step(d,10,"failed",why=str(e)[:300]);_save(folder,d);learned("failed",str(e).replace(path.name,"…")[:200]);raise
    _step(d,10,"done",name=out.name,size=r["to"]["size"],sha256=r["to"]["sha256"]);again=rework.again(Path(r["receipt"]),path);after={x["path"]:x.get("is",{}) for x in studies.study(out)["rows"]} if not pak else _read_back(out,good);wrong=[t["path"] for t in good if [after.get(t["path"],{}).get(k) for k in ("width","height","format")]!=[*t["to"],t["format"]]];put={x["path"]:x["after"]["sha256"] for x in r["changed"]};other=[g["path"] for g in given if put.get(g["path"])!=g["gives"]];count={}
    for t in good:
        for x in t["defects"]:count[x]=count.get(x,0)+1
    fine=bool(again["result"] and again["original"]) and not wrong and not other;_step(d,11,"done" if fine else "failed",package_as_in_the_receipt=bool(again["result"]),textures_with_the_planned_size=len(good)-len(wrong),**({"given_as_planned":len(given)-len(other)} if given else {}),defects=count,not_known="Whether the game shows it. That is only seen in the game")
    files=", ".join(p.name for p in uesmall.beside(out))+" (all three)" if kind=="UTOC" else out.name
    d["result"]={"package":str(out),"receipt":r["receipt"],**({"beside":path.name} if pak else {}),**({"with":[p.name for p in uesmall.beside(out)[1:]]} if kind=="UTOC" else {}),"install":[f"Close the game","Copy "+files+f" into the folder of {path.name}","Start the game and look at a place with changed textures"] if pak else [f"Close the game, and keep a copy of the old {path.name} outside of the game",f"Put the new {path.name} in its place","Start the game and look at a place with changed textures"],"restore":["Close the game and delete "+files+". Nothing of the game was replaced"] if pak else [f"Close the game and put the old {path.name} back. Its SHA-256 is {d['package']['file_sha256']}"],"done_in_the_game":False}
    if loose and fine:
        laid=rework.lay(Path(r["receipt"]),result/"open");d["result"]|={"open_files":laid,"open_folder":"open","install":["Close the game","Copy what lies in the folder open into the folder that the file loader of the game reads, with all its folders. Which folder that is stands on the page of the loader","Start the game and look at a place with changed textures"],"restore":["Close the game and delete the files that you copied. The package of the game was not replaced"]}
    _step(d,12,"done",installed=False,why="The engine puts nothing into a game. The steps are in result")
    try:
        if good:learned("done" if fine else "failed",None if fine else "The check of the new package failed")
        _step(d,13,"done",kept="time, size and settings, without a name")
    except (ValueError,OSError):_step(d,13,"failed")
    _save(folder,d);return brief(d)
