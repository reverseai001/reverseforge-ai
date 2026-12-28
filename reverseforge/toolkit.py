"""Static tool selection and explicit opt-in adapters. No target execution."""
from pathlib import Path
import json
import os
import re
import shutil
import zipfile
import tempfile
from .evidence import is_link,read_bounded, digest_bytes
from .identify import identify
from .analysis import run_tool

CATALOG = {
    "ghidra": ("Ghidra", "integrated", "https://github.com/NationalSecurityAgency/ghidra"),
    "readelf": ("GNU readelf", "integrated", "https://sourceware.org/binutils/"),
    "objdump": ("GNU objdump", "integrated", "https://sourceware.org/binutils/"),
    "javap": ("JDK javap", "adapter", "https://docs.oracle.com/en/java/javase/17/docs/specs/man/javap.html"),
    "wasm-objdump": ("WABT", "adapter", "https://webassembly.github.io/wabt/doc/wasm-objdump.1.html"),
    "ilspycmd": ("ILSpy CLI", "adapter", "https://github.com/icsharpcode/ILSpy"),
    "jadx": ("JADX", "adapter", "https://github.com/skylot/jadx"),
    "apkanalyzer": ("Android SDK apkanalyzer", "adapter", "https://developer.android.com/tools/apkanalyzer"),
    "rabin2": ("radare2 rabin2", "adapter", "https://book.rada.re/tools/rabin2/intro.html"),
    "radare2": ("radare2", "recommended", "https://github.com/radareorg/radare2"),
    "angr": ("angr", "recommended", "https://github.com/angr/angr"),
    "godot": ("Godot editor plugin", "scaffold", "https://docs.godotengine.org/en/stable/tutorials/plugins/editor/making_plugins.html"),
    "unity": ("Unity source package / game SDK", "scaffold", "https://docs.unity3d.com/"),
    "unreal": ("Unreal Engine game SDK / plugins", "recommended", "https://dev.epicgames.com/documentation/"),
    "fabric": ("Fabric mod development", "recommended", "https://docs.fabricmc.net/"),
}
ROUTES = {"ELF": ["ghidra","readelf","objdump","rabin2","radare2","angr"],
          "PE": ["ghidra","objdump","rabin2","radare2"], "Mach-O": ["ghidra","rabin2","radare2"],
          "JAR": ["javap","jadx"], "APK": ["apkanalyzer","jadx"], "DEX": ["jadx"], "WebAssembly": ["wasm-objdump"]}
ENGINE = {"godot": ["godot"], "unity": ["unity"], "unreal": ["unreal"], "fabric": ["fabric"]}

def plan(target=None, *, engine=None, authorized=False):
    if not authorized:
        raise ValueError("Explicit permission required")
    if engine is not None and engine not in ENGINE:
        raise ValueError("Unknown declared engine")
    evidence = identify(Path(target)) if target is not None else None
    if not evidence and not engine:
        raise ValueError("Supply a file or declare an engine")
    ids = list(ENGINE.get(engine, []))
    if evidence:
        if evidence["format"] == "PE" and evidence.get("managed"):
            ids += ["ilspycmd","ghidra","objdump"]
        else:
            ids += ROUTES.get(evidence["format"], [])
    return {"schema_version":1,"input":evidence,"declared_engine":engine,
            "engine_confirmed":False,"tools":[{"id":k,"name":CATALOG[k][0],"support":CATALOG[k][1],
              "docs":CATALOG[k][2],"on_path":bool(shutil.which(k)) if k not in ("unity","unreal","fabric","angr","ghidra") else None}
              for k in dict.fromkeys(ids)],
            "limitations":"File headers and user-declared engine only; no engine inference. Prefer officially supported mod APIs. Availability is not compatibility."}

def jadx_source(exe, target, class_name):
    """Java approximation of one class. exe is a command name or a path that the user chose."""
    with tempfile.TemporaryDirectory(prefix="rf-jadx-") as temp:
        src=Path(temp)/"class.java"
        result=run_tool([exe,"--no-res","--threads-count","1","--single-class",class_name,
                         "--single-class-output",str(src),str(target)],timeout=45)
        if result["status"]=="ok":
            if is_link(src) or not src.is_file():
                result.update(status="error",error="JADX did not produce a source file")
            else:
                try:
                    raw=read_bounded(src,256*1024)
                    if not raw.strip():raise ValueError("Empty source")
                    result.update(source=raw.decode("utf-8",errors="replace"),source_sha256=digest_bytes(raw))
                except ValueError:
                    result.update(status="error",error="JADX source empty or exceeds capture cap")
    return result

def inspect(target, output, tool, *, authorized, class_name=None):
    if not authorized:
        raise ValueError("Explicit permission required for external static analysis")
    target=Path(target).resolve()
    output=Path(output).resolve()
    if output.exists() or output in target.parents:
        raise ValueError("Use a fresh output directory")
    before=identify(target)
    fmt=before["format"]
    if tool=="javap" and fmt=="JAR":
        if not class_name or not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*",class_name):
            raise ValueError("Specify a fully qualified class from the JAR")
        if os.pathsep in str(target):
            raise ValueError("JAR path cannot contain a classpath separator")
        with zipfile.ZipFile(target) as z:
            entries=z.namelist()
            if entries.count(class_name.replace(".","/")+".class")!=1:
                raise ValueError("Class absent or ambiguous in JAR")
        args=["javap","-c","-p","-classpath",str(target),class_name]
    elif tool=="jadx" and fmt in ("JAR","APK","DEX"):
        if not class_name or not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*(?:\.[A-Za-z_$][A-Za-z0-9_$]*)*",class_name):
            raise ValueError("Specify a fully qualified class")
        args=None
    elif tool=="rabin2" and fmt in ("ELF","PE","Mach-O"):
        args=["rabin2","-ISisj",str(target)]
    elif tool=="wasm-objdump" and fmt=="WebAssembly":
        args=["wasm-objdump","-x","-d",str(target)]
    elif tool=="ilspycmd" and fmt=="PE" and before.get("managed") is True:
        args=["ilspycmd",str(target)]
    else:
        raise ValueError("Tool and file format are incompatible or adapter unsupported")
    if tool=="jadx":
        result=jadx_source("jadx",target,class_name)
    else:
        result=run_tool(args,timeout=45)
    if identify(target)["sha256"]!=before["sha256"]:
        raise ValueError("Target changed during analysis")
    report={"schema_version":1,"input":before,"adapter":tool,"result":result,
            "limitations":"External static parser, not a sandbox. Run on authorized inputs in an isolated environment. Tool output is untrusted; no target execution or equivalence claim."}
    output.mkdir(parents=True,exist_ok=False)
    with (output/"tool-report.json").open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,indent=2,ensure_ascii=False)
    return report
