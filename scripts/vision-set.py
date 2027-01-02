"""Public textures with the answer of their makers, for learning, for setting limits and for measuring. Three sources that have nobody in common:

    ambientCG (CC0-1.0)        learn       its materials with a category
    Poly Haven (CC0-1.0)       calibrate and evaluate, never both for one name
    0 A.D. (CC-BY-SA 3.0, Wildfire Games, https://www.wildfiregames.com)   a real game: terrain by its names, things by their folders

    python scripts/vision-set.py choose         asks the three sites and writes benchmarks/vision-set.json. Only for a new list
    python scripts/vision-set.py get FOLDER     the pictures of the list, each held against its SHA-256 and kept with 512 pixels at most

The pictures stay in FOLDER, which must not be in the repository. Names and folders are the answers, so no recognizer may read them."""
import argparse,hashlib,io,json,re,struct,sys,urllib.error,urllib.request,zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];LIST=ROOT/"benchmarks"/"vision-set.json";SIDE=512
# category of ambientCG -> material, finer material
ACG={"Tiles":"stone tiles","Paving Stones":"stone paving","Tactile Paving":"stone paving","Bricks":"stone brick","Painted Bricks":"stone brick","Rock":"stone rock","Rocks":"stone rock","Concrete":"stone concrete","Asphalt":"stone asphalt","Road":"stone asphalt","Gravel":"stone gravel","Roofing Tiles":"stone rooftiles","Marble":"stone marble","Onyx":"stone marble","Granite":"stone marble","Travertine":"stone marble","Terrazzo":"stone terrazzo","Plaster":"stone plaster","Painted Plaster":"stone plaster",
    "Wood":"wood grain","Chipboard":"wood grain","Wood Floor":"wood planks","Planks":"wood planks","Wood Siding":"wood planks","Painted Wood":"wood","Bark":"wood bark","Wicker":"wood wicker","Bamboo":"wood",
    "Metal":"metal plain","Sheet Metal":"metal plain","Painted Metal":"metal painted","Diamond Plate":"metal plates","Metal Plates":"metal plates","Metal Walkway":"metal plates","Corrugated Steel":"metal corrugated","Rust":"metal rust","Chainmail":"metal",
    "Fabric":"fabric cloth","Carpet":"fabric carpet","Leather":"leather","Grass":"plant grass","Moss":"plant moss","Scattered Leaves":"plant leaves","Snow":"other snow","Ice":"other snow","Clay":"earth","Plastic":"other plastic","Rubber":"other plastic","Cardboard":"other paper","Paper":"other paper"}
GROUND={"sand":"sand","grass":"plant grass","moss":"plant moss","leaves":"plant leaves","snow":"other snow","dirt":"earth soil","soil":"earth soil","mud":"earth mud"}
POLY={"Brick & Block/Clay Brick":"stone brick","Brick & Block/Concrete Block & Paver":"stone","Brick & Block/Stone Block & Paver":"stone","Concrete/Cast Walls & Floors":"stone concrete","Concrete/Plaster & Stucco":"stone plaster","Stone/Walls & Rubble":"stone","Stone/Slabs & Tiles":"stone tiles","Stone/Rock & Cliffs":"stone rock","Stone/Cobblestone & Paving":"stone paving","Ground & Terrain/Gravel & Pebbles":"stone gravel","Asphalt & Bitumen/Asphalt":"stone asphalt","Asphalt & Bitumen/Roads":"stone asphalt","Ceramic/Terracotta":"stone","Ceramic/Glazed Tiles":"stone tiles","Ceramic/Quarry & Unglazed":"stone tiles","Ceramic/Terrazzo & Mosaic":"stone terrazzo",
    "Wood/Boards & Planks":"wood planks","Wood/Veneer":"wood grain","Wood/Bark":"wood bark","Wood/Engineered Wood":"wood grain","Ground & Terrain/Soil & Mud":"earth","Ground & Terrain/Sand":"sand","Ground & Terrain/Snow":"other snow","Ground & Terrain/Grass & Vegetation":"plant grass",
    "Metal/Sheet & Corrugated":"metal","Metal/Cladding & Shutters":"metal","Metal/Plate & Grating":"metal plates","Textiles & Leather/Woven":"fabric cloth","Textiles & Leather/Knit":"fabric knit","Textiles & Leather/Denim":"fabric cloth","Textiles & Leather/Sackcloth":"fabric cloth","Textiles & Leather/Patterned & Jacquard":"fabric cloth","Textiles & Leather/Pile & Velvet":"fabric","Textiles & Leather/Carpet & Matting":"fabric carpet","Textiles & Leather/Technical":"fabric cloth","Textiles & Leather/Leather":"leather","Plastic & Rubber/Rubber":"other plastic","Plastic & Rubber/Plastic":"other plastic","Plastic & Rubber/Foam":"other plastic"}
