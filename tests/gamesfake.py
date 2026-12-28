"""Installed games for the tests: folders and notes of the stores as they are on Windows, and programs with real headers. Nothing here can run."""
import json
import struct
from pathlib import Path
from reverseforge import gamefind

def program(version=None,text=None,dlls=(),machine=0x8664,managed=False,seed=0):
    """A PE file with an import table and, with version (four numbers), the resource that Windows shows as details."""
    data=bytearray(8192);rva=0x1000;directory=[(0,0)]*16
    if dlls:
        at=0;names=0x400
        for d in dlls:struct.pack_into("<IIIII",data,at,0,0,0,rva+names,0);data[names:names+len(d)+1]=d.encode()+b"\0";at+=20;names+=len(d)+1
        directory[1]=(rva,at+20)
    if version:
        word=lambda s:s.encode("utf-16-le")+b"\0\0";pad=lambda b:b+b"\0"*(-len(b)%4)
        def block(key,value,kind,children=b""):
            head=pad(b"\0"*6+word(key));body=pad(head+value) if children else head+value;whole=body+children;return struct.pack("<HHH",len(whole),len(value)//2 if kind else len(value),kind)+whole[6:]
        a,b,c,d=version;fixed=struct.pack("<13I",0xFEEF04BD,0x10000,a<<16|b,c<<16|d,a<<16|b,c<<16|d,0,0,0,0,0,0,0);strings=b""
        for k,v in (("CompanyName","Lab"),("FileVersion",text or ".".join(map(str,version))),("ProductName","Lab Game"),("ProductVersion",text or ".".join(map(str,version)))):strings+=pad(block(k,word(v),1))
        info=block("VS_VERSION_INFO",fixed,0,block("StringFileInfo",b"",1,block("040904b0",b"",1,strings)));base=0x800
        for at,ident,to in ((0,16,24|1<<31),(24,1,48|1<<31),(48,1033,72)):struct.pack_into("<IIHHHH",data,base+at,0,0,0,0,0,1);struct.pack_into("<II",data,base+at+16,ident,to)
        struct.pack_into("<IIII",data,base+72,rva+base+96,len(info),0,0);data[base+96:base+96+len(info)]=info;directory[2]=(rva+base,96+len(info))
    if managed:directory[14]=(rva+0x700,72)
    out=bytearray(0x400);out[:2]=b"MZ";struct.pack_into("<I",out,60,128);out[128:132]=b"PE\0\0";struct.pack_into("<HHIIIHH",out,132,machine,1,0,0,0,240,0x22);opt=152
    struct.pack_into("<H",out,opt,0x20b);struct.pack_into("<I",out,opt+108,16)
    for i,(v,n) in enumerate(directory):struct.pack_into("<II",out,opt+112+8*i,v,n)
    out[opt+240:opt+248]=b".rdata\0\0";struct.pack_into("<IIII",out,opt+248,len(data),rva,len(data),0x400);out[0x3f0]=seed;return bytes(out+data)

def write(root,files):
    for n,raw in files.items():p=Path(root)/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
def unity(folder,version=(1,4,2,0),**more):
    """A Unity game with Mono, BepInEx, one plugin folder, settings and loose textures."""
    write(folder,{"Lab.exe":program((2021,3,5,0),"2021.3.5f1"),"UnityPlayer.dll":program((2021,3,5,0),"2021.3.5f1",("KERNEL32.dll","d3d11.dll","OPENGL32.dll"),seed=1),"Lab_Data/globalgamemanagers":b"\0"*20+b"2021.3.5f1\0"+b"\0"*200,"Lab_Data/Managed/Assembly-CSharp.dll":program(managed=True,seed=2),"MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll":program(seed=3),"BepInEx/core/BepInEx.dll":program(managed=True,seed=4),"BepInEx/config/settings.cfg":b"[Video]\nShadows = 2\n","Lab_Data/resources.assets":b"x"*4000,"UnityCrashHandler64.exe":program(seed=5)+b"\0"*90000,**more})
def acf(appid,name,folder,build,flags=4,target=0):return f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n\t"installdir"\t\t"{folder}"\n\t"buildid"\t\t"{build}"\n\t"TargetBuildID"\t\t"{target}"\n\t"UserConfig"\n\t{{\n\t\t"language"\t\t"brazilian"\n\t}}\n}}\n'.encode()
def stores(base):
    """All four stores below base. Returns what the functions of gamefind should answer."""
    base=Path(base);steam=base/"Steam";lib=base/"D"/"SteamLibrary"
    write(steam,{"steamapps/libraryfolders.vdf":('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n'%tuple(str(p).replace("\\","\\\\") for p in (steam,lib))).encode(),"steamapps/appmanifest_228980.acf":acf(228980,"Steamworks Common Redistributables","Steamworks Shared",1),"steamapps/appmanifest_9.acf":acf(9,"Not there","Gone",5),"steamapps/appmanifest_8.acf":b'"AppState" {',"steamapps/common/Steamworks Shared/x.txt":b"x"})
    write(lib,{"steamapps/appmanifest_123.acf":acf(123,"Lab Game","Lab",7001,6,7002),"steamapps/appmanifest_124.acf":acf(124,"Só baixando","Half",1,1026),"steamapps/common/Half/x.txt":b"x"});unity(lib/"steamapps/common/Lab")
    epic=base/"Epic";items=base/"Manifests";write(epic,{"Runner/Runner/Binaries/Win64/Runner-Win64-Shipping.exe":program((5,1,1,0),"++UE5+Release-5.1-CL-0",("d3d12.dll",)),"Runner/Engine/x.txt":b"x","Runner/Runner.exe":program(seed=7)})
    write(items,{"a.item":json.dumps({"FormatVersion":0,"bIsIncompleteInstall":False,"DisplayName":"Runner","AppName":"abc","InstallLocation":str(epic/"Runner"),"LaunchExecutable":"Runner/Binaries/Win64/Runner-Win64-Shipping.exe","AppVersionString":"2.3-hotfix","AppCategories":["public","games"]}).encode(),"b.item":json.dumps({"DisplayName":"Plugin","InstallLocation":str(epic/"Runner"),"AppCategories":["addons"]}).encode(),"c.item":b"{"})
    gog=base/"GOG";write(gog,{"Old/old.exe":program((1,0,3,7),dlls=("d3d9.dll",),machine=0x14c)});keys={"":{},"1207":{"gamename":"Old Game","path":str(gog/"Old"),"exe":str(gog/"Old/old.exe"),"ver":"1.0.3 (gog)","buildid":"555","gameid":"1207"},"1208":{"gamename":"Extra","path":str(gog/"Old"),"dependson":"1207"}}
    xbox=base/"X";write(xbox,{".GamingRoot":b"RGBX"+struct.pack("<I",1)+"XboxGames\0".encode("utf-16-le"),"XboxGames/Space/Content/appxmanifest.xml":b'<?xml version="1.0"?><Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"><Identity Name="Lab.Space" Publisher="CN=Lab" Version="1.9.4.0"/><Properties><DisplayName>Space</DisplayName></Properties><Applications><Application Id="Game" Executable="GameLaunchHelper.exe"/></Applications></Package>',"XboxGames/Space/Content/GameLaunchHelper.exe":program(seed=8),"XboxGames/Space/Content/Space.exe":program((1,9,4,0),dlls=("d3d12.dll",),seed=9),"XboxGames/GameSave/x.txt":b"x"})
    return {"steam_folders":lambda:[steam],"epic_folder":lambda:items,"registry":lambda path:keys if path.endswith("Games") else {},"drives":lambda:[xbox]}
def install(base):
    for k,v in stores(base).items():setattr(gamefind,k,v)
