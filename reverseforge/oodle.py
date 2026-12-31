"""Content packed with Oodle, opened by a program that the owner of this computer installed. Nothing for it comes with ReverseForge, and nothing is downloaded.

The program is ooz (https://github.com/zao/ooz, GPL-3.0), built as a library. Its place is in REVERSEFORGE_OODLE, or it lies in ReverseForge/tools/ooz.
It runs in a process of its own: its licence stays its own, and since it was not written for damaged input, a crash ends that process and not the work.
What it gives back is only taken when the length is right. Oodle is a compression and no protection; an encrypted package stays closed.
Without the program everything works as before, and such files are listed as not readable."""
import atexit,os,struct,subprocess,threading
from pathlib import Path

NAMES=("liblibooz.so","libooz.so","libooz.dll","ooz.dll","liblibooz.dylib","libooz.dylib");MOST=512*1024*1024;WAIT=60
CHILD="""import sys,struct,ctypes as c
i,o=sys.stdin.buffer,sys.stdout.buffer;f=c.CDLL(sys.argv[1]).Ooz_Decompress;size=c.c_size_t
f.argtypes=[c.c_char_p,c.c_int,c.c_char_p,size,c.c_int,c.c_int,c.c_int,c.c_void_p,size,c.c_void_p,c.c_void_p,c.c_void_p,size,c.c_int];f.restype=c.c_int
while 1:
    h=i.read(8)
    if len(h)<8:break
    n,plain=struct.unpack("<II",h);b=i.read(n);d=c.create_string_buffer(plain+64)
    r=d.raw[:plain] if len(b)==n and f(b,n,d,plain,0,0,0,None,0,None,None,None,0,0)==plain else b""
    o.write(struct.pack("<I",len(r)));o.write(r);o.flush()
"""
BAD="A block packed with Oodle could not be opened by ooz"
def here():
    """The library, or None. A place that was named and holds nothing counts as none."""
    from .diagnostics import home
    told=os.environ.get("REVERSEFORGE_OODLE")
    if told:return p if (p:=Path(told)).is_absolute() and p.is_file() else None
    return next((p for n in NAMES if (p:=home()/"tools"/"ooz"/n).is_file()),None)
def _command(library):
    from .needs import engine_python
    return [engine_python(),"-I","-c",CHILD,str(library)]
class _Reader:
    def __init__(self):self.lock=threading.Lock();self.p=None;self.library=None
    def close(self):
        p,self.p=self.p,None
        if p:
            p.kill()
            for f in (p.stdin,p.stdout):
                try:f.close()
                except OSError:pass
            p.wait()
    def __call__(self,b,plain):
        with self.lock:
            library=here()
            if library is None:raise ValueError("This content is packed with Oodle, and ooz is not installed")
            if library!=self.library or self.p and self.p.poll() is not None:self.close()
            if self.p is None:
                try:self.p=subprocess.Popen(_command(library),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}))
                except OSError as e:raise ValueError("ooz could not be started") from e
                self.library=library
            p=self.p;late=threading.Timer(WAIT,p.kill);late.daemon=True;late.start();good=False
            try:
                p.stdin.write(struct.pack("<II",len(b),plain)+b);p.stdin.flush();h=p.stdout.read(4);n=struct.unpack("<I",h)[0] if len(h)==4 else -1
                r=p.stdout.read(n) if n==plain else b"";good=n in (0,plain) and len(r)==max(n,0)
            except OSError:r=b""
            finally:
                late.cancel()
                if not good:self.close()
            if len(r)!=plain:raise ValueError(BAD)
            return r
_reader=_Reader()
def unpack(b,plain):
    """The content of one block. The size it must have is known from the package."""
    if not 0<plain<=MOST or not 0<len(b)<=MOST:raise ValueError(BAD)
    return _reader(bytes(b),plain)
def close():
    """Ends the process, if there is one."""
    with _reader.lock:_reader.close()
atexit.register(close)
