"""Native libraries of an Android package. The files here are written by hand; scripts/verify-android-native.sh checks real ones against javac, readelf and nm."""
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from reverseforge import android_native as native,artifacts
from reverseforge.projects import init
from tests.test_v560 import Base

def library(exports,*,machine=183,align=16384,stack=6,shift=0):
    """A 64-bit library with a dynamic table: {name: address}."""
    text=b"\0libx.so\0libc.so\0";at={}
    for n in exports:at[n]=len(text);text+=n.encode()+b"\0"
    symbols=bytes(24)+b"".join(struct.pack("<IBBHQQ",at[n],0x12,0,7,v,4) for n,v in exports.items());table=struct.pack("<4I",1,len(exports)+1,0,0)
    base=64+3*56;s_at=base;t_at=s_at+len(symbols);h_at=t_at+len(text);d_at=h_at+len(table)
    dynamic=b"".join(struct.pack("<qQ",*x) for x in ((1,9),(14,1),(5,t_at),(6,s_at),(4,h_at),(30,8),(0,0)));end=d_at+len(dynamic)
    head=b"\x7fELF\2\1\1"+bytes(9)+struct.pack("<HHIQQQIHHHHHH",3,machine,1,0,64,0,0,64,56,3,0,0,0)
    return head+struct.pack("<IIQQQQQQ",1,5,0,shift,shift,end,end,align)+struct.pack("<IIQQQQQQ",2,6,d_at,d_at,d_at,len(dynamic),len(dynamic),8)+struct.pack("<IIQQQQQQ",0x6474e551,stack,0,0,0,0,0,16)+symbols+text+table+dynamic
def dex(methods):
    """A DEX with one class; methods: (name, [types of the arguments], native)."""
    kind="Lorg/example/App_1;";strings=sorted({kind,"V",*(m for m,_,_ in methods),*(a for _,args,_ in methods for a in args)});types=sorted({kind,"V",*(a for _,args,_ in methods for a in args)})
    s_at=0x70;t_at=s_at+4*len(strings);p_at=t_at+4*len(types);m_at=p_at+12*len(methods);c_at=m_at+8*len(methods);data=c_at+32;tail=b"";offs=[];protos=b"";rows=b""
    for v in strings:offs.append(data+len(tail));tail+=bytes([len(v)])+v.encode()+b"\0"
    for i,(m,args,_) in enumerate(methods):
        tail+=bytes(-(data+len(tail))%4);a=data+len(tail) if args else 0
        if args:tail+=struct.pack("<I",len(args))+b"".join(struct.pack("<H",types.index(x)) for x in args)
        protos+=struct.pack("<3I",strings.index("V"),types.index("V"),a);rows+=struct.pack("<HHI",types.index(kind),i,strings.index(m))
    where=data+len(tail);tail+=bytes([0,0,0,len(methods)])
    for i,(_,_,n) in enumerate(methods):tail+=bytes([int(i>0)])+(b"\x81\x02" if n else b"\1")+b"\0"
    defs=struct.pack("<8I",types.index(kind),1,types.index(kind),0,0xffffffff,0,where,0)
    return b"dex\n035\0"+bytes(24)+struct.pack("<3I",data+len(tail),0x70,0x12345678)+bytes(12)+struct.pack("<12I",len(strings),s_at,len(types),t_at,len(methods),p_at,0,0,len(methods),m_at,1,c_at)+bytes(8)+b"".join(struct.pack("<I",o) for o in offs)+b"".join(struct.pack("<I",strings.index(t)) for t in types)+protos+rows+defs+tail

class Native(Base):
    def apk(self,**libs):
        p=self.root/"a.apk"
        with zipfile.ZipFile(p,"w",zipfile.ZIP_DEFLATED) as z:
            z.writestr("classes.dex",dex([("go",[],True),("over",["I"],True),("over",["Ljava/lang/String;","[I"],True),("lost",[],True),("plain",[],False)]))
            for n,raw in libs.items():z.writestr("lib/arm64-v8a/"+n+".so",raw)
        return p
    def test_java_names(self):
        self.assertEqual(native.symbol("org.example.App_1","go"),"Java_org_example_App_11_go");self.assertEqual(native.symbol("a.B$C","çé","[Ljava/lang/String;I"),"Java_a_B_00024C__000e7_000e9___3Ljava_lang_String_2I")
    def test_methods_find_their_functions(self):
        long="Java_org_example_App_11_over__Ljava_lang_String_2_3I";r=native.libraries(self.apk(libone=library({"Java_org_example_App_11_go":0x1000,long:0x2000,"Java_org_other_x":0x3000,"JNI_OnLoad":0x4000})),authorized=True);m={(x["method"],x["arguments"]):x["in"] for x in r["methods"]}
        self.assertEqual(m["go",""],{"lib/arm64-v8a/libone.so":{"function":"Java_org_example_App_11_go","address":"0x1000"}});self.assertEqual(m["over","Ljava/lang/String;[I"]["lib/arm64-v8a/libone.so"]["function"],long);self.assertEqual((m["over","I"],m["lost",""]),({},{}));self.assertNotIn(("plain",""),m)
        self.assertEqual((r["native_methods"],r["linked"],r["libraries"][0]["java_functions_without_method"],r["libraries"][0]["needs"]),(4,2,1,["libc.so"]));self.assertIn("JNI_OnLoad",r["findings"][-1])
    def test_what_android_asks_of_a_library(self):
        r=native.libraries(self.apk(good=library({}),small=library({},align=4096),moved=library({},shift=4096),stack=library({},stack=7),other=library({},machine=62),broken=b"\x7fELF"),authorized=True);x={l["path"].split("/")[-1][:-3]:l for l in r["libraries"]}
        self.assertEqual({k:x[k]["ready_for_16k"] for k in ("good","small","moved")},{"good":True,"small":False,"moved":False});self.assertTrue(x["stack"]["executable_stack"]);self.assertTrue(x["other"]["wrong_folder"]);self.assertEqual((x["broken"]["status"],r["status"]),("unreadable","partial"));self.assertTrue(x["good"]["binds_at_start"])
    def test_damaged_files_are_refused_and_never_hang(self):
        good=library({"a":1,"b":2})
        for cut in range(0,len(good),7):
            try:native.elf(good[:cut])
            except ValueError:pass
        for at in range(16,len(good),3):
            try:native.elf(good[:at]+b"\xff\xff\xff\xff"+good[at+4:])
            except ValueError:pass
        for bad in (b"",b"MZ"+bytes(100),good[:4]+b"\3"+good[5:]):
            with self.assertRaises(ValueError):native.elf(bad)
    def test_a_library_becomes_a_file_of_the_project(self):
        p=self.root/"p";init(p,"demo","Native",authorized=True);raw=library({"a":4096});apk=artifacts.bring(p,self.apk(libone=raw),authorized=True)["id"]
        code,out,_=self.cli("apk-native-take",p,apk,"lib/arm64-v8a/libone.so","--authorized");d=json.loads(out);self.assertEqual((code,d["status"],(p/d["path"]).read_bytes()==raw),(0,"added",True));self.assertEqual(native.take(p,apk,"lib/arm64-v8a/libone.so",authorized=True)["id"],d["id"])
        for bad in ("lib/arm64-v8a/none.so","../x.so","classes.dex"):self.assertEqual(self.cli("apk-native-take",p,apk,bad,"--authorized")[0],2,bad)
        self.assertEqual(self.cli("apk-native",self.root/"a.apk")[0],2);self.assertEqual(self.cli("apk-native",self.root/"a.apk","--authorized")[0],0)
if __name__=="__main__":unittest.main()
