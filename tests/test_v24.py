import json
import random
import shutil
import struct
import sys
import unittest
import unittest.mock
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
from reverseforge import android_build,android_evidence,android_project,android_spec
from reverseforge.android_apk import classes,intake
from reverseforge.android_binary import elements,manifest
from reverseforge.evidence import load_packet,prepare
from reverseforge.projects import init,status as ledger
from reverseforge.proposals import validate

EXAMPLE=Path(__file__).parents[1]/"examples/android/pilot"
IDS={"name":0x01010003,"debuggable":0x0101000f,"exported":0x01010010,"minSdkVersion":0x0101020c,"versionCode":0x0101021b,"versionName":0x0101021c,"targetSdkVersion":0x01010270}

def axml(tree,strip=False):
    """Binary manifest from (tag, attributes, children). strip leaves out attribute names, as some packers do."""
    keys=sorted(IDS);strings=list(keys)
    def s(v):
        if v not in strings:strings.append(v)
        return strings.index(v)
    body=b""
    def walk(node):
        nonlocal body
        tag,attrs,kids=node;rows=[]
        for k,v in attrs.items():
            key=s(k);rows.append(struct.pack("<IIIHBBI",0xffffffff,key,s(v) if isinstance(v,str) else 0xffffffff,8,0,3 if isinstance(v,str) else 0x12 if isinstance(v,bool) else 0x10,s(v) if isinstance(v,str) else 0xffffffff if v is True else int(v)))
        body+=struct.pack("<HHIII",0x102,16,36+20*len(rows),1,0xffffffff)+struct.pack("<IIHHHHHH",0xffffffff,s(tag),20,20,len(rows),0,0,0)+b"".join(rows)
        for k in kids:walk(k)
        body+=struct.pack("<HHIIIII",0x103,16,24,1,0xffffffff,0xffffffff,s(tag))
    walk(tree);data=b"";offsets=[]
    for i,v in enumerate(strings):
        offsets.append(len(data));v="" if strip and i<len(keys) else v;data+=struct.pack("<H",len(v))+v.encode("utf-16-le")+b"\0\0"
    data+=b"\0"*(-len(data)%4);start=28+4*len(strings);pool=struct.pack("<HHIIIIII",1,28,start+len(data),len(strings),0,0,start,0)+b"".join(struct.pack("<I",o) for o in offsets)+data
    ids=struct.pack("<HHI",0x180,8,8+4*len(keys))+b"".join(struct.pack("<I",IDS[k]) for k in keys);return struct.pack("<HHI",3,8,8+len(pool)+len(ids)+len(body))+pool+ids+body

def app(package="org.example.app",split=None,debuggable=False):
    act=("activity",{"name":package+".Main","exported":True},[("intent-filter",{},[("action",{"name":"android.intent.action.MAIN"},[])])])
    return ("manifest",{"package":package,"versionCode":7,"versionName":"1.4",**({"split":split} if split else {})},[("uses-sdk",{"minSdkVersion":24,"targetSdkVersion":36},[]),("uses-permission",{"name":"android.permission.INTERNET"},[]),("application",{"debuggable":debuggable},[act,("service",{"name":package+".Sync"},[])])])

def dex(rows):
    """Small DEX with names only. rows: (class, parent, [methods])."""
    strings=sorted({x for c,p,m in rows for x in (c,p,*m)});types=sorted({x for c,p,_ in rows for x in (c,p)});methods=[(types.index(c),strings.index(n)) for c,_,m in rows for n in m]
    at=0x70;s_at=at;t_at=s_at+4*len(strings);m_at=t_at+4*len(types);c_at=m_at+8*len(methods);data=c_at+32*len(rows);tail=b"";offs=[]
    for v in strings:offs.append(data+len(tail));tail+=bytes([len(v)])+v.encode()+b"\0"
    defs=b"";n=0
    for c,p,m in rows:
        where=data+len(tail);tail+=bytes([0,0,0,len(m)])
        for i,_ in enumerate(m):tail+=(bytes([n]) if i==0 else b"\1")+b"\1\0"
        n+=len(m);defs+=struct.pack("<8I",types.index(c),1,types.index(p),0,0xffffffff,0,where if m else 0,0)
    head=b"dex\n035\0"+bytes(24)+struct.pack("<3I",data+len(tail),0x70,0x12345678)+bytes(12)+struct.pack("<12I",len(strings),s_at,len(types),t_at,0,0,0,0,len(methods),m_at,len(rows),c_at)+bytes(8)
    return head+b"".join(struct.pack("<I",o) for o in offs)+b"".join(struct.pack("<I",strings.index(t)) for t in types)+b"".join(struct.pack("<HHI",t,0,n) for t,n in methods)+defs+tail

