"""Writes a small installer database (MSI) for tests, by the published layout of compound files. It has no cabinet and installs nothing."""
import struct
_B64="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._"
def coded(name,table=True):
    out=["\u4840"] if table else [];i=0
    while i<len(name):
        a=_B64.find(name[i]);b=_B64.find(name[i+1]) if i+1<len(name) else -1
        if a<0:out.append(name[i]);i+=1
        elif b<0:out.append(chr(0x4800+a));i+=1
        else:out.append(chr(0x3800+a+(b<<6)));i+=2
    return "".join(out)
def compound(streams,clsid=bytes(16)):
    """streams: {name as stored: bytes}"""
    END=0xfffffffe;names=sorted(streams,key=lambda n:(len(n),n.upper()));mini=b"";minifat=[];big=[];where={}
    for n in names:
        b=streams[n]
        if len(b)<4096:
            k=(len(b)+63)//64;at=len(minifat);where[n]=at if k else END;minifat+=[*range(at+1,at+k),END][:k] if k else [];mini+=b.ljust(k*64,b"\0")
        else:big.append(n)
    parts=[];put=lambda b:(parts.append(b.ljust((len(b)+511)//512*512,b"\0")),sum(len(p)//512 for p in parts[:-1]))[1];chains=[]
    def add(b):
        at=put(b);chains.append((at,len(parts[-1])//512));return at
    size=(1+len(names)+3)//4*4*128;dirs=add(bytes(size));root=add(mini) if mini else END;mf=add(struct.pack(f"<{len(minifat)}I",*minifat)+b"\xff"*(-len(minifat)*4%512)) if minifat else END
    for n in big:where[n]=add(streams[n])
    used=sum(len(p)//512 for p in parts);nfat=1
    while (used+nfat)>nfat*128:nfat+=1
    fat=[0xffffffff]*(nfat*128)
    for at,k in chains:fat[at:at+k]=[*range(at+1,at+k),END]
    fat[used:used+nfat]=[0xfffffffd]*nfat
    def entry(name,kind,child,right,start,size,cls=bytes(16)):
        raw=name.encode("utf-16-le");return raw.ljust(64,b"\0")+struct.pack("<HBBIII",len(raw)+2,kind,1,0xffffffff,right,child)+cls+bytes(20)+struct.pack("<IQ",start,size)
    rows=[entry("Root Entry",5,1 if names else 0xffffffff,0xffffffff,root,len(mini),clsid)]+[entry(n,2,0xffffffff,i+2 if i+1<len(names) else 0xffffffff,where[n],len(streams[n])) for i,n in enumerate(names)]
    parts[0]=b"".join(rows).ljust(size,b"\0");head=b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"+bytes(16)+struct.pack("<HHHHH",0x3e,3,0xfffe,9,6)+bytes(10)+struct.pack("<9I",nfat,dirs,0,4096,mf,(len(minifat)*4+511)//512,END,0,0)[:-4]
    head+=struct.pack("<109I",*([used+i for i in range(nfat)]+[0xffffffff]*(109-nfat)));assert len(head)==512
    return head+b"".join(parts)+struct.pack(f"<{len(fat)}I",*fat)
S=0xd00|72;K=0x2000;I2=0x502;I4=0x504
TABLES={"Property":[("Property",S|K),("Value",0xf00)],"Directory":[("Directory",S|K),("Directory_Parent",S|0x1000),("DefaultDir",0xf00|255)],"Component":[("Component",S|K),("ComponentId",S|0x1000),("Directory_",S),("Attributes",I2),("Condition",S|0x1000),("KeyPath",S|0x1000)],
    "File":[("File",S|K),("Component_",S),("FileName",0xf00|255),("FileSize",I4),("Version",S|0x1000),("Language",S|0x1000),("Attributes",I2|0x1000),("Sequence",I2)],"CustomAction":[("Action",S|K),("Type",I2),("Source",S|0x1000),("Target",0xd00|255|0x1000)],"InstallExecuteSequence":[("Action",S|K),("Condition",0xd00|255|0x1000),("Sequence",I2|0x1000)],
    "Feature":[("Feature",S|K),("Title",0xf00|64|0x1000)],"Media":[("DiskId",I2|K),("Cabinet",0xd00|255|0x1000)],"Binary":[("Name",S|K),("Data",0x900)]}
ROWS={"Property":[("ProductName","Programa de teste ção"),("ProductVersion","1.2.3"),("Manufacturer","ReverseForge"),("Longa","x"*70000)],"Directory":[("TARGETDIR",None,"SourceDir"),("ProgramFilesFolder","TARGETDIR","."),("APP","ProgramFilesFolder","TESTE~1|Programa de teste:src"),("SUB","APP","dados")],
    "Component":[("Main","{11111111-1111-1111-1111-111111111111}","APP",0,None,"f1"),("Data",None,"SUB",0,"VersionNT>=600",None)],"File":[("f1","Main","TESTE.EXE|teste.exe",70000,"1.2.3.0",None,None,1),("f2","Data","info.txt",12,None,None,None,2)],
    "CustomAction":[("Preparar",1,"helper","Entrada"),("Apagar",0xc22,"APP","cmd.exe /c del x"),("Pasta",51,"APPDIR","[ProgramFilesFolder]x")],"InstallExecuteSequence":[("Preparar",None,100),("Apagar","REMOVE",200)],"Feature":[("Tudo","Completo")],"Media":[(1,"#dados.cab")],"Binary":[("helper",1)]}
def installer(tables=TABLES,rows=ROWS,wide=False,page=1252,clsid=bytes.fromhex("84100c0000000000c000000000000046")):
    pool=[""];at={"":0};k=3 if wide else 2
    def ref(t):
        if t not in at:
            at[t]=len(pool);pool.append(t)
        return at[t]
    def pack(columns,data):
        out=b""
        for i,(_,t) in enumerate(columns):
            for r in data:
                v=r[i]
                out+=struct.pack("<H",v or 0) if t&0xfff==0x900 else ref(v or "").to_bytes(k,"little") if t&0x800 else (0 if v is None else v+0x80000000).to_bytes(4,"little") if t&0xff==4 else (0 if v is None else (v+0x8000)&0xffff).to_bytes(2,"little")
        return out
    streams={coded(n):pack(c,rows.get(n,[])) for n,c in tables.items()};streams[coded("_Tables")]=pack([("Name",0x800)],[(n,) for n in tables]);streams[coded("_Columns")]=pack([("Table",0x800),("Number",2),("Name",0x800),("Type",2)],[(n,i,c,t) for n,v in tables.items() for i,(c,t) in enumerate(v,1)])
    head=struct.pack("<I",page|(0x80000000 if wide else 0));data=b""
    for t in pool[1:]:
        b=t.encode("cp1252");head+=struct.pack("<HH",len(b),1) if len(b)<=0xffff else struct.pack("<HHHH",0,1,len(b)&0xffff,len(b)>>16);data+=b
    text=b"x64;1046\0";summary=b"\xfe\xff"+bytes(22)+struct.pack("<I",1)+bytes(16)+struct.pack("<I",48)+struct.pack("<IIII",24+len(text),1,7,16)+struct.pack("<II",30,len(text))+text
    return compound({**streams,coded("_StringPool"):head,coded("_StringData"):data,"\x05SummaryInformation":summary},clsid)
