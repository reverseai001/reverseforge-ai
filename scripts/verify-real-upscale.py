"""End-to-end smoke on original synthetic RGBA image, no protected game data."""
from pathlib import Path
import argparse
import tempfile
from PIL import Image
from reverseforge.texture_batch import init,run,status

p=argparse.ArgumentParser();p.add_argument('weights',type=Path);a=p.parse_args()
with tempfile.TemporaryDirectory() as d:
    root=Path(d);src=root/'textures';src.mkdir();out=root/'batch';control=root/'control'
    im=Image.new('RGBA',(32,32))
    im.putdata([((x*23+y*7)%256,(x*y*13)%256,(y*19)%256,0 if x<4 else 255) for y in range(32) for x in range(32)])
    im.save(src/'original.png')
    script=Path('scripts/realesrgan-x2.py').resolve()
    init(src,out,backend='realesrgan',authorized=True,script=script,weights=a.weights)
    result=run(src,out,authorized=True,script=script,weights=a.weights)
    assert result['completed']==1 and result['invalid']==[]
    assert run(src,out,authorized=True,script=script,weights=a.weights)['processed_this_run']==0
    init(src,control,backend='lanczos',authorized=True);run(src,control,authorized=True)
    ai=Image.open(next((out/'items').glob('*/image.png')));lanczos=Image.open(next((control/'items').glob('*/image.png')))
    assert ai.size==(64,64) and ai.getchannel('A').getextrema()==(0,255)
    assert ai.convert('RGB').tobytes()!=lanczos.convert('RGB').tobytes()
    print('REAL_X2PLUS_OK: 32x32 -> 64x64; alpha retained; differs from Lanczos; restart verified')