DEX=dex([("Lorg/example/app/Main;","Landroid/app/Activity;",["<init>","onCreate"]),("Lorg/example/app/a;","Ljava/lang/Object;",["b"])])

class Android(v19.Base):
    def apk(self,name="a.apk",files=None,tree=None):
        p=self.root/name
        with zipfile.ZipFile(p,"w") as z:
            if tree is not False:z.writestr("AndroidManifest.xml",axml(tree or app()))
            for k,v in {"classes.dex":DEX,**(files or {})}.items():z.writestr(k,v)
        return p
    def packet(self):
        def read(command,timeout=30):return {"status":"ok","tool":command[0],"stdout":".class public Lorg/example/app/a;\n.method public b()V\n","stderr":"","truncated":False}
        sdk=self.root/"sdk/cmdline-tools/latest";(sdk/"bin").mkdir(parents=True);(sdk/"bin/apkanalyzer").write_text("");(sdk/"source.properties").write_text("Pkg.Revision=19.0\n")
        with unittest.mock.patch.object(android_evidence,"run_tool",read):self.run_report=android_evidence.collect(self.apk(),self.root/"run",["org.example.app.a"],authorized=True,sdk=self.root/"sdk")
        self.packet_path=self.root/"packet/packet.json";return prepare(self.root/"run",self.root/"packet",authorized=True)
    def spec(self,change=None):
        d=json.loads((EXAMPLE/"spec.json").read_text());d["packet_id"]=self.packet()["packet_id"] if not hasattr(self,"packet_path") else load_packet(self.packet_path)["packet_id"]
        if change:change(d)
        p=self.root/"spec.json";p.write_text(json.dumps(d));return p

