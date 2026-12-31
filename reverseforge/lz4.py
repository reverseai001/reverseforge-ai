"""LZ4, from the public description of the format (lz4 block and frame format). No library of others is needed for it.

Every length comes from the file, so each one is held against what is there and against the size that the caller allows."""
import struct

BAD="A block of this file is damaged"
def block(b,most,out=None):
    """The content of one bare block. most is the size that it may reach. out holds what came before it, for blocks that look back into it."""
    out=bytearray() if out is None else out;i=0;n=len(b);most+=len(out)
    try:
        while i<n:
            t=b[i];i+=1;k=t>>4
            if k==15:
                while True:
                    x=b[i];i+=1;k+=x
                    if x!=255:break
            if k:
                if i+k>n or len(out)+k>most:raise ValueError(BAD)
                out+=b[i:i+k];i+=k
            if i==n:return out
            back=b[i]|b[i+1]<<8;i+=2;k=t&15
            if k==15:
                while True:
                    x=b[i];i+=1;k+=x
                    if x!=255:break
            k+=4;at=len(out)-back
            if not back or at<0 or len(out)+k>most:raise ValueError(BAD)
            if back>=k:out+=out[at:at+k]
            else:s=bytes(out[at:]);out+=(s*(k//back+1))[:k]
    except IndexError as e:raise ValueError(BAD) from e
    # A block always ends with bytes of its own, never behind a repetition.
    raise ValueError(BAD)
def frame(b,most):
    """The content of a frame. Its checksums (xxHash) are not looked at, but the size that it tells is."""
    if len(b)<7 or b[:4]!=b"\x04\x22\x4d\x18" or b[4]>>6!=1 or b[4]&1:raise ValueError(BAD)
    flags=b[4];at=6;told=None
    if flags&8:
        if len(b)<14:raise ValueError(BAD)
        told=struct.unpack_from("<Q",b,6)[0];at=14
    at+=1;each={4:1<<16,5:1<<18,6:1<<20,7:1<<22}.get(b[5]>>4&7);out=bytearray()
    if not each:raise ValueError(BAD)
    while True:
        if at+4>len(b):raise ValueError(BAD)
        n=struct.unpack_from("<I",b,at)[0];at+=4;plain=n>>31;n&=0x7fffffff
        if not n:break
        if at+n>len(b) or n>each or len(out)>=most:raise ValueError(BAD)
        part=b[at:at+n];at+=n+(4 if flags&16 else 0)
        if plain:out+=part
        # Without bit 5 a block may look back into the ones before it.
        elif flags&32:out+=block(part,min(each,most-len(out)))
        else:block(part,min(each,most-len(out)),out)
    if len(out)>most or told not in (None,len(out)):raise ValueError(BAD)
    return bytes(out)
def pack(b):
    """One bare block. It is a simple packer: each place looks at the last one with the same four bytes. Noise is stepped over faster and faster."""
    out=bytearray();seen={};n=len(b);i=start=miss=0;last=n-12
    def put(k,m):
        out.append(min(k,15)<<4|min(m,15))
        if k>=15:out.extend(b"\xff"*((k-15)//255));out.append((k-15)%255)
    while i<last:
        w=b[i:i+4];j=seen.get(w);seen[w]=i
        if j is None or i-j>65535:miss+=1;i+=1+(miss>>6);continue
        k=4;most=n-5-i
        while k<most and b[i+k:i+k+32]==b[j+k:j+k+32]:k+=32
        while k<most and b[i+k]==b[j+k]:k+=1
        k=min(k,most)
        while i>start and j and b[i-1]==b[j-1]:i-=1;j-=1;k+=1
        put(i-start,k-4);out+=b[start:i];out+=struct.pack("<H",i-j)
        if k>=19:out+=b"\xff"*((k-19)//255);out.append((k-19)%255)
        i+=k;start=i;miss=0
    put(n-start,0);out+=b[start:];return bytes(out)
def _turn(x,k):return (x<<k|x>>32-k)&0xffffffff
def check(b):
    """xxHash32 with seed 0 for less than 16 bytes, which is all that the header of a frame needs."""
    h=(0x165667B1+len(b))&0xffffffff;i=0
    while i+4<=len(b):h=_turn(h+struct.unpack_from("<I",b,i)[0]*0xC2B2AE3D&0xffffffff,17)*0x27D4EB2F&0xffffffff;i+=4
    for c in b[i:]:h=_turn(h+c*0x165667B1&0xffffffff,11)*0x9E3779B1&0xffffffff
    for m,k in ((0x85EBCA77,15),(0xC2B2AE3D,13)):h=(h^h>>k)*m&0xffffffff
    return h^h>>16
def pack_frame(b):
    """A frame of independent blocks of 4 MiB that tells its size, with a header that others can check."""
    head=b"\x68\x70"+struct.pack("<Q",len(b));out=bytearray(b"\x04\x22\x4d\x18"+head+bytes([check(head)>>8&255]))
    for i in range(0,len(b),1<<22):
        p=b[i:i+(1<<22)];z=pack(p);out+=struct.pack("<I",len(z))+z if len(z)<len(p) else struct.pack("<I",len(p)|1<<31)+p
    return bytes(out)+bytes(4)
