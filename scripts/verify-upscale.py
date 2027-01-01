"""Check the real models on this computer, PBRify V4 and SPAN V4 first and the two of Real-ESRGAN, with an original image. Also the pilot for a graphics card.

    python scripts/verify-upscale.py --device cpu --authorized
    python scripts/verify-upscale.py --device gpu --authorized     (NVIDIA; prints speed and memory)

--authorized allows the download of missing models. The output has no names of files, folders or users.
"""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import artifacts,capabilities,jobs,projects,texture_runs,texture_sets,tiles,upscale as u,worker

def picture(size):
    """Original test image: soft shapes, thin lines and noise, which repeats at its edges."""
    import numpy as np
    from PIL import Image
    y,x=np.mgrid[:size,:size]*2*np.pi/size;a=np.stack([128+70*np.sin(3*x)*np.cos(2*y),120+60*np.cos(x+4*y),110+50*np.sin(5*x-2*y)],2);a[(x*8%6.28<.5)|(y*6%6.28<.4)]*=.5
    return Image.fromarray(np.clip(a+np.random.default_rng(3).normal(0,9,a.shape),0,255).astype(np.uint8))

def recover(cuda,run):
    """Allow less and less memory until it does not suffice. Then the smaller steps must still give the whole image."""
    room=1.2
    try:
        while room>0.1:
            cuda.empty_cache();cuda.set_per_process_memory_fraction(min(1,(cuda.memory_reserved()+room*2**30)/cuda.mem_get_info()[1]));limit=tiles.Budget(512,4);assert run(limit)
            if limit.events:return limit,room
            room*=.75
    finally:cuda.set_per_process_memory_fraction(1.0)
    raise AssertionError("The memory limit was not reached; the recovery stays untested")

def whole_folder(base,image,device):
    """A mixed folder as the page Texturas IA does it: read, sample, measure, the rest. The model makes colors only."""
    import numpy as np
    from PIL import Image
    f=base/"folder";(f/"wall").mkdir(parents=True);root=base/"set";projects.init(root,"folder","Folder check",authorized=True)
    for i,s in enumerate((32,48,64,64,40)):image.crop((i,i,i+s,i+s)).save(f/f"wall/stone{i}_albedo.png")
    Image.new("RGB",(32,32),(128,128,255)).save(f/"wall/stone0_n.png");Image.new("RGB",(32,32),(20,200,30)).save(f/"wall/stone0_orm.png");(f/"broken_d.png").write_bytes(b"none");i=texture_sets.add(root,f,authorized=True)["id"];texture_sets.scan(root,i,authorized=True)
    p=texture_sets.plan(root,i,ai=True);assert {g["model"] for g in p["groups"]}=={"pbrify-v4"} and {x["why"] for x in p["left_out"]}=={"map_kept","unreadable"},p  # the profile, without a word of the person
    texture_sets.settle(root,i,model="pbrify-span-v4",maps="exact")
    go=lambda **k:(texture_runs.begin(root,i,authorized=True,device=device,ai=True,**k),worker.work(root,location="local",authorized=True,keep_free=0,probe=device=="gpu"))[0];state=lambda:texture_runs.state(root,i,ai=True,device=device);first=go(sample=True);s=state();assert s["ready"]==first["files"]==5 and s["missing"]==2 and not s["time"]["without"],s
    go();done=state();assert (done["ready"],done["missing"],done["failed_count"])==(7,0,0),done;rows=texture_runs.pairs(root,i)["results"];assert {r["class"]:(r["backend"],r["device"]) for r in rows}=={"color":("model",device),"normal":("lanczos","cpu"),"data":("lanczos","cpu")},rows
    for r in rows:
        if r["class"]=="color":
            a=np.asarray(Image.open(f/r["path"])).astype(float);b=np.asarray(Image.open(root/"runs/jobs"/r["job"]/"out/files"/r["output"])).astype(float);h,w=a.shape[:2];assert abs(b.reshape(h,2,w,2,3).mean((1,3)).mean((0,1))-a.mean((0,1))).max()<2
    texture_runs.begin(root,i,authorized=True,device=device,ai=True,compare=True,control=True,models=["pbrify-span-v4","x4plus","x2plus"]);worker.work(root,location="local",authorized=True,keep_free=0,probe=device=="gpu");c=texture_runs.compared(root,i);assert {"lanczos","pbrify-span-v4","x4plus","x4plus-tones","x2plus"}=={m["name"] for m in c["methods"]} and all(m["mean_difference"] for m in c["methods"]),c
    for m in c["methods"]:print(f"  {m['name']}: {m['seconds_per_megapixel']} s for a megapixel, difference to the original {m['mean_difference']} of 255, on {m['device']}")
    peak=max((j["gpu_memory_peak_bytes"] or 0) for x in done["runs"] for j in x["jobs"]);print(f"whole folder: {done['ready']} textures, first {first['files']} as a sample; the rest was expected in {s['time']['low_seconds']} to {s['time']['high_seconds']} s and took {sum(r['seconds'] for r in rows if r['job']!=first['jobs'][0]):.1f} s"+(f"; peak {peak/2**30:.2f} GiB" if peak else ""))