class IntakeTests(Android):
    def test_identity_and_components(self):
        r=intake(self.apk(),authorized=True);m=r["manifest"];self.assertEqual((r["status"],m["package"],m["version_code"],m["version_name"],m["min_sdk"],m["target_sdk"],m["permissions"]),("read","org.example.app",7,"1.4",24,36,["android.permission.INTERNET"]))
        self.assertEqual([(c["kind"],c["exported"],c["actions"]) for c in m["components"]],[("activity",True,["android.intent.action.MAIN"]),("service",None,[])]);self.assertEqual(r["frameworks"][0]["framework"],"android-native")
        with self.assertRaises(ValueError):intake(self.apk(),authorized=False)
    def test_manifest_without_attribute_names(self):self.assertEqual(manifest(axml(app(debuggable=True),strip=True)),manifest(axml(app(debuggable=True))));self.assertTrue(manifest(axml(app(debuggable=True)))["debuggable"])
    def test_classes(self):
        r=classes(self.apk(),authorized=True);self.assertEqual([(c["name"],c["parent"],c["methods"]) for c in r["classes"]],[("org.example.app.Main","android.app.Activity",["<init>","onCreate"]),("org.example.app.a","java.lang.Object",["b"])])
        r=classes(self.apk("b.apk",{"classes2.dex":b"broken"}),authorized=True,contains="main");self.assertEqual((r["status"],r["matching"],r["unreadable"][0]["dex"]),("partial",1,"classes2.dex"))
    def test_frameworks(self):
        hermes=bytes.fromhex("c61fbc03c103191f")+bytes(20)
        for want,files in ((("flutter","aot"),{"lib/arm64-v8a/libflutter.so":b"x","lib/arm64-v8a/libapp.so":b"x","assets/flutter_assets/a":b""}),(("react-native","hermes-bytecode"),{"lib/arm64-v8a/libhermes.so":b"x","assets/index.android.bundle":hermes}),(("react-native","javascript"),{"lib/arm64-v8a/libjsc.so":b"x","assets/index.android.bundle":b"var a=1"}),(("unity","il2cpp"),{"lib/arm64-v8a/libunity.so":b"x","lib/arm64-v8a/libil2cpp.so":b"x"}),(("cordova","web"),{"assets/www/cordova.js":b""})):
            f=intake(self.apk("f.apk",files),authorized=True)["frameworks"];self.assertEqual([(x["framework"],x["variant"],x["classification"]) for x in f],[(*want,"inferred")])
    def test_other_formats(self):
        self.assertEqual(intake(self.apk(tree=app(split="config.arm64_v8a")),authorized=True)["status"],"split_only")
        r=intake(self.apk("s.apks",{"base.apk":b""},tree=False),authorized=True);self.assertEqual((r["status"],r["format"]),("unsupported_format","apk_set"));r=intake(self.apk("b.aab",{"BundleConfig.pb":b""},tree=False),authorized=True);self.assertEqual(r["format"],"app_bundle")
        self.assertEqual(intake(self.apk("z.zip",tree=False),authorized=True)["status"],"not_an_android_package")
    def test_unsafe_archives(self):
        with self.assertRaises(ValueError):intake(self.apk("u.apk",{"../x":b""}),authorized=True)
        p=self.apk("d.apk")
        with self.assertWarns(UserWarning),zipfile.ZipFile(p,"a") as z:z.writestr("classes.dex",b"second")
        with self.assertRaises(ValueError):intake(p,authorized=True)
        self.assertEqual(intake(self.apk("c.apk",{"res/a.xml":b"","res/A.xml":b""}),authorized=True)["status"],"read")
    def test_damaged_files_fail_cleanly(self):
        rng=random.Random(24);x=axml(app());good=0
        for i in range(1500):
            a,b=bytearray(x),bytearray(DEX)
            for raw in (a,b):
                for _ in range(rng.choice((1,3,12))):raw[rng.randrange(len(raw))]=rng.choice((0,255,rng.randrange(256)))
            if i%5==0:a=a[:rng.randrange(len(a))];b=b[:rng.randrange(len(b))]
            try:manifest(bytes(a));good+=1
            except ValueError:pass
            if i%5==0:
                p=self.root/"x.apk"
                with zipfile.ZipFile(p,"w") as z:z.writestr("AndroidManifest.xml",bytes(a));z.writestr("classes.dex",bytes(b))
                raw=bytearray(p.read_bytes());raw[rng.randrange(len(raw))]=rng.randrange(256);p.write_bytes(raw)
                for f in (intake,classes):
                    try:f(p,authorized=True);good+=1
                    except ValueError:pass
        self.assertGreater(good,0)
        with self.assertRaises(ValueError):elements(b"<manifest/>")

class EvidenceTests(Android):
    def test_packet_and_proposal(self):
        p=self.packet();self.assertEqual((self.run_report["status"],self.run_report["tool_version"]),("ok","cmdline-tools 19.0"));self.assertEqual(p["selected_functions"][0]["name"],"org.example.app.a");facts={r["fact"]:r for r in p["android"]}
        self.assertEqual((facts["identity"]["classification"],facts["framework"]["classification"]),("observed","inferred"));self.assertIn("A-numbered",(self.root/"packet/TASK.md").read_text())
        def go(kind,ref):
            q=self.root/"p.json";q.write_text(json.dumps({"schema_version":1,"packet_id":p["packet_id"],"agent":"claude","files":[{"path":"Logic.kt","content":"object Logic"}],"claims":[{"id":"c","classification":kind,"statement":"s","evidence_ids":[ref]}]}));return validate(self.packet_path,q)["status"]
        self.assertEqual([go("observed","F0001"),go("observed",facts["identity"]["evidence_id"]),go("observed",facts["framework"]["evidence_id"]),go("inferred",facts["framework"]["evidence_id"]),go("observed","A0099")],["ready_for_human_review"]*2+["invalid","ready_for_human_review","invalid"])
    def test_tool_failure_is_reported(self):
        with unittest.mock.patch.object(android_evidence,"run_tool",lambda c,timeout=30:{"status":"error","tool":"x","stdout":"","stderr":"no such class"}):
            (self.root/"sdk/cmdline-tools/latest/bin").mkdir(parents=True);(self.root/"sdk/cmdline-tools/latest/bin/apkanalyzer").write_text("");r=android_evidence.collect(self.apk(),self.root/"r",["org.example.app.a"],authorized=True,sdk=self.root/"sdk")
        self.assertEqual((r["status"],r["failed_classes"]),("error",["org.example.app.a"]))
        for names in ([],["a b"],["-x"],["a","a"]):
            with self.assertRaises(ValueError):android_evidence.collect(self.apk(),self.root/"q",names,authorized=True,sdk=self.root/"sdk")
        with self.assertRaises(ValueError):android_evidence.collect(self.apk(),self.root/"q",["a"],authorized=True)

