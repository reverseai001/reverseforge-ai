"""Small opt-in public metadata smoke. No mod file downloads or credentials."""
from reverseforge.mod_scout import discover

checks=[
    ("github","Minecraft","sodium",None,None),
    ("modrinth","Minecraft","sodium","1.21.1",None),
    ("gamebanana","Deadlock","hud",None,20948),
]
success=0
for provider,game,feature,version,gbid in checks:
    report=discover(game,feature,version=version,providers=[provider],gamebanana_id=gbid,allow_network=True,limit=3)
    status=report["provider_status"][0]
    print(f"MOD_SCOUT_LIVE {provider} {status['status']} count={status.get('count',0)} reason={status.get('reason','none')}",flush=True)
    if status["status"]=="ok":
        success+=1
        assert len(report["results"])<=3 and all(x["reuse"]=="review_required" for x in report["results"])
assert success>0,"No public metadata endpoint available; offline unit checks do not verify live search"
