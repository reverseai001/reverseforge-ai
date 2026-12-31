"""A temporary folder that does not stay behind for ever. When a program is killed, nobody removes its folder; the next one of the same kind does.

Each folder holds a file that its program keeps locked. The system lets go of a lock when a program ends, however it ends. So a folder whose lock can be taken
belongs to nobody. A folder without that file is not ours to judge and stays, and so does one that is a minute old or less."""
import contextlib
import os
import shutil
import tempfile
import time
from pathlib import Path
from .evidence import is_link
try:import fcntl
except ImportError:fcntl=None;import msvcrt

MARK=".reverseforge-in-use"
def _hold(fd):
    try:
        if fcntl:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        else:os.lseek(fd,0,os.SEEK_SET);msvcrt.locking(fd,msvcrt.LK_NBLCK,1)
        return True
    except OSError:return False
def _release(fd):
    if not fcntl:
        with contextlib.suppress(OSError):os.lseek(fd,0,os.SEEK_SET);msvcrt.locking(fd,msvcrt.LK_UNLCK,1)
    os.close(fd)
def sweep(prefix,older=60):
    """Remove the folders of this kind that a killed program left. How many."""
    n=0
    for d in Path(tempfile.gettempdir()).glob(prefix+"*"):
        mark=d/MARK
        try:
            if is_link(d) or not d.is_dir() or is_link(mark) or not mark.is_file() or time.time()-mark.stat().st_mtime<=older or hasattr(os,"getuid") and d.stat().st_uid!=os.getuid():continue
            fd=os.open(mark,os.O_RDWR)
        except OSError:continue
        free=_hold(fd);_release(fd)
        if free:shutil.rmtree(d,ignore_errors=True);n+=not d.exists()
    return n
@contextlib.contextmanager
def folder(prefix):
    with contextlib.suppress(OSError):sweep(prefix)
    with tempfile.TemporaryDirectory(prefix=prefix,ignore_cleanup_errors=True) as t:
        fd=os.open(Path(t)/MARK,os.O_RDWR|os.O_CREAT,0o600);_hold(fd)
        try:yield t
        finally:_release(fd)
