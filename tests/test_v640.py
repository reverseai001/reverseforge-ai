"""v6.4: the speed of a transfer goes on from file to file, small files take one request, and connections are used again (RF-48)."""
import http.server
import sys
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,drive,moves,net
import test_v460

MIB=1024*1024

class Clock:
    """The time of the speed, moved by the test."""
    def __init__(self):self.t=1000.0
    def monotonic(self):return self.t
    def time(self):return self.t

class Pace(unittest.TestCase):
    def setUp(self):self.c=Clock();p=patch.object(moves,"time",self.c);p.start();self.addCleanup(p.stop);self.m=moves.Moves()
    def begin(self,sizes):self.m.now={"what":"send","state":"running","bytes_total":sum(sizes),"bytes_done":0,"files_done":0};return self.m._budget(sizes={str(i):[s] for i,s in enumerate(sizes)})
    def test_22_small_files_have_one_steady_speed(self):
        """What the owner saw: the speed began again with each file, so the time that is left jumped by a factor of a hundred."""
        sizes=[(200 if i%3 else 900)*1024 for i in range(22)];b=self.begin(sizes);seen=[];done=0
        for i,s in enumerate(sizes):
            b.tell(str(i),0);self.c.t+=1.5;b.tell(str(i),s);done+=s;self.c.t+=.5;r=self.m.state();seen.append((r["speed"],r["seconds_left"]))
            self.assertEqual((r["bytes_done"],r["files_done"]),(done,i))
        rate=sum(sizes)/(2*len(sizes));self.assertTrue(all(v is not None for v in seen))
        for i,(speed,left) in list(enumerate(seen))[4:]:self.assertTrue(rate*.6<speed<rate*1.6,(i,speed,rate));self.assertLess(abs(left-2*(21-i)),14,(i,left))
        self.assertEqual(seen[-1][1],0)
    def test_what_was_there_before_is_no_speed(self):
        b=self.begin([100*MIB,10*MIB]);b.tell("0",60*MIB);self.assertIsNone(self.m.state()["speed"]);self.c.t+=2;b.tell("0",62*MIB);r=self.m.state();self.assertEqual((r["speed"],r["seconds_left"],r["bytes_done"]),(MIB,48,62*MIB))
        # The next file was sent in part earlier: the bar goes on, the speed does not jump.
        self.c.t+=38;b.tell("0",100*MIB);b.tell("1",8*MIB);r=self.m.state();self.assertEqual((r["speed"],r["seconds_left"],r["bytes_done"]),(MIB,2,108*MIB))
    def test_a_pause_brings_the_speed_down(self):
        b=self.begin([100*MIB]);b.tell("0",0)
        for i in range(1,41):self.c.t+=1;b.tell("0",i*MIB)
        self.assertEqual(self.m.state()["speed"],MIB);self.c.t+=15;self.assertLess(self.m.state()["speed"],MIB*.6);self.c.t+=60;r=self.m.state();self.assertEqual(r["speed"],0);self.assertGreater(r["seconds_left"],60)
        self.c.t+=100;self.assertIsNone(self.m.state()["seconds_left"])
    def test_thousands_of_files_keep_few_looks(self):
        n=3000;b=self.begin([1024]*n)
        for i in range(n):b.tell(str(i),0);self.c.t+=.01;b.tell(str(i),1024)
        self.assertLess(len(self.m.seen),300);self.assertAlmostEqual(self.m.state()["speed"],102400,delta=6000)
    def test_the_phases_of_a_backup(self):
        m=self.m=moves.Backups();m.now={"what":"save","state":"running",**m._facts()};told=[];step=m._step(lambda **k:(told.append(k),m.now.update(k)));step(phase="send",bytes_total=20*MIB,bytes_done=8*MIB);b=m._budget(8*MIB);b.tell("a",0);self.c.t+=4;b.tell("a",8*MIB);step(bytes_done=16*MIB)
        r=m.state();self.assertEqual((r["speed"],r["seconds_left"]),(2*MIB,2));m._budget(16*MIB).tell("b",2*MIB);self.assertEqual(m.state()["speed"],2*MIB)