def main():
    import numpy as np
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--device",choices=("cpu","gpu"),required=True);p.add_argument("--size",type=int,help="Side of the test image");p.add_argument("--authorized",action="store_true");a=p.parse_args()
    if not a.authorized:p.error("Add --authorized to allow the download of missing models")
    u.download(authorized=True,only=["pbrify-v4","pbrify-span-v4","x4plus","x2plus"]);gpu=a.device=="gpu";size=a.size or (512 if gpu else 96);image=picture(size);caps=capabilities.discover(probe=gpu)
    if gpu:
        print("GPU check:",caps["gpu_check"]["status"],"-",caps["gpu_check"]["reason"]);print("card:",json.dumps(caps["gpus"]))
        if not caps["gpu_check"]["usable"]:raise SystemExit("The GPU cannot be used; nothing else was tested")
    for name,scale in (("x2plus",2),("x4plus",4),("pbrify-span-v4",2),("pbrify-span-v4",4),("pbrify-v4",2)):
        m=u.Model(name,scale,device=a.device);limit=tiles.budget(m);start=time.monotonic();big,facts=u.enlarge(image,kind="color",scale=scale,model=m,limit=limit,edges="wrap");seconds=time.monotonic()-start;b=np.asarray(big).astype(int)
        src=np.asarray(image).astype(int);small=b.reshape(size,scale,size,scale,3).mean((1,3))
        # Swapped channels or a shifted image would fail here. How much the model changes details is printed, not judged.
        match=np.corrcoef(small.ravel(),src.ravel())[0,1];shift=abs(small.mean((0,1))-src.mean((0,1))).max();assert big.size==(size*scale,)*2 and match>.75 and shift<2,(match,shift)
        plain=np.asarray(u.enlarge(image,kind="color",scale=scale,edges="wrap")[0]).astype(int);assert abs(plain-b).mean()>.5,"The model result equals Lanczos"
        print(f"{name}, {scale}x: {size} -> {size*scale} in {seconds:.1f} s, {json.dumps(limit.state())}, correlation with the original {match:.3f}, {facts}, peak {(m.peak() or 0)/2**30:.2f} GiB")
        t=64 if gpu else 32;o=np.asarray(u.enlarge(image,kind="color",scale=scale,model=m,limit=tiles.Budget(t,4 if gpu else 2),edges="wrap")[0]).astype(int)
        jump=abs(o[:,1:]-o[:,:-1]).mean((0,2));border=[x*scale-1 for x in range(t,size,t)];ratio=jump[border].mean()/abs(b[:,1:]-b[:,:-1]).mean((0,2))[border].mean();print(f"  small tiles: mean difference {abs(o-b).mean():.2f} of 255, steps at tile borders {ratio:.2f} times those without tiles");assert .8<ratio<1.25
        if gpu:
            c=np.asarray(u.enlarge(image.crop((0,0,64,64)),kind="color",scale=scale,model=u.Model(name,scale,device="cpu"),limit=tiles.Budget(64,1))[0]).astype(int);g=np.asarray(u.enlarge(image.crop((0,0,64,64)),kind="color",scale=scale,model=m,limit=tiles.Budget(64,1))[0]).astype(int);print(f"  GPU against CPU: largest difference {abs(c-g).max()} of 255");assert abs(c-g).max()<=2
            half=u.Model(name,scale,device="gpu",precision="fp16");limit=tiles.budget(half);start=time.monotonic();h=np.asarray(u.enlarge(image,kind="color",scale=scale,model=half,limit=limit,edges="wrap")[0]).astype(int);print(f"  fp16: {time.monotonic()-start:.1f} s, {json.dumps(limit.state())}, mean difference {abs(h-b).mean():.3f}");del half
            limit,room=recover(m.torch.cuda,lambda limit:u.enlarge(image,kind="color",scale=scale,model=m,limit=limit,edges="wrap")[0].size==(size*scale,)*2);print(f"  with about {room:.2f} GiB allowed: {json.dumps(limit.state())}")
        del m
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        root=Path(t)/"p";projects.init(root,"upscale","Upscale check",authorized=True);image.crop((0,0,64,64)).save(root/"inputs/a.png");i=artifacts.add(root,"inputs/a.png",authorized=True,origin="original test image")["id"];s=jobs.describe(root,"texture-upscale",[i],params={"class":"color","scale":4,"backend":"model","model":"pbrify-v4","device":a.device},mode="local");q=jobs.Queue(root);q.submit(s)
        r=worker.work(root,location="local",authorized=True,keep_free=0,probe=gpu);assert r["status"]=="ok" and r["jobs"],(r,q.show(s["job_id"]));worker.check_result(root,s["job_id"]);print("job with the model: done and checked")
        whole_folder(Path(t),image,a.device)
    print(f"UPSCALE_OK ({a.device})")
if __name__=="__main__":main()
