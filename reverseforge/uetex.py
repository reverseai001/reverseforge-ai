"""The levels of a texture inside a cooked asset of Unreal Engine 4 and 5: found, taken out as a DDS, and put back in the same places.

An asset names the format of its texture, and behind it lie the levels, the largest first. Each one has a small record, then its pixels when they are
kept in this file, then its width, height and depth. The pixels of large levels lie in the .ubulk beside it instead, one after the other.
Nothing here guesses from a version: the chain must close from the first level to the last in exactly one way, with every size where it
belongs and every byte of the .ubulk used. If it does not, the texture is refused. What is put back has the same format, size and number of levels,
so that no table of the asset changes. The layout was worked out from the bytes of public samples; no code of others is here."""
import re
import struct

# Name in Unreal -> (bytes of a block of 4x4 or None, name in dds.py or None, DXGI number)
FORMATS={"DXT1":(8,"bc1",71),"DXT3":(16,None,74),"DXT5":(16,"bc3",77),"BC4":(8,"bc4",80),"BC5":(16,"bc5",83),"BC6H":(16,None,95),"BC7":(16,"bc7",98),"B8G8R8A8":(None,"rgba8",28)}  # a DDS gets it as RGBA, which more programs open
_u=lambda b,at:struct.unpack_from("<I",b,at)[0]
def size(form,w,h):
    n=FORMATS[form][0];return w*h*4 if n is None else ((w+3)//4)*((h+3)//4)*n
def _chain(b,at,form,wide,high,count,spent,bulk):
    """Every way in which the levels from here on can lie: lists of (where, offset, size, w, h)."""
    if not count:
        # Behind the last level: 0, because these are not the tiles of a virtual texture.
        return [[]] if at+4<=len(b) and _u(b,at)==0 and spent==bulk else []
    # Some versions write the size of the smallest levels as the block of 4 that they fill.
    n=size(form,wide,high);found=[];sizes={(wide,high,1)}|({(max(4,wide),max(4,high),1)} if FORMATS[form][0] else set())
    for head in (4,20):
        if at+head+12>len(b):continue
        if head==20:
            flags,have,disk=struct.unpack_from("<III",b,at)
            if have!=n or disk!=n:continue
        for inside in (True,False):
            end=at+head+(n if inside else 0)
            if end+12>len(b) or struct.unpack_from("<III",b,end) not in sizes or not inside and spent+n>bulk:continue
            here=("asset",at+head,n,wide,high) if inside else ("bulk",spent,n,wide,high)
            found+=[[here,*rest] for rest in _chain(b,end+12,form,max(1,wide//2),max(1,high//2),count-1,spent+(0 if inside else n),bulk)]
            if len(found)>1:return found
    return found
def _older(b,at,form,wide,high,count,bulk):
    """The levels as Unreal Engine 4 wrote them, or None. Each begins with a 1, and its record tells by its marks where the pixels lie, and at which offset:
    right here, in the .ubulk, or at the end of this very file, which is how it was before there were two files."""
    begin=at
    for deep in (3,2):  # the depth came with 4.20
        at=begin;out=[];spent=0;first=None;last=0
        for k in range(count):
            w,h=max(1,wide>>k),max(1,high>>k);n=size(form,w,h);sizes={(w,h,1)[:deep]}|({(max(4,w),max(4,h),1)[:deep]} if FORMATS[form][0] else set())
            if at+24+4*deep>len(b):break
            one,marks,have,disk,far=struct.unpack_from("<4Iq",b,at);at+=24
            # 2: packed by itself; 0x800: in a file of its own that need not be there; 0x2000: with longer numbers.
            if one!=1 or have!=n or disk!=n or marks&0x2802:break
            if marks&0x40:out.append(("asset",at,n,w,h));at+=n
            elif marks&0x100:
                first=far if first is None else first
                if far-first!=spent:break
                out.append(("bulk",spent,n,w,h));spent+=n
            elif marks&1:
                if far!=last:break
                out.append(("end",last,n,w,h));last+=n
            else:break
            if at+4*deep>len(b) or struct.unpack_from(f"<{deep}I",b,at) not in sizes:break
            at+=4*deep
        else:
            if spent!=bulk or at+8>len(b) or _u(b,at) and _u(b,at+4):continue  # 0 for no virtual texture, or the name that ends the list
            if last:
                # Where the pixels at the end begin also stands in front of the asset, in the list of its parts.
                base=len(b)-4-last
                if base<at or b[-4:]!=b"\xc1\x83\x2a\x9e" or struct.pack("<q",base) not in b[:begin]:continue
                out=[("asset",base+x[1],*x[2:]) if x[0]=="end" else x for x in out]
            return out
    return None
def find(b,bulk=0):
    """The one flat texture of an asset (.uexp, or .uasset where the two are one file): format, size and where each level lies. bulk: size of the .ubulk, or 0."""
    hits=[]
    for m in re.finditer(rb"PF_(\w{1,40})\0",b):
        i,at=m.start(),m.end()
        if i<16 or _u(b,i-4)!=len(m[0]) or at+8>len(b):continue
        wide,high,more=struct.unpack_from("<III",b,i-16);form=m[1].decode()
        if not 0<wide<=16384 or not 0<high<=16384:continue
        if more!=1:raise ValueError("Only a flat texture with one picture can be changed here, no cube, array or volume")
        first,count=struct.unpack_from("<ii",b,at)
        if form not in FORMATS:raise ValueError(f"The format of this texture ({form[:20]}) is not handled here")
        if not 0<=first<16 or not 0<count<=16:continue
        for levels in _chain(b,at+8,form,wide>>first or 1,high>>first or 1,count,0,bulk) or [x for x in (_older(b,at+8,form,wide>>first or 1,high>>first or 1,count,bulk),) if x]:hits.append({"format":form,"width":wide>>first or 1,"height":high>>first or 1,"levels":levels})
    if len(hits)!=1:raise ValueError("The levels of this texture do not lie in a way that is known here" if not hits else "The levels of this texture could lie in more than one way")
    return hits[0]
def resize(head,b,bulk,new):
    """(.uasset, .uexp, .ubulk) of an asset in the form of Unreal Engine 4 with a texture of another size. head: the .uasset where the two are apart, else None and b is the one file.
    A DDS of the same format, 2, 4 or more times as large to both sides, or as much smaller. Every level below the old size keeps its kind of place, and the new ones go to where the largest was. Each
    number that tells a length or a place is first found with the value that it has to have; if one is not, the asset is refused."""
    from . import assets
    t=find(b,len(bulk));form=t["format"];got=new[:4]==b"DDS " and len(new)>=148 and _same(new,form)
    if not got:raise ValueError(f"The new texture has another format than the old one ({form})")
    high,wide=struct.unpack_from("<II",new,12);old=(t["width"],t["height"]);more=wide.bit_length()-old[0].bit_length();count=1 if len(t["levels"])==1 else len(t["levels"])+more
    if not wide or not high or (wide,high)!=tuple(x<<more if more>=0 else x>>-more for x in old) or more<0 and any(x%(1<<-more) for x in old) or max(wide,high)>16384:raise ValueError(f"The new texture is {wide}x{high}, and the old one {old[0]}x{old[1]}. It has to be 2, 4 or more times as large to both sides")
    if count<1 or max(1,_u(new,28))<count:raise ValueError(f"The new texture has {max(1,_u(new,28))} levels, and {count} are needed")
    front=b if head is None else head;rows=assets.lists(front)
    if rows is None or len(rows[1])!=1:raise ValueError("This asset holds more than its texture, or lists in a form that is not known here. Its texture can only be changed for one of the same size")
    m=[m for m in re.finditer(rb"PF_(\w{1,40})\0",b) if m.start()>=24 and _u(b,m.start()-4)==len(m[0]) and m[1].decode()==form and struct.unpack_from("<III",b,m.start()-16)==(*old,1) and struct.unpack_from("<ii",b,m.end())==(0,len(t["levels"]))]
    if len(m)!=1 or _u(b,m[0].end()+8)!=1:raise ValueError("The records of this texture are not in the form of Unreal Engine 4. It can only be changed for one of the same size")
    i,at=m[0].start(),m[0].end()+8;ends=_u(b,at+4)&1 and not _u(b,at+4)&0x140;add=0 if head is None else len(head);deep=next((d for d in (3,2) if _walk(b,at,t,d)),None)
    if deep is None:raise ValueError("The records of this texture are not in the form of Unreal Engine 4. It can only be changed for one of the same size")
    first,after,written,small=_walk(b,at,t,deep);large=sum(x[0]=="bulk" for x in t["levels"]);far=min(count,large+more) if large else 0
    if large and far<0:raise ValueError("The new texture is too small for the way in which this one is kept")
    tail=sum(x[2] for x in t["levels"]) if ends else 0;start=add+len(b)-4-tail
    # the levels anew
    place=148 if new[84:88]==b"DX10" else 128;turn=form=="B8G8R8A8" and (_u(new,128) in (28,29) if place==148 else False);mid=bytearray();fresh=bytearray();last=bytearray();records=[];stored=[]
    for k in range(count):
        w,h=max(1,wide>>k),max(1,high>>k);n=size(form,w,h);d=new[place:place+n];place+=n
        if len(d)!=n:raise ValueError("The new texture is cut off")
        if turn:d=_turned(d)
        stored.append(d);mark=first if k<far or ends else small;records.append((len(mid),k<far,len(fresh)));shown=next((x for x in written if x[0]==(w,h)),None)
        mid+=struct.pack("<4Iq",1,mark,n,n,len(last) if ends else add+at+len(mid)+24)
        if ends:last+=d
        elif k<far:fresh+=d
        else:mid+=d
        mid+=struct.pack("<III",*(shown[1] if shown else (w,h)),1)[:4*deep]
    grown=len(mid)-(after-at);begin=start+grown
    for o,out,place in records:
        if out:struct.pack_into("<q",mid,o+16,place-begin)
    a=bytearray(b[:at]+bytes(mid)+b[after:len(b)-4-tail]+bytes(last)+b[-4:]);struct.pack_into("<II",a,i-16,wide,high);struct.pack_into("<i",a,at-4,count)
    # where the texture ends: in 8 bytes, or in 4 as it was before
    o,f=(i-24,"<q") if struct.unpack_from("<q",b,i-24)[0]==start-8 else (i-20,"<i");_moved(a,o,f,start-8,grown);to=a if head is None else bytearray(head);_,_,_,_,o,wide_=rows[1][0];f="<q" if wide_==8 else "<i"
    _moved(to,o,f,start-struct.unpack_from(f,to,o+wide_)[0],grown);hits=[x.start() for x in re.finditer(re.escape(struct.pack("<q",start)),front[:len(head) if head is not None else i-24])]
    if len(hits)!=1:raise ValueError("Where the pixels of this asset begin is not told in the way that is known here")
    _moved(to,hits[0],"<q",start,grown);a,to,fresh=bytes(a),None if head is None else bytes(to),bytes(fresh);z=find(a,len(fresh))
    if (z["width"],z["height"],len(z["levels"]))!=(wide,high,count) or [(a if x[0]=="asset" else fresh)[x[1]:x[1]+x[2]] for x in z["levels"]]!=stored:raise ValueError("The new texture would not read as it was given")
    return to,a,fresh
def _moved(b,at,form,want,by):
    if struct.unpack_from(form,b,at)[0]!=want:raise ValueError("A length in this asset is not the one that it has to be. Its texture can only be changed for one of the same size")
    struct.pack_into(form,b,at,want+by)
def _walk(b,at,t,deep):
    """(mark of the first level, place behind the last, [(size, size as it is written)], mark of the last) of records in the form of Unreal Engine 4, or None."""
    first=None;shown=[]
    for where,_,n,w,h in t["levels"]:
        if at+24>len(b) or _u(b,at)!=1:return None
        mark=_u(b,at+4);first=mark if first is None else first;at+=24+(n if mark&0x40 else 0)
        if at+4*deep>len(b):return None
        x=struct.unpack_from("<II",b,at)
        if x not in ((w,h),(max(4,w),max(4,h))) or deep==3 and _u(b,at+8)!=1:return None
        shown.append(((w,h),x));at+=4*deep
    return (first,at,shown,mark)
def _turned(b):b=bytearray(b);b[0::4],b[2::4]=b[2::4],b[0::4];return bytes(b)  # BGRA and RGBA, either way
def _pieces(t,b,bulk):
    out=[(b if where=="asset" else bulk)[at:at+n] for where,at,n,_,_ in t["levels"]];return [_turned(x) for x in out] if t["format"]=="B8G8R8A8" else out
def header(number,wide,high,mips,row,blocks):
    """The front of a .dds with one picture. row: the bytes of its first level, or of a row of pixels when it is not in blocks."""
    return b"DDS "+struct.pack("<7I44x",124,0x1007|(0x80000 if blocks else 8)|(0x20000 if mips>1 else 0),high,wide,row,0,mips)+struct.pack("<II4s5I",32,4,b"DX10",0,0,0,0,0)+struct.pack("<5I",0x1000|(0x400008 if mips>1 else 0),0,0,0,0)+struct.pack("<5I",number,3,0,1,0)
def dds(b,bulk=b""):
    """The texture as a DDS with all its levels. The asset keeps apart whether its colours are sRGB; that is not told here."""
    t=find(b,len(bulk));number=FORMATS[t["format"]][2];n=len(t["levels"]);blocks=FORMATS[t["format"]][0]
    return header(number,t["width"],t["height"],n,t["levels"][0][2] if blocks else t["width"]*4,blocks)+b"".join(_pieces(t,b,bulk))
def _same(new,form):
    """Whether a DDS has this format."""
    return (_u(new,128) if new[84:88]==b"DX10" else new[84:88]) in {"DXT1":{71,72,b"DXT1"},"DXT3":{74,75,b"DXT3"},"DXT5":{77,78,b"DXT5"},"BC4":{80,b"ATI1",b"BC4U"},"BC5":{83,b"ATI2",b"BC5U"},"BC6H":{95},"BC7":{98,99},"B8G8R8A8":{87,91,28,29}}[form]
def put(b,bulk,new):
    """(asset, .ubulk) with the levels of a DDS in the places of the old ones. new: a DDS of the same format and size, with at least as many levels."""
    t=find(b,len(bulk));form=t["format"];n,name,number=FORMATS[form]
    if new[:4]!=b"DDS " or len(new)<148:raise ValueError("Expected a .dds")
    ten=new[84:88]==b"DX10";what=_u(new,128) if ten else new[84:88]
    if not _same(new,form):raise ValueError(f"The new texture has another format than the old one ({form})")
    high,wide=struct.unpack_from("<II",new,12);mips=max(1,_u(new,28))
    if (wide,high)!=(t["width"],t["height"]):raise ValueError(f"The new texture is {wide}x{high}, and the old one {t['width']}x{t['height']}. In an asset of Unreal the size has to stay")
    if mips<len(t["levels"]):raise ValueError(f"The new texture has {mips} levels, and the old one {len(t['levels'])}")
    at=148 if ten else 128;a,c=bytearray(b),bytearray(bulk)
    for where,to,n,_,_ in t["levels"]:
        piece=new[at:at+n];at+=n
        if len(piece)!=n:raise ValueError("The new texture is cut off")
        if form=="B8G8R8A8" and what in (28,29):piece=_turned(piece)
        (a if where=="asset" else c)[to:to+n]=piece
    a,c=bytes(a),bytes(c)
    if find(a,len(c))!=t:raise ValueError("The new pixels would make the asset read in another way")
    return a,c
