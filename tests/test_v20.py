import contextlib
import io
import json
import shutil
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path
from reverseforge import skse_plugin as skse
from reverseforge.cli import main
from reverseforge.ue4ss import parse_list,review
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19

OLD=1700000000;NEW=1760000000

def data(name=b"Original",independence=0,ex=0,versions=(),required=0,version=1):
    return skse._DATA.pack(version,3,name,b"Author",b"private@example.invalid",ex,independence,*(list(versions)+[0]*16)[:16],required)

def dll(payload=None,names=("SKSEPlugin_Load","SKSEPlugin_Version"),time=OLD,machine=0x8664):
    """Smallest PE32+ DLL that holds an export table and the version structure."""
    payload=data() if payload is None else payload;base=0x1000;names=sorted(names);n=len(names)
    tables=40+4*n+4*n+2*n;text=b"";name_rvas=[]
    for x in names:name_rvas.append(base+tables+len(text));text+=x.encode()+b"\0"
    where=base+tables+len(text);rvas=[where if x=="SKSEPlugin_Version" else where+len(payload) for x in names]
    export=struct.pack("<IIHHIIIIIII",0,0,0,0,0,1,n,n,base+40,base+40+4*n,base+40+8*n)+struct.pack(f"<{n}I",*rvas)+struct.pack(f"<{n}I",*name_rvas)+struct.pack(f"<{n}H",*range(n))+text
    body=export+payload+b"\xc3";body+=bytes(-len(body)%512)
    optional=bytearray(240);struct.pack_into("<H",optional,0,0x20b);struct.pack_into("<III",optional,108,16,base,len(export))
    head=b"MZ"+bytes(58)+struct.pack("<I",64)+b"PE\0\0"+struct.pack("<HHIIIHH",machine,1,time,0,0,240,0x2022)+optional+struct.pack("<8sIIIIIIHHI",b".rdata",len(body),base,len(body),512,0,0,0,0,0x40000040)
    return head.ljust(512,b"\0")+body

