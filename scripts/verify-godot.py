"""Load only the repository's original generated editor addon in a fresh project."""
from pathlib import Path
import sys
import subprocess
import tempfile
from reverseforge.modding import godot_scaffold
from reverseforge.sdk_review import review

with tempfile.TemporaryDirectory() as t:
    p=Path(t)/"project"
    godot_scaffold(p,"rf_smoke",authorized=True)
    assert review(p,authorized=True,rehearse=True)["status"]=="rehearsal_passed"
    (p/"project.godot").write_text('config_version=5\n[application]\nconfig/name="ReverseForge original fixture"\n[editor_plugins]\nenabled=PackedStringArray("res://addons/rf_smoke/plugin.cfg")\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n')
    result=subprocess.run([sys.argv[1],"--headless","--editor","--path",str(p),"--quit-after","120"],capture_output=True,text=True,timeout=60)
    log=result.stdout+"\n"+result.stderr
    print(log)
    assert result.returncode==0 and "rf_smoke addon registered" in log and "SCRIPT ERROR" not in log and "Parse Error" not in log, "Godot editor plugin activation not confirmed"
    print("GODOT_ORIGINAL_EDITOR_PLUGIN_ACTIVATED")
