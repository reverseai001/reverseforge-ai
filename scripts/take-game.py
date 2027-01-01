"""python -I scripts/take-game.py GAME.zip FOLDER: only the containers and the program of a public game of Unreal out of its .zip, for reading. Nothing is started, and no name leads out of the folder."""
import shutil,sys,zipfile
from pathlib import Path,PurePosixPath
box,to=Path(sys.argv[1]),Path(sys.argv[2]);to.mkdir();total=0
with zipfile.ZipFile(box) as z:
    for x in z.infolist():
        p=PurePosixPath(x.filename.replace("\\","/"))
        if x.is_dir() or p.suffix.lower() not in (".pak",".utoc",".ucas",".exe") or p.is_absolute() or ".." in p.parts or ":" in x.filename:continue
        total+=x.file_size
        if total>6<<30:raise SystemExit("too large")
        d=to.joinpath(*p.parts);d.parent.mkdir(parents=True,exist_ok=True)
        with z.open(x) as a,open(d,"wb") as b:shutil.copyfileobj(a,b,1<<20)
        print(x.file_size,p)
