"""Original fixtures through the real isolated runner. Usage: verify-behavior.py IMAGE (a local image with gcc, sh and cat)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from reverseforge.behavior import compare
from reverseforge.evidence import digest_bytes,prepare
from reverseforge.oracle import import_result,request
from reverseforge.session import import_proposal,init_session

HEAD="#include <stdio.h>\n#include <stdlib.h>\n"
GOOD=HEAD+"int main(int c,char**v){int n=c>1?atoi(v[1]):0;if(n<0)n=0;if(n>100)n=100;printf(\"%d\\n\",n*10);return 0;}\n"
SAME=HEAD+"static int clamp(int n){return n<0?0:n>100?100:n;}\nint main(int c,char**v){printf(\"%d\\n\",10*clamp(c>1?atoi(v[1]):0));return 0;}\n"
WRONG=SAME.replace("n<0?0:","")
UNSTABLE="#define _POSIX_C_SOURCE 199309L\n"+HEAD+"#include <time.h>\nint main(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);printf(\"%ld\\n\",t.tv_nsec);return 0;}\n"
SLOW="int main(void){for(;;);}\n"
FLOOD=HEAD+"int main(void){for(;;)puts(\"flood\");}\n"
BROKEN="int main(void){return missing;}\n"
# Each line must report a refusal: no root, no network route, nothing writable outside /tmp and no exec from /tmp.
PROBE="#define _DEFAULT_SOURCE\n"+HEAD+'''#include <arpa/inet.h>
#include <errno.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
int main(void){
 struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(80)};inet_pton(AF_INET,"192.0.2.1",&a.sin_addr);
 int s=socket(AF_INET,SOCK_STREAM,0);printf("network %d\\n",connect(s,(struct sockaddr*)&a,sizeof a)==-1&&errno==ENETUNREACH);
 printf("uid %d\\n",getuid()==65534&&geteuid()==65534);
 printf("root_fs %d\\n",fopen("/escape","w")==NULL);printf("binary %d\\n",fopen("/rf/candidate","r+")==NULL);
 FILE*f=fopen("/tmp/x","w");if(f){fputs("#!/bin/sh\\n",f);fclose(f);}chmod("/tmp/x",0755);
 printf("tmp_exec %d\\n",f!=NULL&&execl("/tmp/x","x",(char*)0)==-1);
 printf("docker_socket %d\\n",access("/var/run/docker.sock",F_OK)!=0);return 0;}
'''
CASES=[{"id":i,"args":[a],"expected":{"exit":0,"stdout":o+"\n","stderr":""}} for i,a,o in (("negative","-3","0"),("normal","5","50"),("cap","120","1000"))]

def main(image):
    with tempfile.TemporaryDirectory() as t:
        base=Path(t);(base/"original.c").write_text(GOOD);subprocess.run(["gcc","-O1",str(base/"original.c"),"-o",str(base/"original")],check=True);run=base/"run";run.mkdir();raw=json.dumps({"name":"fixture","address":"1000","status":"ok","pseudo_c":"int fixture(void);"}).encode()+b"\n"
        (run/"functions.jsonl").write_bytes(raw);(run/"ghidra-run.json").write_text(json.dumps({"status":"ok","functions_sha256":digest_bytes(raw),"input":{"sha256":digest_bytes((base/"original").read_bytes())}}))
        packet=prepare(run,base/"packet",authorized=True)
        def go(label,first,second,cases=CASES,spec=None,**kw):
            root=base/label;init_session(base/"packet/packet.json",root)
            for agent,code in (("gpt",first),("claude",second)):
                p=base/f"{label}-{agent}.json";p.write_text(json.dumps({"schema_version":1,"packet_id":packet["packet_id"],"agent":agent,"files":[{"path":"main.c","content":code}],"claims":[{"id":"c","classification":"observed","statement":"Original fixture.","evidence_ids":["F0001"]}]}))
                assert import_proposal(root,agent,p)["status"]=="ready_for_human_review"
            (base/f"{label}-cases.json").write_text(json.dumps(spec or {"schema_version":1,"cases":cases}))
            r=compare(root,"gpt","claude",base/f"{label}-cases.json",image,base/f"{label}-report.json",authorized=True,allow_execution=True,**kw);print(label,r["status"],r["counts"],flush=True);return r
        one=[{"id":"only"}]
        r=go("same",GOOD,SAME);assert r["status"]=="observed_match" and all(o["meets_expected"] for c in r["cases"] for o in c["observations"].values()),r
        r=go("wrong",GOOD,WRONG);assert r["status"]=="observed_difference" and [c["id"] for c in r["cases"] if c["status"]=="difference"]==["negative"],r
        r=go("probe",PROBE,PROBE,one);text=r["cases"][0]["observations"]["gpt"]["stdout"];assert r["status"]=="observed_match" and text.count(" 1\n")==6 and " 0\n" not in text,r
        assert go("unstable",UNSTABLE,GOOD,one)["cases"][0]["status"]=="unstable"
        r=go("limits",SLOW,FLOOD,one,timeout=3);assert {k:v["state"] for k,v in r["cases"][0]["observations"].items()}=={"gpt":"timeout","claude":"output_limit"} and r["status"]=="inconclusive",r
        assert go("broken",BROKEN,GOOD,one)["status"]=="build_failed"
        # This fixture is our own program, so the kit may run here. A program under analysis needs the separate VM.
        (base/"ask.json").write_text(json.dumps({"schema_version":1,"cases":[{k:c[k] for k in ("id","args")} for c in CASES]}));kit=base/"kit";request(base/"packet/packet.json",base/"ask.json",kit,authorized=True)
        subprocess.run([sys.executable,str(kit/"vm_runner.py"),"--program",str(base/"original"),"--label","original fixture","--confirm-isolated-vm"],check=True,stdout=subprocess.DEVNULL)
        assert import_result(kit/"request.json",kit/"observations.json",base/"imported.json",authorized=True)["status"]=="imported"
        spec=json.loads((base/"imported.json").read_text());r=go("oracle",SAME,WRONG,**{"spec":spec});o=r["oracle"];print("oracle",o["status"],o["agents"],flush=True)
        assert o["status"]=="some_meet" and o["agents"]["gpt"]["met"]==3 and o["agents"]["claude"]["missed"]==["negative"],o
    print("BEHAVIOR_ISOLATION_OK image",r["image_id"],"docker",r["environment"]["docker"])

if __name__=="__main__":main(sys.argv[1])
