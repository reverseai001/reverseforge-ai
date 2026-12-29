exec(open("/tmp/claude-0/s/833650508693/scratchpad/engine/look.py").read())
P=Path("/tmp/claude-0/s/833650508693/scratchpad/engine/pilot/rea");t,rows,run=get("cjson","O2-stripped")
f={int(x.stem,16)-0x100000 for x in (P/"all/functions").iterdir()};true=set(t["functions"]);own={int(r["address"],16)-0x100000 for r in rows if ":" not in r["address"]}
print("rea true found",len(f&true),"of",len(true),"ours",len(own&true),"same set",f==own,len(f-own),len(own-f))
u=json.loads(subprocess.run(["npx","--no-install","rea","inspect-elf-unwind-ranges","/tmp/claude-0/s/833650508693/scratchpad/engine/bench/build/cjson/O2-stripped/target/cjson","--limit","1000","--format","json"],cwd=P,capture_output=True,text=True).stdout)
import re;s=json.dumps(u);print(s[1500:2600]);
