"""What an installer of Windows (MSI) says it would do, read from its own tables. Nothing is installed, unpacked or run.

An MSI is a compound file (CFB, also called OLE) with a small database inside: streams with coded names, one pool of texts, and tables that
are stored column by column. Only those tables are read. The cabinets with the files, the programs of custom actions and the scripts are
named, never opened. Every number that the file gives is checked before it is used, and every list has a limit.
"""
import re
import struct
from pathlib import Path
from .evidence import is_link

MAGIC=b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
MOST_SIZE=4*1024**3;MOST_STREAM=64*1024*1024;MOST_ENTRIES=20000;MOST_TEXTS=500000;MOST_ROWS=2000
_FREE=0xfffffffa  # and above: markers, no sector
_CLASS={"000c1084":"MSI","000c1086":"MSP","000c1082":"MST"}
_B64="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._"
_BAD="The structure of this compound file cannot be read"

class Compound:
    """The streams of a compound file by name. close() when done."""
    def __init__(self,path):
        path=Path(path)
        if is_link(path) or not path.is_file():raise ValueError("Expected regular non-link file")
        self.size=path.stat().st_size;self.f=path.open("rb")
        try:self._open()
        except (struct.error,IndexError,OverflowError):self.close();raise ValueError(_BAD) from None
        except BaseException:self.close();raise
    def close(self):self.f.close()
    def __enter__(self):return self
    def __exit__(self,*a):self.close()
    def _open(self):
        h=self.f.read(512)
        if h[:8]!=MAGIC or len(h)<512 or self.size>MOST_SIZE:raise ValueError(_BAD)
        major,order,shift,mini=struct.unpack_from("<HHHH",h,26);nfat,first=struct.unpack_from("<II",h,44);self.cutoff,minifat,nmini,difat,ndifat=struct.unpack_from("<5I",h,56)
        if order!=0xfffe or (major,shift) not in ((3,9),(4,12)) or mini!=6:raise ValueError(_BAD)
        self.sector=1<<shift;self.total=max(0,(self.size+self.sector-1)//self.sector-1);per=self.sector//4
        if nfat>self.total or nmini>self.total or ndifat>self.total:raise ValueError(_BAD)
        spots=[x for x in struct.unpack_from("<109I",h,76) if x<_FREE];seen=set()
        while difat<_FREE and ndifat:
            if difat in seen:raise ValueError(_BAD)
            seen.add(difat);v=struct.unpack(f"<{per}I",self._at(difat));spots+=[x for x in v[:-1] if x<_FREE];difat=v[-1]
        if len(spots)<nfat:raise ValueError(_BAD)
        self.fat=[];[self.fat.extend(struct.unpack(f"<{per}I",self._at(x))) for x in spots[:nfat]]
        raw=self._chain(first,MOST_ENTRIES*128);self.entries=[]
        for i in range(0,len(raw)-127,128):
            e=raw[i:i+128];n=struct.unpack_from("<H",e,64)[0];start,size=struct.unpack_from("<IQ",e,116)
            if e[66] in (1,2,5):self.entries.append({"name":e[:max(0,min(n,64)-2)].decode("utf-16-le","replace"),"type":e[66],"class":e[80:96],"start":start,"size":size if major==4 else size&0xffffffff})
        root=next((e for e in self.entries if e["type"]==5),None)
        if root is None:raise ValueError(_BAD)
        self.root=root;v=self._chain(minifat,MOST_STREAM) if minifat<_FREE and nmini else b"";self.minifat=struct.unpack(f"<{len(v)//4}I",v);self.ministream=None
        self.streams={}
        for e in self.entries:
            if e["type"]==2:self.streams.setdefault(plain(e["name"]),e)
    def _at(self,n):
        if n>=self.total:raise ValueError(_BAD)
        self.f.seek((n+1)*self.sector);b=self.f.read(self.sector)
        return b.ljust(self.sector,b"\0") if n==self.total-1 else b
    def _chain(self,n,most):
        out=[];seen=set()
        while n<_FREE:
            if n in seen or n>=len(self.fat) or len(out)*self.sector>=most:raise ValueError(_BAD)
            seen.add(n);out.append(self._at(n));n=self.fat[n]
        return b"".join(out)
    def read(self,name):
        """The bytes of one stream, or None if there is none with this name."""
        e=self.streams.get(name)
        if e is None:return None
        if e["size"]>MOST_STREAM:raise ValueError("A table of this file is too large")
        if e["size"]>=self.cutoff:b=self._chain(e["start"],e["size"]+self.sector)
        else:
            if self.ministream is None:self.ministream=self._chain(self.root["start"],MOST_STREAM) if self.root["start"]<_FREE else b""
            n=e["start"];out=[];seen=set()
            while n<_FREE and len(out)*64<e["size"]:
                if n in seen or n>=len(self.minifat):raise ValueError(_BAD)
                seen.add(n);out.append(self.ministream[n*64:n*64+64]);n=self.minifat[n]
            b=b"".join(out)
        if len(b)<e["size"]:raise ValueError(_BAD)
        return b[:e["size"]]

def plain(name):
    """The name of a stream as Windows Installer means it. A table begins with "!"."""
    out=[]
    for c in name:
        n=ord(c)
        if 0x3800<=n<0x4800:n-=0x3800;out+=[_B64[n&63],_B64[n>>6]]
        elif 0x4800<=n<0x4840:out.append(_B64[n-0x4800])
        elif n==0x4840:out.append("!")
        else:out.append(c)
    return "".join(out)
def kind(path):
    """MSI, MSP (a patch), MST (a transform) or CFB for another compound file. ValueError when the structure cannot be read."""
    with Compound(path) as c:return _kind(c)
def _kind(c):
    g=c.root["class"];known=_CLASS.get(f"{struct.unpack_from('<I',g)[0]:08x}") if g[4:]==bytes.fromhex("00000000c000000000000046") else None;tables={"!_StringPool","!_StringData","!_Tables","!_Columns"}<=set(c.streams)
    return known if known in ("MSP","MST") else "MSI" if tables else "CFB"

class Database:
    def __init__(self,c):
        self.c=c;pool=c.read("!_StringPool") or b"";data=c.read("!_StringData") or b""
        if len(pool)<4:raise ValueError(_BAD)
        head=struct.unpack_from("<I",pool)[0];self.wide=3 if head>>31 else 2;page=head&0x7fffffff;self.page="utf-8" if page in (0,65001) else f"cp{page}"
        try:"".encode(self.page)
        except LookupError:self.page="cp1252"
        v=struct.unpack(f"<{len(pool)//4*2}H",pool[:len(pool)//4*4]);self.texts=[""];i=2;at=0
        while i+1<len(v) and len(self.texts)<MOST_TEXTS:
            n,refs=v[i],v[i+1];i+=2
            if not n and refs and i+1<len(v):n=v[i]|v[i+1]<<16;i+=2  # a text of 64 KB or more takes two places
            if at+n>len(data):raise ValueError(_BAD)
            self.texts.append((at,n));at+=n
        self.data=data;self.counts={};names=self._rows("_Tables",[("Name",0x800)]);self.columns={}
        for r in self._rows("_Columns",[("Table",0x800),("Number",2),("Name",0x800),("Type",2)]):self.columns.setdefault(r["Table"],[]).append(((r["Number"] or 0),r["Name"],(r["Type"] or 0)&0xffff))
        for k in self.columns:self.columns[k]=[(n,t) for _,n,t in sorted(self.columns[k])]
        self.tables=sorted(r["Name"] for r in names if r["Name"])
    def text(self,n):
        if not n:return ""
        if n>=len(self.texts):raise ValueError(_BAD)
        a,m=self.texts[n];return self.data[a:a+m].decode(self.page,"replace")
    def _rows(self,table,columns,most=MOST_TEXTS):
        raw=self.c.read("!"+table)
        if raw is None:return []
        blob=lambda t:t&0xfff==0x900;width=lambda t:2 if blob(t) else self.wide if t&0x800 else 4 if t&0xff==4 else 2  # a binary column says only that there is a stream
        w=[width(t) for _,t in columns];row=sum(w)
        if not row or len(raw)%row:raise ValueError(_BAD)
        n=len(raw)//row;out=[{} for _ in range(min(n,most))];at=0
        for (name,t),k in zip(columns,w):
            for i in range(len(out)):
                x=int.from_bytes(raw[at+i*k:at+i*k+k],"little")
                out[i][name]=bool(x) if blob(t) else self.text(x) if t&0x800 else None if not x else x-(1<<8*k-1)
            at+=n*k
        self.counts[table]=n;return out
    def rows(self,table,most=MOST_ROWS):
        """Rows of a table as dictionaries, at most `most`. counts[table] has how many there are."""
        return self._rows(table,self.columns.get(table,[]),most) if table in self.columns else []

def _summary(b,page):
    """Texts of the summary: what the author wrote about the package, and for which processor it says it is."""
    out={}
    if not b or len(b)<48 or b[:2]!=b"\xfe\xff":return out
    at=struct.unpack_from("<I",b,44)[0];n=struct.unpack_from("<I",b,at+4)[0]
    for i in range(min(n,64)):
        k,p=struct.unpack_from("<II",b,at+8+i*8);name={2:"title",3:"subject",4:"author",6:"comments",7:"template",9:"package_code",18:"made_with"}.get(k)
        if name and struct.unpack_from("<I",b,at+p)[0]==30:m=struct.unpack_from("<I",b,at+p+4)[0];out[name]=b[at+p+8:at+p+8+min(m,1000)].split(b"\0")[0].decode(page,"replace")
    return out
_ACTION={1:"dll",2:"exe",5:"script",6:"script",17:"dll",18:"exe",19:"message",21:"script",22:"script",34:"exe",35:"folder",37:"script",38:"script",50:"exe",51:"property",53:"script",54:"script"}
def _long(v):return v.split("|")[-1]
def _folders(rows):
    """Where each folder of the installer lies, with the names that the installer uses for places that only Windows knows."""
    at={r["Directory"]:r for r in rows};out={}
    for k in at:
        parts=[];x=k;seen=set()
        while x in at and x not in seen:
            seen.add(x);r=at[x];name=_long((r.get("DefaultDir") or "").split(":")[0]);up=r.get("Directory_Parent")
            if x=="TARGETDIR" or not up or up==x:parts.append("["+x+"]");break
            if re.fullmatch(r"[A-Za-z0-9]*(Folder|Folder64)",x):parts.append("["+x+"]");break
            if name!=".":parts.append(name)
            x=up
        out[k]="/".join(reversed(parts))
    return out
def read(path,*,authorized):
    """Properties, files, components, features and custom actions of an MSI. A table that cannot be read is named in `unread`, and the others are still told."""
    if not authorized:raise ValueError("Explicit authorization required")
    with Compound(path) as c:
        what=_kind(c)
        if what!="MSI":raise ValueError("This compound file is no installer of Windows" if what=="CFB" else "This is a patch or a transform, and not an installer of Windows")
        try:db=Database(c)
        except (struct.error,IndexError):raise ValueError(_BAD) from None
        unread=[]
        def rows(t,most=MOST_ROWS):
            try:return db.rows(t,most)
            except (ValueError,struct.error,IndexError):unread.append(t);return []
        props={r.get("Property"):r.get("Value") for r in rows("Property")};folders=_folders(rows("Directory",50000));parts=rows("Component",50000);home={r.get("Component"):folders.get(r.get("Directory_"),"") for r in parts};files=rows("File")
        order={r.get("Action"):r.get("Sequence") for r in rows("InstallExecuteSequence",5000)};acts=[]
        for r in rows("CustomAction"):
            t=(r.get("Type") or 0)&0xffffffff;acts.append({"name":r.get("Action"),"kind":_ACTION.get(t&0x3f,"other"),"type":t,"source":(r.get("Source") or "")[:300],"target":(r.get("Target") or "")[:1000],"later":bool(t&0x400),"as_system":bool(t&0x400 and t&0x800),"sequence":order.get(r.get("Action"))})
        try:about=_summary(c.read("\x05SummaryInformation"),db.page)
        except (ValueError,struct.error,IndexError):about={};unread.append("SummaryInformation")
        n=lambda t:db.counts.get(t,0);names=[k for k in c.streams if not k.startswith(("!","\x05"))]
        out={"schema_version":1,"kind":"msi","classification":"observed","summary":about,"processor":(about.get("template") or "").split(";")[0] or None,
            "properties":[{"name":k,"value":(v or "")[:2000]} for k,v in sorted((k or "",v) for k,v in props.items())],
            "files":[{"path":"/".join(x for x in (home.get(r.get("Component_"),""),_long(r.get("FileName") or "")) if x),"size":r.get("FileSize"),"version":r.get("Version") or None,"component":r.get("Component_")} for r in files],
            "components":[{"name":r.get("Component"),"id":r.get("ComponentId") or None,"folder":folders.get(r.get("Directory_"),""),"condition":(r.get("Condition") or None)} for r in parts[:MOST_ROWS]],
            "features":[{"name":r.get("Feature"),"title":r.get("Title") or None} for r in rows("Feature")],"actions":acts,
            "cabinets":[{"name":r.get("Cabinet"),"inside":(r.get("Cabinet") or "").startswith("#")} for r in rows("Media") if r.get("Cabinet")],"tables":db.tables[:500],"streams":sorted(names)[:500]}
        rows("Registry",1);rows("ServiceInstall",1);rows("Shortcut",1)
        out["counts"]={"files":n("File"),"components":n("Component"),"features":n("Feature"),"actions":n("CustomAction"),"properties":n("Property"),"registry":n("Registry"),"services":n("ServiceInstall"),"shortcuts":n("Shortcut"),"tables":len(db.tables)}
        out["bytes"]=sum(f["size"] or 0 for f in out["files"]);out["limit"]=MOST_ROWS;out["unread"]=sorted(set(unread));out["scope"]="Read from the tables of the installer. It was not started, no custom action ran, and no cabinet or program inside was opened. What the tables say is what the author declared."
        return out
