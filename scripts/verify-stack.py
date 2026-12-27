"""Real disposable installation/rollback of original synthetic mod files."""
import json
import tempfile
from pathlib import Path
from reverseforge.evidence import digest_bytes
from reverseforge.mod_stack import plan,rehearse

with tempfile.TemporaryDirectory() as td:
    root=Path(td);fixture=root/"fixture";p=root/"stack.json"
    def mod(mid,version,content,req=(),loader="1.0"):
        path="Data/rules.ini";dst=fixture/"payloads"/mid/version/path
        dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(content)
        return {"id":mid,"version":version,"game":"Original score fixture","edition":"PC","game_versions":["1.0"],
            "loaders":{"rf-loader":[loader]},"requires":list(req),"conflicts":[],
            "files":[{"path":path,"size":len(content),"sha256":digest_bytes(content)}]}
    base=fixture/"base/Data/rules.ini";base.parent.mkdir(parents=True);base.write_bytes(b"base=10\n")
    (fixture/"base/untouched.txt").write_bytes(b"original")
    core=mod("core","1.0",b"core=20\n")
    addon2=mod("addon","2.0",b"addon=50\n",loader="2.0")
    addon1=mod("addon","1.0",b"addon=30\n",req=[{"id":"core","versions":["1.0"]}])
    s={"schema_version":1,"target":{"game":"Original score fixture","edition":"PC","version":"1.0","loaders":{"rf-loader":"1.0"}},
       "catalog":[addon2,addon1,core],"requested":[{"id":"addon","versions":["2.0","1.0"]}],"overrides":{}}
    p.write_text(json.dumps(s))
    r=plan(p,authorized=True);assert r["status"]=="blocked"
    assert any(x["kind"]=="different_file_content" for x in r["attempt_diagnostics"])
    print("CONFLICT_BLOCKED",r["attempt_diagnostics"])
    s["overrides"]={"Data/rules.ini":"addon"};p.write_text(json.dumps(s))
    r=plan(p,authorized=True);assert r["status"]=="plan_ready" and r["install_order"]==["core","addon"]
    assert r["selected"][1]["version"]=="1.0"
    print("RESOLVED_STACK",[(m["id"],m["version"]) for m in r["selected"]],r["collisions"],r["rejected_candidates"])
    result=rehearse(p,fixture,authorized=True)
    assert result["status"]=="rehearsal_passed" and result["initial_tree_id"]==result["restored_tree_id"]
    assert base.read_bytes()==b"base=10\n"
    print("REVERSIBLE_STACK_OK",result["steps"],"RESTORED",result["restored_file_contents"])
