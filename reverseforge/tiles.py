"""Enlarge an image in tiles that fit the free memory, and recover when it runs out.

Nothing here knows PyTorch or a GPU. A backend has:
  scale            how much larger the output is
  infer(patches)   uint8 array N,H,W,3 -> uint8 array N,H*scale,W*scale,3; raises OutOfMemory
  free()           bytes that can be used now, or None if unknown
  cost(side)       bytes that one patch of this side needs, measured, or None if unknown
NumPy is loaded only when it is used, because a computer without it can still describe jobs.
"""

SIDES=(512,384,256,192,128,96,64,32)  # all are multiples of 8, which every supported model accepts
PAD=32  # measured with both models: no visible border between tiles
MAX_BATCH=16
FALLBACK=192

class OutOfMemory(Exception):
    """The backend could not get enough memory. It must be usable again when this is raised."""

class Budget:
    """Tile side and number of tiles per step. They only go down, and are kept for the next images and attempts."""
    def __init__(self,tile,batch,events=()):self.tile=tile;self.batch=batch;self.events=list(events)
    def lower(self,side,count):
        """The next smaller step after count tiles of this side did not fit, or an error if there is none."""
        if count>1:self.batch=count//2
        else:
            smaller=[s for s in SIDES if s<side]
            if not smaller:raise ValueError("Not enough memory even for the smallest tile. Close other programs that use it, or use the CPU")
            self.tile=smaller[0]
        self.events.append({"tile":self.tile,"batch":self.batch})
    def state(self):return {"tile":self.tile,"batch":self.batch,"events":self.events[-20:]}

def budget(backend,*,percent=80,tile=None):
    """Measure one small patch and choose what fits into this share of the free memory."""
    if type(percent) is not int or not 10<=percent<=95:raise ValueError("Use 10 to 95 percent of the free memory")
    if tile is not None and tile not in SIDES:raise ValueError("Tile sides: "+", ".join(map(str,SIDES)))
    side=64+2*PAD;free=backend.free();cost=backend.cost(side) if free is not None else None
    if not free or not cost:return Budget(tile or FALLBACK,1)
    room=free*percent//100;each=lambda s:max(1,cost*(s+2*PAD)**2//side**2)
    for s in SIDES:
        if (tile is None or s<=tile) and each(s)<=room:return Budget(s,max(1,min(MAX_BATCH,room//each(s))))
    return Budget(SIDES[-1],1)

def extend(image,left,right,edges):
    """Continue an image beyond its edges: with its other side if it repeats, else mirrored."""
    import numpy as np
    return np.pad(image,((left,right),(left,right))+((0,0),)*(image.ndim-2),mode="wrap" if edges=="wrap" else "symmetric")

def strips(image,backend,limit,*,edges="mirror",start=0):
    """Yield (first row, end row, enlarged rows) from top to bottom, beginning with source row start.

    A strip is finished before it is yielded, so a caller that stores strips can continue after any interruption."""
    import numpy as np
    h,w=image.shape[:2];k=backend.scale;y=start
    # A small image needs no larger tile than its own size.
    side=lambda:min(limit.tile,(max(h,w)+7)//8*8)
    big=extend(image,PAD,PAD+limit.tile,edges)
    while y<h:
        t=side();rows=np.empty((min(t,h-y)*k,w*k,3),np.uint8);columns=list(range(0,w,t));i=0
        while i<len(columns):
            part=columns[i:i+limit.batch]
            try:out=backend.infer(np.stack([big[y:y+t+2*PAD,x:x+t+2*PAD] for x in part]))
            except OutOfMemory:out=None
            if out is None:
                limit.lower(t,len(part))
                if side()!=t:break  # another tile size: this strip starts again, finished strips stay
                continue
            if out.shape!=(len(part),(t+2*PAD)*k,(t+2*PAD)*k,3) or out.dtype!=np.uint8:raise ValueError("The model returned another size than expected")
            for x,o in zip(part,out):
                a=o[PAD*k:(PAD+t)*k,PAD*k:(PAD+t)*k];right=min(x+t,w);rows[:,x*k:right*k]=a[:rows.shape[0],:(right-x)*k]
            i+=len(part)
        else:
            end=min(y+t,h);yield y,end,rows;y=end
