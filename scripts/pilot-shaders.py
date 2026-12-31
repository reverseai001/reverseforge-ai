"""What opens a shader, tried where the answer is known. Only on an isolated machine (the job "shaders" of tests.yml).

    python scripts/pilot-shaders.py WORK [--container GAME.utoc] [--oodle LIBRARY] --out result.json

1. Shaders of our own are compiled by DXC, vkd3d-compiler and glslang. Is each recognised, with its stage and model, and can a tool take it apart?
2. With --container, the groups of a public project are opened by a reader of Oodle in a process of its own (LIBRARY is ooz, GPL-3.0, which is no part
   of ReverseForge). Then each shader is asked for its stage, and the answer is held against the index of the engine. Only numbers are written, no code of the project."""
import argparse,json,random,re,shutil,struct,subprocess,sys,time
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import assets,inside,shaders

HLSL={"vertex":("vs","float4x4 m;struct O{float4 p:SV_Position;float2 u:TEXCOORD0;};O main(float3 p:POSITION,float2 u:TEXCOORD0){O o;o.p=mul(float4(p,1),m);o.u=u*2;return o;}"),
"pixel":("ps","Texture2D ownPicture:register(t3);SamplerState s:register(s1);float4 tint;float4 main(float4 p:SV_Position,float2 u:TEXCOORD0):SV_Target{return ownPicture.Sample(s,u)*tint;}"),
"compute":("cs","RWBuffer<float> o:register(u0);[numthreads(8,4,1)]void main(uint3 i:SV_DispatchThreadID){o[i.x]=i.y*2.0;}")}
GLSL={"vertex":("vert","#version 450\nlayout(location=0) in vec3 p;layout(location=0) out vec2 u;void main(){gl_Position=vec4(p,1);u=p.xy;}"),
"pixel":("frag","#version 450\nlayout(set=0,binding=3) uniform sampler2D ownPicture;layout(location=0) in vec2 u;layout(location=0) out vec4 c;void main(){c=texture(ownPicture,u);}"),
"compute":("comp","#version 450\nlayout(local_size_x=8,local_size_y=4) in;layout(set=0,binding=0) buffer B{float o[];};void main(){o[gl_GlobalInvocationID.x]=2.0;}")}
def run(*a,feed=None):
    try:p=subprocess.run([str(x) for x in a],input=feed,capture_output=True,timeout=120);return p.returncode,p.stdout+p.stderr
    except subprocess.TimeoutExpired:return -1,b"took too long"
    except FileNotFoundError:return -2,b"not installed"
def version(tool,*a):
    if not shutil.which(tool):return None
    lines=run(tool,*a)[1].decode("utf-8","replace").strip().splitlines();return lines[0][:120] if lines else "?"