class SkseTests(v19.Base):
    def go(self,raw,**kw):
        p=self.root/"plugin.dll";p.write_bytes(raw);return skse.inspect(p,authorized=True,**kw)
    def test_size_gate_before_hashing(self):
        p=self.root/"large.dll";p.write_bytes(b"MZ")
        with patch.object(skse,"MAX_DLL",1), patch.object(skse,"stream_hash") as digest:
            with self.assertRaises(ValueError):skse.inspect(p,authorized=True)
            digest.assert_not_called()
    def test_versions(self):
        # Values from the comments in skse_version.h.
        self.assertEqual([skse.pack(v) for v in ("1.6.353","1.6.629","1.6.1170","1.7.99")],[0x01061610,0x01062750,0x01064920,0x01070630]);self.assertEqual(skse.unpack(0x01064921),{"version":"1.6.1170","store":"gog"})
        for bad in ("1.6","1.6.5000","x",None):
            with self.assertRaises(ValueError):skse.pack(bad)
    def test_declared_data(self):
        r=self.go(dll(data(versions=[skse.pack("1.6.1170")],required=skse.pack("2.2.6"))))
        self.assertEqual((r["status"],r["declared"]["name"],r["declared"]["skse_required"]),("inspected","Original","2.2.6"));self.assertEqual(r["declared"]["compatible_runtimes"],[{"version":"1.6.1170","store":"steam"}]);self.assertNotIn("private@",json.dumps(r))
    def test_compatibility(self):
        listed=dll(data(versions=[skse.pack("1.6.1170")],required=skse.pack("2.2.6")))
        for raw,kw,status,why in (
            (listed,{"runtime":"1.6.1170","skse":"2.2.6"},"declared_compatible",[]),(listed,{"runtime":"1.6.1170"},"unknown",[]),
            (listed,{"runtime":"1.6.1170","skse":"2.2.5"},"declared_incompatible",["needs_newer_skse"]),(listed,{"runtime":"1.6.1170","skse":"2.2.6","store":"gog"},"declared_incompatible",["runtime_not_listed"]),
            (dll(data(independence=2|4)),{"runtime":"1.7.99"},"declared_compatible",[]),(dll(data(independence=2)),{"runtime":"1.6.640"},"declared_incompatible",["only_before_1.6.629"]),(dll(data(independence=2,ex=1)),{"runtime":"1.6.640"},"declared_compatible",[]),
            (dll(data(independence=1|4)),{"runtime":"1.6.1170"},"unknown",[]),(dll(data(independence=1|4)),{"runtime":"1.6.1170","address_library":"present"},"declared_compatible",[]),(dll(data(independence=1|4)),{"runtime":"1.6.1170","address_library":"absent"},"declared_incompatible",["address_library_missing"]),
            (dll(data(independence=1|4)),{"runtime":"1.7.99","address_library":"present"},"declared_incompatible",["needs_rebuild_for_new_address_library"]),(dll(data(independence=1|4),time=NEW),{"runtime":"1.7.99","address_library":"present"},"declared_compatible",[]),(dll(data(independence=1|4,ex=2)),{"runtime":"1.7.99","address_library":"present"},"declared_compatible",[]),
            (dll(data(independence=8)),{"runtime":"1.6.1170"},"declared_incompatible",["unknown_independence_flags"]),(dll(data(name=b"")),{"runtime":"1.6.1170"},"declared_incompatible",["no_name"]),
            (dll(names=("SKSEPlugin_Query","SKSEPlugin_Load")),{"runtime":"1.6.1170"},"declared_incompatible",["no_version_data"]),(dll(names=("SKSEPlugin_Query","SKSEPlugin_Load")),{"runtime":"1.5.97"},"unknown",[]),
            (dll(data(independence=6),names=("SKSEPlugin_Version",)),{"runtime":"1.6.1170"},"declared_incompatible",["no_load_export"])):
            r=self.go(raw,**kw);self.assertEqual((r["status"],r["reasons"]),(status,why),(kw,r))
    def test_malformed(self):
        good=dll()
        for raw in (b"MZ",b"x"*600,good[:300],good[:700],dll(machine=0x14c)):
            with self.assertRaises(ValueError):self.go(raw)
        for i in range(0,len(good),7):
            bad=bytearray(good);bad[i]^=0xff
            try:self.go(bytes(bad),runtime="1.6.1170")
            except ValueError:pass
        with self.assertRaises(ValueError):skse.inspect(self.root/"plugin.dll",authorized=False)
    @unittest.skipUnless(shutil.which("clang") and shutil.which("lld-link"),"clang and lld-link")
    def test_real_linker_output(self):
        src=self.root/"p.c";src.write_text('''typedef unsigned U;
struct V{U dataVersion,pluginVersion;char name[256],author[256],supportEmail[252];U ex,flags,versions[16],required;};
__declspec(dllexport) const struct V SKSEPlugin_Version={1,7,"Linked fixture","","",0,0,{0x01064920},0};
__declspec(dllexport) int SKSEPlugin_Load(const void*p){return p!=0;}
''');obj=self.root/"p.obj";out=self.root/"linked.dll"
        subprocess.run(["clang","--target=x86_64-pc-windows-msvc","-ffreestanding","-c",str(src),"-o",str(obj)],check=True,capture_output=True,timeout=120)
        subprocess.run(["lld-link","/dll","/noentry","/nodefaultlib",f"/out:{out}",str(obj)],check=True,capture_output=True,timeout=120)
        r=skse.inspect(out,authorized=True,runtime="1.6.1170");self.assertEqual((r["status"],r["declared"]["name"],r["declared"]["plugin_version"]),("declared_compatible","Linked fixture",7))