class SpecTests(Android):
    def problems(self,change):return android_spec.check(self.spec(change),self.packet_path)["problems"]
    def test_pilot_is_ready(self):r=android_spec.check(self.spec(),self.packet_path);self.assertEqual((r["status"],r["requirements"]),("ready",{"observed":2,"inferred":0,"original":1}))
    def test_problems(self):
        framework=next(r["evidence_id"] for r in self.packet()["android"] if r["classification"]=="inferred")
        for change,part in ((lambda d:d["app"].update(package="org.example.app"),"own package"),(lambda d:d["app"].update(package="org.fun.x"),"package"),(lambda d:d["requirements"][0].update(evidence_ids=[]),"needs evidence"),(lambda d:d["requirements"][0].update(evidence_ids=[framework]),"inferred facts"),(lambda d:d["requirements"][0].update(evidence_ids=["F0009"]),"unknown evidence"),
                            (lambda d:d["functions"].pop(),"no function covers"),(lambda d:d["functions"][1]["cases"][0].update(returns=1.5),"does not fit"),(lambda d:d["functions"][1]["cases"][0].update(returns=True),"does not fit"),(lambda d:d["functions"][0].update(name="object"),"invalid name"),(lambda d:d["functions"][0]["cases"].clear(),"2–100"),(lambda d:d.update(packet_id="0"*64),"different evidence"),(lambda d:d.update(extra=1),"Unsupported"),(lambda d:d["app"].update(name='@x'),"app name")):
            found=self.problems(change);self.assertTrue(any(part in x for x in found),(part,found))
    def test_template(self):
        self.packet();r=android_spec.template(self.packet_path,self.root/"t.json",authorized=True);self.assertIn("F0001",r["evidence_ids"]);self.assertEqual(android_spec.check(self.root/"t.json",self.packet_path)["status"],"invalid")

