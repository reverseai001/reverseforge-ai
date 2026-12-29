"""Windows job objects: one group for a program and everything that it starts, also after the program itself has ended.

The parent of a process says little on Windows: when it ends, its children have no tie to it any more. A job keeps them
together. Only documented functions of kernel32 are used, and nothing is installed."""
import subprocess
import threading
import time

SUSPENDED=4

def _api():
    import ctypes
    from ctypes import wintypes as w
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    for name,args,back in (("CreateJobObjectW",(w.LPVOID,w.LPCWSTR),w.HANDLE),("SetInformationJobObject",(w.HANDLE,ctypes.c_int,w.LPVOID,w.DWORD),w.BOOL),("QueryInformationJobObject",(w.HANDLE,ctypes.c_int,w.LPVOID,w.DWORD,w.LPVOID),w.BOOL),
        ("AssignProcessToJobObject",(w.HANDLE,w.HANDLE),w.BOOL),("TerminateJobObject",(w.HANDLE,w.UINT),w.BOOL),("OpenProcess",(w.DWORD,w.BOOL,w.DWORD),w.HANDLE),("IsProcessInJob",(w.HANDLE,w.HANDLE,w.LPVOID),w.BOOL),("WaitForSingleObject",(w.HANDLE,w.DWORD),w.DWORD),("CloseHandle",(w.HANDLE,),w.BOOL),("CreateToolhelp32Snapshot",(w.DWORD,w.DWORD),w.HANDLE),
        ("Thread32First",(w.HANDLE,w.LPVOID),w.BOOL),("Thread32Next",(w.HANDLE,w.LPVOID),w.BOOL),("OpenThread",(w.DWORD,w.BOOL,w.DWORD),w.HANDLE),("ResumeThread",(w.HANDLE,),w.DWORD)):
        f=getattr(k,name);f.argtypes=args;f.restype=back
    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_=[("ProcessTime",ctypes.c_int64),("JobTime",ctypes.c_int64),("LimitFlags",w.DWORD),("MinimumWorkingSet",ctypes.c_size_t),("MaximumWorkingSet",ctypes.c_size_t),("ActiveProcessLimit",w.DWORD),("Affinity",ctypes.c_size_t),("PriorityClass",w.DWORD),("SchedulingClass",w.DWORD),
            ("Io",ctypes.c_uint64*6),("ProcessMemory",ctypes.c_size_t),("JobMemory",ctypes.c_size_t),("PeakProcessMemory",ctypes.c_size_t),("PeakJobMemory",ctypes.c_size_t)]
    class Count(ctypes.Structure):  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
        _fields_=[("Times",ctypes.c_int64*4),("PageFaults",w.DWORD),("Total",w.DWORD),("Active",w.DWORD),("Terminated",w.DWORD)]
    class Work(ctypes.Structure):  # JOBOBJECT_BASIC_AND_IO_ACCOUNTING_INFORMATION
        _fields_=[("Basic",Count),("Io",ctypes.c_uint64*6)]
    class Thread(ctypes.Structure):  # THREADENTRY32
        _fields_=[("Size",w.DWORD),("Usage",w.DWORD),("Id",w.DWORD),("Owner",w.DWORD),("BasePriority",w.LONG),("DeltaPriority",w.LONG),("Flags",w.DWORD)]
    class Ids(ctypes.Structure):  # JOBOBJECT_BASIC_PROCESS_ID_LIST
        _fields_=[("Assigned",w.DWORD),("InList",w.DWORD),("List",ctypes.c_size_t*1024)]
    return ctypes,k,Limits,Count,Thread,Ids,Work

