"""A package of a game opened by a program of others that the person has, beside our own reading: the same files, and the same content?

repak reads PAK, retoc UTOC, and bsatool, of OpenMW, BSA. Neither comes with ReverseForge, and none is fetched here. Each one gets a fixed question: the list,
and a few files. A difference is told with both sides and decides nothing: it says that one of the two is wrong, not which one."""
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path
from . import inside
from .evidence import is_link
from .largefiles import MIB,stream_hash
from .studies import plain

PROGRAMS={"PAK":"repak","BSA":"bsatool","UTOC":"retoc"};MOST=20;MOST_TOLD=50;MOST_LIST=256*MIB
SCOPE="Another program opened the package too. That both agree is a good sign and no proof: only the running game shows what it accepts."

def _run(argv,to,seconds):
    """The end of a program that asks nothing, with its answer in a file, so that a long one does not fill the memory."""
    with to.open("wb") as f:
        try:p=subprocess.run([str(x) for x in argv],stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.PIPE,timeout=seconds)
        except subprocess.TimeoutExpired as e:raise ValueError(f"{Path(argv[0]).name} did not end within {seconds} seconds") from e
        except OSError as e:raise ValueError(f"{Path(argv[0]).name} cannot be started here") from e
    return p.returncode,p.stderr[-300:].decode("utf-8","replace").strip()
def ask(path,*,program=None,names=(),seconds=120):
    """What the other program says, beside what we say. names: files to compare first; others are added up to MOST. None when no program is there."""
    path=Path(path).absolute();kind=inside.pack_kind(path);tool=PROGRAMS.get(kind)
    if tool is None:
        if program:raise ValueError(f"No other reader is known here for a package of this kind ({kind})")
        return None
    exe=shutil.which(tool) if program is None else str(Path(program).absolute())
    if exe is None:return None
    if program and not Path(program).is_file():raise ValueError(f"The program is not there: {Path(program).name}")
    if is_link(path):raise ValueError("Expected a package that is no link")
    pack=inside.PACKS[kind](path)
    if kind=="UTOC":return _container(path,pack,exe,{"witness":tool,"program":Path(exe).name,"scope":SCOPE},seconds)
    root=pack.about["mount"].removeprefix("../../../") if kind=="PAK" else "";ours={plain(root+r["path"]):r for r in pack.rows};out={"witness":tool,"program":Path(exe).name,"scope":SCOPE}
    with tempfile.TemporaryDirectory(prefix="reverseforge-") as t:
        t=Path(t);code,said=_run([exe,"list",path],t/"list",seconds)
        if code or (t/"list").stat().st_size>MOST_LIST:return {**out,"status":"cannot read it","said":said}
        theirs={plain(x):x for x in (t/"list").read_text(encoding="utf-8",errors="replace").splitlines() if x.strip()}
        only=lambda a,b:sorted(a.keys()-b.keys());here,there=only(ours,theirs),only(theirs,ours);both=[k for k in ours if k in theirs and not ours[k]["problem"] and ours[k]["size"]<=64*MIB]
        first=[k for k in (plain(root+n) for n in names) if k in both];rest=[k for k in both if k not in set(first)];step=max(1,len(rest)//MOST);same=0;differ=[];silent=[]
        for i,k in enumerate(dict.fromkeys([*first,*rest[::step][:max(0,MOST-len(first))]])):
            to=t/f"f{i}";h=hashlib.sha256()
            if kind=="PAK":code,_=_run([exe,"get",path,theirs[k]],to,seconds)
            else:
                folder=t/f"d{i}";folder.mkdir();code,_=_run([exe,"extract","-f",path,theirs[k],folder],t/"said",seconds);got=[p for p in folder.rglob("*") if p.is_file() and not is_link(p)];code=code or len(got)!=1;to=got[0] if not code else to
            if code:silent.append(k);continue
            for b in pack.pieces(ours[k]):h.update(b)
            if stream_hash(to)["sha256"]==h.hexdigest():same+=1
            else:differ.append(k)
            to.unlink()
    agrees=not (here or there or differ or silent)
    return {**out,"status":"differs" if not agrees else "agrees" if same else "the lists agree, no content was compared","files":len(ours),"listed_by_both":len(ours)-len(here),"compared":same+len(differ)+len(silent),"same_content":same,**{k:v[:MOST_TOLD] for k,v in (("only_we_list",here),("only_the_other_lists",there),("other_content",differ),("not_given_by_the_other",silent)) if v}}
def _container(path,pack,exe,out,seconds):
    """retoc makes the hash of every piece again and lists the names. It fetches a library of Epic for Oodle by itself, so it is never asked about a container that is packed that way."""
    if any(x.casefold()=="oodle" for x in pack.about["compressions"]):return {**out,"status":"not asked","said":"This container is packed with Oodle, and retoc would fetch a library of Epic for it"}
    with tempfile.TemporaryDirectory(prefix="reverseforge-") as t:
        t=Path(t);code,said=_run([exe,"verify",path],t/"verify",seconds)
        if code:return {**out,"status":"differs" if "hash mismatch" in said else "cannot read it","said":said}
        code,said=_run([exe,"list",path,"--path"],t/"list",seconds)
        if code or (t/"list").stat().st_size>MOST_LIST:return {**out,"status":"cannot read it","said":said}
        theirs=[plain(x).strip() for x in (t/"list").read_text(encoding="utf-8",errors="replace").splitlines()];mount=plain(pack.about["mount"]);ours={plain(r["path"]) for r in pack.rows if not r["path"].startswith("(no name)/")};seen={x[x.index(mount)+len(mount):] for x in theirs if mount in x};here=sorted(ours-seen);there=sorted(seen-ours)
    return {**out,"status":"differs" if here or there else "agrees","files":len(ours),"listed_by_both":len(ours&seen),"pieces_with_the_right_hash":len({r["piece"] for r in pack.rows}),**{k:v[:MOST_TOLD] for k,v in (("only_we_list",here),("only_the_other_lists",there)) if v}}
