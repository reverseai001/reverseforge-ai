#!/usr/bin/env bash
# Checks android_set.py with real tools on an original example: aapt2 makes the manifests, bundletool the app bundle and the set of APKs, d8 the DEX file and gcc the libraries.
# Needs javac, aarch64-linux-gnu-gcc, R8_JAR (r8), AAPT2 (the program) and BUNDLETOOL_JAR (scripts/install-android-check-tools.sh gets the last three). No Android SDK, no device; nothing of the app is run.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${R8_JAR:?}" "${AAPT2:?}" "${BUNDLETOOL_JAR:?}"
work="$(mktemp -d)"; trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/{fw/res/values,classes,dex,out,java/org/example/parts,base/res/{values,values-de,drawable-hdpi,drawable-xhdpi},tools/res/values}
# The names and numbers of the framework that the manifests use, in a package of our own instead of android.jar.
python3 - "$work" <<'P'
import struct,sys,zlib
from pathlib import Path
w=Path(sys.argv[1]);a={"label":(0x01010001,"string|reference"),"name":(0x01010003,"string"),"exported":(0x01010010,"boolean"),"hasCode":(0x0101000c,"boolean"),"minSdkVersion":(0x0101020c,"integer|string"),"versionCode":(0x0101021b,"integer"),"versionName":(0x0101021c,"string"),"targetSdkVersion":(0x01010270,"integer|string"),"extractNativeLibs":(0x010104ea,"boolean"),"isFeatureSplit":(0x0101055b,"boolean"),"isSplitRequired":(0x01010591,"boolean"),"compileSdkVersion":(0x01010572,"integer"),"compileSdkVersionCodename":(0x01010573,"string"),"icon":(0x01010002,"reference")}
(w/"fw/res/values/attrs.xml").write_text("<resources>"+"".join(f'<public type="attr" name="{n}" id="{i:#010x}"/><attr name="{n}" format="{f}"/>' for n,(i,f) in a.items())+"</resources>")
(w/"fw/AndroidManifest.xml").write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="android"/>')
png=lambda n:b"\x89PNG\r\n\x1a\n"+b"".join(struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)) for t,d in ((b"IHDR",struct.pack(">IIBBBBB",n,n,8,2,0,0,0)),(b"IDAT",zlib.compress((b"\0"+b"\x20\x80\xc0"*n)*n)),(b"IEND",b"")))
for d,n in (("hdpi",12),("xhdpi",16)):(w/f"base/res/drawable-{d}/dot.png").write_bytes(png(n))
(w/"base/res/values/s.xml").write_text('<resources><string name="app">Parts</string></resources>');(w/"base/res/values-de/s.xml").write_text('<resources><string name="app">Teile</string></resources>');(w/"tools/res/values/s.xml").write_text('<resources><string name="tools">Tools</string></resources>')
head='<manifest xmlns:android="http://schemas.android.com/apk/res/android" xmlns:dist="http://schemas.android.com/apk/distribution" package="org.example.parts" android:versionCode="42" android:versionName="4.2"'
(w/"base/AndroidManifest.xml").write_text(head+'><uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35"/><uses-permission android:name="android.permission.INTERNET"/><application android:label="@string/app" android:icon="@drawable/dot" android:extractNativeLibs="false"><activity android:name="org.example.parts.Main" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/></intent-filter></activity></application></manifest>')
(w/"tools/AndroidManifest.xml").write_text(head+' split="tools" android:isFeatureSplit="true"><uses-sdk android:minSdkVersion="26" android:targetSdkVersion="35"/><dist:module dist:title="@string/app"><dist:delivery><dist:on-demand/></dist:delivery><dist:fusing dist:include="true"/></dist:module><application android:hasCode="false"/></manifest>')
P
cat > "$work/java/org/example/parts/Main.java" <<'J'
package org.example.parts;
public class Main { public native int twice(int a); native int nowhere(); public int plain() { return 1; } }
J
"$AAPT2" compile --dir "$work/fw/res" -o "$work/fw.zip"; "$AAPT2" link --manifest "$work/fw/AndroidManifest.xml" -o "$work/framework.apk" "$work/fw.zip"
for m in base tools; do "$AAPT2" compile --dir "$work/$m/res" -o "$work/$m.zip"; done
"$AAPT2" link --proto-format --auto-add-overlay -I "$work/framework.apk" --manifest "$work/base/AndroidManifest.xml" -o "$work/base.apk" "$work/base.zip"
"$AAPT2" link --auto-add-overlay -I "$work/framework.apk" --manifest "$work/base/AndroidManifest.xml" -o "$work/binary.apk" "$work/base.zip"
"$AAPT2" link --proto-format --auto-add-overlay --package-id 0x80 --allow-reserved-package-id -I "$work/framework.apk" -I "$work/binary.apk" --manifest "$work/tools/AndroidManifest.xml" -o "$work/tools.apk" "$work/tools.zip"
javac --release 11 -d "$work/classes" "$work/java/org/example/parts/Main.java"; java -cp "$R8_JAR" com.android.tools.r8.D8 --min-api 26 --output "$work/dex" $(find "$work/classes" -name '*.class')
echo 'int Java_org_example_parts_Main_twice(void*e,void*o,int a){return 2*a;}' > "$work/l.c"
aarch64-linux-gnu-gcc -shared -fPIC -nostdlib -Wl,-z,max-page-size=16384 "$work/l.c" -o "$work/arm64.so"; gcc -shared -fPIC -nostdlib -Wl,-z,max-page-size=16384 "$work/l.c" -o "$work/x64.so"
python3 - "$work" <<'P'
import sys,zipfile
from pathlib import Path
w=Path(sys.argv[1])
for m in ("base","tools"):
    with zipfile.ZipFile(w/f"{m}.apk") as src,zipfile.ZipFile(w/f"out/{m}.zip","w",zipfile.ZIP_DEFLATED) as z:
        for n in src.namelist():z.writestr("manifest/AndroidManifest.xml" if n=="AndroidManifest.xml" else n,src.read(n))
        if m=="base":z.write(w/"dex/classes.dex","dex/classes.dex");z.write(w/"arm64.so","lib/arm64-v8a/libparts.so");z.write(w/"x64.so","lib/x86_64/libparts.so")