class Ue4ssTests(v19.Base):
    def mod(self,name,*files):
        for f in files:
            p=self.root/"Mods"/name/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"")
        (self.root/"Mods"/name).mkdir(parents=True,exist_ok=True)
    def go(self,text=None):
        if text is not None:(self.root/"Mods/mods.txt").write_bytes(text)
        return review(self.root/"Mods",authorized=True)
    def kinds(self,r):return {i["kind"] for i in r["issues"]}
    def test_order_and_enablement(self):
        self.mod("Lua","Scripts/main.lua");self.mod("Cpp","dlls/main.dll");self.mod("Off","scripts/main.lua");self.mod("Auto","scripts/main.lua","enabled.txt");self.mod("shared")
        r=self.go(b"\xef\xbb\xbfCpp : 1\r\nLua : 1\r\n\r\n; note : 1\r\nOff : 0\r\n");self.assertEqual((r["ordered"],r["unordered"],r["not_started"],r["status"]),(["Cpp","Lua"],["Auto"],["Off"],"consistent"))
    def test_problems(self):
        self.mod("Good","scripts/main.lua");self.mod("Empty","scripts/x.lua");self.mod("NoDll","dlls/other.dll");self.mod("Plain","read.me");self.mod("Has Space","scripts/main.lua");self.mod("Dot.One","scripts/main.lua");self.mod("Dot.Two","scripts/main.lua");self.mod("Forced","scripts/main.lua","enabled.txt")
        r=self.go(b"good : 1\nGood : 1\nGood : 1\nGone : 1\nForced : 0\nDot : 1\nbroken line\nab\n")
        self.assertEqual(self.kinds(r),{"missing_main_lua","missing_main_dll","not_a_mod_folder","space_in_folder_name","dot_shortens_name","same_name_as_another_folder","name_case_differs","listed_twice","listed_but_not_installed","enabled_txt_overrides_disabled"})
        self.assertEqual((r["ordered"],r["unordered"]),(["Good","Dot"],["Forced"]));self.assertEqual([x["reason"] for x in r["ignored_lines"]],["no_colon","too_short"])
    def test_missing_list_and_gates(self):
        self.mod("Lua","scripts/main.lua");self.assertEqual(self.kinds(self.go()),{"no_mods_txt"})
        with self.assertRaises(ValueError):review(self.root/"Mods",authorized=False)
        with self.assertRaises(ValueError):review(self.root/"none",authorized=True)
        self.assertEqual(parse_list(b"A:B:1xyz\n")[0],[{"line":1,"name":"A","enabled":True}])
    def test_cli(self):
        self.mod("Lua","scripts/main.lua");self.go(b"Lua : 1\n")
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(["ue4ss-review",str(self.root/"Mods"),"--authorized"]),0)
        (self.root/"p.dll").write_bytes(dll())
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(["skse-inspect",str(self.root/"p.dll"),"--runtime","1.6.1170","--authorized"]),1)

@unittest.skipUnless(sys.version_info>=(3,11),"tomllib")
class JarJarTests(v19.Base):
    LOADERS=v19.LoaderTests.LOADERS;go=v19.LoaderTests.go;reasons=v19.LoaderTests.reasons
    def bundle(self,mid,rows,deps=""):
        meta={"jars":[{"identifier":{"group":"org.example","artifact":a},"version":{"range":r,"artifactVersion":v},"path":f"META-INF/jarjar/{a}.jar","isObfuscated":False} for a,v,r,_ in rows]}
        return v19.toml(mid,deps=deps,files={"META-INF/jarjar/metadata.json":json.dumps(meta),**{f"META-INF/jarjar/{a}.jar":raw for a,_,_,raw in rows}})
    def test_bundled_mod_satisfies_dependency(self):
        for loader,name in (("neoforge","neoforge.mods.toml"),("forge","mods.toml")):
            raw=self.bundle("addon",[("lib","2.1","[2,3)",v19.toml("lib","2.1",name=name))],v19.need("addon","lib","[2,3)",**({"mandatory":True} if loader=="forge" else {})))
            if loader=="forge":raw=self.rename(raw)
            r=self.go(loader,{"a.jar":raw},["addon"]);self.assertEqual((r["status"],r["evidence"][0]["bundled"][0]["id"]),("catalog_ready","lib"),r["excluded"])
    def rename(self,raw):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:return v19.zipped({n.replace("neoforge.mods.toml","mods.toml"):z.read(n) for n in z.namelist()})
    def test_plain_library_and_version_choice(self):
        lib=v19.zipped({"a.class":b"x"})
        r=self.go("neoforge",{"a.jar":self.bundle("aa",[("util","1.5","[1,2)",lib)]),"b.jar":self.bundle("bb",[("util","1.2","[1.1,2)",lib)])},["aa","bb"])
        self.assertEqual(r["status"],"catalog_ready");self.assertEqual(r["evidence"][0]["bundled_libraries"][0]["identifier"],"org.example:util");self.assertEqual(r["evidence"][0]["bundled"],[])
        r=self.go("neoforge",{"a.jar":self.bundle("aa",[("util","1.5","[1.5,2)",lib)]),"b.jar":self.bundle("bb",[("util","1.2","[1.1,1.4)",lib)])},["aa","bb"])
        self.assertEqual(r["status"],"catalog_partial");self.assertIn("jarjar_no_common_version:org.example:util",r["evidence"][1]["notes"])
    def test_invalid_metadata_is_excluded(self):
        r=self.go("neoforge",{"a.jar":v19.toml("aa",files={"META-INF/jarjar/metadata.json":'{"jars":[{"path":"x"}]}'})},["aa"]);self.assertEqual(r["status"],"blocked");self.assertIn("jarjar",self.reasons(r)[0])

if __name__=="__main__":unittest.main()
