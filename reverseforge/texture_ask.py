"""A model with words for the few textures that nothing else could settle: Qwen3-VL 4B or 8B (Apache-2.0). Optional, slow and never the first to be asked.

    get(model, authorized=True)      the model and the program that runs it (llama.cpp, MIT), from fixed addresses with a pinned SHA-256
    with Program(model) as url: ...  the program at work on this computer alone; leaving ends it and gives the memory of the card back
    ask(pictures, url, ...)          each picture twice, the second time with the choices in the other order; only what was said both times counts
    kept(shas)                       answers from before

A server that already runs (llama.cpp, LM Studio, Ollama) can be named instead, but only one on this computer: no picture of a game leaves it. The answer is one word of a fixed
list or "unknown". Names, folders and what others said are not shown to the model, so that it cannot only agree."""
import base64
import contextlib
import io
import json
import os
import secrets
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from . import texture_vectors as store
from .evidence import is_link
from .largefiles import stream_hash
from .texture_kinds import FINE_OF

_HF="https://huggingface.co/Qwen/"
def _qwen(size,rev,bytes_,sha,eyes,eyes_sha,card):return {"id":f"qwen3-vl-{size.lower()}","name":f"Qwen3-VL {size}","maker":"Alibaba","license":"Apache-2.0","page":_HF+f"Qwen3-VL-{size}-Instruct-GGUF","at":_HF+f"Qwen3-VL-{size}-Instruct-GGUF/resolve/{rev}/","files":{f"Qwen3VL-{size}-Instruct-Q4_K_M.gguf":(bytes_,sha),f"mmproj-Qwen3VL-{size}-Instruct-Q8_0.gguf":(eyes,eyes_sha)},"card":card}
MODELS={m["id"]:m for m in (
    _qwen("4B","1cd86afb9a95c410a6038ab3b40d8b578c892266",2497281664,"66358cb18bb6b3b1b6675aa412c7a88ef01d228f481184d13668e5201c730a0a",453974304,"30ba2c7dd3127a4561b6cba9d13d0f711c91bdb38742e2f56d73c8cb596bd06d",4.5),
    _qwen("8B","f982a07559d4a2f6c8744d840bf6fccab30eea96",5027784800,"67d1659bfe71b89d50b45a4ad1a9e5b997e5bb16ce5da66a6a6167abd569e9e2",752289728,"c6ba85508d82f42590e6eb77d5340369ab6fecf107a7561d809523d8aa5f3bfd",7.5))}
# Vulkan on Windows: 31 MB, works with the driver of any card and needs no package of CUDA.
_LLAMA="https://github.com/ggml-org/llama.cpp/releases/download/b13895/";PROGRAM={"version":"b13895","license":"MIT","page":"https://github.com/ggml-org/llama.cpp","folder":"llama-b13895"}
_GET={"nt":(_LLAMA+"llama-b13895-bin-win-vulkan-x64.zip","6ac73346eb5f5f1b561ea5e15e33f1db6199ea00d85c093d8ba399024a752c40",31271768,False),"posix":(_LLAMA+"llama-b13895-bin-ubuntu-x64.tar.gz","81ceae9d635a396eb11a4e4d57249a70f5a59861aa32b8f43ff191abae753ae3",24937604,True)}
EXE="llama-server.exe" if os.name=="nt" else "llama-server";SIDE=448;PROMPT=2;MOST=5000
def spec(model):
    if model not in MODELS:raise ValueError("No model with words is called so. There are: "+", ".join(MODELS))
    return MODELS[model]
def place(model):
    from .upscale import models_home
    spec(model);return models_home()/"readers"/model
def program():
    from .needs import tools_home
    p=Path(tools_home())/PROGRAM["folder"];return next((x for x in p.rglob(EXE) if x.is_file() and not is_link(x)),None) if p.is_dir() else None
def here(model):return all((p:=place(model)/n).is_file() and not is_link(p) and p.stat().st_size==z for n,(z,_) in spec(model)["files"].items())
def listed():return {"program":{**{k:PROGRAM[k] for k in ("version","license","page")},"here":program() is not None},"models":[{"id":i,"name":m["name"],"maker":m["maker"],"license":m["license"],"page":m["page"],"bytes":sum(z for z,_ in m["files"].values()),"card_memory_gb":m["card"],"here":here(i)} for i,m in MODELS.items()]}
def get(model,*,authorized,stop=None):
    if not authorized:raise ValueError("Explicit authorization required")
    from . import toolbox
    from .needs import tools_home
    m=spec(model);to=place(model);to.mkdir(parents=True,exist_ok=True);o={"say":toolbox._quiet,"stop":stop or toolbox._never}
    if program() is None:url,sha,size,top=_GET[os.name];t=Path(tools_home());t.mkdir(parents=True,exist_ok=True);toolbox.put(t,PROGRAM["folder"],url,sha,size,top=top,**o)
    for n,(size,sha) in m["files"].items():
        if not ((to/n).is_file() and (to/n).stat().st_size==size):toolbox.download(m["at"]+n,sha,to/n,size=size,part=to/f".get-{sha[:16]}",**o)
    return {"id":model,"folder":str(to),"license":m["license"],"bytes":sum(z for z,_ in m["files"].values()),"program":str(program())}

