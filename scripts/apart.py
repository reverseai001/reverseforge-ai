"""Runs one Python program of others with nothing in reach but its own folder. Linux on x86-64, without privileges: Landlock and seccomp of the kernel, for a process that gives up its rights by itself.

    python scripts/apart.py TOOL.py SHA256 FOLDER [argument ...]

The program may read the Python of the system and its own file, and read and write in FOLDER. It has no network, starts no other program, sees no variables of the environment and no open files,
and has limits for time, memory and the size of a file. Before it starts, every one of these walls is tried from within; if one does not hold, or the file has another hash, nothing runs."""
import ctypes,hashlib,json,os,resource,struct,subprocess,sys
from pathlib import Path
READ=1|4|8;WRITE=2|4|8|32|256|16384;ALL=(1<<16)-1
# What would leave the process: sockets, other programs, other processes, and ways around the filter itself.
NEVER=(41,42,49,50,53,56,57,58,59,62,101,165,200,248,249,250,272,308,310,311,321,322,323,425,426,427,428,435)
def _call(libc,*a):
    r=libc.syscall(*a)
    if r<0:raise OSError(ctypes.get_errno(),os.strerror(ctypes.get_errno()))
    return r
def _walls(read,write):
    libc=ctypes.CDLL(None,use_errno=True);libc.syscall.restype=ctypes.c_long;n=ctypes.c_long
    version=_call(libc,n(444),None,n(0),n(1))
    if version<6:raise OSError(f"Landlock {version} is too old")
    rules=ctypes.create_string_buffer(struct.pack("<3Q",ALL,3,3),24);fd=_call(libc,n(444),rules,n(24),n(0))
    for paths,rights in ((read,READ),(write,WRITE)):
        for p in paths:
            at=os.open(p,os.O_PATH|os.O_CLOEXEC);mine=rights if os.path.isdir(p) else rights&(1|2|4|16384);_call(libc,n(445),n(fd),n(1),ctypes.create_string_buffer(struct.pack("<Qi",mine,at),12),n(0));os.close(at)
    if libc.prctl(38,1,0,0,0):raise OSError("no_new_privs was refused")
    _call(libc,n(446),n(fd),n(0));os.close(fd)
    op=lambda code,k,t=0,f=0:struct.pack("<HBBI",code,t,f,k);no=op(6,0x50000|1)
    f=[op(0x20,4),op(0x15,0xC000003E,1,0),op(6,0x80000000),op(0x20,0),op(0x35,0x40000000,0,1),no]
    for x in NEVER:f+=[op(0x15,x,0,1),no]
    f.append(op(6,0x7FFF0000));code=ctypes.create_string_buffer(b"".join(f));program=ctypes.create_string_buffer(struct.pack("<HxxxxxxQ",len(f),ctypes.addressof(code)),16)
    if libc.prctl(22,2,program,0,0):raise OSError("The filter was refused")
def _tried(home,folder):
    """{what: whether it is out of reach} as seen from within."""
    import socket
    def shut(f):
        try:f();return False
        except PermissionError:return True
        except OSError:return False
    return {"the home folder":shut(lambda:os.listdir(home)),"files outside of the folder":shut(lambda:os.listdir(Path(folder).parent)),"the settings of the system":shut(lambda:open("/etc/passwd").close()),"other processes":shut(lambda:os.listdir("/proc")),"writing outside of the folder":shut(lambda:open(Path(folder).parent/"out-of-reach","w").close()),"the network":shut(lambda:socket.socket()),"sockets of this computer":shut(lambda:socket.socket(socket.AF_UNIX)),"starting a program":shut(lambda:os.execv("/usr/bin/true",["true"])),"a second process":shut(os.fork),"signals":shut(lambda:os.kill(os.getppid(),0)),"no variables":not os.environ}
def _inside(tool,want,folder,home,*args):
    """In the new process: limits, walls, proof, and only then the program."""
    import runpy
    if hashlib.sha256(Path(tool).read_bytes()).hexdigest()!=want:raise SystemExit("The program is not the one that was checked")
    for k,v in ((resource.RLIMIT_CPU,60),(resource.RLIMIT_AS,2<<30),(resource.RLIMIT_FSIZE,256<<20),(resource.RLIMIT_NOFILE,64),(resource.RLIMIT_CORE,0)):resource.setrlimit(k,(v,v))
    os.closerange(3,256);os.chdir(folder);os.environ.clear();os.umask(0o077);_walls([p for p in ("/usr","/lib","/lib64",tool) if os.path.exists(p)],[folder]);held=_tried(home,folder);print("APART "+json.dumps(held),flush=True)
    if not all(held.values()):raise SystemExit("A wall does not hold, so nothing was started")
    sys.argv=[tool,*args]
    try:runpy.run_path(tool,run_name="__main__")
    except Exception as e:
        while e.__traceback__.tb_next:e.__traceback__=e.__traceback__.tb_next
        print("WHERE "+" ".join(f"{k}={repr(v)[:400]}" for k,v in e.__traceback__.tb_frame.f_locals.items() if not callable(v))[-6000:]);raise
def run(tool,sha256,folder,*args,seconds=90):
    """(ended, what it said, {wall: held}) of one run."""
    tool,folder=(str(Path(p).resolve()) for p in (tool,folder))
    if sys.platform!="linux" or os.uname().machine!="x86_64":raise OSError("These walls are only built for Linux on x86-64")
    if os.geteuid()==0:raise OSError("Not as root")
    r=subprocess.run(["/usr/bin/python3","-I","-S","-B",str(Path(__file__).resolve()),"--inside",tool,sha256,folder,str(Path.home()),*args],env={},stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=seconds,cwd=folder,close_fds=True);first,_,rest=r.stdout.partition("\n");held=json.loads(first[6:]) if first.startswith("APART ") else {};return r.returncode,(rest if held else r.stdout)+r.stderr,held
if __name__=="__main__":
    if sys.argv[1:2]==["--inside"]:_inside(*sys.argv[2:])
    else:
        if len(sys.argv)<4:raise SystemExit(__doc__)
        code,said,held=run(*sys.argv[1:]);print(json.dumps({"ended":code,"walls":held,"said":said[-4000:]},indent=1));raise SystemExit(code)
