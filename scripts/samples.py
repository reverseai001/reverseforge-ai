"""Packages that others made and published with a licence: fetch them, and hold our readers against independent evidence.

    python scripts/samples.py get FOLDER [--only TEXT]
    python scripts/samples.py check FOLDER [--repak PROGRAM] [--retoc PROGRAM] [--wolvenkit "dotnet WolvenKit.CLI.dll"] [--out RESULT.json]

benchmarks/samples.json holds the address, the licence and the SHA-256 of each file. The files stay in FOLDER, which must not be in the repository.
What counts as evidence: the content that the maker of a sample published beside it, the maker's own list of what a package holds, the same content in two packages that
were made differently, and what a program of others says about the same file. A file that only our reader opened is named as such.
The programs of others are only asked for lists and for content that is not packed with Oodle: for Oodle they would fetch a library of others.
With ooz installed (REVERSEFORGE_OODLE, see reverseforge/oodle.py) our own readers open that content too, and it is held against the same content stored plain."""
import argparse,hashlib,json,os,random,re,shlex,subprocess,sys,tempfile,time,urllib.parse,urllib.request,zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import assets,inside,redarchive
LIST=json.loads((ROOT/"benchmarks"/"samples.json").read_text(encoding="utf-8"));PACKAGE=(".pak",".utoc",".archive",".bsa",".ba2")
def each():
    for s in LIST["sources"]:
        for f in s["files"]:
            name=f[0];tag=None
            if name.startswith("release:"):tag,name=name[8:].split("/",1)
            q=urllib.parse.quote(name);base=s["repo"]
            url=f"https://github.com/{base}/releases/download/{tag}/{q}" if tag else f"https://media.githubusercontent.com/media/{base}/{s['ref']}/{q}" if "lfs" in f[3:] else f"https://raw.githubusercontent.com/{base}/{s['ref']}/{q}"
            yield {"repo":base,"path":base.replace("/","__")+"/"+name,"url":url,"size":f[1],"sha256":f[2]}
def tree(s,folder):
    """The hashes that Git keeps of the loose files of a repository, for the makers who publish what they packed."""
    p=folder/"trees"/(s["repo"].replace("/","__")+".json")
    if p.is_file():return
    p.parent.mkdir(exist_ok=True);q=urllib.request.Request(f"https://api.github.com/repos/{s['repo']}/git/trees/{s['ref']}?recursive=1",headers={"Accept":"application/vnd.github+json",**({"Authorization":"Bearer "+t} if (t:=os.environ.get("GITHUB_TOKEN")) else {})})
    with urllib.request.urlopen(q,timeout=60) as r:p.write_text(json.dumps({x["sha"]:x["path"] for x in json.load(r)["tree"] if x["type"]=="blob"}),encoding="utf-8")
def blob(pack,row,size):
    """(hash that Git would give to this content, the same with the line ends of Linux)."""
    b=b"".join(pack.pieces(row));h=lambda b:hashlib.sha1(b"blob %d\0"%len(b)+b,usedforsecurity=False).hexdigest();return h(b),h(b.replace(b"\r\n",b"\n"))
