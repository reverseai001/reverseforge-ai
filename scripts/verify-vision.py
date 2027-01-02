"""The whole way of scripts/validar-visao.ps1 with a real model on a package that is made here: public pictures (scripts/vision-set.py), stored as the engine of FINAL FANTASY XII stores its own, under names that say nothing.

    python scripts/verify-vision.py make PICTURES OWN.vbf TRUTH.json     the package, and what its makers say is on the pictures
    python scripts/verify-vision.py label FOLDER TRUTH.json              fills rotular.csv, in place of a person
    python scripts/verify-vision.py check FOLDER                         what has to hold after both rounds

It tests that the parts work together. How right the answers are in a game is only known from its owner."""
import csv,hashlib,importlib.util,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/"tests")]
def make(pictures,to,truth):
    import io,tempfile
    import numpy as np
    from PIL import Image
    from reverseforge import assets,dds
    from tests.phyre_files import texture
    from tests.test_packs import vbf
    s=importlib.util.spec_from_file_location("vision_set",ROOT/"scripts"/"vision-set.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);rows=[r for r in json.loads(m.LIST.read_text(encoding="utf-8"))["rows"] if m.where(pictures,r).is_file()];files=[];said={}
    def stored(im):
        with tempfile.TemporaryDirectory() as t:p=Path(t)/"a.dds";dds.write(im,p,kind="color",format="bc3",header="legacy",mips=True);b=p.read_bytes()
        x=assets.dds(b);return texture("DXT5",x["width"],x["height"],x["mips"],b[128:])
    for i,r in enumerate(rows):
        h=hashlib.sha256(r["id"].encode()).hexdigest();p=f"gamedata/d3d11/artdata/shared/map/q{h[:3]}_{i:03}_{h[:16]}{h[16:32]}1f.dds.phyre";im=Image.open(m.where(pictures,r)).convert("RGBA").resize((128,128));files.append((p,stored(im)));said[p.removesuffix(".phyre")]={k:r[k] for k in ("stuff","fine","object") if k in r}
        if i%10==0:files.append((p.replace(f"_{h[:16]}",f"_n_{h[:16]}"),stored(Image.fromarray(np.full((64,64,4),(128,128,255,255),np.uint8)))))
    to.write_bytes(vbf(files));truth.write_text(json.dumps(said),encoding="utf-8");print(len(files),"textures")
def label(folder,truth):
    from reverseforge import texture_sample as s
    said=json.loads(truth.read_text(encoding="utf-8"));d=json.loads((folder/s.RECORD).read_text(encoding="utf-8"));by={r["number"]:r["path"].lower() for r in d["files"]};p=folder/s.TABLE;rows=list(csv.DictReader(p.read_text(encoding="utf-8-sig").splitlines(),delimiter=";"))
    for r in rows:
        n=by[int(r["numero"])];t=said.get(n);r["mapa"]="Diffuse" if t is not None else "Normal"
        for col,ask in (("material","stuff"),("submaterial","fine"),("objeto","object")):
            if t and t.get(ask):r[col]=s.SAY[col][t[ask]]
    with p.open("w",encoding="utf-8-sig",newline="") as f:w=csv.DictWriter(f,list(rows[0]),delimiter=";");w.writeheader();w.writerows(rows)
def check(folder):
    j=lambda n:json.loads((folder/n).read_text(encoding="utf-8"));a,b,c,v,t,f=(j(n) for n in ("2-antes.json","5-depois.json","12-inventario.json","4-olhar.json","8-ensinar.json","11-final.json"))
    ok={"every_picture_was_measured":b["looked_at_pixels"]==b["textures"],"nothing_was_known_from_names":a["measures"]["stuff"]["answered"]==0,"the_words_reach_further":any(x["carried_to"] for x in t["carried_to_pictures_that_look_the_same"].values()),"no_map_goes_to_a_color_model":not f["safety"]["and_are_no_color"],"the_sample_taught_nothing":not f["learned_from"],"no_model_said_which_map_it_is":not {"eye","alike","reader"}&set(c["measures"]["map"]["by"]),"models_answered_or_kept_silent":f["with_models_that_look"]["stuff"]["precision"]["of"]>0}
    print(json.dumps({"checks":ok,"materials":{"before":a["measures"]["stuff"]["answered"],"with_the_model":b["measures"]["stuff"]["answered"],"after_teaching":c["measures"]["stuff"]["answered"],"of":c["textures"]},"stuff":f["with_models_that_look"]["stuff"],"object":f["with_models_that_look"]["object"],"taught":t,"look":v["eyes"]},indent=1));return 0 if all(ok.values()) else 1
if __name__=="__main__":
    a=sys.argv[1:];p=[Path(x).resolve() for x in a[1:]];sys.exit({"make":make,"label":label,"check":check}[a[0]](*p) or 0)
