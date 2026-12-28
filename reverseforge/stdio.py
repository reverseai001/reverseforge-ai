"""Take standard input away from everything else in this process."""
import os

def take_input():
    """A private descriptor for standard input; descriptor 0 becomes the null device.

    On Windows, a thread that waits for input blocks every other look at the same pipe. Libraries such as OpenBLAS in
    NumPy look at standard input when they are loaded, so a job that loads them would hang for ever."""
    fd=os.dup(0);null=os.open(os.devnull,os.O_RDONLY)
    try:os.dup2(null,0)
    finally:os.close(null)
    if os.name=="nt":
        import ctypes
        import msvcrt
        k=ctypes.WinDLL("kernel32",use_last_error=True);k.SetStdHandle.argtypes=(ctypes.c_ulong,ctypes.c_void_p)
        if not k.SetStdHandle(0xFFFFFFF6,msvcrt.get_osfhandle(0)):raise ctypes.WinError(ctypes.get_last_error())  # STD_INPUT_HANDLE
    return fd
