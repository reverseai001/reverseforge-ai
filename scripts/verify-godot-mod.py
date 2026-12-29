"""Real proof for mods of Godot games: an original game is exported with the real Godot and the real Godot Mod Loader, and the Studio puts a mod in, checks it and takes it out.

    python scripts/verify-godot-mod.py GODOT TEMPLATE LOADER [--sets 60]

GODOT is the editor of 4.5.1, TEMPLATE its linux_release.x86_64, LOADER the unpacked source of Godot Mod Loader 7.0.1. No game of others is used.
Then sets of random mods, good and broken, are started, and the answer of the loader is compared with reverseforge/godot.py."""
import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import artifacts,games,godot,modding,modinstall,modinventory,projects

GAME={"project.godot":'config_version=5\n[application]\nconfig/name="ReverseForge original game"\nrun/main_scene="res://main.tscn"\nconfig/features=PackedStringArray("4.5")\n[autoload]\nModLoaderStore="*res://addons/mod_loader/mod_loader_store.gd"\nModLoader="*res://addons/mod_loader/mod_loader.gd"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n',
    "main.tscn":'[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://main.gd" id="1"]\n[node name="Main" type="Node"]\nscript = ExtResource("1")\n',
    "score.gd":'extends RefCounted\nfunc points(hits: int) -> int:\n\treturn hits * 10\n',
    "main.gd":'extends Node\nfunc _ready() -> void:\n\tvar on := []\n\tfor mod in ModLoaderStore.mod_load_order:\n\t\tif mod.is_active and mod.is_loadable:\n\t\t\ton.append([mod.dir_name, mod.importance])\n\tvar off := []\n\tfor name in ModLoaderStore.mod_data:\n\t\tif not ModLoaderStore.mod_data[name].is_loadable:\n\t\t\toff.append(name)\n\tprint("RF " + JSON.stringify({"on": on, "off": off, "nodes": ModLoader.get_children().map(func(n): return str(n.name)), "score": load("res://score.gd").new().points(4)}))\n\tget_tree().quit()\n',
    "export_presets.cfg":'[preset.0]\nname="Linux"\nplatform="Linux"\nrunnable=true\nexport_filter="all_resources"\ninclude_filter=""\nexclude_filter=""\nexport_path=""\n[preset.0.options]\ncustom_template/release="%s"\nbinary_format/embed_pck=%s\nbinary_format/architecture="x86_64"\ntexture_format/s3tc_bptc=true\n'}
MAIN='extends Node\nfunc _init() -> void:\n\tModLoaderMod.install_script_extension("res://mods-unpacked/%s/extensions/score.gd")\n'
EXTENSION='extends "res://score.gd"\nfunc points(hits: int) -> int:\n\treturn super(hits) * 2\n'
def run(*a,cwd,home):
    # Its own home folder: the loader keeps the profile of the player there.
    env={k:v for k,v in os.environ.items() if k in ("PATH","LANG","TMPDIR")}|{"HOME":str(home),"XDG_DATA_HOME":str(home/"data"),"XDG_CONFIG_HOME":str(home/"config"),"XDG_CACHE_HOME":str(home/"cache")}
    r=subprocess.run([str(x) for x in a],cwd=cwd,env=env,capture_output=True,text=True,timeout=180,errors="replace");return r.stdout+r.stderr
def exported(base,editor,template,loader,embed):
    p=base/("inside" if embed else "beside");shutil.copytree(loader/"addons",p/"addons");home=base/"home"
    for n,t in GAME.items():(p/n).write_text(t%(template.as_posix(),"true" if embed else "false") if n=="export_presets.cfg" else t,encoding="utf-8",newline="\n")
    out=base/("game-inside" if embed else "game");out.mkdir();log=run(editor,"--headless","--path",p,"--import",cwd=p,home=home)+run(editor,"--headless","--path",p,"--export-release","Linux",out/"game.x86_64",cwd=p,home=home)
    if not (out/"game.x86_64").is_file():raise SystemExit("The export failed:\n"+log[-3000:])
    return out
def play(folder,home):
    home.mkdir(parents=True,exist_ok=True);log=run(folder/"game.x86_64","--headless",cwd=folder,home=home);said=re.search(r"^RF (\{.*\})$",log,re.M)
    if not said:raise SystemExit("The game did not answer:\n"+log[-3000:])
    return json.loads(said[1]),log
def pack(path,ident,m,*,main=True,folder=None,extra=()):
    at=f"mods-unpacked/{folder or ident}"
    with zipfile.ZipFile(path,"w") as z:
        z.writestr(at+"/manifest.json",m if isinstance(m,str) else json.dumps(m))
        if main:z.writestr(at+"/mod_main.gd","extends Node\n")
        for n,t in extra:z.writestr(f"{at}/{n}",t)
def said(name,**more):
    g={"authors":["x"],"compatible_mod_loader_version":["7.0.1"],"compatible_game_version":["0.0.0"],**{k:more.pop(k) for k in list(more) if k in ("optional_dependencies","incompatibilities","load_before","compatible_mod_loader_version")}}
    return {"name":name,"namespace":"tests","version_number":"1.0.0","website_url":"","description":"","dependencies":[],**more,"extra":{"godot":g}}
