"""Several methods on one texture of a game, without opening the game: numbers in both ways, the result as the game will read it, and a page that shows all of them on a lit surface.

    run(source, folder, ...)        each method makes the texture; report.json has numbers only, preview.html has the pictures
    page(out, pictures, ...)        the page alone, from any pictures: one file, nothing is loaded from elsewhere

The page turns, lights and zooms all of them together, shows one at a time with the keys 1 to 9, and can hide the names, so that a choice is not made by a name."""
import base64
import io
import json
import time
from pathlib import Path
from .evidence import is_link

PAGE=Path(__file__).with_name("preview3d.html");MOST=9;MOST_SIDE=4096

def _png(image):
    b=io.BytesIO();image.save(b,format="PNG");return "data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()
def page(out,pictures,*,normal=None,green=None,rough=None,numbers=None,note=None):
    """pictures: {name: Pillow image}. The maps are shared by all of them."""
    if not 1<=len(pictures)<=MOST:raise ValueError(f"The page shows 1 to {MOST} pictures")
    if normal is not None and green not in ("up","down"):raise ValueError("Say which way the green of the normal map points: up or down")
    if any(max(i.size)>MOST_SIDE for i in pictures.values()):raise ValueError(f"The page shows pictures up to {MOST_SIDE} pixels")
    d={"methods":[{"name":k,"picture":_png(i),"numbers":(numbers or {}).get(k)} for k,i in pictures.items()],"normal":normal and _png(normal),"green":green,"rough":rough and _png(rough),"note":note or "A luz e o zoom são iguais para todos. Arraste para girar, use a roda para o zoom e Shift com arrastar para mover a luz. As teclas de 1 a 9 mostram um método só, no mesmo ponto de vista."}
    Path(out).write_text(PAGE.read_text(encoding="utf-8").replace("/*DATA*/",json.dumps(d,ensure_ascii=False).replace("<","\\u003c")),encoding="utf-8",newline="\n");return Path(out)
def _first(m):
    """The four that the owner puts first, in front."""
    from .texture_advice import PREFERRED
    v=PREFERRED["models"];return v.index(m) if m in v else len(v)
def _maps(path):
    from .textureforge import _read
    return None if path is None else _read(path)[0].convert("RGB")
def run(source,folder,*,kind="color",scale=2,models=None,form="bc7",device="auto",normal=None,green=None,rough=None,edges="mirror",control=False,authorized=False,say=lambda text:None):
    """models: ids of texture-models; without them, every one that is on this computer. control: the exact method beside them, for numbers. It is no remaster, and nobody has to look at it."""
    if not authorized:raise ValueError("Explicit authorization required")
    import numpy as np
    from PIL import Image
    from . import __version__,dds,defects,looks,texture_runs,tiles,upscale as u
    from .textureforge import _read
    from .usage import Held
    source,folder=Path(source),Path(folder)
    if is_link(source) or folder.exists() or not folder.parent.is_dir():raise ValueError("Name a new folder, in one that exists")
    have=u.found();models=list(dict.fromkeys(models or sorted([m for m in have if m in u.MODELS and kind in u.MODELS[m]["for"] and u.MODELS[m]["scale"]>=scale and (m not in u.FIRST)],key=_first)[:MOST-control]))
    if len(models)+control>MOST:raise ValueError(f"At most {MOST} methods at once")
    if not models and not control:raise ValueError("No model for this is on this computer. texture-models shows how to get one. --control makes the exact method alone")
    for m in models:u.check(kind,scale,u.backend_of(m),edges,model=m);u.match(m,scale)
    if lost:=[m for m in models if m not in have]:raise ValueError("Not on this computer: "+", ".join(lost)+". texture-models --download --authorized --only "+" ".join(lost))
    image,meta=_read(source)
    if max(image.size)*scale>MOST_SIDE:raise ValueError(f"The result would be larger than {MOST_SIDE} pixels. Cut out a part first")
    maps=[_maps(normal),_maps(rough)]
    if maps[0] is not None and green is None:
        from . import texture_maps
        green=texture_maps.green(np.asarray(maps[0]))["points"]
        if green is None:raise ValueError("This normal map does not say which way its green points. Say it: up (OpenGL) or down (DirectX)")
    folder.mkdir();rows=[];shown={}
    for m in ((None,) if control else ())+tuple(models):
        say(f"{m or 'lanczos'}…")
        try:
            with Held() as held:
                net=u.Model(m,scale,device=device) if m else None;limit=tiles.budget(net) if net else None
                if net:net.again()
                start=time.monotonic();big,facts=u.enlarge(image,kind=kind,scale=scale,edges=edges,model=net,limit=limit);seconds=time.monotonic()-start;peak=net.peak() if net else None
            back=texture_runs._reference(u,source,kind,scale,**({"model":net,"limit":limit} if net else {})) if kind in ("color","cutout") else None
            name=u.MODELS[m]["name"] if m else "Lanczos";made=np.asarray(big.convert("RGB"));big.save(folder/f"{m or 'lanczos'}.png");game={}
            if form!="png":
                if form in ("bc1","bc4","bc5") and big.mode=="RGBA" and np.asarray(big)[...,3].min()<255:raise ValueError(form+" would lose the alpha channel; use bc3 or bc7")
                at=folder/f"{m or 'lanczos'}.dds";wrote=dds.write(big,at,kind=kind,format=form);read=Image.fromarray(dds.decode(dds.read(at),0));after=np.asarray(read.convert("RGB"));game={"stored_as":form,"mipmaps":len(dds.read(at)["levels"]),"error_of_the_format":wrote["measured"].get("mean_error"),"unlike_after_the_format":looks.likeness(made,after)["unlike"]};big=read.convert(big.mode)
            rows.append({"method":m or "lanczos","name":name,"seconds":round(seconds,2),"device":net.about["device"] if net else "cpu","native_scale":net.about.get("native_scale") if net else None,"memory_bytes":held.most,"gpu_memory_bytes":peak,**({k:back[k] for k in ("mean_difference","ssim","unlike","detail")} if back else {}),"after_shrinking":facts.get("mean_difference_after_shrinking"),"defects":[x["defect"] for x in facts.get("defects") or defects.look(np.asarray(image),np.asarray(big),kind)],**game});shown[name]=big
        except (ValueError,tiles.OutOfMemory) as e:rows.append({"method":m or "lanczos","problem":(str(e) or type(e).__name__)[:200]})
        finally:net=limit=None
    if not shown:raise ValueError("No method worked: "+rows[0]["problem"])
    page(folder/"preview.html",shown,normal=maps[0],green=green,rough=maps[1],numbers={r["name"]:{"error":r.get("mean_difference"),**{k:r.get(k) for k in ("seconds","unlike","detail","defects")}} for r in rows if "name" in r})
    r={"schema_version":1,"kind":"texture-trial","engine":__version__,"class":kind,"scale":scale,"from":list(image.size),"card":next((x for x in [_card(device)] if x),None),"methods":rows,"scope":"mean_difference and ssim: fidelity; unlike and detail: kind of surface. Both from the texture made smaller, enlarged again and held against itself. No file name and no picture is in this report. What looks best is for the eyes, in preview.html"}
    (folder/"report.json").write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n");return {**r,"folder":str(folder)}
