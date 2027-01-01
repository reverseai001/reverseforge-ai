"""Movements packed with ACL, the Animation Compression Library (MIT, Nicholas Frechette), which Unreal uses from 5.3 on. Read, and written again with other keys.

The layout is a fact of the format, as the sources of ACL 2.0 to 2.1 describe it; the code is ours. A block says what it is, how long it is and its own check sum, so nothing is guessed.
Each bone has a turning, a place and a size. Each of them is at rest, or stands still, or has one value for each picture: then as a share of its range in the whole movement, and of a
smaller range in each stretch of pictures. What does not change keeps every bit; what changes gets the fewest bits that keep it within CLOSE."""
import math
import struct

KINDS=("rotation","translation","scale");TAG=struct.pack("<I",0xac11ac11);VERSIONS=range(7,11)  # 2.0.0 to 2.1.0
MOST=1<<20;_BITS={7:(*range(3,20),32)};_PLAIN=-1;NONE=0xFFFFFFFF
CLOSE={"rotation":1.5e-5,"translation":.001,"scale":1e-5}  # how far a number may be from the one that was asked: of a turn a part of it (about 0.005 degrees), of a place centimetres
def check(b):
    """FNV-1a, 32 bits."""
    x=2166136261
    for c in b:x=(x^c)*16777619&NONE
    return x
def find(b,start=0):
    """Where a block of movements of bones lies in b: (from, to), or None."""
    while (at:=b.find(TAG,start))>=0:
        start=at+1;a=at-8
        if a<0 or len(b)<at+68:continue
        size,mark=struct.unpack_from("<2I",b,a)
        if 76<=size<=len(b)-a and b[at+7]==12 and check(b[at:a+size])==mark:return a,a+size
    return None
def _f(v):return struct.unpack("<f",struct.pack("<f",v))[0]
def _w(v):
    """The fourth number of a turning, as ACL works it out: also where rounding made the other three too long."""
    v=(*v,math.sqrt(abs(1-sum(x*x for x in v))));q=math.sqrt(sum(x*x for x in v));return tuple(x/q for x in v) if q>1+1e-6 else v
def _between(a,b,f,turn):
    """What a game shows between two pictures, where one was left out."""
    if turn and sum(x*y for x,y in zip(a,b))<0:b=[-x for x in b]
    v=[x+(y-x)*f for x,y in zip(a,b)]
    if turn:q=math.sqrt(sum(x*x for x in v)) or 1.0;v=[x/q for x in v]
    return tuple(v)
def _range(ends,own):
    """Where the numbers of a stretch begin, and how far they go."""
    low,span=ends[:3],ends[3:];return (low,span) if own is None else ([l+e*o/255 for l,e,o in zip(low,span,own[:3])],[e*o/255 for e,o in zip(span,own[3:])])
def _code(v,low,span,bits):
    x=0;top=(1<<bits)-1
    for y,l,s in zip(v,low,span):x=x<<bits|(max(0,min(top,round((y-l)/s*top))) if s else 0)
    return x
def _packed(rows,low,span,sizes,close,own):
    """[bits, range, codes] of a stretch, with the fewest bits that keep every number close enough."""
    for bits in sizes:
        if bits>23:break
        top=(1<<bits)-1;codes=[]
        for v in rows:
            x=_code(v,low,span,bits)
            if any(abs(l+s*(x>>bits*(2-c)&top)/top-y)>close for c,(y,l,s) in enumerate(zip(v,low,span))):break
            codes.append(x)
        else:return [bits,own,codes]
    return [sizes[-1],own and bytes(6),[_raw(v) for v in rows]]