def digest(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        while b:=f.read(1<<20):h.update(b)
    return h.hexdigest()
def get(folder,only):
    def one(x):
        p=folder/x["path"]
        if p.is_file() and p.stat().st_size==x["size"] and digest(p)==x["sha256"]:return None
        p.parent.mkdir(parents=True,exist_ok=True);h=hashlib.sha256();n=0;t=p.with_name(p.name+".part")
        with urllib.request.urlopen(x["url"],timeout=90) as r,t.open("wb") as f:
            while (b:=r.read(1<<20)) and n<=x["size"]:f.write(b);h.update(b);n+=len(b)
        if (n,h.hexdigest())!=(x["size"],x["sha256"]):t.unlink();return x["path"]+": not the bytes that the list names"
        t.replace(p)
        if p.suffix==".zip":
            with zipfile.ZipFile(p) as z:
                for i in z.infolist():
                    leaf=re.sub(r"[^\w.-]+","_",i.filename.replace("\\","/").rsplit("/",1)[-1])
                    if leaf.lower().endswith(PACKAGE):(q:=p.with_suffix("")/leaf).parent.mkdir(exist_ok=True);q.write_bytes(z.read(i))
    with ThreadPoolExecutor(8) as pool:bad=[r for r in pool.map(one,[x for x in each() if only in x["path"]]) if r]
    for s in LIST["sources"]:
        if only in s["repo"] and any(re.search(r"\.(bsa|ba2|zip)$",f[0]) for f in s["files"]):tree(s,folder)
    print("\n".join(bad) or "all files are there and agree with their SHA-256");return bool(bad)
def told(cmd,**k):
    r=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=120,**k);return r.returncode,r.stdout,r.stderr
def look(p):return inside.packed(p,inside.pack_kind(p),most=10**6,hashed=2**31)
def pixels(p):
    """The part of a .dds behind its header, which every tool writes a little differently."""
    b=p.read_bytes();return b[148 if b[84:88]==b"DX10" else 128:]