def some(rng,folder):
    """One random set: chains, circles, missing mods, load_before, and files that the loader refuses."""
    names=[f"mod_{c}" for c in "abcdefg"[:rng.randint(2,7)]];ids=[f"tests-{n}" for n in names]+["tests-absent"];folder.mkdir(parents=True)
    for n in names:
        me=f"tests-{n}";pick=lambda k:rng.sample([i for i in ids if i!=me],min(k,len(ids)-1));kind=rng.random();more={}
        if rng.random()<.5:more["dependencies"]=pick(rng.randint(1,2))
        if rng.random()<.3:more["optional_dependencies"]=pick(1)
        if rng.random()<.3:more["load_before"]=pick(1)
        if rng.random()<.15:more["incompatibilities"]=pick(1)
        m=said(n,**more);how={}
        if kind<.05:m["version_number"]="1.0"
        elif kind<.08:how["folder"]="tests-other_name"
        elif kind<.11:how["main"]=False
        elif kind<.14:m["dependencies"]=[me]
        elif kind<.17:m["dependencies"]=["no_hyphen"]
        elif kind<.19:m["name"]="ab"
        pack(folder/f"{rng.choice('xyz')}_{n}.zip",me,m,**how)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("godot",type=Path);p.add_argument("template",type=Path);p.add_argument("loader",type=Path);p.add_argument("--sets",type=int,default=60);p.add_argument("--seed",type=int,default=7);a=p.parse_args();editor,template,source=(x.resolve() for x in (a.godot,a.template,a.loader))
    with tempfile.TemporaryDirectory(prefix="rf-godot-") as td:
        t=Path(td);game,inside=[exported(t,editor,template,source,e) for e in (False,True)]
        for g in (game,inside):
            d=godot.package(g,"game.x86_64")[1];assert d["godot"]=="4.5.1" and any(n.startswith(godot.LOADER) for n in d["files"]),d
            r=godot.loader(g,"game.x86_64");assert r and r["starts"]==[],r
        print("PACKAGES_READ",len(d["files"]),"files, beside the program and inside it")
        clean=play(game,t/"h0")[0];assert clean["score"]==40 and clean["nodes"]==[],clean
        # The template of the Studio, as it is, and a mod that changes the game.
        modding.godot_mod_scaffold(t/"made","first_mod",authorized=True);root=t/"project";projects.init(root,"demo","Godot",authorized=True);starter,changes=t/"first_mod_0.1.0.zip",t/"double score 1.0.zip"
        with zipfile.ZipFile(starter,"w") as z:
            for f in sorted((t/"made/mods-unpacked").rglob("*")):
                if f.is_file():z.write(f,f.relative_to(t/"made").as_posix())
        pack(changes,"tests-double_score",said("double_score",dependencies=["local_author-first_mod"]),extra=[("extensions/score.gd",EXTENSION)])
        with zipfile.ZipFile(changes) as z:old={n:z.read(n) for n in z.namelist()}
        with zipfile.ZipFile(changes,"w") as z:
            for n,raw in old.items():z.writestr(n,MAIN%"tests-double_score" if n.endswith("mod_main.gd") else raw)
        before={f.name:f.read_bytes() for f in game.iterdir()};shelf=games.Games();ident=shelf.link(root,game,authorized=True)["id"];shelf.start(root,ident)
        while (w:=shelf.show(root,ident)["work"]) and w.get("phase")!="failed":time.sleep(.05)
        loaders=shelf.show(root,ident)["profile"]["loaders"];assert any(x.startswith("Godot Mod Loader") for x in loaders),loaders;done=[]
        for f in (changes,starter):
            shutil.copy(f,root/"inputs"/f.name);r=artifacts.add(root,"inputs/"+f.name,authorized=True,origin="Original test mod");plan=modinstall.plan(root,ident,r["id"]);assert plan["way"]=="godot" and [x["path"] for x in plan["rows"]]==[f"mods/{modinstall._own(f)}.zip"],plan
            done.append(modinstall.apply(root,ident,r["id"],plan["code"],authorized=True)["install"]);row=next(x for x in modinventory.starts(root,ident,authorized=True)["loaders"] if x["loader"]=="Godot Mod Loader");now,_=play(game,t/f"h{len(done)}")
            assert [x["name"] for x in row["starts"]]==now["nodes"]==[x[0] for x in now["on"]],(row,now);print("INSTALLED",f.name,"| the loader started",now["nodes"],"| points",now["score"])
        assert now["nodes"]==["local_author-first_mod","tests-double_score"] and now["score"]==80,now
        for i in reversed(done):modinstall.undo(root,i,authorized=True)
        assert {f.name:f.read_bytes() for f in game.iterdir()}==before and play(game,t/"h3")[0]==clean;print("REMOVED: every file of the game is as before, and the points are",clean["score"])
        rng=random.Random(a.seed);wrong=0;count=0;sets=[t/f"set{i}" for i in range(a.sets)]
        for s in sets:
            s.mkdir()
            for f in game.iterdir():os.link(f,s/f.name)
            some(rng,s/"mods")
        def one(s):
            real,log=play(s,s/"home");mine=godot.loader(s,"game.x86_64");return s,real,mine,log
        with ThreadPoolExecutor(4) as pool:
            for s,real,mine,log in pool.map(one,sets):
                on={x[0] for x in real["on"]};told={x["name"] for x in mine["starts"]};rank=dict(map(tuple,real["on"]));count+=len(list((s/"mods").iterdir()))
                order=[rank.get(x["name"],-1) for x in mine["starts"]]
                if on!=told or order!=sorted(order,reverse=True):wrong+=1;print("DIFFERENT",s.name,sorted(on),sorted(told),mine["stopped"]);print({f.name:json.loads(zipfile.ZipFile(f).read(next(n for n in zipfile.ZipFile(f).namelist() if n.endswith("manifest.json")))) for f in (s/"mods").iterdir()} if wrong==1 else "")
        print(f"{a.sets} random sets, {count} mods, {wrong} answers differ from the real loader")
        if wrong:raise SystemExit("GODOT_MODS_DIFFER")
        print("GODOT_MODS_OK")
if __name__=="__main__":main()
