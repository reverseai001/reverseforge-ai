"""Compare original version test cases with the official Fabric public version API, never launch game/mods."""
import subprocess
import sys
import tempfile
from pathlib import Path
from reverseforge.fabric_metadata import matches,parse_range

CASES=[
    ("1.2.3","*"),("1.2.3",""),("1.2.3","1.2.3"),("1.2.3+mc1.20","=1.2.3"),
    ("1.2","1.2.0"),("1.20.1",">=1.20 <1.21"),("1.2.9","~1.2.3"),
    ("1.9.0","^1.2.3"),("0.9.0","^0.2.3"),("1.2.9","1.2.x"),
    ("1.2.3.7","1.2.3.x"),("1.21-rc.1","<1.21"),("1.21-rc.1",">=1.21-"),
    ("1.0-beta.10",">1.0-beta.2"),("1.0-beta",">1.0-9"),("release-a","release-a"),
    ("release-a",">=release-a"),("1.3-alpha","1.x"),("1.2.4","1.2.3"),
    ("1.21",">=1.20 <1.21"),("1.3.0","~1.2.3"),("2.0.0","^1.2.3"),
    ("1.3.0","1.2.x"),("1.2.4.0","1.2.3.x"),("1.21-rc.1","<1.21-"),
    ("1.21-rc.1",">=1.21"),("1.2.2","~1.2.3"),("release-b",">=release-a"),
    ("release-a",">=1.0"),("2.0-alpha","1.x"),
]
jar=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as td:
    p=Path(td)
    (p/"VersionOracle.java").write_text('''
import net.fabricmc.loader.api.Version;
import net.fabricmc.loader.api.metadata.version.VersionPredicate;
public class VersionOracle {
    public static void main(String[] args) throws Exception {
        for(int i=0;i<args.length;i+=2){
            System.out.println(VersionPredicate.parse(args[i+1]).test(Version.parse(args[i])));
        }
    }
}
''')
    subprocess.run(["javac","-cp",str(jar),str(p/"VersionOracle.java")],check=True,timeout=30)
    actual=subprocess.run(["java","-cp",str(p)+":"+str(jar),"VersionOracle",*[x for pair in CASES for x in pair]],capture_output=True,text=True,check=True,timeout=30).stdout.splitlines()
    assert len(actual)==len(CASES),actual
    differences=[]
    for (v,r),value in zip(CASES,actual):
        expected=str(matches(v,[parse_range(r)])).lower()
        if expected!=value:differences.append((v,r,expected,value))
    print("FABRIC_VERSION_API",len(CASES),"cases; differences:",differences)
    assert not differences,differences
