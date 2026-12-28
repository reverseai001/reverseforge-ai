"""Original Kotlin/Gradle project from an app specification: one form per function, a logic file to write, and tests from the examples."""
import json
import re
from pathlib import Path
from xml.sax.saxutils import quoteattr
from .android_spec import load,problems
from .evidence import digest_bytes,digest_object,load_object,load_packet,read_bounded

# One combination that was built together. Change it only with a new real build.
PINS={"gradle":"8.14","agp":"8.13.2","kotlin":"2.2.21","junit":"4.13.2","compile_sdk":36,"build_tools":"36.0.0","jdk":17}
MANIFEST="android-project.json"
KOTLIN={"string":"String","int":"Int","long":"Long","double":"Double","boolean":"Boolean"}

def text(v):
    """Kotlin string literal. Everything outside printable ASCII is escaped, and so is the template sign."""
    out=[]
    for c in v:
        if c in '"\\$':out.append("\\"+c)
        elif " "<=c<="~":out.append(c)
        else:raw=c.encode("utf-16-be");out+=[f"\\u{raw[i]:02x}{raw[i+1]:02x}" for i in range(0,len(raw),2)]
    return '"'+"".join(out)+'"'

def literal(kind,v):
    if kind=="string":return text(v)
    if kind=="boolean":return "true" if v else "false"
    if kind=="double":return f"({float(v)!r})"
    if kind=="long":return "Long.MIN_VALUE" if v==-2**63 else f"({v}L)"
    return "Int.MIN_VALUE" if v==-2**31 else f"({v})"

def _signature(f):return f"fun {f['name']}({', '.join(p['name']+': '+KOTLIN[p['type']] for p in f['params'])}): {KOTLIN[f['returns']]}"

def _form(f):
    lines=[f"        heading({text(f['title'])})"];args=[]
    for i,p in enumerate(f["params"]):
        name=f"{f['name']}Input{i}"
        if p["type"]=="boolean":lines.append(f"        val {name} = switch({text(p['title'])})");args.append(name+".isChecked")
        else:lines.append(f"        val {name} = field({text(p['title'])}, {({'string':'InputType.TYPE_CLASS_TEXT','double':'NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL'}).get(p['type'],'NUMBER')})");args.append(name+".text.toString()"+{"string":"","int":".trim().toInt()","long":".trim().toLong()","double":".trim().toDouble()"}[p["type"]])
    return "\n".join([*lines,f"        action({text(f['title'])}) {{ Logic.{f['name']}({', '.join(args)}).toString() }}"])