def _ready(root,d,path):
    """{name: picture} of the original and of every result of it that is here, newest first."""
    from PIL import Image
    from . import dds,texture_runs,texture_sets as sets
    from .artifacts import _inside
    from .textureforge import _read
    from .upscale import MODELS
    row=next((f for f in texture_runs.listed(root,d["id"],paths=[path])["files"]),None)
    if row is None:raise ValueError("This texture is not in the list")
    if sets._linked(Path(d["folder"]),path):raise ValueError("Links are not followed")
    out={"Original":_read(Path(d["folder"])/path)[0]}
    for x in row["results"]:
        p=_inside(root,f"runs/jobs/{x['job']}/out/files/{x['output']}")[1];m=x.get("model");name=(MODELS[m]["name"] if m in MODELS else m or "Cálculo, sem IA")+f" · {x['scale']}x"
        if len(out)>=MOST or not p.is_file() or is_link(p) or max(x["width"],x["height"])>MOST_SIDE:continue
        while name in out:name+=" ·"
        out[name]=Image.fromarray(dds.decode(dds.read(p),0)) if p.suffix==".dds" else Image.open(p).copy()
    if len(out)<2:raise ValueError("This texture has no result here yet, or none that the page can show")
    return out
def of_set(root,ident,path,results=False):
    """The page for one texture of the newest comparison of a folder, or with results: the original beside every result of it that is ready. With the normal map of the same material if the folder has one. It is kept in the project."""
    import numpy as np
    from PIL import Image
    from . import artifacts,texture_maps,texture_runs,texture_sets as sets
    from .artifacts import _inside
    from .texture_names import words
    from .textureforge import _read
    d=sets.load(root,ident);c={"methods":[],"textures":[]} if results else texture_runs.compared(root,ident);row={"results":{}} if results else next((t for t in c["textures"] if t["path"]==path),None)
    if row is None:raise ValueError("This texture is in no comparison of this folder")
    numbers={m["name"]:{"seconds":row["results"][m["name"]]["seconds"],"error":row["results"][m["name"]]["difference"],"unlike":m.get("unlike"),"detail":m.get("detail"),"defects":[]} for m in c["methods"] if m["name"] in row["results"]};pictures=_ready(root,d,path) if results else {}
    for name,x in list(row["results"].items())[:MOST]:
        p=_inside(root,f"runs/jobs/{x['job']}/out/files/{x['output']}")[1]
        if p.is_file() and not is_link(p):pictures[name]=Image.open(p).copy()
    if not pictures:raise ValueError("The pictures of this comparison are not there now")
    # The normal map of the same material: the same folder and the same words but for the last, or none.
    stem=lambda q:words(Path(q).name)[:-1] or words(Path(q).name);normal=green=None
    with sets.closing(sets._db(root,ident)) as db:near=[r["path"] for r in db.execute(f"SELECT path FROM files WHERE problem IS NULL AND {sets._KIND} IN ('normal','normal-xy') ORDER BY path") if Path(r["path"]).parent==Path(path).parent and stem(r["path"]) in (stem(path),words(Path(path).name))]
    if len(near)==1 and not sets._linked(Path(d["folder"]),near[0]):
        try:
            a=_read(Path(d["folder"])/near[0])[0].convert("RGB");green=texture_maps.green(np.asarray(a))["points"]
            if green and max(a.size)<=MOST_SIDE:normal=a
        except (ValueError,OSError,SyntaxError):pass  # the page is good without it
    place=_inside(root,"private/previews")[1];artifacts._make(root,place);return page(place/f"{ident}{'-resultados' if results else ''}.html",pictures,normal=normal,green=green,numbers=numbers or None,note=("A luz usa o mapa normal do mesmo material. " if normal else "")+"O zoom e a luz são iguais para todos. Arraste para girar, use a roda para o zoom e Shift com arrastar para mover a luz. As teclas de 1 a 9 mostram um método só."+("" if results else " A distância da aparência e o detalhe são a média de todas as texturas do teste."))
def _card(device):
    if device=="cpu":return None
    try:import torch
    except ImportError:return None
    return torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