class ProjectTests(Android):
    def make(self,logic=EXAMPLE/"Logic.kt",change=None,name="app"):
        p=self.root/name;self.report=android_project.scaffold(self.spec(change),self.packet_path,p,authorized=True,logic=logic);return p
    def test_scaffold(self):
        p=self.make();self.assertEqual((self.report["logic"],self.report["cases"]),("supplied",9));test=next(p.rglob("ContractTest.kt")).read_text();self.assertIn("assertEquals((3.11), Logic.toMiles((5.0)), 1e-9)",test);self.assertEqual(test.count("@Test"),9);android_project.read(p)
        stub=next(self.make(None,name="stub").rglob("Logic.kt")).read_text();self.assertIn("fun hikeMinutes(distance: Double, climb: Int): Int = TODO(",stub)
        everything="".join(f.read_text() for f in p.rglob("*") if f.is_file());self.assertNotIn(".method public b",everything)
    def test_text_cannot_leave_its_literal(self):
        bad='a"${x}\\\n\u2028é😀';lit=android_project.text(bad);self.assertRegex(lit,r'^"(?:[ !#%-\[\]-~]|\\["\\$]|\\u[0-9a-f]{4})*"$');self.assertEqual(json.loads(lit.replace("\\$","$")),bad)
        self.assertEqual([android_project.literal(k,v) for k,v in (("long",-2**63),("int",-2**31),("int",-3),("double",1),("boolean",True))],["Long.MIN_VALUE","Int.MIN_VALUE","(-3)","(1.0)","true"])
        p=self.make(change=lambda d:d["app"].update(name='A & "B" <c>'));self.assertIn("A &amp;",next(p.rglob("AndroidManifest.xml")).read_text())
    def test_changed_projects_are_refused(self):
        p=self.make();logic=next(p.rglob("Logic.kt"));logic.write_text(logic.read_text()+"\n// edited\n");android_project.read(p)
        gradle=p/"app/build.gradle.kts";text=gradle.read_text();gradle.write_text(text+'\nprintln("x")\n');m=json.loads((p/"android-project.json").read_text())
        for f in m["files"]:f["sha256"]=__import__("hashlib").sha256((p/f["path"]).read_bytes()).hexdigest()
        (p/"android-project.json").write_text(json.dumps(m))
        with self.assertRaises(ValueError):android_project.read(p)
        gradle.write_text(text);android_project.read(p);(p/"app/extra.gradle").write_text("")
        with self.assertRaises(ValueError):android_project.read(p)
        with self.assertRaises(ValueError):self.make(self.packet_path,name="wrong")
    @unittest.skipUnless(shutil.which("sh") and sys.platform!="win32","POSIX shell")
    def test_build_flow_with_a_stand_in(self):
        # Stand-in for Gradle: checks the plumbing, not Android. scripts/verify-android.py does the real build.
        p=self.make();apk=self.apk();sdk=self.root/"sdk2";(sdk/"platforms/android-36").mkdir(parents=True);(sdk/"platforms/android-36/android.jar").write_bytes(b"")
        def gradle(cases):
            g=self.root/"gradle";g.write_text(f'''#!/bin/sh
case "$*" in *--version*) echo "Gradle 8.14";; *testDebug*) d=app/build/test-results/testDebugUnitTest; mkdir -p $d; echo '<testsuite>{cases}</testsuite>' > $d/TEST-a.xml; [ -z "$SECRET_TOKEN" ];; *--offline*assembleDebug*) mkdir -p app/build/outputs/apk/debug; cp {apk} app/build/outputs/apk/debug/app-debug.apk;; *) exit 3;; esac
''');g.chmod(0o755);return g
        go=lambda out,cases,**kw:android_build.build(p,self.root/out,sdk=sdk,gradle=gradle(cases),authorized=True,**kw);good='<testcase name="a"/>'*9
        with unittest.mock.patch.dict("os.environ",{"SECRET_TOKEN":"x"}):self.assertEqual(go("o1",good,run_tests=True)["status"],"built_and_tested")
        self.assertEqual(go("o2",good)["status"],"built_untested");self.assertEqual(go("o3",'<testcase name="a"><failure message="m"/></testcase>'+'<testcase name="a"/>'*8,run_tests=True)["tests"]["passed"],8)
        self.assertEqual(go("o4",'<testcase name="a"/>'*8,run_tests=True)["status"],"tests_failed");self.assertEqual(go("o5",good,allow_network=True)["status"],"build_failed");self.assertFalse((p/"app/build").exists())
        with self.assertRaises(ValueError):go("o1",good)

class CliTests(Android):
    def test_commands(self):
        a=self.apk();self.assertEqual(v19.cli("apk-intake",a,"--authorized")[0],0);self.assertEqual(v19.cli("apk-classes",a,"--authorized")[0],0);self.assertEqual(v19.cli("app-spec-check",self.spec(),self.packet_path)[0],0)
        self.assertEqual(v19.cli("app-scaffold",self.root/"spec.json",self.packet_path,"--out",self.root/"app","--authorized")[0],0)
    def test_ledger_tasks(self):
        init(self.root/"prj","demo","Demo",authorized=True);self.assertEqual(v19.cli("app-tasks",self.root/"prj","--authorized")[0],0);s=ledger(self.root/"prj");self.assertEqual((len(s["tasks"]),s["next_available"]),(6,["mobile-intake"]))
        with self.assertRaises(SystemExit):v19.cli("app-tasks",self.root/"prj","--authorized")

class RoadmapTests(unittest.TestCase):
    def test_mobile_area(self):
        from reverseforge.roadmap import load
        areas={t["area"] for t in load(Path(__file__).parents[1]/"docs/roadmap.json")["tasks"]};self.assertEqual(areas,{"reverse","mods","mobile","collaboration"})

if __name__=="__main__":unittest.main()