# names of terrain in 0 A.D.; a name with two different answers is left out
TERRAIN={"grass":"plant grass","forestfloor":None,"forrestfloor":None,"plants":None,"flora":None,"shrubs":None,"scrub":None,"farmland":None,"cliff":"stone rock","rocks":"stone rock","rock":"stone rock","mountain":"stone rock","paving":"stone paving","tile":"stone tiles","citytile":"stone tiles","sand":"sand","dunes":"sand","dirt":"earth soil","mud":"earth mud","snow":"other snow","ice":"other snow","gravel":"stone gravel","pebbles":"stone gravel","road":None,"wood":"wood planks","clay":"earth"}
PLACES=(("terrain/types/","ground",300),("skins/structural/","architecture",120),("skins/props/shield/","weapons",120),("skins/props/helmet/","clothes",60),("skins/props/armor/","clothes",24),("skins/skeletal/","clothes",120),("skins/props/head/","skin",120),("skins/gaia/","vegetation",120),("skies/","sky",80),("ui/session/portraits/","interface",120))
NO_GROUND=re.compile(r"_(norm|spec|ao|normal|specular)\w*\.|/ao/|trireme|bireme|ballista|catapult|ship|test|blue|neon|grid|gray\.|metal_|stone_|slab|decal")
def ask(url,start=None,stop=None,most=64<<20):
    h={"User-Agent":"texture-benchmark"}
    if start is not None:h["Range"]=f"bytes={start}-{stop}" if start>=0 else f"bytes={start}"
    with urllib.request.urlopen(urllib.request.Request(url,headers=h),timeout=90) as r:
        if start is not None and r.status!=206:raise ValueError("this site no longer gives parts of a file")
        b=r.read(most+1)
        if len(b)>most:raise ValueError("too large")
        return b,r.headers
class Far(io.RawIOBase):
    """A file on a site, read in parts, so that of an archive with six maps only one is fetched."""
    def __init__(self,url):
        self.url=url;self.tail,h=ask(url,-65536);self.size=int(h["Content-Range"].rpartition("/")[2]);self.at=0
    def seekable(self):return True
    def readable(self):return True
    def tell(self):return self.at
    def seek(self,n,how=0):self.at=n if how==0 else self.at+n if how==1 else self.size+n;return self.at
    def read(self,n=-1):
        n=self.size-self.at if n<0 else min(n,self.size-self.at);a=self.at;first=self.size-len(self.tail)
        if n<=0:return b""
        b=self.tail[a-first:a-first+n] if a>=first else ask(self.url,a,a+n-1)[0];self.at+=len(b);return b
def color_of(url):
    f=Far(url)
    with zipfile.ZipFile(f) as z:
        i=next(i for i in z.infolist() if i.filename.endswith("_Color.jpg"))
        if i.file_size>64<<20:raise ValueError("too large")
        b,_=ask(url,i.header_offset,min(f.size-1,i.header_offset+30+len(i.filename)+1024+i.compress_size));n,m=struct.unpack_from("<HH",b,26);raw=b[30+n+m:30+n+m+i.compress_size]
    import zlib
    out=raw if i.compress_type==0 else zlib.decompress(raw,-15)
    if zlib.crc32(out)!=i.CRC:raise ValueError("damaged")
    return out
