"""Study: how Unreal Engine 5.0 to 5.2 tells where the levels of a texture lie, in numbers only. Which length and which place would move if a texture had another size?

    python scripts/study-unreal-levels.py OUT.json CONTAINER.utoc [CONTAINER.utoc ...]     REVERSEFORGE_OODLE: the library of ooz, for what is packed with Oodle

The public games of these versions are packed with Oodle, so this runs where ooz is. It writes places, sizes and marks, never pixels, names or other content."""
import json,re,struct,sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import inside,uesmall,uetex
def one(box):
    k=inside.PACKS["UTOC"](box);rows={r["path"]:r for r in k.rows};version=k.about["version"];head=[r for r in k.rows if k.ids[r["piece"]*12+11]==uesmall._kinds(version)["head"]];out={"container":box.name,"version":version,"list_form":uesmall._Header(b"".join(k.pieces(head[0]))).form if len(head)==1 else None,"textures":0};said=Counter();kinds={};no=Counter()
    for n,r in rows.items():
        if not n.endswith(".uasset") or "/T_" not in n and "Sprite" in n:continue
        try:b=b"".join(k.pieces(r))
        except ValueError as e:no[str(e)[:80]]+=1;continue
        if b"PF_" not in b:continue
        x=rows.get(n[:-7]+".ubulk");more=b"".join(k.pieces(x)) if x else b""
        try:t=uetex.find(b,len(more))
        except ValueError as e:no[str(e)[:80]]+=1;continue
        out["textures"]+=1;u=lambda at:struct.unpack_from("<I",b,at)[0];front=u(4);cooked=u(20);m=next(m for m in re.finditer(rb"PF_(\w{1,40})\0",b) if m.start()>=40 and m[1].decode()==t["format"] and u(m.start()-4)==len(m[0]));i,at=m.start(),m.end()+8;begin=at;lv=[];spent=0;tail=at
        for where,place,size,w,h in t["levels"]:
            first=tail;gap=place-first if where=="asset" else None
            if gap is None:gap=20 if struct.unpack_from("<II",b,first+4)==(size,size) else 4
            record=list(struct.unpack_from("<IIIq",b,first)) if gap==20 else [u(first)];tail=first+gap+(size if where=="asset" else 0)+12
            if gap==20:
                far=record[3];here=first+20
                for name,v in ({"its place in the file":here,"its place behind the front":here-front,"its place as it was cooked":here-front+cooked} if where=="asset" else {"its place in the .ubulk":spent,"that less the cooked file":spent-(len(b)-front+cooked),"that less the cooked file and its last mark":spent-(len(b)-front+cooked-4),"that less this file":spent-len(b)}).items():
                    if far==v:said[f"{where}, marks {record[0]:#x}: {name}"]+=1;break
                else:said[f"{where}, marks {record[0]:#x}: {name_off(far,here,spent,len(b),front,cooked)}"]+=1
            else:said[f"{where}: a number, {record[0]==len(lv)}"]+=1
            lv.append([where,first,gap,size,w,h,record]);spent+=size if where=="bulk" else 0
        key=(t["format"],bool(more),len(lv))
        if key not in kinds and len(kinds)<14:
            off=struct.unpack_from("<7i",b,24);e=off[2] if 0<off[2]<front-72 else 0;kinds[key]={"format":t["format"],"size":[t["width"],t["height"]],"asset":len(b),"bulk":len(more),"summary":list(struct.unpack_from("<16I",b)),"object":[*struct.unpack_from("<qq",b,e)] if e else None,"before":list(struct.unpack_from("<10i",b,i-44)),"name_at":i,"levels_begin":begin,"levels_end":tail,"behind":b[tail:tail+32].hex(),"levels":lv}
        # a number in front of the name that tells where the texture ends: from the start of the file, as it was cooked, or from its own place
        hits=[f"{back} before the name, {length} bytes, {what}, {extra} behind the last level" for back in range(20,61,4) for form,length in (("<q",8),("<i",4)) for v in struct.unpack_from(form,b,i-back) for what,base in (("in the file",0),("behind the front",front),("as cooked",front-cooked),("from its own place",i-back)) for extra in range(0,13,4) if v==tail+extra-base and (length==8 or v)]
        said["the end is told: "+("; ".join(h for h in hits if " 8 bytes" in h) or "; ".join(hits) or "nowhere")]+=1
    out["said"]=said.most_common(40);out["refused"]=no.most_common(8);out["examples"]=list(kinds.values());return out
def name_off(far,here,spent,long,front,cooked):return f"off by {far-here} from the place, {far-spent} from the .ubulk, file {long}, front {front}, cooked {cooked}"
if __name__=="__main__":
    end=[one(Path(p).resolve()) for p in sys.argv[2:]];Path(sys.argv[1]).write_text(json.dumps(end,indent=1)+"\n",encoding="utf-8",newline="\n")
    for x in end:print(json.dumps({k:v for k,v in x.items() if k!="examples"},indent=1))
