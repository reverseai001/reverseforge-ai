"""Manual authenticated metadata check from an authorized environment, never CI."""
import argparse
from reverseforge.mod_scout import discover
p=argparse.ArgumentParser()
p.add_argument("--domain",required=True)
p.add_argument("--game",required=True)
p.add_argument("--feature",default="hud")
p.add_argument("--allow-network",action="store_true",required=True)
a=p.parse_args()
r=discover(a.game,a.feature,providers=["nexus"],nexus_domain=a.domain,allow_network=a.allow_network,limit=3)
s=r["provider_status"][0]
print("NEXUS_METADATA",s.get("status"),"scanned",s.get("scanned",0),"detail_requests",s.get("detail_requests",0),"skipped_unavailable",s.get("skipped_unavailable",0),"matches",s.get("count",0))
if s.get("status")!="ok" or not s.get("scanned",0):
    raise SystemExit("Metadata unavailable or incomplete; inspect provider status locally. No automated retry.")
print("Authenticated recent metadata sample processed; not full catalog search.")
