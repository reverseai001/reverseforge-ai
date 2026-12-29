"""Stands in for PresentMon in tests: another program with the same options. --process_id --output_file --timed --terminate_after_timed
--delay --no_console_stats --session_name --terminate_existing_session --terminate_on_proc_exit. A second call ends the first one, as the real one does."""
import os
import sys
import tempfile
import time
from pathlib import Path
a=sys.argv[1:];get=lambda n:a[a.index("--"+n)+1] if "--"+n in a else None
flag=Path(tempfile.gettempdir())/f"{get('session_name')}.end"
if "--terminate_existing_session" in a:flag.touch();sys.exit(0)
how=os.environ.get("STANDIN","")
if how=="rights":print("error: failed to start trace session: access denied. PresentMon requires either administrative privileges or to be run by a user in the \"Performance Log Users\" user group.");sys.exit(6)
if how=="silent":sys.exit(3)
end=time.time()+(60 if how=="long" else .3)
while time.time()<end and not flag.exists():time.sleep(.02)
flag.unlink(missing_ok=True);rows=5 if how=="short" else 1200
Path(get("output_file")).write_text("Application,ProcessID,SwapChainAddress,PresentMode,CPUStartTime,FrameTime,CPUBusy,GPUBusy\n"+"".join(f"jogo.exe,{get('process_id')},0x1,Flip,{i},{16+i%5/10+time.time()%1/100:.6f},2,8\n" for i in range(rows)),encoding="utf-8",newline="\n")