P
java -jar "$BUNDLETOOL_JAR" build-bundle --modules="$work/out/base.zip,$work/out/tools.zip" --output="$work/app.aab"
keytool -genkeypair -keystore "$work/k" -storepass android -keypass android -alias a -keyalg RSA -dname CN=example -validity 30 >/dev/null 2>&1
java -jar "$BUNDLETOOL_JAR" build-apks --bundle="$work/app.aab" --output="$work/app.apks" --aapt2="$AAPT2" --ks="$work/k" --ks-key-alias=a --ks-pass=pass:android --key-pass=pass:android
java -jar "$BUNDLETOOL_JAR" dump manifest --bundle="$work/app.aab" > "$work/manifest.txt"
python3 - "$work" "$AAPT2" <<'P'
import re,subprocess,sys,tempfile,zipfile
from pathlib import Path
from reverseforge import android_binary,android_native,android_set
w=Path(sys.argv[1]);told=(w/"manifest.txt").read_text()
b=android_set.whole(w/"app.aab",authorized=True);m=b["manifest"];assert (b["format"],b["status"],b["findings"],[p["name"] for p in b["parts"]])==("aab","read",[],["base","tools"]),b
assert (m["package"],m["version_code"],m["version_name"],m["min_sdk"],m["target_sdk"])==("org.example.parts",*(int(re.search(k+r'="(\d+)"',told)[1]) if k!="versionName" else "4.2" for k in ("versionCode","versionName","minSdkVersion","targetSdkVersion"))),m
with zipfile.ZipFile(w/"binary.apk") as z:same=android_binary.manifest(z.read("AndroidManifest.xml"))
for k in same:assert k=="label" or same[k]==m[k],(k,same[k],m[k])
assert (b["features"],list(b["processors"]),b["dex_files"])==(["tools"],["arm64-v8a","x86_64"],1)
s=android_set.whole(w/"app.apks",authorized=True);kinds={p["name"]:p for p in s["parts"]};real={}
with zipfile.ZipFile(w/"app.apks") as z,tempfile.TemporaryDirectory() as t:
    for n in z.namelist():
        if not n.endswith(".apk"):continue
        text=subprocess.run([sys.argv[2],"dump","badging",z.extract(n,t)],capture_output=True,text=True).stdout;real[n]=(re.search(r"split='([^']*)'",text) or [0,""])[1]
mine={**{n:p for n,p in kinds.items()},**{p["name"]:p for p in s.get("other_forms",[])}};assert mine.keys()==real.keys(),(mine.keys(),real)
name=lambda p:"" if p["kind"]=="base" else p["feature"] if p["kind"]=="feature" else (p["of"]+"." if "of" in p else "")+"config."+(p.get("abi","").replace("-","_") or p.get("density") or p.get("language") or "?")
for n,p in kinds.items():assert name(p)==real[n],(n,p,real[n])
assert (s["status"],s["findings"],list(s["processors"]),s["features"])==("read",[],["arm64-v8a","x86_64"],["tools"]) and {"de"}<=set(s["languages"]) and {"hdpi","xhdpi"}<=set(s["densities"]),s
n=android_native.libraries(w/"app.apks",authorized=True);assert (n["linked"],n["native_methods"],n["abis"])==(1,2,["arm64-v8a","x86_64"]) and len(n["methods"][0]["in"])==2,n["methods"]
print("Parts as aapt2 names them:",len(real),"|",sorted(set(real.values()))[:6],"... | processors:",list(s["processors"]),"| other forms:",len(s.get("other_forms",[])));print("Java method and native function found in different parts:",list(n["methods"][0]["in"])[0]);print("ANDROID_SET_OK")
P
