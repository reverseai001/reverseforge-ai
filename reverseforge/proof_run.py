"""The process that runs the tests of an agent. proof.py starts it: python -I -B proof_run.py FOLDER RESULT FILE...

FOLDER is a copy that is thrown away. Before the first line of the tests, this file puts a guard into the interpreter that code
in Python cannot take out again: no network, no other programs, no native libraries of the folder, and files only within FOLDER.
That stops mistakes and simple misuse. It is no virtual machine, and the window says so. It uses only the standard library."""
import json
import os
import sys

def guard(folder):
    real=os.path.realpath;home=real(folder)
    # What the interpreter needs for its own modules can be read, and nothing else outside of the folder.
    base={real(p) for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,os.path.dirname(os.__file__),*[p for p in sys.path if p and os.path.isdir(p)]) if p and real(p) not in (os.sep,real("/usr"))}|{p for p in ("/usr/share/zoneinfo","/usr/lib/locale","/etc/localtime") if os.name!="nt"}
    fold=os.path.normcase;home=fold(home);base=tuple(fold(p) for p in base);null={fold(os.devnull),fold("nul")};sep=os.sep;busy=[False];bound=[]
    under=lambda p,d:p==d or p.startswith(d.rstrip(sep)+sep)
    def place(p):
        if isinstance(p,int) or p is None:return None  # an open file
        p=os.fsdecode(p);return None if fold(p) in null else fold(real(p))
    def inside(p,write):
        q=place(p)
        if q is None or under(q,home) or not write and any(under(q,d) for d in base):return
        raise PermissionError(f"The tests may {'write' if write else 'read'} only in their own folder")
    changes={"os.remove":(0,),"os.rename":(0,1),"os.link":(0,1),"os.symlink":(0,1),"os.mkdir":(0,),"os.rmdir":(0,),"os.chmod":(0,),"os.chown":(0,),"os.truncate":(0,),"os.utime":(0,),"os.setxattr":(0,),"os.removexattr":(0,),"shutil.rmtree":(0,),"shutil.move":(0,1),"sqlite3.connect":(0,)}
    looks={"os.listdir","os.scandir","os.walk","os.fwalk","os.chdir","glob.glob"}
    never=("subprocess.","os.system","os.exec","os.fork","os.posix_spawn","os.spawn","os.startfile","os.kill","pty.","ctypes.","winreg.","_winapi.","webbrowser.","signal.pthread_kill","gc.get_","ftplib.","smtplib.","telnetlib.","imaplib.","poplib.","nntplib.","urllib.Request","http.client.","syslog.","ensurepip.","sqlite3.load_extension","sqlite3.enable_load_extension","cpython.remote_debugger")
    def hook(event,args):
        if busy[0]:return
        if not (event=="open" or event=="import" or event.startswith(("os.","shutil.","glob.","socket.","sqlite3.")) or event.startswith(never)):return
        busy[0]=True
        try:
            if event=="open":
                path,mode,flags=(tuple(args)+(None,None))[:3];write=bool(isinstance(mode,str) and set(mode)&set("wax+") or isinstance(flags,int) and flags&(os.O_WRONLY|os.O_RDWR|os.O_APPEND|os.O_CREAT|os.O_TRUNC));inside(path,write)
            elif event=="import":
                f=args[1] if len(args)>1 else None
                if args[0] in ("_ctypes","ctypes","_posixsubprocess","_winapi_test") or f and under(place(f) or "",home) and str(f).lower().endswith((".so",".pyd",".dll",".dylib")):raise PermissionError(f"The tests may not load {args[0]}")
            elif event in changes:
                for n in changes[event]:
                    if n<len(args) and not (event=="os.symlink" and n==0 and not os.path.isabs(os.fsdecode(args[0]))) and args[n]!=":memory:":inside(args[n],True)
            elif event in looks:
                if args and args[0] is not None:inside(args[0],False)
            elif event.startswith("socket."):
                # asyncio on Windows talks to itself through a local connection. Only a port that this process opened counts.
                if event=="socket.__new__":return
                if event=="socket.bind" and isinstance(args[1],tuple) and args[1][:2] in (("127.0.0.1",0),("::1",0)):bound.append(args[0]);return
                if event=="socket.connect" and isinstance(args[1],tuple) and args[1][0] in ("127.0.0.1","::1") and any(s.fileno()!=-1 and s.getsockname()[1]==args[1][1] for s in bound):return
                raise PermissionError("The tests have no network")
            elif event.startswith(never):raise PermissionError("The tests may not start programs or use the system: "+event)
        finally:busy[0]=False
    sys.addaudithook(hook)

def main(folder,result,files):
    import asyncio,importlib.util,inspect,sqlite3,tempfile,time,traceback,unittest,unittest.mock  # loaded before the guard, since some of them need native modules
    try:
        import resource
        for what,most in ((resource.RLIMIT_CPU,300),(resource.RLIMIT_FSIZE,2**28),(resource.RLIMIT_AS,2**32),(resource.RLIMIT_CORE,0)):resource.setrlimit(what,(most,most))
    except (ImportError,ValueError,OSError):pass  # Windows has the limits of its job object
    out=open(result,"w",encoding="utf-8",newline="\n");folder=os.path.realpath(folder);os.chdir(folder);tempfile.tempdir=os.path.join(folder,".tmp");os.makedirs(tempfile.tempdir,exist_ok=True);sys.path.insert(0,folder);sys.argv=["unittest"];guard(folder)
    suite=unittest.TestSuite();loader=unittest.TestLoader();broken=[]
    for n,name in enumerate(files):
        path=os.path.join(folder,*name.split("/"));near=os.path.dirname(path)
        if near not in sys.path:sys.path.insert(1,near)
        plain=name[:-3].replace("/",".");key=plain if all(x.isidentifier() for x in plain.split(".")) and plain not in sys.modules else f"rf_test_{n}"
        try:
            spec=importlib.util.spec_from_file_location(key,path);m=importlib.util.module_from_spec(spec);sys.modules[key]=m;spec.loader.exec_module(m);suite.addTests(loader.loadTestsFromModule(m))
            # Functions test_… without a class, as pytest takes them, if they need nothing.
            for k,f in list(vars(m).items()):
                if k.startswith("test_") and inspect.isfunction(f) and f.__module__==key and not inspect.signature(f).parameters:suite.addTest(unittest.FunctionTestCase(f,description=f"{name}: {k}"))
        except unittest.SkipTest as e:broken.append({"name":name,"result":"skipped","text":str(e)[:500]})
        except BaseException as e:broken.append({"name":name,"result":"error","text":"".join(traceback.format_exception(type(e),e,e.__traceback__))[-1500:]})
    r=unittest.TextTestRunner(stream=sys.stderr,verbosity=2,buffer=False).run(suite) if suite.countTestCases() else unittest.TestResult()
    say=lambda t:t.shortDescription() if isinstance(t,unittest.FunctionTestCase) and t.shortDescription() else t.id()
    rows=[*broken,*({"name":say(t),"result":k,"text":x[-1500:]} for k,v in (("failed",r.failures),("error",r.errors),("skipped",r.skipped),("passed unexpectedly",[(t,"") for t in r.unexpectedSuccesses])) for t,x in v)]
    json.dump({"ran":r.testsRun,"skipped":sum(x["result"]=="skipped" for x in rows),"bad":sum(x["result"]!="skipped" for x in rows),"rows":rows[:60]},out);out.close();sys.stdout.flush();sys.stderr.flush();os._exit(0 if not any(x["result"]!="skipped" for x in rows) else 1)

if __name__=="__main__":main(sys.argv[1],sys.argv[2],sys.argv[3:])