def _raw(v):return int.from_bytes(struct.pack(f">{len(v)}f",*v),"big")
class Clip:
    """A block. lines(kind, track) gives its values; set() gives it others; bytes() writes it."""
    def __init__(self,b):
        b=bytes(b)
        if len(b)<76 or b[8:12]!=TAG or struct.unpack_from("<I",b)[0]!=len(b):raise ValueError("This is no movement packed with ACL")
        if check(b[8:])!=struct.unpack_from("<I",b,4)[0]:raise ValueError("The movement packed with ACL is damaged: its check sum is another")
        self.version,self.way,kind,self.tracks,self.samples,self.rate,self.flags=struct.unpack_from("<HBBIIfI",b,12);x=self.flags
        if self.version not in VERSIONS:raise ValueError("This movement is packed with a version of ACL that is not known here")
        if self.way or kind!=12:raise ValueError("This block of ACL holds no movement of bones")
        if x>>8&1:raise ValueError("Pictures of this movement lie in another file (an ACL database). That is not read here")
        self.form=x>>4&15
        if self.form not in (0,2,3):raise ValueError("The turnings of this movement are kept in a form that is not known here")
        if not 0<self.tracks<=65535 or not 0<self.samples<=MOST:raise ValueError("The movement packed with ACL is damaged")
        self.scaled=bool(x&1);self.rest=float(x>>1&1);self.loops=bool(x>>30&1);self.named=bool(x>>31);self.known=self.version==7 or bool(x>>9&1);self.b=b;self.sizes=_BITS.get(self.version,(*range(3,20),31))
        self.spread={"rotation":self.form==3,"translation":bool(x>>3&1),"scale":bool(x>>2&1)};self.wide={"rotation":4 if self.form==0 else 3,"translation":3,"scale":3}
        try:self._read()
        except (struct.error,IndexError):raise ValueError("The movement packed with ACL is damaged") from None
        if self._write()!=self._plain():raise ValueError("This movement is packed with ACL in a way that is not known here")  # what cannot be written as it was is not touched
    def _plain(self):
        """What lies between the sums and the names: without names, as a game keeps it, nearly all."""
        return self.b[32:self.end]
    def _read(self):
        b=self.b;at=32;h=struct.unpack_from("<13I",b,at);n,self.padded=h[0],h[1];moving=h[2:5];still=h[5:8];heads,types,fixed,ranges=h[9:13];T=self.tracks
        if not 0<n<=self.samples or sum(moving)+sum(still)>3*T:raise ValueError("The movement packed with ACL is damaged")
        self.starts=list(struct.unpack_from(f"<{n}I",b,at+52)) if n>1 else [0]
        if self.starts[0] or any(p>=q for p,q in zip(self.starts,self.starts[1:]+[self.samples])):raise ValueError("The movement packed with ACL is damaged")
        each=16;self.keep=[list(range(self._count(s))) for s in range(n)]
        if self.flags>>10&1:  # pictures that follow from those around them were left out
            each=20
            for s in range(n):
                w=struct.unpack_from("<I",b,at+heads+20*s+16)[0];m=self._count(s);self.keep[s]=[c for c in range(32) if w>>31-c&1]
                if m>32 or not self.keep[s] or self.keep[s][0] or self.keep[s][-1]!=m-1:raise ValueError("The movement packed with ACL is damaged")
        words=(T+15)//16;self.kind={};p=at+types
        for k in KINDS:
            if k=="scale" and not self.scaled:self.kind[k]=[0]*T;continue
            w=struct.unpack_from(f"<{words}I",b,p);p+=4*words;self.kind[k]=[w[i//16]>>2*(15-i%16)&3 for i in range(T)]
            if 3 in self.kind[k]:raise ValueError("The movement packed with ACL is damaged")
        self.still={};self.move={};p=at+fixed
        if [[v.count(s) for v in self.kind.values()] for s in (2,1)]!=[list(moving),list(still)]:raise ValueError("The movement packed with ACL is damaged")
        for k in KINDS:
            own=[i for i,s in enumerate(self.kind[k]) if s==1];w=self.wide[k];group=4 if k=="rotation" and w==3 else 1
            for j in range(0,len(own),group):
                g=own[j:j+group];v=struct.unpack_from(f"<{w*len(g)}f",b,p);p+=4*w*len(g)
                for c,i in enumerate(g):self.still[k,i]=v[c::len(g)]
        p=at+ranges;self.order=[(k,i) for k in KINDS for i,s in enumerate(self.kind[k]) if s==2]
        for k in KINDS:
            own=[i for i,s in enumerate(self.kind[k]) if s==2];group=4 if k=="rotation" else 1
            for j in range(0,len(own),group):
                g=own[j:j+group]
                if not self.spread[k]:
                    for i in g:self.move[k,i]=[None,[]]
                    continue
                v=struct.unpack_from(f"<{6*len(g)}f",b,p);p+=24*len(g)
                for c,i in enumerate(g):self.move[k,i]=[v[c::len(g)],[]]
        slots,size=self._slots()
        if size!=self.padded:raise ValueError("The movement packed with ACL is damaged")
        for s in range(n):
            pose,_,_,q=struct.unpack_from("<4I",b,at+heads+each*s);q+=at;forms=b[q:q+size];q+=size;q+=q%2;part=b[q:q+6*size*(n>1)];q+=len(part);q+=-q%4;count=len(self.keep[s]);widths=[]
            for k,i in self.order:
                slot=slots.get((k,i));bits=_PLAIN if slot is None else forms[slot]
                if bits>31 and not(self.version==7 and bits==32) or bits>23 and bits<31:raise ValueError("The movement packed with ACL is damaged")
                raw=bits==_PLAIN or bits>23;widths.append(32*self.wide[k] if raw else 3*bits);self.move[k,i][1].append([bits,self._own(part,slot,k) if slot is not None and n>1 else None,[]])
            if sum(widths)!=pose or q+(pose*count+7)//8>len(b):raise ValueError("The movement packed with ACL is damaged")
            self.end=q+(pose*count+7)//8
            for c in range(count):
                a=c*pose;z=a+pose;x=int.from_bytes(b[q+a//8:q+(z+7)//8],"big")>>-z%8;left=pose
                for key,w in zip(self.order,widths):left-=w;self.move[key][1][s][2].append(x>>left&(1<<w)-1)
    def _count(self,s):return (self.starts+[self.samples])[s+1]-self.starts[s]
    def _slots(self):
        """Where the form of each moving line stands in its stretch. Turnings come in fours, filled up."""
        out={};at=0
        for k in KINDS:
            if not self.spread[k]:continue
            for kk,i in self.order:
                if kk==k:out[k,i]=at;at+=1
            if k=="rotation":at+=-at%4
        return out,at
    @staticmethod
    def _spots(slot,k):return [slot//4*24+slot%4+4*c for c in range(6)] if k=="rotation" else [6*slot+c for c in range(6)]
    def _own(self,part,slot,k):return bytes(part[j] for j in self._spots(slot,k))
    def _write(self):
        """What lies between the front of the block and its end."""
        n=len(self.starts);order=self.order=[(k,i) for k in KINDS for i,s in enumerate(self.kind[k]) if s==2];slots,size=self._slots();types=b"";fixed=b"";ranges=b""
        for k in KINDS if self.scaled else KINDS[:2]:
            w=[0]*((self.tracks+15)//16)
            for i,s in enumerate(self.kind[k]):w[i//16]|=s<<2*(15-i%16)
            types+=struct.pack(f"<{len(w)}I",*w)
        for k in KINDS:
            for s in (1,2):
                own=[i for i,x in enumerate(self.kind[k]) if x==s]
                if s==2 and not self.spread[k]:continue
                group=4 if k=="rotation" and (s==2 or self.wide[k]==3) else 1
                for j in range(0,len(own),group):
                    g=[self.still[k,i] if s==1 else self.move[k,i][0] for i in own[j:j+group]];v=[x for c in zip(*g) for x in c];row=struct.pack(f"<{len(v)}f",*v)
                    if s==1:fixed+=row
                    else:ranges+=row
        less=any(len(k)<self._count(s) for s,k in enumerate(self.keep)) or self.flags>>10&1;each=20 if less else 16;heads=52+(4*(n+1) if n>1 else 0);a=heads+each*n;c=a+len(types);d=c+len(fixed);out=bytearray(d+len(ranges))
        struct.pack_into("<13I",out,0,n,size,*(self.kind[k].count(2) for k in KINDS),*(self.kind[k].count(1) for k in KINDS),NONE,heads,a,c,d)
        if n>1:struct.pack_into(f"<{n+1}I",out,52,*self.starts,NONE)
        out[a:c]=types;out[c:d]=fixed;out[d:]=ranges
        for s in range(n):
            if less:struct.pack_into("<I",out,heads+20*s+16,sum(1<<31-c for c in self.keep[s]))
            at=len(out);forms=bytearray(size);part=bytearray(6*size*(n>1));widths=[]
            for k,i in order:
                bits,own,_=self.move[k,i][1][s];widths.append(32*self.wide[k] if bits==_PLAIN or bits>23 else 3*bits)
                if (slot:=slots.get((k,i))) is not None:
                    forms[slot]=bits
                    if own is not None:
                        for j,x in zip(self._spots(slot,k),own):part[j]=x
            pose=sum(widths);by=[sum(w for (k,_),w in zip(order,widths) if k==kind) for kind in KINDS[:2]];struct.pack_into("<4I",out,heads+each*s,pose,*by,at);out+=forms;out+=bytes(len(out)%2);out+=part;out+=bytes(-len(out)%4);rows=[self.move[key][1][s][2] for key in order];bits=[]
            n_=len(self.keep[s]);whole=pose*n_;x=0
            for c in range(n_):
                y=0
                for w,r in zip(widths,rows):y=y<<w|r[c]
                # All pictures of a stretch follow each other without a gap, the first bit first. A stretch has some 16 of them, so one long number is quick enough.
                x=x<<pose|y
            out+=(x<<-whole%8).to_bytes((whole+7)//8,"big")
        return bytes(out)
    def bytes(self):
        """The block again. Without the names and notes that a tool may have left behind it: they would no longer be true."""
        out=self._write()+bytes(15);flags=self.flags&0x7FFFFFFF&~1|self.scaled;head=TAG+struct.pack("<HBBIIfI",self.version,0,12,self.tracks,self.samples,self.rate,flags);return struct.pack("<2I",32+len(out),check(head+out))+head+out
    def line(self,k,i):
        """The values of a bone: one where it stands still, one for each picture where it moves, or None where the movement says nothing and the bone is at rest."""
        s=self.kind[k][i];turn=k=="rotation";full=lambda v:tuple(v) if not turn or len(v)==4 else _w(v)
        if s==0:return [(0.0,0.0,0.0,1.0) if turn else (self.rest,)*3 if k=="scale" else (0.0,)*3] if self.known else None
        if s==1:return [full(self.still[k,i])]
        ends,parts=self.move[k,i];out=[]
        for s,part in enumerate(parts):
            have=self._kept(k,ends,part);keep=self.keep[s]
            if len(keep)==self._count(s):out+=have;continue
            for p,q,a,b in zip(keep,keep[1:],have,have[1:]):out+=[a,*(_between(a,b,(c-p)/(q-p),turn) for c in range(p+1,q))]
            out.append(have[-1])
        return out
    def _kept(self,k,ends,part):
        """The values of a stretch, without the pictures that were left out."""
        bits,own,codes=part;turn=k=="rotation";full=lambda v:tuple(v) if not turn or len(v)==4 else _w(v)
        if bits==_PLAIN or bits>23:n=self.wide[k];return [full(struct.unpack(f"<{n}f",struct.pack(f"<{n}I",*(x>>32*(n-1-j)&NONE for j in range(n))))) for x in codes]
        if not bits:  # still in this stretch: 16 bits for each number, of the range of the whole
            if own is None:raise ValueError("The movement packed with ACL is damaged")
            u=[(own[2*c]<<8|own[2*c+1])/65535 for c in range(3)] if turn else [v/65535 for v in struct.unpack("<3H",own)];return [full([l+e*x for l,e,x in zip(ends[:3],ends[3:],u)])]*len(codes)
        low,span=_range(ends,own);top=(1<<bits)-1;return [full([l+e*(x>>bits*(2-c)&top)/top for c,(l,e) in enumerate(zip(low,span))]) for x in codes]
    def fill(self):
        """Puts the pictures back that were left out, as a game shows them: a new line may need them. The bits of the others stay."""
        for (k,i),(ends,parts) in self.move.items():
            whole=self.line(k,i)
            for s,part in enumerate(parts):
                bits,own,codes=part;a=self.starts[s];rows=[[_f(x) for x in v[:self.wide[k]]] for v in whole[a:a+self._count(s)]]
                if not bits:part[2]=[0]*len(rows)
                elif bits==_PLAIN or bits>23:part[2]=[_raw(v) for v in rows]
                else:
                    part[:]=_packed(rows,*_range(ends,own),[bits]+[x for x in self.sizes if x>bits],CLOSE[k],own)
                    if part[0]==bits:
                        for c,x in zip(self.keep[s],codes):part[2][c]=x
        self.keep=[list(range(self._count(s))) for s in range(len(self.starts))];self.flags&=~(1<<10)
    def open(self):
        """A movement that ends where it began does without its last picture. This puts it back, so that the end can be another one; each line is then packed anew."""
        if not self.loops:return
        lines={key:self.line(*key) for key in self.order}
        if self._count(len(self.starts)-1)>31:raise ValueError("This movement ends where it began. Keep its first and its last picture the same")
        self.fill();self.samples+=1;self.keep[-1].append(len(self.keep[-1]));self.loops=False;self.flags&=~(1<<30)
        for (k,i),line in lines.items():self.set(k,i,line+line[:1])
    def set(self,k,i,line):
        """Gives a bone other values: one, or one for each picture."""
        if len(line) not in (1,self.samples):raise ValueError("The new movement has another number of pictures")
        rows=[];turn=k=="rotation"
        for v in line:
            if any(not math.isfinite(x) or abs(x)>1e30 for x in v):raise ValueError("A number of the movement is none")
            if turn:
                q=math.sqrt(sum(x*x for x in v))
                if q<1e-6:raise ValueError("A turn of the movement is none")
                v=[x/q*(-1 if v[3]<0 else 1) for x in v][:self.wide[k]]  # the fourth number is worked out by the game, and never below zero
            rows.append([_f(x) for x in v])
        if k=="scale" and not self.scaled:self.scaled=True
        close=CLOSE[k];self.still.pop((k,i),None);self.move.pop((k,i),None)
        if all(abs(x-y)<=close/4 for v in rows for x,y in zip(v,rows[0])):self.kind[k][i]=1;self.still[k,i]=tuple(rows[0]);return
        for a,keep in zip(self.starts,self.keep):
            if any(max(abs(x-y) for x,y in zip(_between(line[a+p],line[a+q],(c-p)/(q-p),turn)[:3],line[a+c]))>close for p,q in zip(keep,keep[1:]) for c in range(p+1,q)):self.fill();break
        self.kind[k][i]=2;parts=[[rows[a+c] for c in keep] for a,keep in zip(self.starts,self.keep)];plain=lambda p:[_raw(v) for v in p]
        if not self.spread[k]:self.move[k,i]=[None,[[_PLAIN,None,plain(p)] for p in parts]];return
        low=[min(c) for c in zip(*rows)];span=[_f(max(c)-l) for c,l in zip(zip(*rows),low)];out=[]
        for p in parts:
            own=None;a,e=low,span
            if len(parts)>1:
                u=[[(x-l)/s if s else 0.0 for x in c] for c,l,s in zip(zip(*p),low,span)];first=[max(0,min(255,math.floor(min(c)*255+1e-9))) for c in u];size=[max(0,min(255,math.ceil(max(c)*255-f-1e-9))) for c,f in zip(u,first)]
                own=bytes(first+size);a,e=_range((*low,*span),own)
            out.append(_packed(p,a,e,self.sizes,close,own))
        self.move[k,i]=[(*low,*span),out]