class Small(test_v460.Drive):
    """Many small files over the real way of the window."""
    def many(self,n=22):
        ids=[]
        for i in range(n):p=self.root/f"inputs/s{i}.bin";p.parent.mkdir(exist_ok=True);p.write_bytes(bytes([i])*(1000+i));ids.append(artifacts.add(self.root,f"inputs/s{i}.bin",authorized=True,origin="test")["id"])
        return ids
    def go(self,ids):p=self.call("drive.plan",project=self.pid,files=ids);self.call("drive.send",project=self.pid,plan=p["plan"]);return self.wait()
    def uploads(self):return [x[0]+" "+x[1].get("uploadType","") for x in self.g.log if "/upload/" in x[0]]
    def test_one_request_and_few_connections(self):
        self.ready();ids=self.many();net._open.close();self.g.log.clear();made=[];real=net._Connections._new
        with patch.object(net._Connections,"_new",staticmethod(lambda *a:made.append(1) or real(*a))):r=self.go(ids)
        self.assertEqual((r["state"],r["files_done"],r["bytes_done"]),("done",22,r["bytes_total"]));self.assertEqual(len(self.objects()),22)
        up=[x for x in self.g.log if "/upload/" in x[0] and x[1].get("uploadType")=="multipart"];self.assertGreaterEqual(len(up),22);self.assertFalse([x for x in self.g.log if "resumable" in str(x[1])])
        self.assertLessEqual(len(made),3);self.assertLess(len(self.g.log),22+20)
        for f in self.objects():self.assertEqual(f["data"],(self.root/"inputs"/f"s{f['data'][0]}.bin").read_bytes())
    def test_a_lost_answer_makes_no_second_copy(self):
        self.ready();ids=self.many(3);self.g.fault("POST /upload.*multipart","lose")
        with patch.object(drive,"_sleep",lambda s:None):self.assertEqual(self.go(ids)["state"],"done")
        self.assertEqual(len(self.objects()),3)
    def test_a_lost_request_goes_the_longer_way(self):
        self.ready();ids=self.many(2);self.g.fault("POST /upload.*multipart","drop")
        with patch.object(drive,"_sleep",lambda s:None):self.assertEqual(self.go(ids)["state"],"done")
        self.assertEqual(len(self.objects()),2);self.assertTrue([x for x in self.uploads() if "resumable" in x])
    def test_a_checksum_that_comes_later(self):
        self.ready();ids=self.many(2);self.g.checksum_delay=2
        with patch.object(drive,"_sleep",lambda s:None):self.assertEqual(self.go(ids)["state"],"done")
        self.assertEqual(len(self.objects()),2)
        # None at all: told, and not sent again by itself.
        self.g.checksum_delay=10**6;p=self.root/"inputs/late.bin";p.write_bytes(b"late");one=[artifacts.add(self.root,"inputs/late.bin",authorized=True,origin="test")["id"]]
        with patch.object(drive,"_sleep",lambda s:None):r=self.go(one)
        self.assertEqual(r["state"],"failed");self.assertIn("no checksum yet",r["error"]);self.assertEqual(len([f for f in self.objects() if f["data"]==b"late"]),1)
    def test_a_damaged_copy_does_not_count(self):
        self.ready();ids=self.many(1);self.g.damage="."
        with patch.object(drive,"_sleep",lambda s:None):r=self.go(ids)
        self.assertEqual(r["state"],"failed");self.assertIn("does not have the recorded hash",r["error"])
    def test_a_file_that_changed_is_not_sent(self):
        self.ready();ids=self.many(1);p=self.call("drive.plan",project=self.pid,files=ids);real=drive.DriveStore._whole
        def changed(s,source,sha,size):source.write_bytes(b"x"*size);return real(s,source,sha,size)
        with patch.object(drive.DriveStore,"_whole",changed):self.call("drive.send",project=self.pid,plan=p["plan"]);r=self.wait()
        self.assertEqual(r["state"],"failed");self.assertIn("nothing was sent",r["error"]);self.assertEqual(self.objects(),[])