def files(d,logic=None):
    a=d["app"];package=a["package"];folder=package.replace(".","/")
    if logic is None:logic=f"package {package}\n\n/** Write the behavior here, in your own words and code. ContractTest checks the examples from spec.json. */\nobject Logic {{\n"+"\n".join(f"    {_signature(f)} = TODO({text(f['title'])})" for f in d["functions"])+"\n}\n"
    elif not re.search(rf"(?m)^package {re.escape(package)}\s*$",logic) or not re.search(r"(?m)^object Logic\b",logic):raise ValueError(f"The logic file needs 'package {package}' and 'object Logic'")
    tests=[]
    for f in d["functions"]:
        for i,c in enumerate(f["cases"]):
            call=f"Logic.{f['name']}({', '.join(literal(p['type'],v) for p,v in zip(f['params'],c['args']))})"
            tests.append(f"    @Test fun {f['name']}Case{i}() = assertEquals({literal(f['returns'],c['returns'])}, {call}{', 1e-9' if f['returns']=='double' else ''})")
    return {
        "settings.gradle.kts":'pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }\ndependencyResolutionManagement {\n    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)\n    repositories { google(); mavenCentral() }\n}\nrootProject.name = "app-project"\ninclude(":app")\n',
        "gradle.properties":"org.gradle.jvmargs=-Xmx2g -Dfile.encoding=UTF-8\nandroid.useAndroidX=true\nandroid.builder.sdkDownload=false\nkotlin.compiler.execution.strategy=in-process\n",
        "app/build.gradle.kts":f'''plugins {{
    id("com.android.application") version "{PINS['agp']}"
    id("org.jetbrains.kotlin.android") version "{PINS['kotlin']}"
}}

android {{
    namespace = "{package}"
    compileSdk = {PINS['compile_sdk']}
    buildToolsVersion = "{PINS['build_tools']}"
    defaultConfig {{
        applicationId = "{package}"
        minSdk = {a['min_sdk']}
        targetSdk = {PINS['compile_sdk']}
        versionCode = {a['version_code']}
        versionName = "{a['version_name']}"
    }}
    compileOptions {{
        sourceCompatibility = JavaVersion.VERSION_{PINS['jdk']}
        targetCompatibility = JavaVersion.VERSION_{PINS['jdk']}
    }}
}}

kotlin {{ compilerOptions {{ jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_{PINS['jdk']}) }} }}

dependencies {{ testImplementation("junit:junit:{PINS['junit']}") }}
''',
        "app/src/main/AndroidManifest.xml":f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <application android:label={quoteattr(a['name'])} android:allowBackup="false" android:supportsRtl="true" android:theme="@android:style/Theme.DeviceDefault.DayNight">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
'''.replace("Theme.DeviceDefault.DayNight","Theme.DeviceDefault.DayNight" if a["min_sdk"]>=29 else "Theme.DeviceDefault"),
        f"app/src/main/java/{folder}/MainActivity.kt":f'''package {package}

import android.app.Activity
import android.os.Bundle
import android.text.InputType
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/** Plain form, generated from spec.json: one group of fields per function. */
class MainActivity : Activity() {{
    private lateinit var page: LinearLayout
    private var nextId = 1

    override fun onCreate(savedInstanceState: Bundle?) {{
        super.onCreate(savedInstanceState)
        val edge = (16 * resources.displayMetrics.density).toInt()
        page = LinearLayout(this).apply {{ orientation = LinearLayout.VERTICAL; setPadding(edge, edge, edge, edge) }}
{chr(10).join(_form(f) for f in d["functions"])}
        setContentView(ScrollView(this).apply {{ fitsSystemWindows = true; addView(page) }})
    }}

    private fun <T : View> add(view: T): T {{ view.id = nextId++; page.addView(view); return view }}
    private fun heading(label: String) = add(TextView(this)).apply {{ text = label; textSize = 20f }}
    private fun field(label: String, type: Int) = add(EditText(this)).apply {{ hint = label; inputType = type }}
    private fun switch(label: String) = add(CheckBox(this)).apply {{ text = label }}
    private fun action(label: String, run: () -> String) {{
        val button = add(Button(this)).apply {{ text = label }}
        val result = add(TextView(this)).apply {{ textSize = 18f; freezesText = true }}
        button.setOnClickListener {{
            result.text = try {{ run() }} catch (e: IllegalArgumentException) {{ "Check the values and try again" }}
        }}
    }}

    private companion object {{ const val NUMBER = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_SIGNED }}
}}
''',
        f"app/src/main/java/{folder}/Logic.kt":logic,
        f"app/src/test/java/{folder}/ContractTest.kt":f"package {package}\n\nimport org.junit.Assert.assertEquals\nimport org.junit.Test\n\n/** Generated from the examples in spec.json. */\nclass ContractTest {{\n"+"\n".join(tests)+"\n}\n",
        "spec.json":json.dumps(d,indent=2,ensure_ascii=False)+"\n",
        "README.md":f"# {a['name']}\n\nOriginal Android app generated from `spec.json`. Write the behavior in `Logic.kt`; the other files are generated.\n\nBuild with `reverseforge app-build`. Tested tool versions: Gradle {PINS['gradle']}, Android Gradle Plugin {PINS['agp']}, Kotlin {PINS['kotlin']}, SDK {PINS['compile_sdk']}, Java {PINS['jdk']} or later. The APK is signed with a throwaway debug key. A release key must stay out of this folder.\n"}

def describe(d,rows,supplied):
    """Manifest for these files. The evidence identity is a record: only the packet itself can confirm it."""
    return {"schema_version":2,"kind":"android-app-project","spec_id":digest_object(d),"evidence":{"packet_id":d["packet_id"],"evidence_ids":sorted({x for r in d["requirements"] for x in r["evidence_ids"]})},"package":d["app"]["package"],"tools":PINS,"logic":"supplied" if supplied else "to_write",
            "files":[{"path":k,"sha256":digest_bytes(v.encode()),"editable":k.endswith("/Logic.kt")} for k,v in sorted(rows.items())]}

def copy(wanted,target):
    """Write files below target. Refuse any path that would leave it."""
    target=Path(target).resolve()
    for rel in wanted:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*",rel) or {".",".."}&set(rel.split("/")) or target not in (target/rel).resolve().parents:raise ValueError("Unsafe project path")
    for rel,content in wanted.items():p=target/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content.encode())

def scaffold(spec_path,packet_path,out,*,authorized,logic=None):
    if not authorized:raise ValueError("Explicit authorization required")
    d=load(spec_path,packet_path);out=Path(out)
    if out.exists() or out.is_symlink():raise ValueError("Use a fresh output directory")
    source=None if logic is None else read_bounded(Path(logic),256*1024).decode("utf-8")
    rows=files(d,source);m=describe(d,rows,logic is not None);out.mkdir(parents=True);copy(rows,out)
    (out/MANIFEST).write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8",newline="\n")
    return {"status":"written",**{k:m[k] for k in ("spec_id","package","tools","logic")},"files":len(rows),"cases":sum(len(f["cases"]) for f in d["functions"]),"scope":"Project source only. Nothing was built, and no text or asset of the analyzed app was copied."}

def read(root,packet_path=None):
    """Manifest, specification and file contents, checked from the beginning.

    Whoever can edit the project can also edit its manifest, so a matching hash proves nothing. The specification is validated
    again before any of its fields reaches a path or a build script, and every generated file is generated again.
    """
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError("Expected a real project directory")
    m=load_object(root/MANIFEST,1024*1024);d=load_object(root/"spec.json",2*1024*1024)
    found=problems(d,load_packet(Path(packet_path)) if packet_path is not None else None)
    if found:raise ValueError("Project specification is not valid: "+"; ".join(found[:5]))
    logic=root/f"app/src/main/java/{d['app']['package'].replace('.','/')}/Logic.kt"
    if logic.is_symlink() or not logic.is_file():raise ValueError("Logic.kt is missing")
    wanted=files(d,read_bounded(logic,256*1024).decode("utf-8"));seen=set()
    for p in root.rglob("*"):
        if p.is_symlink() or not p.is_dir():seen.add(p.relative_to(root).as_posix())
        if len(seen)>1000:raise ValueError("Unexpected project files")
    if seen!=set(wanted)|{MANIFEST}:raise ValueError("Unexpected or missing project files: "+", ".join(sorted(seen^(set(wanted)|{MANIFEST}))[:5]))
    for rel,content in wanted.items():
        if (root/rel).is_symlink() or read_bounded(root/rel,2*1024*1024)!=content.encode():raise ValueError("Generated file was changed: "+rel)
    want=describe(d,wanted,m.get("logic")=="supplied");rows=m.get("files")
    if isinstance(rows,list):m={**m,"files":[{**r,"sha256":None} if isinstance(r,dict) and r.get("editable") is True else r for r in rows]}
    want["files"]=[{**r,"sha256":None} if r["editable"] else r for r in want["files"]]
    if m!=want:raise ValueError("Project manifest does not match its specification and files")
    return m,d,wanted
