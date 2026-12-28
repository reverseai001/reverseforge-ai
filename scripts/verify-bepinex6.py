"""Compare bepinex-review with the real BepInEx 6 chainloader on random original plugins. Needs the .NET 8 SDK and network access to NuGet.
Usage: verify-bepinex6.py [folders]. The loader only runs plugins generated here."""
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from reverseforge.bepinex import review
from reverseforge.semver import parse,satisfies

VERSION="6.0.0-be.794"
PROJECT=f'''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework><RestoreAdditionalProjectSources>https://nuget.bepinex.dev/v3/index.json</RestoreAdditionalProjectSources></PropertyGroup>
<ItemGroup><PackageReference Include="BepInEx.NET.Common" Version="{VERSION}"/><PackageReference Include="Microsoft.CodeAnalysis.CSharp" Version="4.8.0"/></ItemGroup></Project>'''
PROGRAM='''using System;using System.IO;using System.Linq;using System.Reflection;using System.Collections.Generic;using BepInEx;using BepInEx.Bootstrap;using BepInEx.NET.Common;using Microsoft.CodeAnalysis;using Microsoft.CodeAnalysis.CSharp;
public class Loader:BaseChainloader<BasePlugin>{public List<string> Loaded=new();
 public override BasePlugin LoadPlugin(PluginInfo i,Assembly a){Loaded.Add(i.Metadata.GUID+"@"+i.Metadata.Version);return null;}}
public static class P{public static void Main(string[] a){
 var parse=typeof(BepInPlugin).GetMethod("TryParseLongVersion",BindingFlags.NonPublic|BindingFlags.Static);
 foreach(var l in File.ReadAllLines(a[0]+"/ranges.txt")){var x=l.Split('\\t');string r;try{r=new SemanticVersioning.Range(x[0]).IsSatisfied((SemanticVersioning.Version)parse.Invoke(null,new object[]{x[1]})).ToString();}catch{r="error";}Console.WriteLine("R\\t"+r);}
 var refs=((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")).Split(Path.PathSeparator).Select(p=>MetadataReference.CreateFromFile(p)).ToArray();
 Paths.SetExecutablePath(Path.Combine(a[0],"Demo.exe"),a[0]);
 foreach(var d in Directory.GetDirectories(a[0]+"/plugins").OrderBy(x=>x,StringComparer.Ordinal)){
  var n=Path.GetFileName(d);var r=CSharpCompilation.Create("P"+n,new[]{CSharpSyntaxTree.ParseText(File.ReadAllText(d+"/p.cs"))},refs,new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary)).Emit(d+"/p.dll");
  if(!r.Success)throw new Exception(string.Join("\\n",r.Diagnostics));var l=new Loader();string s;try{l.LoadPlugins(d);s=string.Join(" ",l.Loaded);}catch(Exception e){s="error "+e.GetType().Name;}Console.WriteLine("L\\t"+n+"\\t"+s);}}}
'''
RANGES=["1.2.3",">1.2.3",">=1.2.3","<1.2.3","<=1.2.3","^1.2.3","~1.2.3","^0.2.3","^0.0.3","1.x","1.2.*","*","1","1.2","~1","^1.2","^0","^0.0","1.0.0 - 2.0.0","1.0 - 2","1.2.3 - 2.3",">=1.0.0 <2.0.0","1.0.0 || 2.0.0",">1.2","<=1.2","<1.2",">=1.2.3-beta","^1.2.3-beta.2","> 1.0.0  < 2.0.0","v1.2.3","1.2.3-beta - 2.0.0","=1"]
VERSIONS=["1.2.3","1.2.4","1.2","1.3.0","2.0.0","0.2.3","0.3.0","0.0.3","1.0.0","1.2.3-beta","1.2.3-beta.2","1.2.3-beta.10","1.2.4-alpha","2.0.0-rc","2.3.9","2.4.0","1.0.1.7","0.0.0"]

def folder(rng):
    """Between two and seven plugins with random versions, dependencies, exclusions and process filters."""
    ids=rng.sample(["a","B","c","d.x","E","f","g"],rng.randint(2,7));out=["using BepInEx;using BepInEx.NET.Common;"];n=0
    for i in ids:
        for v in rng.sample(VERSIONS,2 if rng.random()<.2 else 1):
            n+=1;marks=[f'BepInPlugin("{i}","{i}","{v}")']
            for d in rng.sample([x for x in [*ids,"gone"] if x!=i],rng.choice((0,0,1,1,2)) if len(ids)>1 else 0):
                kind=rng.random();marks.append(f'BepInDependency("{d}")' if kind<.4 else f'BepInDependency("{d}",BepInDependency.DependencyFlags.SoftDependency)' if kind<.65 else f'BepInDependency("{d}","{rng.choice(RANGES)}")')
            if rng.random()<.1:marks.append(f'BepInIncompatibility("{rng.choice(ids)}")')
            if rng.random()<.15:marks.append(f'BepInProcess("{rng.choice(("Demo.exe","demo","Other"))}")')
            out.append(f'[{",".join(marks)}] public class P{n}:BasePlugin{{public override void Load(){{}}}}')
    return "\n".join(out)

def main(count):
    rng=random.Random(6)
    with tempfile.TemporaryDirectory(prefix="rf-bepinex6-") as t:
        root=Path(t);app=root/"app";app.mkdir();(app/"h.csproj").write_text(PROJECT);(app/"h.cs").write_text(PROGRAM);data=root/"data"
        for i in range(count):d=data/"plugins"/f"{i:04d}";d.mkdir(parents=True);(d/"p.cs").write_text(folder(rng))
        pairs=[(r,v) for r in RANGES for v in VERSIONS];(data/"ranges.txt").write_text("".join(f"{r}\t{v}\n" for r,v in pairs))
        p=subprocess.run(["dotnet","run","-c","Release","--project",str(app),"--",str(data)],capture_output=True,text=True,timeout=600)
        if p.returncode:raise SystemExit(p.stdout[-3000:]+p.stderr[-2000:])
        lines=[l.split("\t") for l in p.stdout.splitlines()];real=[l[1] for l in lines if l[0]=="R"];bad=[(q,w) for q,w in zip(pairs,real) if str(satisfies(q[1],q[0]))!=w]
        assert len(real)==len(pairs) and not bad,bad[:10]
        rows=[l for l in lines if l[0]=="L"];assert len(rows)==count,len(rows);seen=loaded=cycles=0
        for _,name,want in rows:
            r=review(data/"plugins"/name,authorized=True,process="Demo.exe");versions={}
            cycle=any(i["kind"]=="dependency_cycle" for i in r["issues"]);got=" ".join(r["load_order"]);names=" ".join(x.partition("@")[0] for x in want.split());cycles+=cycle
            assert r["loader"]=="6" and not r["undecided"] and (want.startswith("error")==cycle) and (cycle or got==names),(name,want,got,r["not_loaded"],(data/"plugins"/name/"p.cs").read_text())
            loaded+=len(r["load_order"]);seen+=1
        print(f"BEPINEX6_LOADER_OK {VERSION}: {seen} folders, {loaded} plugins loaded in the same order, {cycles} cycles, {len(pairs)} range checks")

if __name__=="__main__":main(int(sys.argv[1]) if len(sys.argv)>1 else 400)