# ---- the program

_DIRECT=urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy: the address is this computer
def local(url):
    """The address of a server on this computer, and of no other."""
    u=urllib.parse.urlsplit(url)
    if u.scheme!="http" or u.hostname not in ("127.0.0.1","localhost","::1") or u.username or u.query or u.fragment:raise ValueError("Only a server on this computer is asked, for example http://127.0.0.1:8080/v1. Pictures of a game are not sent anywhere")
    return url.rstrip("/")
class Program:
    """llama-server with one model and a place for each of the two orders, so that the words of a question are read once. Reachable only from this computer and only with a key that is made for this run."""
    def __init__(self,model,*,device="auto",wait=300):
        if program() is None or not here(model):raise ValueError(f"{spec(model)['name']} is not on this computer: texture-vision get {model} --authorized")
        for n,(size,sha) in spec(model)["files"].items():
            if stream_hash(place(model)/n)!={"size":size,"sha256":sha}:raise ValueError(f"{n} does not have the pinned SHA-256; delete it and get it again")
        self.model=model;self.device=device;self.wait=wait;self.key=secrets.token_hex(16);self.p=None
    def __enter__(self):
        with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
        words,eyes=(str(place(self.model)/n) for n in spec(self.model)["files"]);self.url=f"http://127.0.0.1:{port}/v1";self.log=store.place().parent/"llama-server.log";self.log.parent.mkdir(parents=True,exist_ok=True)
        env={**os.environ,"LLAMA_API_KEY":self.key}
        with self.log.open("wb") as f:self.p=subprocess.Popen([str(program()),"-m",words,"--mmproj",eyes,"--host","127.0.0.1","--port",str(port),"-c","8192","--parallel","2","-ngl","0" if self.device=="cpu" else "99",*(["--no-mmproj-offload"] if self.device=="cpu" else [])],stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,env=env,cwd=str(program().parent),**({"creationflags":0x08000000} if os.name=="nt" else {}))
        end=time.monotonic()+self.wait
        try:
            while True:
                if self.p.poll() is not None:raise ValueError(f"The program for {spec(self.model)['name']} ended at once. Its words are in {self.log}")
                with contextlib.suppress(OSError):
                    if _DIRECT.open(f"http://127.0.0.1:{port}/health",timeout=5).status==200:return self
                if time.monotonic()>end:raise ValueError(f"{spec(self.model)['name']} was not ready after {self.wait} seconds. Its words are in {self.log}")
                time.sleep(.5)
        except BaseException:self.__exit__();raise
    def __exit__(self,*_):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:self.p.wait(20)
            except subprocess.TimeoutExpired:self.p.kill();self.p.wait(20)

# ---- asking

def _lists():
    from . import texture_kinds as k
    return {"object":[x for x in k.OBJECTS],"stuff":[x for x in k.STUFF],"fine":sorted(k.FINE_OF)}
def question(turned=False):
    """(the words, the form of the answer). turned: the choices in the other order, because a model likes what stands first."""
    way=(lambda v:v[::-1]) if turned else (lambda v:v);lists={k:[*way(v),"unknown"] for k,v in _lists().items()};about={"object":"what this texture shows or belongs to in the game","stuff":"the main material of the surface that is shown","fine":"the finer kind of that material"}
    text="This is one texture of a 3D game, laid flat as it is stored. It may be a repeated surface, or the skin of a thing cut into pieces. Answer only from what can be seen.\n"+"\n".join(f"- {k}: {about[k]}. One of: {', '.join(v)}" for k,v in lists.items())+"\nWrite \"unknown\" wherever the picture does not show it clearly. A wrong word does more harm than \"unknown\"."
    return text,{"type":"object","properties":{k:{"type":"string","enum":v} for k,v in lists.items()},"required":list(lists),"additionalProperties":False}
