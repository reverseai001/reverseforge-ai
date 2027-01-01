"""How often the models that use a texture say what it shows: on public mods of Skyrim and Fallout 4, against the folder of the texture, which the game itself gives a meaning.

    python scripts/bench-texture-users.py MODS --out FILE       MODS: a folder with one folder for each mod, as scripts/bench-purpose.py authors wants them

The folder of the texture is only the truth here. What is counted is every texture of a model, its normal map too, so three files of one axe are three rows. Names of files stay out of the result."""
import argparse,json,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import texture_kinds as kinds,texture_users as users

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("mods",type=Path);p.add_argument("--out",type=Path,required=True);a=p.parse_args();pack=kinds.packs()["skyrim"];rows=[];mods=[];least=users.LEAST
    for mod in sorted(a.mods.iterdir()):
        used,n=users.users([mod],pack)
        if not n["models"]:continue
        mods.append({"mod":mod.name.replace("__","/"),**n,"textures":len(used)});users.LEAST=1
        for t,by in used.items():
            if v:=users.voice(by):rows.append((v[0],kinds.by_pack(pack,"x/"+t)[0].get("object",{}).get("value"),sum(bool(x) for x in by.values())))
        users.LEAST=least
    def of(f):x=[r for r in rows if f(r[2])];b=[r for r in x if r[1]];return {"answers":len(x),"the_folder_says_it_too":len(b),"the_same":sum(r[0]==r[1] for r in b),"only_the_models_say_it":len(x)-len(b)}
    r={"schema_version":1,"kind":"texture-users","mods":mods,"textures":sum(m["textures"] for m in mods),"one_model":of(lambda n:n==1),"two_or_more":of(lambda n:n>1),"wrong":dict(Counter(f"{x[0]}, not {x[1]}" for x in rows if x[1] and x[0]!=x[1])),"least_models_in_the_engine":least}
    a.out.write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(r,indent=1))
if __name__=="__main__":main()
