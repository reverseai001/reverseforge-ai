"""LZ4, only unpacked, from the public description of the format (lz4 block and frame format). No library of others is needed for it.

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
