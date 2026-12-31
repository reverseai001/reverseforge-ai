"""BLAKE3, the hash that containers of Unreal Engine keep for each of their pieces. Written from its public specification (https://github.com/BLAKE3-team/BLAKE3-specs, CC0).
Python has none of its own. With NumPy, which the engine has for pictures, many blocks go through at once; without it the result is the same and only takes longer."""
import struct

IV=(0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19);_M=0xffffffff
_ORDER=[tuple(range(16))]
for _ in range(6):_ORDER.append(tuple(_ORDER[-1][i] for i in (2,6,3,10,7,0,4,13,1,11,12,5,9,14,15,8)))
_G=((0,4,8,12),(1,5,9,13),(2,6,10,14),(3,7,11,15),(0,5,10,15),(1,6,11,12),(2,7,8,13),(3,4,9,14))
def _mix(chain,words,count,size,flags):
    """One block, on plain numbers or on columns of 32-bit numbers of NumPy alike."""
    v=[*chain,*IV[:4],count,0,size,flags]
    for o in _ORDER:
        for k,(a,b,c,d) in enumerate(_G):
            A,B,C,D=v[a],v[b],v[c],v[d]
            A=A+B+words[o[2*k]]&_M;D=D^A;D=(D>>16|D<<16)&_M;C=C+D&_M;B=B^C;B=(B>>12|B<<20)&_M
            A=A+B+words[o[2*k+1]]&_M;D=D^A;D=(D>>8|D<<24)&_M;C=C+D&_M;B=B^C;B=(B>>7|B<<25)&_M
            v[a],v[b],v[c],v[d]=A,B,C,D
    return [v[i]^v[i+8] for i in range(8)]
def _leaf(b,number,root):
    """The chaining value of one piece of up to 1,024 bytes."""
    chain=IV;parts=[b[i:i+64] for i in range(0,len(b),64)] or [b""]
    for i,p in enumerate(parts):chain=_mix(chain,struct.unpack("<16I",p.ljust(64,b"\0")),number,len(p),(i==0)|(i==len(parts)-1 and (2|root*8)))
    return chain
def _leaves(b):
    whole=len(b)//1024;out=[]
    if whole>1:
        try:import numpy as np
        except ImportError:np=None
        if np:
            for at in range(0,whole,4096):
                n=min(4096,whole-at);w=np.frombuffer(b,"<u4",n*256,at*1024).reshape(n,16,16).astype(np.uint32);chain=[np.full(n,x,np.uint32) for x in IV];number=np.arange(at,at+n,dtype=np.uint32);full=lambda x:np.full(n,x,np.uint32)
                for i in range(16):
                    v=[*chain,*map(full,IV[:4]),number,full(0),full(64),full((i==0)|(i==15)*2)];words=[w[:,i,k] for k in range(16)]
                    chain=_fast(v,words)
                out+=np.stack(chain,1).tolist()
        else:out=[_leaf(b[i*1024:i*1024+1024],i,False) for i in range(whole)]
    else:whole=0
    out+=[_leaf(b[i*1024:i*1024+1024],i,False) for i in range(whole,(len(b)+1023)//1024)];return out
def _fast(v,words):
    # The same steps as _mix, in place. Numbers of 32 bits run over by themselves here.
    v=[x.copy() for x in v]
    for o in _ORDER:
        for k,(a,b,c,d) in enumerate(_G):
            for m,p,q in ((words[o[2*k]],16,12),(words[o[2*k+1]],8,7)):
                v[a]+=v[b];v[a]+=m;x=v[d]^v[a];v[d]=x>>p|x<<32-p;v[c]+=v[d];x=v[b]^v[c];v[b]=x>>q|x<<32-q
    return [v[i]^v[i+8] for i in range(8)]
def digest(b):
    """The 32 bytes of BLAKE3."""
    if len(b)<=1024:return struct.pack("<8I",*_leaf(b,0,True))
    row=_leaves(b)
    # Pairs from the left, and an odd one goes up as it is: this is the tree of the specification.
    while len(row)>2:row=[_mix(IV,(*row[i],*row[i+1]),0,64,4) if i+1<len(row) else row[i] for i in range(0,len(row),2)]
    return struct.pack("<8I",*_mix(IV,(*row[0],*row[1]),0,64,12))
