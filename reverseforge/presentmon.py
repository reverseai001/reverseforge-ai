"""Read and compare frame time captures of PresentMon. Nothing is started, injected or changed.

Column names as documented for PresentMon 1.9.2, 2.3.0 and the current version (checked 2026-12-28):
https://github.com/GameTechDev/PresentMon/blob/main/README-ConsoleApplication.md
"""
import csv
import math
from pathlib import Path
from .evidence import is_link

MAX_BYTES=256*1024*1024
MAX_ROWS=2_000_000
# what: names in the current version, in 2.x and in 1.x; lower case
_COLUMNS={"frame":("msbetweenpresents","frametime"),"gpu":("msgpubusy","gpubusy","msgpuactive"),"cpu":("mscpubusy","cpubusy"),"input":("msclicktophotonlatency","clicktophotonlatency")}
_REQUIRED={"application","processid","swapchainaddress"}

def _number(v):
    try:x=float(v)
    except (TypeError,ValueError):return None
    return x if math.isfinite(x) else None

def _generation(names):
    if "cpustarttime" in names or any(n.startswith("cpustart") for n in names):return "2.x" if "frametime" in names else "current"
    if "timeinseconds" in names and "msbetweenpresents" in names:return "1.x"
    raise ValueError("Not a PresentMon capture with known columns")

def read(path,*,application=None,skip_seconds=0):
    """Frames of one program and one swap chain, the one with the most frames unless application is given."""
    p=Path(path)
    if is_link(p) or not p.is_file() or p.stat().st_size>MAX_BYTES:raise ValueError("Expected a PresentMon CSV file up to 256 MiB")
    if not 0<=skip_seconds<=3600:raise ValueError("Skip 0 to 3600 seconds")
    groups={};bad=0
    with p.open(encoding="utf-8-sig",newline="",errors="replace") as f:
        rows=csv.reader(f)
        try:
            head=[h.strip().lower() for h in next(rows,[])]
            if len(set(head))!=len(head) or not _REQUIRED<=set(head):raise ValueError("Not a PresentMon capture with known columns")
            generation=_generation(set(head));at={n:i for i,n in enumerate(head)};use={k:next((at[n] for n in names if n in at),None) for k,names in _COLUMNS.items()}
            if use["frame"] is None:raise ValueError("The capture has no frame times")
            for n,r in enumerate(rows):
                if n>=MAX_ROWS:raise ValueError("The capture has too many rows")
                if len(r)!=len(head):bad+=1;continue
                get=lambda name:r[at[name]].strip() if name in at else None
                key=(get("application")[:200],get("processid"),get("swapchainaddress"));shown=None
                if "dropped" in at:shown=get("dropped")=="0"
                elif "displayedtime" in at:shown=_number(get("displayedtime")) is not None
                groups.setdefault(key,[]).append({**{k:_number(r[i]) if i is not None else None for k,i in use.items()},"shown":shown,"type":get("frametype"),"mode":get("presentmode")})
        except csv.Error as e:raise ValueError("The file is not valid CSV: "+str(e)) from None
    fit={k:v for k,v in groups.items() if application is None or k[0].lower()==application.lower()}
    if not fit:raise ValueError("No frames"+(" of "+application if application else "")+". Programs in this file: "+(", ".join(sorted({k[0] for k in groups})[:10]) or "none"))
    key=max(fit,key=lambda k:len(fit[k]));frames=fit[key];kept=[];t=0
    for f in frames:
        if t>=skip_seconds*1000:kept.append(f)
        t+=max(0,f["frame"] or 0)
    return {"generation":generation,"application":key[0],"frames":kept,"skipped":len(frames)-len(kept),"incomplete_rows":bad,"other_swap_chains":len(groups)-1}

def _rank(sorted_,q):return sorted_[max(0,math.ceil(q*len(sorted_))-1)]