for _n in [n for n in dir(test_v460.Drive) if n.startswith("test_")]:setattr(Small,_n,None)  # they run in test_v460

class Connections(unittest.TestCase):
    def setUp(self):
        test=self;self.asked=[];self.links=0
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version="HTTP/1.1"
            def setup(self):test.links+=1;super().setup()
            def log_message(self,*a):pass
            def do(self):
                n=int(self.headers.get("Content-Length") or 0);self.rfile.read(n);test.asked.append((self.command,self.path));out=b"original";code=200
                if self.path.startswith("/away"):code=302;out=b""
                if self.path.startswith("/chunks"):
                    self.send_response(200);self.send_header("Transfer-Encoding","chunked");self.end_headers();self.wfile.write(b"8\r\noriginal\r\n0\r\n\r\n");return
                self.send_response(code)
                if code==302:self.send_header("Location","/other")
                self.send_header("Content-Length",str(len(out)));self.end_headers();self.wfile.write(out)
                if self.path.startswith("/bye"):self.close_connection=True  # without telling it
            do_GET=do_POST=do
        class S(http.server.ThreadingHTTPServer):daemon_threads=True
        self.server=S(("127.0.0.1",0),H);threading.Thread(target=self.server.serve_forever,args=(0.02,),daemon=True).start();self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.base=f"http://127.0.0.1:{self.server.server_port}";net._open.close();self.addCleanup(net._open.close)
    def get(self,path,method="GET",**kw):return net.request(method,self.base+path,origins=[self.base],**kw)
    def test_used_again(self):
        for path in ("/a","/chunks","/away","/b"):a=self.get(path,params={"q":"é &"})
        self.assertEqual(a.body,b"original");self.assertEqual(self.links,1);self.assertEqual(urllib.parse.parse_qs(self.asked[-1][1].split("?")[1]),{"q":["é &"]});self.assertEqual([x[1].split("?")[0] for x in self.asked],["/a","/chunks","/away","/b"])
    def test_too_large_or_cut_off_is_not_kept(self):
        with self.assertRaises(ValueError):self.get("/a",cap=3)
        self.assertEqual(sum(map(len,net._open.free.values())),0);self.assertEqual(self.get("/b").status,200);self.assertEqual(self.links,2)
    def test_one_that_ended_at_rest(self):
        self.get("/bye");end=threading.Event();end.wait(.2);self.assertEqual(self.get("/a","POST",body=b"x").status,200);self.assertEqual(self.links,2)
        # It ends in the very moment of the next request: only a request that changes nothing is sent again.
        self.get("/bye")
        with patch.object(net,"_readable",lambda s:False):
            end.wait(.2);self.assertEqual(self.get("/a").status,200);self.get("/bye");end.wait(.2);n=len(self.asked)
            with self.assertRaises(net.Unreachable):self.get("/a","POST",body=b"x")
            self.assertEqual(len(self.asked),n)
    def test_one_at_rest_for_long_is_closed(self):
        self.get("/a")
        with patch.object(net,"IDLE",0):self.get("/a")
        self.assertEqual(self.links,2)
    def test_the_proxy_of_the_system(self):
        u=urllib.parse.urlsplit("https://www.googleapis.com/x")
        with patch.object(net.urllib.request,"getproxies",lambda:{"https":"http://me:p%40ss@127.0.0.1:9"}),patch.object(net.urllib.request,"proxy_bypass",lambda h:False):
            _,c,used=net._open.take(u,5);self.assertEqual((c.host,c.port,c._tunnel_host,c._tunnel_port,used),("127.0.0.1",9,"www.googleapis.com",443,False));self.assertEqual(c._tunnel_headers["Proxy-Authorization"],"Basic bWU6cEBzcw==")
        with patch.object(net.urllib.request,"getproxies",lambda:{"https":"http://127.0.0.1:9"}),patch.object(net.urllib.request,"proxy_bypass",lambda h:True):self.assertEqual(net._open.take(u,5)[1].host,"www.googleapis.com")

if __name__=="__main__":unittest.main()
