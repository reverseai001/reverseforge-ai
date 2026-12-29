#!/usr/bin/env bash
# Checks android_native.py with real tools on an original example: the DEX file comes from d8, the names from javac -h, the libraries from gcc for ARM64 and the facts from readelf and nm.
# Needs javac, aarch64-linux-gnu-gcc and R8_JAR (scripts/install-android-check-tools.sh gets it). Nothing of the package is run.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${R8_JAR:?Name the r8 jar with R8_JAR}"
work="$(mktemp -d)"; trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/java/org/example/native_1" "$work/classes" "$work/headers" "$work/dex"
cat > "$work/java/org/example/native_1/Mixer.java" <<'J'
package org.example.native_1;
public class Mixer {
    public native int add(int a, int b);
    public native int add(long a, String b, int[][] c);
    public static native String under_score(byte[] data);
    public native void \u00e7\u00e3o();
    native double missing(double x);
    public int plain() { return 3; }
    static class Inner { native void go(Mixer m, Object... all); }
}
J
javac --release 11 -h "$work/headers" -d "$work/classes" "$work/java/org/example/native_1/Mixer.java"
java -cp "$R8_JAR" com.android.tools.r8.D8 --min-api 26 --output "$work/dex" $(find "$work/classes" -name '*.class')
grep -ho 'Java_[A-Za-z0-9_]*' "$work"/headers/*.h | sort -u > "$work/names"
{ echo 'int helper(int a){return a*3;}'; grep -v missing "$work/names" | while read -r n; do echo "int $n(void *e,void *o){return helper((int)(long)o);}"; done; } > "$work/lib.c"
for page in 4096 16384; do aarch64-linux-gnu-gcc -shared -fPIC -nostdlib -Wl,-z,max-page-size=$page -Wl,-soname,libmixer.so "$work/lib.c" -o "$work/mixer-$page.so"; done
sed 's/helper((int)(long)o)/0/' "$work/lib.c" > "$work/late.c"; echo 'int JNI_OnLoad(void *v,void *r){return 65542;}' > "$work/onload.c"
aarch64-linux-gnu-gcc -shared -fPIC -nostdlib -Wl,-z,max-page-size=16384 -Wl,--hash-style=sysv -Wl,-z,now "$work/onload.c" -o "$work/late.so"
python3 - "$work" <<'P'
import re,subprocess,sys,zipfile
from pathlib import Path
from reverseforge import android_native as n
w=Path(sys.argv[1]);apk=w/"app.apk"
def stored(z,name,raw,align):
    i=zipfile.ZipInfo(name);here=z.fp.tell()+30+len(name);i.extra=b"\0"*((align-here%align)%align);z.writestr(i,raw)
with zipfile.ZipFile(apk,"w") as z:
    z.write(w/"dex/classes.dex","classes.dex");stored(z,"lib/arm64-v8a/libmixer.so",(w/"mixer-16384.so").read_bytes(),16384);stored(z,"lib/arm64-v8a/libold.so",(w/"mixer-4096.so").read_bytes(),4096);stored(z,"lib/arm64-v8a/liblate.so",(w/"late.so").read_bytes(),16384);stored(z,"lib/arm64-v8a/libmoved.so",(w/"late.so").read_bytes(),4096+16384)
r=n.libraries(apk,authorized=True);names=set((w/"names").read_text().split());lib={x["path"].split("/")[-1]:x for x in r["libraries"]}
found={x["function"] for m in r["methods"] for x in m["in"].values()};assert found==names-{m for m in names if "missing" in m},(names,found)
assert [m["method"] for m in r["methods"] if not m["in"]]==["missing"] and r["native_methods"]==len(names),r["methods"]
for file,name in (("mixer-16384.so","libmixer.so"),("mixer-4096.so","libold.so"),("late.so","liblate.so")):
    e=n.elf((w/file).read_bytes());real={l.split()[2]:int(l.split()[0],16) for l in subprocess.run(["aarch64-linux-gnu-nm","-D","--defined-only",w/file],capture_output=True,text=True,check=True).stdout.splitlines() if l.split()[1] in "Tt"}
    assert {k:v for k,v in e["exports"].items()}==real,(file,e["exports"],real)
    align={int(a,16) for a in re.findall(r"^\s+LOAD.*?(0x[0-9a-f]+)\s*$",subprocess.run(["readelf","-lW",w/file],capture_output=True,text=True,check=True).stdout,re.M)};assert min(align)==e["segment_alignment"],align
    assert e["machine"]=="arm64" and e["binds_at_start"]==(file=="late.so") and lib[name]["pages_16k"]==(file!="mixer-4096.so")
assert [lib[x]["ready_for_16k"] for x in ("libmixer.so","libold.so","liblate.so")]==[True,False,True],r["findings"]
print("Native libraries of a real package: names as javac writes them:",len(names),"| symbols as nm:",sum(x["exports"] for x in r["libraries"]),"| findings:",r["findings"])
print("ANDROID_NATIVE_OK")
P
