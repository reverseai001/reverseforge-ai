"""Compare maven_versions with the official maven-artifact library. Usage: script.py DIRECTORY_WITH_MAVEN_JARS"""
import itertools
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from reverseforge import maven_versions as maven

JAVA='''
import org.apache.maven.artifact.versioning.*;
public class Oracle{public static void main(String[] a)throws Exception{
 java.io.BufferedReader r=new java.io.BufferedReader(new java.io.InputStreamReader(System.in));String l;
 while((l=r.readLine())!=null){String[] p=l.split("\\t",-1);
  if(p[0].equals("C"))System.out.println(Integer.signum(new ComparableVersion(p[1]).compareTo(new ComparableVersion(p[2]))));
  else try{System.out.println(VersionRange.createFromVersionSpec(p[1]).containsVersion(new DefaultArtifactVersion(p[2])));}
  catch(InvalidVersionSpecificationException e){System.out.println("invalid");}}}}
'''
random.seed(19)
versions="1 1.0 1.0.0 1.20.1 1.20.2-1.0.0 1.0-alpha 1.0-alpha-1 1.0a1 1.0b2 1.0-beta.2 1.0-m3 1.0-rc1 1.0-cr1 1.0-SNAPSHOT 1.0-ga 1.0-final 1.0.RELEASE 1.0-sp 1.0-sp1 1.0-xyz 1.0.xyz2 1.0-1 1.0.1 1-1.0.0 0.0NONE 52 52.0.3 21.1.77-beta 2.0- 1..2 01.02 1.0+build5 1.0-abc-2 1.0.0.X1 1.0.0-X2 12345678901234567890".split()
named=len(versions)
for _ in range(400):
    s=random.choice("012")
    for _ in range(random.randint(0,4)):s+=random.choice([".","-",""])+random.choice("0 1 2 10 a b rc alpha beta sp ga x foo snapshot".split())
    versions.append(s)
ranges=["*","1.0","[1.0]","(1.0)","[1.0,2.0)","(1,2]","[1,)","(,2]","(,1.0],[1.2,)","[1.20,1.21)","[52,)","[2,1]","[1,1]","(1,1)","[1,2),(2,3]","[1,3],[2,4]","[1.0,2.0","(,)","[1.0-alpha,1.0]","[1,2]3"]
pairs=[("C",a,b) for a,b in itertools.product(versions[:named],repeat=2)]+[("C",random.choice(versions),random.choice(versions)) for _ in range(20000)]
pairs+=[("R",r,v) for r in ranges for v in versions[:120]]
cp=str(Path(sys.argv[1]).resolve())+"/*"
with tempfile.TemporaryDirectory() as td:
    (Path(td)/"Oracle.java").write_text(JAVA)
    subprocess.run(["javac","-cp",cp,str(Path(td)/"Oracle.java")],check=True,timeout=60,capture_output=True)
    actual=subprocess.run(["java","-cp",td+":"+cp,"Oracle"],input="\n".join("\t".join(p) for p in pairs)+"\n",capture_output=True,text=True,check=True,timeout=120).stdout.splitlines()
assert len(actual)==len(pairs)
bad=[]
for (kind,a,b),value in zip(pairs,actual):
    if kind=="C":mine=str(maven.compare(a,b))
    else:
        try:mine=str(maven.contains(maven.parse_range(a),b)).lower()
        except ValueError:mine="invalid"
    if mine!=value:bad.append((kind,a,b,mine,value))
print("MAVEN_VERSION_API",len(pairs),"pairs; differences:",bad[:20])
assert not bad
