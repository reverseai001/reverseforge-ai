"""Several processes at once on one queue: the limit for agents, the same job, and the shared queue."""
import json
import subprocess
import sys
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v28 as v28
import test_v282 as v282
from reverseforge import jobs,mcp_server as m,policy,shared

# Each process waits for the file "go", so that all of them start together.
CHILD='''
import sys,time
from pathlib import Path
from reverseforge import mcp_server as m
root=Path(sys.argv[1]);go=Path(sys.argv[2]);ids=sys.argv[3:]
Path(str(go)+"-"+str(__import__("os").getpid())).touch()
while not go.exists():time.sleep(0.001)
for i in ids:
    try:print(m._submit(root,["inspect"],"inspect",[i])["status"],flush=True)
    except ValueError as e:print("full" if "waiting already" in str(e) else "error "+str(e),flush=True)
'''

class LimitAcrossProcesses(v28.Project):
    def files(self,n):return [self.item(f"inputs/{i}.bin",b"MZ%d"%i) for i in range(n)]
    def together(self,groups):
        go=self.root/"go";ps=[subprocess.Popen([sys.executable,"-c",CHILD,str(self.p),str(go),*g],cwd=HERE.parent,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for g in groups]
        end=time.monotonic()+60
        while len(list(self.root.glob("go-*")))<len(ps):
            self.assertLess(time.monotonic(),end);self.assertTrue(all(p.poll() is None for p in ps));time.sleep(0.01)
        go.touch();out=Counter()
        for p in ps:
            a,b=p.communicate(timeout=60);self.assertEqual((p.returncode,b),(0,""));out.update(a.split("\n")[:-1])
        return out
    def test_limit_holds(self):
        ids=self.files(48);out=self.together([ids[i::8] for i in range(8)])
        self.assertEqual(out,{"queued":m.MAX_WAITING,"full":48-m.MAX_WAITING});self.assertEqual(len(jobs.Queue(self.p).list("queued")),m.MAX_WAITING)
    def test_one_place_left(self):
        ids=self.files(m.MAX_WAITING+7)
        for i in ids[:m.MAX_WAITING-1]:m._submit(self.p,["inspect"],"inspect",[i])
        self.assertEqual(self.together([[i] for i in ids[m.MAX_WAITING-1:]]),{"queued":1,"full":7})
    def test_same_job_at_once_and_when_full(self):
        ids=self.files(m.MAX_WAITING+1);self.assertEqual(self.together([ids[:1]]*8),{"queued":1,"unchanged":7});(self.root/"go").unlink()
        for p in self.root.glob("go-*"):p.unlink()
        for i in ids[1:m.MAX_WAITING]:m._submit(self.p,["inspect"],"inspect",[i])
        self.assertEqual(self.together([[ids[0],ids[-1]]]*4),{"unchanged":4,"full":4})
        events=jobs.Queue(self.p).show(jobs.describe(self.p,"inspect",[ids[0]],mode="local")["job_id"])["events"];self.assertEqual([e["event"] for e in events],["submitted"])

class SharedAtOnce(v282.Shared):
    """Threads here, each with its own queue object. The lock is on a file, so processes meet it in the same way."""
    def together(self,call,n=6):
        # Every look at the list takes a while, so without the lock all of them see the list from before.
        qs=[self.queue() for _ in range(n)];out=[];real=shared.SharedQueue._latest;gate=threading.Barrier(n)
        def slow(q):r=real(q);time.sleep(0.1);return r
        def go(q):
            gate.wait()
            try:out.append(call(q))
            except ValueError as e:out.append(str(e))
        with patch.object(shared.SharedQueue,"_latest",slow):
            ts=[threading.Thread(target=go,args=(q,)) for q in qs];[t.start() for t in ts];[t.join() for t in ts]
        return Counter(x["status"] if isinstance(x,dict) else x for x in out)
    def test_one_file_for_one_job(self):
        spec=self.spec();self.assertEqual(self.together(lambda q:q.submit(spec)),{"queued":1,"unchanged":5});self.assertEqual(len(self.files("job")),1)
    def test_one_new_round(self):
        job=self.q.submit(self.spec())["job_id"];self.q.cancel(job);self.assertEqual(self.together(lambda q:q.retry(job)),{"queued":1,"Only failed or cancelled jobs can be repeated":5});self.assertEqual((len(self.files("job")),self.q.show(job)["round"]),(2,2))
    def test_two_computers_agree_on_one(self):
        # Another computer has no lock with this one. Both files stay, and every side picks the same.
        spec=self.spec();other=self.queue(self.away());old=other._latest();self.q.submit(spec)
        with patch.object(other,"_latest",lambda:old):self.assertEqual(other.submit(spec)["status"],"queued")
        self.assertEqual(len(self.files("job")),2);a,b=(q._latest()[spec["job_id"]]["file"]["id"] for q in (self.q,other));self.assertEqual(a,b);self.assertEqual(len(self.q.list()),1)

class Settings(v28.Project):
    def test_two_choices_at_once(self):
        # Read, wait, write: without a lock the slower one would bring back what the other changed.
        real=policy.settings;gate=threading.Barrier(2)
        def slow(root):r=real(root);time.sleep(0.1);return r
        policy.configure(self.p,storage="manual")
        def go(**kw):gate.wait();policy.configure(self.p,**kw)
        with patch.object(policy,"settings",slow):
            ts=[threading.Thread(target=go,kwargs=k) for k in ({"storage":"local-only"},{"cache_bytes":5*10**9})];[t.start() for t in ts];[t.join() for t in ts]
        s=real(self.p);self.assertEqual((s["storage"],s["cache_bytes"]),("local-only",5*10**9))

if __name__=="__main__":unittest.main()