def report(path,**kw):
    d=read(path,**kw);frames=d.pop("frames");types={}
    for f in frames:
        if f["type"] is not None:types[f["type"]]=types.get(f["type"],0)+1
    own=[f for f in frames if f["type"] in (None,"Application","NotSet","Unspecified")] if types else frames;good=[f for f in own if f["frame"] is not None and f["frame"]>0];ms=sorted(f["frame"] for f in good);missing=[]
    if len(ms)<30:raise ValueError("Fewer than 30 usable frames")
    total=sum(ms);slow=lambda share:round(1000/(sum(x:=ms[-max(1,math.ceil(len(ms)*share)):])/len(x)),2);middle=_rank(ms,.5)
    r={**d,"frames":len(good),"unusable_frames":len(own)-len(good),"seconds":round(total/1000,3),"fps_average":round(1000*len(ms)/total,2),"fps_low_1_percent":slow(.01) if len(ms)>=100 else None,"fps_low_01_percent":slow(.001) if len(ms)>=1000 else None,
       "frame_ms":{"median":round(middle,3),"p95":round(_rank(ms,.95),3),"p99":round(_rank(ms,.99),3),"max":round(ms[-1],3)},"frames_over_twice_the_median":sum(x>2*middle for x in ms),"present_modes":sorted({f["mode"] for f in own if f["mode"]})}
    shown=[f["shown"] for f in own if f["shown"] is not None];r["not_displayed"]=len(shown)-sum(shown) if shown else None
    if not shown:missing.append("displayed frames")
    # Generated frames are never counted as rendered ones.
    r["frames_by_type"]=types or None
    if not types:missing.append("frame types, so generated frames cannot be told apart (--track_frame_type)")
    busy=[(f["gpu"],f["frame"]) for f in good if f["gpu"] is not None]
    if busy and any(b for b,_ in busy):r["gpu_busy_ms_average"]=round(sum(b for b,_ in busy)/len(busy),3);r["gpu_busy_95_percent_of_frame"]=round(sum(b>=.95*t for b,t in busy)/len(busy),3)
    else:r["gpu_busy_ms_average"]=r["gpu_busy_95_percent_of_frame"]=None;missing.append("GPU times")
    cpu=[f["cpu"] for f in good if f["cpu"] is not None];r["cpu_busy_ms_average"]=round(sum(cpu)/len(cpu),3) if cpu else None
    if not cpu:missing.append("CPU times")
    delay=[f["input"] for f in good if f["input"]];r["click_to_photon_ms_average"]=round(sum(delay)/len(delay),2) if delay else None
    if not delay:missing.append("input latency")
    missing.append("GPU memory, which these captures do not contain");r["missing"]=missing
    r["definitions"]={"fps_average":"frames divided by the sum of frame times","fps_low_1_percent":"average speed of the slowest 1 percent of frames","percentiles":"nearest rank","gpu_busy_95_percent_of_frame":"share of frames in which the GPU worked for at least 95 percent of the frame time; a hint that the GPU is the limit, not a proof"};return r

_HIGHER=("fps_average","fps_low_1_percent","fps_low_01_percent")
_LOWER=("frame_ms_p99","frames_over_twice_the_median_share","gpu_busy_ms_average","click_to_photon_ms_average")

def compare(before,after,**kw):
    """Compare repeated captures of the same scene. A difference counts only if the runs of both sides do not overlap."""
    if not before or not after or len(before)+len(after)>40:raise ValueError("Give 1 to 20 captures for each side")
    sides=[[report(p,**kw) for p in side] for side in (before,after)];notes=[];rows={}
    for r in (*sides[0],*sides[1]):r["frame_ms_p99"]=r["frame_ms"]["p99"];r["frames_over_twice_the_median_share"]=round(r["frames_over_twice_the_median"]/r["frames"],5)
    every=sides[0]+sides[1];enough=min(map(len,sides))>=3
    if not enough:notes.append("Fewer than 3 captures on a side: no difference is called clear")
    for k,why in (("application","The captures are of different programs"),("generation","The captures use different versions of the metrics"),("present_modes","The present mode differs, which changes frame times by itself")):
        if len({str(r[k]) for r in every})>1:notes.append(why)
    if max(r["seconds"] for r in every)>1.5*min(r["seconds"] for r in every):notes.append("The captures have very different lengths")
    if any(r["frames_by_type"] is None for r in every):notes.append("Generated frames may be counted as rendered ones")
    for k in (*_HIGHER,*_LOWER):
        a,b=([r[k] for r in s] for s in sides)
        if None in a+b:rows[k]=None;continue
        x,y=sum(a)/len(a),sum(b)/len(b);apart=max(a)<min(b) or max(b)<min(a);better=(y>x)==(k in _HIGHER)
        rows[k]={"before":round(x,5),"before_range":[min(a),max(a)],"after":round(y,5),"after_range":[min(b),max(b)],"change_percent":round(100*(y-x)/x,2) if x else None,"result":"no clear difference" if not (enough and apart) else "better" if better else "worse"}
    return {"captures":{"before":len(before),"after":len(after)},"metrics":rows,"notes":notes,"scope":"Only these captures. The scene, settings, driver and temperature are not in the files; note them yourself."}