def read(text):
    """The answer as words of the lists; anything else is no answer."""
    a=text.find("{");b=text.rfind("}")
    try:d=json.loads(text[a:b+1])
    except ValueError:return None
    return {k:d[k] if isinstance(d.get(k),str) and d[k] in v else None for k,v in _lists().items()} if isinstance(d,dict) else None
STYLE="picture-first"  # with the words first, 15 of 23 materials were right, with the picture first 17 of 21 (docs/BENCHMARK.md, 51)
def _one(url,key,name,png,turned,timeout,style=None):
    """style: how the question is put, compared by scripts/bench-vision.py try. words-first; picture-first; describe: the picture first, and a short description before the words."""
    style=style or STYLE;text,form=question(turned)
    if style=="describe":text+='\nFirst write in "seen", in at most 20 words, which colors, pattern and things you see. Then choose the words that fit it.';form={**form,"properties":{"seen":{"type":"string","maxLength":200},**form["properties"]},"required":["seen",*form["required"]]}
    parts=[{"type":"text","text":text},{"type":"image_url","image_url":{"url":"data:image/png;base64,"+base64.b64encode(png).decode()}}];parts=parts if style=="words-first" else parts[::-1]
    body={"model":name,"temperature":0,"max_tokens":220,"stream":False,"response_format":{"type":"json_schema","json_schema":{"name":"texture","strict":True,"schema":form}},"messages":[{"role":"user","content":parts}]}
    q=urllib.request.Request(url+"/chat/completions",json.dumps(body).encode(),{"Content-Type":"application/json",**({"Authorization":"Bearer "+key} if key else {})})
    with _DIRECT.open(q,timeout=timeout) as r:d=json.loads(r.read(1<<20))
    return read(d["choices"][0]["message"]["content"] or "")
def version(model):return f"{model}@{next(iter(spec(model)['files'].values()))[1][:12]}/{PROMPT}" if model in MODELS else f"{model}/{PROMPT}"
def ask(pictures,url,*,model,key=None,name=None,timeout=300,say=lambda **k:None):
    """pictures: {sha: a function that gives the Pillow-ready pixels of SIDE x SIDE}. Each answer is kept at once, so a stop loses one picture at most."""
    from PIL import Image
    url=local(url);v=version(model)
    if len(pictures)>MOST:raise ValueError(f"At most {MOST} pictures in one go")
    with store.opened() as db:
        old=store.heard(v,pictures);todo=[s for s in pictures if s not in old];begun=time.perf_counter();bad=both=0
        for i,s in enumerate(todo):
            try:b=io.BytesIO();Image.fromarray(pictures[s]()).save(b,"PNG")
            except (ValueError,OSError,SyntaxError,NotImplementedError,MemoryError):bad+=1;continue
            try:a=[_one(url,key,name or model,b.getvalue(),t,timeout) for t in (False,True)]
            except urllib.error.HTTPError as e:raise ValueError(f"The server refused the question: {e.code} {e.read(300).decode('utf-8','replace')}") from None
            except (OSError,ValueError,KeyError,IndexError,TypeError) as e:raise ValueError(f"The server on this computer does not answer: {e}") from None
            same={k:a[0][k] if a[0] and a[1] and a[0][k]==a[1][k] and a[0][k]!="unknown" else None for k in _lists()};same["fine"]=same["fine"] if FINE_OF.get(same["fine"])==same["stuff"] else None;both+=any(same.values());store._all(db,lambda d:d.execute("INSERT OR REPLACE INTO heard VALUES(?,?,?,?)",(v,s,json.dumps({"same":same,"said":a}),int(time.time()))));say(step=model,done=i+1,of=len(todo))
        t=time.perf_counter()-begun;r={"eye":model,"pictures":len(todo)-bad,"already_asked":len(old),"could_not_be_read":bad,"with_an_answer":both,"seconds":round(t,1),"seconds_each":round(t/len(todo),2) if todo else None}
        if todo:store.note(db,"ask",r)
    return r
def kept(shas):
    """{picture: {question: (answer, who)}}. Two models that disagree give nothing."""
    out={}
    if not store.there():return out
    shas=list(shas)
    with store.opened() as db:models=[m for m,in db.execute("SELECT DISTINCT model FROM heard")]
    for m in models:
        if not m.endswith(f"/{PROMPT}"):continue
        who=MODELS.get(m.split("@")[0],{}).get("name") or m.rsplit("/",1)[0]
        for s,a in store.heard(m,shas).items():
            for k,v in a["same"].items():
                if v:x=out.setdefault(s,{});x[k]=(v,who) if k not in x or x[k] and x[k][0]==v else None
    return {s:{k:v for k,v in a.items() if v} for s,a in out.items()}
