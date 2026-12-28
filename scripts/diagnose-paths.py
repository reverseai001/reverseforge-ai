"""Temporary: which non-ASCII path stops Ghidra on Windows?"""
import ctypes,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge.ghidra import decompile
base=Path(sys.argv[1]);plain=base/"plain tools";accent=base/"João tools"
def short(p):
    b=ctypes.create_unicode_buffer(1024);n=ctypes.windll.kernel32.GetShortPathNameW(str(p),b,1024);return b.value if n else "none"
exe=base/"t.exe";subprocess.run(["gcc","-O1","-g0","-o",str(exe),"examples/desktop/timesheet.c"],check=True);path=os.environ["PATH"];tmp=os.environ["TEMP"]
print("short:",ascii(short(accent)),ascii(short(accent/"tools/ghidra_12.2_PUBLIC")))
def go(name,java,ghidra,work,temp=None):
    work.mkdir(exist_ok=True);t=work/(name+".exe");shutil.copy(exe,t);java=Path(java);os.environ.update(JAVA_HOME=str(java),PATH=f"{java}\\bin;"+path,TEMP=str(temp or tmp),TMP=str(temp or tmp));tempfile.tempdir=None
    r=decompile(t,work/("out-"+name),Path(ghidra),authorized=True,max_functions=20,timeout=120);print("==",name,r["status"],r.get("functions_ok"));
    if r["status"]!="ok":print(ascii(json.dumps(r)[-1500:]))
J="tools/jdk-25.0.5.1";G="tools/ghidra_12.2_PUBLIC";w=base/"work"
go("all-plain",plain/J,plain/G,w)
go("project-accent",plain/J,plain/G,base/"projeção")
(base/"tempé").mkdir();go("temp-accent",plain/J,plain/G,w,base/"tempé")
go("java-accent",accent/J,plain/G,w)
go("ghidra-accent",plain/J,accent/G,w)
go("short",short(accent/J),short(accent/G),w)