def check(folder,a):
    rows=[];add=lambda **r:rows.append(r);found=[p for p in sorted(folder.rglob("*")) if p.suffix.lower() in PACKAGE];short=lambda p:p.relative_to(folder).as_posix();seen={}
    for p in found:
        t=time.monotonic();r={"file":short(p),"bytes":p.stat().st_size}
        try:
            d=seen[r["file"]]=look(p);about=d["about"];r|={"status":"read","format":d["kind"],"version":about.get("version"),"files":d["count"],"with_content":sum(x["sha256"] is not None for x in d["files"]),"compressions":about.get("compressions"),"index_agrees":d["header_agrees"],"damaged":d["damaged"],"evidence":[]}
        except ValueError as e:r|={"status":"refused","why":str(e)[:90]}
        add(**r,seconds=round(time.monotonic()-t,3))
    by={r["file"]:r for r in rows};note=lambda n,kind,ok,of,**k:by[n]["evidence"].append({"kind":kind,"agree":ok,"of":of,**k})
    # 1. The tests of bsa-rs publish the content beside the archive.
    for n,d in seen.items():
        if not n.startswith("Ryan"):continue
        near={q.name.lower():q for q in (folder/n).parent.rglob("*") if q.suffix.lower() not in PACKAGE};ok=of=0
        for x in d["files"]:
            q=near.get(x["path"].rsplit("/",1)[-1].lower())
            if not q or not x["sha256"]:continue
            of+=1
            if q.suffix.lower()==".txt":ok+=x["sha256"] in (digest(q),hashlib.sha256(q.read_bytes().replace(b"\n",b"\r\n")).hexdigest())  # Git may have changed the line ends
            elif q.suffix.lower()!=".dds":ok+=x["sha256"]==digest(q)
            else:
                with tempfile.TemporaryDirectory() as t:inside.take(folder/n,x["path"],Path(t),authorized=True);ok+=pixels(next(Path(t).iterdir()))==pixels(q)
        if of:note(n,"content published by the maker",ok,of)
    # Makers of mods often publish the loose files too: Git's own hash of each is in the tree of the repository.
    for n,d in seen.items():
        t=folder/"trees"/(n.split("/")[0]+".json")
        if n.startswith("Ryan") or not n.endswith((".bsa",".ba2")) or not t.is_file():continue
        loose=json.loads(t.read_text(encoding="utf-8"));leaves={x.rsplit("/",1)[-1].lower() for x in loose.values()};pack=inside.PACKS[d["kind"].upper()](folder/n);mine=[x for x in pack.rows if not x["problem"] and "front" not in x or x.get("front")==b""];there=[x for x in mine if x["path"].replace("\\","/").rsplit("/",1)[-1].lower() in leaves]
        if there:note(n,"loose files in the repository of the maker, by the hash of Git",sum(any(h in loose for h in blob(pack,x,x["size"])) for x in there),len(there),in_the_package=len(pack.rows))
    # A piece without a name is known by its number, which holds the number of the container: two containers never share it.
    named=lambda k:not k.startswith("(no name)/")
    # 2. The same content, stored plain and packed, and the maker's list of what is inside.
    for n in seen:
        for how in ("Zlib","Oodle","OodlePartitioned"):
            o=re.sub(rf"(?<=[-/]){how}(?=[-/.])","Uncompressed",n)
            if o!=n and o in seen:
                A,B=({x["path"]:x for x in seen[k]["files"]} for k in (n,o));both=[k for k in A if A[k]["sha256"]];note(n,"names and sizes of a package made another way",sum(k in B and B[k]["size"]==A[k]["size"] for k in A if named(k)),sum(map(named,B)))
                if both:note(n,"content of a package made another way",sum(B.get(k,{}).get("sha256")==A[k]["sha256"] for k in both if named(k)),sum(map(named,B)))
        if "/Fixtures/UE" in n and "Minimal" in n and n.endswith(".utoc"):
            m=json.loads((folder/re.match(r".*?/UE\d_\d/",n)[0]/"manifest.json").read_text(encoding="utf-8"));mount=seen[n]["about"]["mount"].removeprefix("../../../");have={mount+x["path"] for x in seen[n]["files"]};want=set(m["testContainerBulkPaths"])|{("Engine/Content/" if x.startswith("/Engine/") else "CUE4ParseFixtures/Content/")+x.split("/",2)[2] for x in m["testContainerPackages"]}
            note(n,"list published by the maker",sum(h in want or h.rsplit(".",1)[0] in want for h in have),len(want))
            # What each asset is: class, and format, size and levels of each texture.
            if by[n]["compressions"]!=["Oodle"] or by[n]["with_content"]:
                got={x["path"].rsplit("/",1)[-1].rsplit(".",1)[0]:x for x in assets.survey(folder/n,shared=(folder/n).parent.parent/"global.utoc")["rows"]};v=m["variants"][n.split("/IoStore/")[1].split("/")[0]];leaf=lambda x:x["asset"].rsplit("/",1)[-1].split(".")[0]
                note(n,"class of each asset, as the maker lists it",sum(got.get(leaf(x),{}).get("class")==x["class"] for x in v["assets"]),len(v["assets"]))
                note(n,"format, size and levels of each texture, as the maker lists them",sum(tuple(got.get(leaf(x),{}).get(k) for k in ("format","width","height","mips"))==(x["pixelFormatEnum"][3:],x["width"],x["height"],x["mipCount"]) for x in v["textures"]),len(v["textures"]))
    # 3. Programs of others.
    for n,d in seen.items():
        p=str(folder/n);have={x["path"]:x for x in d["files"]};version=d["about"].get("version")
        if a.repak and n.endswith(".pak") and version<=11:
            c,o,_=told([a.repak,"list",p])
            if not c:theirs=[x for x in o.splitlines() if x];note(n,"repak lists the same paths",len(set(theirs)&set(have)),max(len(theirs),len(have)))
            some=[k for k,x in have.items() if x["sha256"] and x["size"]];some=random.Random(1).sample(some,min(40,len(some)));ok=0
            for k in some:r=subprocess.run([a.repak,"get",p,k],capture_output=True,timeout=60);ok+=hashlib.sha256(r.stdout).hexdigest()==have[k]["sha256"]
            note(n,"repak gives the same content",ok,len(some))
        if a.retoc and n.endswith(".utoc"):
            c,o,_=told([a.retoc,"list","--path","--size",p])
            if c:note(n,"retoc cannot read it",0,0);continue
            theirs=set()
            for line in o.splitlines():
                m=re.match(r"\s*\S+\s+([0-9a-f]{24})\s+\S+\s+(\d+)\s*(.*)$",line)
                if m:theirs.add((None if m[3].strip() in ("-","") else m[3].strip(),int(m[2])))
            by[n]["retoc_lines"]=len(o.splitlines());note(n,"retoc lists the same paths and sizes",sum((None if k.startswith("(no name)") else d["about"]["mount"]+k,x["size"]) in theirs for k,x in have.items()),len(have))
        if a.wolvenkit and n.endswith(".archive"):
            c,o,_=told([*shlex.split(a.wolvenkit),"archiveinfo",p,"--list"]);by[n]["wolvenkit"]=o[-300:] if c else None
            # It knows many names of the game by itself. A name counts when its hash, made here, is the one in the archive.
            theirs=[x.strip() for x in o.splitlines() if x.strip() and not x.startswith("[")];own={k.casefold() for k in have}
            note(n,"WolvenKit lists the same files",sum(k.replace("\\","/").casefold() in own or f"(no name)/{redarchive.key(k):016x}" in own or bool((m:=re.match(r"(\d{8,20})(\.\w+)?$",k)) and f"(no name)/{int(m[1]):016x}" in own) for k in theirs),max(len(own),len(theirs)))
    # 4. Damaged copies: a list or a plain refusal, never another error, and never a content that the whole file does not have under that name.
    r=random.Random(7);hits=0;tried=0;refused=0;slow=0;wrong=[]
    with tempfile.TemporaryDirectory() as t:
        for n in sorted(seen):
            size=(folder/n).stat().st_size
            if size>1_500_000:continue
            whole=(folder/n).read_bytes();good={x["sha256"] for x in seen[n]["files"]}
            for i in range(a.damage):
                b=bytearray(whole)
                if i%4==0:b=b[:r.randrange(len(b))]
                else:
                    for _ in range(r.randrange(1,4)):b[r.choice((r.randrange(min(4096,len(b))),len(b)-1-r.randrange(min(4096,len(b)))))]=r.randrange(256)
                q=Path(t)/("x"+Path(n).suffix);q.write_bytes(b);s=time.monotonic();tried+=1
                try:hits+=any(x["sha256"] and x["sha256"] not in good for x in look(q)["files"])
                except ValueError:refused+=1
                except Exception as e:wrong.append(f"{n}: {type(e).__name__}: {e}"[:200])
                slow=max(slow,time.monotonic()-s)
    # Formats without a checksum cannot tell a changed byte of plain content: that is counted, not hidden.
    end={"tried":tried,"refused":refused,"listed_with_other_content":hits,"slowest_seconds":round(slow,3),"other_errors":wrong}
    out={"schema_version":1,"kind":"samples","measured":time.strftime("%Y-%m-%d"),"samples":rows,"damaged_copies":end}
    if a.out:a.out.write_text(json.dumps(out,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    for x in rows:
        if x["status"]!="read" or not x["evidence"] or any(e["agree"]!=e["of"] for e in x["evidence"]):print(x["file"][-80:],x["status"],x.get("why",""),x.get("evidence"),x.get("wolvenkit") or "")
    print(len(rows),"packages,",sum(x["status"]=="read" for x in rows),"read,",sum(bool(x.get("evidence")) for x in rows),"with evidence of others;",end)
    return bool(wrong)
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("what",choices=("get","check"));a.add_argument("folder",type=Path);a.add_argument("--only",default="");a.add_argument("--repak");a.add_argument("--retoc");a.add_argument("--wolvenkit");a.add_argument("--damage",type=int,default=20);a.add_argument("--out",type=Path);a=a.parse_args()
    if ROOT in a.folder.resolve().parents:raise SystemExit("Choose a folder outside the repository")
    a.folder.mkdir(parents=True,exist_ok=True);raise SystemExit(get(a.folder,a.only) if a.what=="get" else check(a.folder,a))
if __name__=="__main__":main()
