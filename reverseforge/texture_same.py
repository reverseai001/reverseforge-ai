"""The same picture in another size or another compression: the small copy of a wall, a DDS beside its PNG.

    mark(image)              a short text: 16 x 16 shades and the mean color
    groups(rows)             {path: path of the largest copy} for (path, width, height, mark)

Same bytes are found by their hash; this finds what a hash cannot. Only the shape of the shades counts, and the color may move a little. An even picture (a wall of one
tone) says too little and is never grouped. Measured on 199 public textures (scripts/bench-texture-same.py, docs/BENCHMARK.md, 42). A copy is a hint and is never deleted or left out."""
import base64

SIDE=16;ALIKE=.95;COLOR=12;EVEN=2.0;MOST=60_000;STEP=2048

def mark(image):
    """image: a Pillow picture of any size."""
    import numpy as np
    from PIL import Image
    a=np.asarray(image.convert("RGB").resize((SIDE,SIDE),Image.Resampling.BOX),np.float32);g=a@np.array([.299,.587,.114],np.float32);return base64.b85encode(np.rint(g).astype(np.uint8).tobytes()+np.rint(a.mean((0,1))).astype(np.uint8).tobytes()).decode()
def _read(marks):
    import numpy as np
    b=np.frombuffer(b"".join(base64.b85decode(m) for m in marks),np.uint8).reshape(len(marks),-1).astype(np.float32);g=b[:,:SIDE*SIDE];g=g-g.mean(1,keepdims=True);n=np.linalg.norm(g,axis=1);return g/np.maximum(n,1e-6)[:,None],n/SIDE,b[:,SIDE*SIDE:]
def groups(rows):
    import numpy as np
    rows=sorted((r for r in rows if r[3]),key=lambda r:(-r[1]*r[2],r[0]))[:MOST]
    if len(rows)<2:return {}
    u,spread,color=_read([r[3] for r in rows]);good=np.flatnonzero(spread>=EVEN);u,color=u[good],color[good];rows=[rows[i] for i in good];shape=np.array([r[1]/r[2] for r in rows]);out={};n=len(rows)
    # From the largest down: whoever is no copy of a larger one may have copies itself. So one chain of small steps cannot join two pictures that differ.
    near=[[] for _ in range(n)]
    for i in range(0,n,STEP):
        for a,b in np.argwhere(u[i:i+STEP]@u[i:].T>=ALIKE):
            a+=i;b+=i
            if a<b and abs(shape[a]-shape[b])<.02*shape[a] and np.abs(color[a]-color[b]).max()<=COLOR:near[a].append(b)
    for a in range(n):
        if rows[a][0] in out:continue
        for b in near[a]:out.setdefault(rows[b][0],rows[a][0])
    return out