class Job:
    """If the Studio itself ends, Windows closes the job and ends what is in it."""
    def __init__(self):
        self.lock=threading.Lock();self.ending=threading.Lock();self.held=[];self.ctypes,self.k,self.Limits,self.Count,self.Thread,self.Ids,self.Work=_api();self.handle=self._ok(self.k.CreateJobObjectW(None,None))
        try:self._limit(LimitFlags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        except OSError:self.close();raise
    def _limit(self,**kw):v=self.Limits(**kw);self._ok(self.k.SetInformationJobObject(self.handle,9,self.ctypes.byref(v),self.ctypes.sizeof(v)))
    def _ok(self,v):
        if not v:raise self.ctypes.WinError(self.ctypes.get_last_error())
        return v
    def start(self,args,**kw):
        """The program starts held, so that it can start nothing before it is in the job."""
        p=subprocess.Popen(args,**{**kw,"creationflags":kw.get("creationflags",0)|SUSPENDED})
        try:self._ok(self.k.AssignProcessToJobObject(self.handle,int(p._handle)));self._go(p.pid)
        except BaseException:
            p.kill();p.wait()
            for s in (p.stdin,p.stdout,p.stderr):
                if s:s.close()
            raise
        return p
    def _go(self,pid):
        c,k=self.ctypes,self.k;s=k.CreateToolhelp32Snapshot(4,0);t=self.Thread(Size=c.sizeof(self.Thread));found=False
        if s in (None,c.c_void_p(-1).value):raise c.WinError(c.get_last_error())
        try:
            more=k.Thread32First(s,c.byref(t))
            while more:
                if t.Owner==pid:
                    h=self._ok(k.OpenThread(2,False,t.Id))  # THREAD_SUSPEND_RESUME
                    try:
                        if k.ResumeThread(h)==0xFFFFFFFF:raise c.WinError(c.get_last_error())
                        found=True
                    finally:k.CloseHandle(h)
                more=k.Thread32Next(s,c.byref(t))
        finally:k.CloseHandle(s)
        if not found:raise OSError("The program could not be started")
    def active(self):
        """How many programs are left."""
        if self.handle is None:return 0
        v=self.Count();self._ok(self.k.QueryInformationJobObject(self.handle,1,self.ctypes.byref(v),self.ctypes.sizeof(v),None));return v.Active
    def used(self):
        """What all programs of the job used so far, also those that have ended. Windows counts it. The memory is the largest that they reserved together."""
        with self.lock:
            if self.handle is None:return None
            v=self.Work();m=self.Limits()
            for kind,x in ((8,v),(9,m)):self._ok(self.k.QueryInformationJobObject(self.handle,kind,self.ctypes.byref(x),self.ctypes.sizeof(x),None))
        return {"cpu_seconds":(v.Basic.Times[0]+v.Basic.Times[1])/1e7,"memory_peak_bytes":int(m.PeakJobMemory),"read_bytes":int(v.Io[3]),"written_bytes":int(v.Io[4])}
    def kill(self):
        """Windows takes a program off the count and the list as soon as it is told to end. So first nothing new may start, then
        all of them are held to be waited for in end(), and only then they are told."""
        with self.lock:  # the handle is not closed meanwhile
            if self.handle is None:return
            try:self._limit(LimitFlags=0x2008,ActiveProcessLimit=1);self.held+=self._members()
            finally:self.k.TerminateJobObject(self.handle,1)
    def end(self):
        """All of them have ended when this returns."""
        with self.ending:
            self.kill()
            while self.active():time.sleep(0.02);self.kill()
            for h in self.held:self.k.WaitForSingleObject(h,0xFFFFFFFF)
            self.close()
    def _members(self):
        """Handles to wait for. A number can belong to another program by now, so each is asked if it is in this job."""
        c,k=self.ctypes,self.k;v=self.Ids();inside=c.c_int();out=[]
        if not k.QueryInformationJobObject(self.handle,3,c.byref(v),c.sizeof(v),None) and c.get_last_error()!=234:raise c.WinError(c.get_last_error())  # 234: there are more
        for pid in v.List[:v.InList]:
            if not (h:=k.OpenProcess(0x101000,False,pid)):continue  # SYNCHRONIZE, PROCESS_QUERY_LIMITED_INFORMATION
            if k.IsProcessInJob(h,self.handle,c.byref(inside)) and inside.value:out.append(h)
            else:k.CloseHandle(h)
        return out
    def close(self):
        with self.lock:
            h,self.handle=self.handle,None;held,self.held=self.held,[]
            for x in (*held,*([h] if h is not None else [])):self.k.CloseHandle(x)
