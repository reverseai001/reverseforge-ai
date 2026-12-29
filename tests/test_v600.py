"""An Android app in several parts. The packages here are written by hand; scripts/verify-android-set.sh checks real ones, made by aapt2 and bundletool."""
import io
import json
import unittest
import zipfile
from reverseforge import android_native,android_set
from tests.test_v24 import app,axml
from tests.test_v560 import Base
from tests.test_v580 import dex,library

def apk(split=None,package="org.example.app",files=(),manifest=True):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        if manifest:z.writestr("AndroidManifest.xml",axml(app(package=package,split=split)))
        for n,raw in dict(files).items():z.writestr(n,raw)
    return b.getvalue()
def number(v):
    out=b""
    while v>127:out+=bytes([v&127|128]);v>>=7
    return out+bytes([v])
def field(n,raw):return number(n<<3|2)+number(len(raw))+raw
def node(tag,attrs=(),*inside):return field(1,field(3,tag.encode())+b"".join(field(4,field(2,k.encode())+field(3,v.encode())+number(5<<3)+number(77)) for k,v in dict(attrs).items())+b"".join(field(5,x) for x in inside))
BASE={"classes.dex":dex([("go",[],True)])};LIB={"lib/arm64-v8a/libx.so":library({"Java_org_example_App_11_go":0x100})}

class Parts(Base):
    def pack(self,files,name="a.xapk"):
        p=self.root/name
        with zipfile.ZipFile(p,"w") as z:
            for n,raw in files.items():z.writestr(n,raw)
        return p
    def test_parts_make_one_app(self):
        p=self.pack({"org.example.app.apk":apk(files=BASE),"config.arm64_v8a.apk":apk("config.arm64_v8a",files=LIB),"config.pt.apk":apk("config.pt"),"config.xxhdpi.apk":apk("config.xxhdpi"),"camera.apk":apk("camera"),"c2.apk":apk("camera.config.de"),"main.1.org.example.app.obb":b"x","manifest.json":json.dumps({"package_name":"org.example.app","split_apks":[{"file":"config.pt.apk","id":"config.pt"}]})})
        r=android_set.whole(p,authorized=True);self.assertEqual((r["status"],r["format"],r["manifest"]["package"],r["findings"]),("read","apk set","org.example.app",[]));self.assertEqual((r["processors"],r["languages"],r["densities"],r["features"],r["dex_files"],r["extra_data"]),({"arm64-v8a":["libx.so"]},["de","pt"],["xxhdpi"],["camera"],1,["main.1.org.example.app.obb"]))
        self.assertEqual({x["name"]:(x["kind"],x.get("of")) for x in r["parts"]}["c2.apk"],("config","camera"))
        n=android_native.libraries(p,authorized=True);self.assertEqual((n["linked"],n["methods"][0]["in"]),(1,{"config.arm64_v8a.apk!lib/arm64-v8a/libx.so":{"function":"Java_org_example_App_11_go","address":"0x100"}}))
        code,out,_=self.cli("apk-parts",p,"--authorized");self.assertEqual((code,json.loads(out)["kind"]),(0,"apk-whole"));self.assertEqual(self.cli("apk-parts",p)[0],2)
    def test_what_does_not_fit_is_told(self):
        x64={"lib/x86_64/liby.so":library({},machine=62),"lib/x86_64/libx.so":library({},machine=62)}
        r=android_set.whole(self.pack({"b.apk":apk("config.arm64_v8a",files=LIB),"c.apk":apk("config.x86_64",package="org.other",files=x64),"d.apk":apk("config.x86_64"),"e.apk":apk(manifest=False),"manifest.json":json.dumps({"split_apks":[{"file":"gone.apk"}]})}),authorized=True);text=" ".join(r["findings"])
        for x in ("base of the app is not here","different package names: org.example.app, org.other","are the same part","gone.apk","arm64-v8a has no liby.so","e.apk: no manifest"):self.assertIn(x,text)
        self.assertEqual(r["status"],"partial")
    def test_other_forms_of_a_part_are_not_counted_twice(self):
        r=android_set.whole(self.pack({"splits/base-master.apk":apk(files=BASE),"splits/base-master_2.apk":apk(files=BASE),"standalones/standalone.apk":apk(files={**BASE,**LIB}),"toc.pb":b"x"},"a.apks"),authorized=True)
        self.assertEqual((len(r["parts"]),r["dex_files"],[x["name"] for x in r["other_forms"]],r["findings"]),(1,1,["splits/base-master_2.apk","standalones/standalone.apk"],[]))
    def test_modules_of_a_bundle(self):
        head=lambda *inside:node("manifest",{"package":"org.example.app","versionCode":"7","versionName":"1.5"},node("uses-sdk",{"minSdkVersion":"26","targetSdkVersion":"35"}),*inside);main=head(node("uses-permission",{"name":"android.permission.INTERNET"}),node("application",{"debuggable":"true"},node("activity",{"name":"org.example.Main","exported":"true"})))
        files={"BundleConfig.pb":b"x","base/manifest/AndroidManifest.xml":main,"base/dex/classes.dex":BASE["classes.dex"],"base/lib/arm64-v8a/libflutter.so":b"x","tools/manifest/AndroidManifest.xml":head(),"BUNDLE-METADATA/x/y":b""}
        r=android_set.whole(self.pack(files,"a.aab"),authorized=True);m=r["manifest"];self.assertEqual((r["format"],r["status"],m["package"],m["version_code"],m["min_sdk"],m["debuggable"],m["permissions"],m["components"][0]["exported"]),("aab","read","org.example.app",7,26,True,["android.permission.INTERNET"],True))
        self.assertEqual((r["features"],r["dex_files"],r["processors"],r["frameworks"][0]["framework"]),(["tools"],1,{"arm64-v8a":["libflutter.so"]},"flutter"))
        with self.assertRaisesRegex(ValueError,"holds modules"):android_native.libraries(self.root/"a.aab",authorized=True)
        for bad in (b"\xff"*30,main[:-3],node("x"),b""):
            r=android_set.whole(self.pack({**files,"base/manifest/AndroidManifest.xml":bad},"b.aab"),authorized=True);self.assertEqual(r["status"],"partial",bad);self.assertIn("cannot be read",r["findings"][0])
        deep=b""
        for _ in range(60):deep=node("a",{},deep) if deep else node("a")
        with self.assertRaisesRegex(ValueError,"cap"):android_set.proto_elements(deep)
    def test_one_apk_and_other_files(self):
        p=self.root/"one.apk";p.write_bytes(apk(files={**BASE,**LIB}));r=android_set.whole(p,authorized=True);self.assertEqual((r["format"],len(r["parts"]),r["findings"]),("apk",1,[]))
        with self.assertRaisesRegex(ValueError,"no Android package"):android_set.whole(self.pack({"x.txt":b"x"},"x.zip"),authorized=True)
        with self.assertRaises(ValueError):android_set.whole(p,authorized=False)
if __name__=="__main__":unittest.main()