def own(work):
    rows=[]
    def try_(name,stage,make,file,takes,want):
        code,said=run(*make);r={"made_by":name,"stage":stage}
        if code or not file.is_file():return rows.append(r|{"compiled":False,"said":said.decode("utf-8","replace")[:300]})
        b=file.read_bytes();got=assets.shader(b);r|={"compiled":True,"bytes":len(b),"recognised":bool(got),"told":{k:got.get(k) for k in ("stage","model","api","version") if k in got} if got else None}
        r["stage_agrees"]=bool(got) and got.get("stage")==stage;r["behind_a_head_of_the_engine"]=bool(assets.shader(random.Random(1).randbytes(300)+b)) if b[:4]==b"DXBC" else None;r["cut_in_half"]=bool(b[:4]==b"DXBC" and assets.shader(b[:len(b)//2]));r["taken_apart"]={}
        for tool,args,mark in takes:
            if not shutil.which(tool):r["taken_apart"][tool]="not installed";continue
            code,out=run(tool,*args,file);r["taken_apart"][tool]=code==0 and bool(re.search(mark,out,re.S))
            if not r["taken_apart"][tool]:r.setdefault("said",out.decode("utf-8","replace")[:300])
        rows.append(r)
    for stage,(short,text) in HLSL.items():
        src=work/f"{short}.hlsl";src.write_text(text,newline="\n");mark={"vertex":rb"(?i)position","pixel":rb"(?i)sample","compute":rb"(?i)store|thread"}[stage]
        f=work/f"{short}.dxil";try_("dxc",stage,("dxc","-T",short+"_6_0","-E","main","-Fo",f,src),f,[("dxc",("-dumpbin",),mark)],"DXIL")
        f=work/f"{short}-dxc.spv";try_("dxc -spirv",stage,("dxc","-spirv","-T",short+"_6_0","-E","main","-Fo",f,src),f,[("spirv-val",(),b""),("spirv-dis",(),rb"OpEntryPoint"),("spirv-cross",("--version","450"),rb"void main")],"SPIR-V")
        f=work/f"{short}.dxbc";try_("vkd3d-compiler",stage,("vkd3d-compiler","-x","hlsl","-b","dxbc-tpf","-p",short+"_5_0","-e","main","-o",f,src),f,[("vkd3d-compiler",("-x","dxbc-tpf","-b","d3d-asm"),rb"_5_0")],"DXBC")
    for stage,(short,text) in GLSL.items():
        src=work/f"own.{short}";src.write_text(text,newline="\n");f=work/f"{short}.spv"
        try_("glslang",stage,("glslangValidator","-V","-o",f,src),f,[("spirv-val",(),b""),("spirv-dis",(),rb"OpEntryPoint"),("spirv-cross",("--version","450"),rb"void main")],"SPIR-V")
    return rows
CHILD="""import sys,struct,ctypes as c
i,o=sys.stdin.buffer,sys.stdout.buffer;f=c.CDLL(sys.argv[1]).Ooz_Decompress;z=c.c_int(0);none=c.c_void_p(None);size=c.c_size_t
f.argtypes=[c.c_char_p,c.c_int,c.c_char_p,size,c.c_int,c.c_int,c.c_int,c.c_void_p,size,c.c_void_p,c.c_void_p,c.c_void_p,size,c.c_int];f.restype=c.c_int
while (h:=i.read(8)):
    n,plain=struct.unpack("<II",h);b=i.read(n);d=c.create_string_buffer(plain+64)
    got=f(b,n,d,plain,0,0,0,None,0,None,None,None,0,0);r=d.raw[:plain] if got==plain else b""
    o.write(struct.pack("<I",len(r)));o.write(r);o.flush()
"""
class Oodle:
    """The other program. What it gives back is only believed when its length is right; a crash ends that group and not the run."""
    def __init__(self,library):self.library=library;self.p=None;self.crashes=0
    def __call__(self,b,plain):
        if not self.p or self.p.poll() is not None:self.p=subprocess.Popen([sys.executable,"-I","-c",CHILD,self.library],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:
            self.p.stdin.write(struct.pack("<II",len(b),plain)+b);self.p.stdin.flush();h=self.p.stdout.read(4);n=struct.unpack("<I",h)[0];r=self.p.stdout.read(n)
            return r if len(r)==plain else None
        except (OSError,struct.error):self.crashes+=1;self.p=None;return None
SAME={"pixel":"pixel","vertex":"vertex","geometry":"geometry","compute":"compute","mesh":"mesh","amplification":"amplification","ray generation":"library","ray miss":"library","ray hit":"library","ray callable":"library"}
def public(path,oodle,work,each=60):
    pack=inside.PACKS["UTOC"](Path(path));by={r["path"].split("/")[-1]:r for r in pack.rows if r["path"].startswith("(no name)/")};out=[];uses={}
    for r in pack.rows:
        if r["path"].lower().endswith("06") and r["path"].startswith("(no name)/"):uses|=shaders.header(b"".join(pack.pieces(r)))
    for row in pack.rows:
        if not row["path"].endswith(".ushaderbytecode"):continue
        b=b"".join(pack.pieces(row));lib=shaders.library(b);n=len(lib["shaders"]);start=time.monotonic();count=[struct.unpack_from("<I",b,4)[0]]
        # The place of each shader in its group: the upper 30 bits of its entry.
        at=8+20*len(lib["maps"]);at+=4+20*n;at+=4+12*len(lib["groups"]);at+=4+8*len(lib["maps"]);at+=4;place=[x>>34 for x, in struct.iter_unpack("<Q",b[at:at+8*n])]
        group={}
        for i,(s,g) in enumerate(lib["shaders"]):group.setdefault(g,[]).append(i)
        r={"library":row["path"].rsplit("/",1)[-1],"shaders":n,"groups":len(lib["groups"]),"groups_opened":0,"recognised":0,"stage_agrees":0,"stage_differs":Counter(),"not_recognised":Counter(),"models":Counter(),"taken_apart":Counter(),"textures_named_by_slot":0};sample=[]
        for g,(ident,_,plain,packed) in enumerate(lib["groups"]):
            if ident not in by or by[ident]["problem"]:continue
            c=b"".join(pack.pieces(by[ident]))
            if packed!=plain:c=oodle(c,plain) if oodle else None
            if not c or len(c)!=plain:continue
            r["groups_opened"]+=1;own=sorted(group.get(g,()),key=lambda i:place[i])
            for k,i in enumerate(own):
                code=c[place[i]:place[own[k+1]] if k+1<len(own) else plain];got=assets.shader(code)
                if not got:r["not_recognised"][code[:4].hex()]+=1;continue
                r["recognised"]+=1;want=SAME[shaders.STAGES[lib["shaders"][i][0]]];r["models"][got.get("model")]+=1
                if got.get("stage")==want:r["stage_agrees"]+=1
                else:r["stage_differs"][f"{want} read as {got.get('stage')}"]+=1
                at=code.find(b"DXBC");sample.append((got["model"]>="6",code[at:at+struct.unpack_from("<I",code,at+24)[0]]))  # what the engine writes behind the shader is not part of it
        for new,code in random.Random(3).sample(sample,min(each,len(sample))):
            f=work/"one.bin";f.write_bytes(code);tool=("dxc","-dumpbin",f) if new else ("vkd3d-compiler","-x","dxbc-tpf","-b","d3d-asm",f);bad,said=run(*tool);ok=not bad and bool(re.search(rb"(?m)^\s*ret\b",said))
            r["taken_apart"][tool[0]+(": yes" if ok else ": no")]+=1
            if ok and re.search(rb"dcl_resource|= !\{i32 \d+, %\"?(?:class|struct)\.(?:Texture|RWTexture|Buffer)|texture\s+[fsu]\d+",said,re.I):r["textures_named_by_slot"]+=1
            if not ok:r.setdefault("said",said.decode("utf-8","replace")[:200])
        r["seconds"]=round(time.monotonic()-start,1);out.append(r)
    return out
def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("work",type=Path);a.add_argument("--container",type=Path);a.add_argument("--oodle");a.add_argument("--out",type=Path,default=Path("pilot-shaders.json"));a=a.parse_args()
    a.work.mkdir(parents=True,exist_ok=False);r={"schema_version":1,"kind":"shader-pilot","tools":{"dxc":version("dxc","--version"),"vkd3d-compiler":version("vkd3d-compiler","--version"),"glslang":version("glslangValidator","--version"),"spirv-dis":version("spirv-dis","--version"),"spirv-cross":version("spirv-cross","--revision")},"own":own(a.work)}
    if a.container:
        r["public_without_oodle"]=public(a.container,None,a.work)
        if a.oodle:o=Oodle(a.oodle);r["public_with_an_external_reader"]=public(a.container,o,a.work);r["crashes_of_the_reader"]=o.crashes
    a.out.write_text(json.dumps(r,indent=1)+"\n",newline="\n");print(json.dumps(r,indent=1));return 0 if all(x["compiled"] and x["stage_agrees"] for x in r["own"]) else 1
if __name__=="__main__":sys.exit(main())