def kind(t):a=(t or "").split();return {"stuff":a[0],**({"fine":a[1]} if len(a)>1 else {})} if a else {}
def split(name,share=40):return "calibrate" if int(hashlib.sha256(name.encode()).hexdigest()[:8],16)%100<share else "evaluate"
def even(v,n):n=min(n,len(v));return [v[i*len(v)//n] for i in range(n)]
def choose(most):
    rows=[];at=0;by={}
    while True:
        d=json.loads(ask(f"https://ambientcg.com/api/v2/full_json?type=Material&limit=250&offset={at}&sort=Alphabet&include=tagData,displayData")[0])["foundAssets"]
        if not d:break
        at+=len(d)
        for x in d:
            t=ACG.get(x["displayCategory"])
            if x["displayCategory"]=="Ground":v={GROUND[w] for w in x["tags"] if w in GROUND};t=v.pop() if len(v)==1 else None
            if t:by.setdefault(t,{}).setdefault(re.sub(r"[A-Z]$","",x["assetId"]),[]).append(x["assetId"])
    for t,g in sorted(by.items()):
        for name in even(sorted(g),most):rows.append({"id":g[name][0],"from":"ambientcg","use":"learn",**kind(t),"zip":f"https://ambientcg.com/get?file={g[name][0]}_1K-JPG.zip"})
    for i,x in sorted(json.loads(ask("https://api.polyhaven.com/assets?t=textures")[0]).items()):
        if t:=POLY.get("/".join((x.get("category") or "").split("/")[:2])):rows.append({"id":i,"from":"polyhaven","use":split(re.sub(r"[_\d]+$","",i)),**kind("stone rooftiles" if t.startswith("stone") and "roofing" in x["categories"] else t),"url":f"https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{i}/{i}_diff_1k.jpg"})
    g=lambda p:json.loads(ask("https://api.github.com/repos/0ad/0ad/"+p)[0]);rev=g("commits/HEAD")["sha"];tree=g(f"git/trees/{rev}:binaries/data/mods/public/art/textures?recursive=1")["tree"]
    for place,obj,n in PLACES:
        v=[x for x in tree if x["type"]=="blob" and x["path"].startswith(place) and x["size"]<4_000_000 and x["size"]>1500 and x["path"].endswith((".png",".dds")) and not NO_GROUND.search(x["path"][len(place):])];seen=set();w=[]
        for x in sorted(v,key=lambda x:x["path"]):
            k=re.sub(r"\.\w+$","",x["path"])
            if k not in seen:seen.add(k);w.append(x)
        for x in even(w,n):
            r={"id":re.sub(r"\.\w+$","",x["path"]),"from":"0ad","use":"game","object":obj,"url":f"https://raw.githubusercontent.com/0ad/0ad/{rev}/binaries/data/mods/public/art/textures/"+urllib.request.quote(x["path"])}
            if obj=="clothes" and "animal" in x["path"]:r["object"]="creatures"
            if obj=="ground":
                t={TERRAIN[a] for a in re.split(r"[\W_\d]+",x["path"].rsplit("/",1)[1].lower()) if a in TERRAIN}
                if len(t)==1 and (t:=t.pop()):r|=kind(t)
            if obj in ("skin","sky","interface"):r["no_surface"]=True  # a material word for it is wrong
            rows.append(r)
    if LIST.is_file():
        old={(r["from"],r["id"]):r for r in json.loads(LIST.read_text(encoding="utf-8"))["rows"]}
        for r in rows:r.update({k:x[k] for x in [old.get((r["from"],r["id"]),{})] for k in ("url","sha256") if k in x})
    LIST.write_text(json.dumps({"schema_version":1,"kind":"vision-set","licences":{"ambientcg":"CC0-1.0","polyhaven":"CC0-1.0","0ad":"CC-BY-SA-3.0, Wildfire Games"},"rows":rows},separators=(",",":"),ensure_ascii=False).replace('{"id"','\n{"id"')+"\n",encoding="utf-8",newline="\n");print(len(rows))
def part(rows,each,uses=("evaluate","game")):
    """The same few of each answer, for what is too slow for all: only pictures that measure, if nothing else is said."""
    by={}
    for r in rows:
        if r["use"] in uses:by.setdefault((r["use"],r.get("object") or r.get("stuff")),[]).append(r)
    return [r for k in sorted(by,key=str) for r in even(sorted(by[k],key=lambda r:hashlib.sha256(r["id"].encode()).digest()),each)]
def where(folder,r):return folder/r["from"]/(re.sub(r"[^\w-]","_",r["id"])+".png")
def get(folder,learn,only,each=0,uses=("evaluate","game")):
    from PIL import Image
    d=json.loads(LIST.read_text(encoding="utf-8"));shut=set();bad=[]
    def one(r):
        to=where(folder,r)
        if to.is_file() and r.get("sha256") or only and r["from"] not in only:return
        if r["from"] in shut:bad.append(f"{r['from']} {r['id']}: not asked for, because the site wants a pause");return
        try:
            try:b=color_of(r["zip"]) if "zip" in r else ask(r["url"])[0]
            except urllib.error.HTTPError as e:
                if e.code!=404 or r["from"]!="polyhaven" or not learn:raise
                r["url"]=json.loads(ask(f"https://api.polyhaven.com/files/{r['id']}")[0])["Diffuse"]["1k"]["jpg"]["url"];b=ask(r["url"])[0]
            sha=hashlib.sha256(b).hexdigest()
            if not learn and sha!=r.get("sha256"):bad.append(f"{r['from']} {r['id']}: other bytes than the list names");return
            im=Image.open(io.BytesIO(b));im=im.convert("RGBA" if "A" in im.getbands() else "RGB");im.thumbnail((SIDE,SIDE),Image.Resampling.BOX)
        except Exception as e:
            if isinstance(e,urllib.error.HTTPError) and e.code in (429,503,508):shut.add(r["from"])
            bad.append(f"{r['from']} {r['id']}: {e!r}"[:200]);return
        to.parent.mkdir(parents=True,exist_ok=True);im.save(to);r["sha256"]=sha
    with ThreadPoolExecutor(4) as p:list(p.map(one,part(d["rows"],each,uses) if each else d["rows"]))
    if learn:
        d["rows"]=[r for r in d["rows"] if r.get("sha256") or only and r["from"] not in only];LIST.write_text(json.dumps(d,separators=(",",":"),ensure_ascii=False).replace('{"id"','\n{"id"')+"\n",encoding="utf-8",newline="\n")
    print("\n".join(bad) or "all pictures are there");return bool(bad)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("do",choices=("choose","get"));a.add_argument("where",type=Path,nargs="?");a.add_argument("--most",type=int,default=45,help="of each finer material for learning");a.add_argument("--only",nargs="*");a.add_argument("--each",type=int,default=0,help="get: only so many of each answer, of the pictures that measure");a.add_argument("--use",nargs="+",default=["evaluate","game"],help="get --each: of these parts of the list");a.add_argument("--learn",action="store_true",help="Write the hashes of what is fetched into the list")
    x=a.parse_args();sys.exit(choose(x.most) if x.do=="choose" else get(x.where,x.learn and not x.each,x.only,x.each,x.use))
