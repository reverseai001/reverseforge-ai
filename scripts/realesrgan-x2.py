"""Original, pinned x2plus runner compatible with ReverseForge's batch adapter."""
import argparse
import hashlib
from pathlib import Path

SHA256 = '49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb'

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--model_name', choices=['RealESRGAN_x2plus'], required=True)
    p.add_argument('--model_path', type=Path, required=True)
    p.add_argument('--outscale', choices=['2'], required=True)
    p.add_argument('--suffix', choices=['rf'], required=True)
    p.add_argument('--ext', choices=['png'], required=True)
    p.add_argument('--tile', type=int, choices=[128], required=True)
    p.add_argument('--fp32', action='store_true', required=True)
    a = p.parse_args()
    with a.model_path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != SHA256:
            p.error('Unexpected x2plus weights hash')
    import numpy as np
    import torch
    from PIL import Image
    from spandrel import ImageModelDescriptor, ModelLoader
    torch.set_num_threads(min(4, torch.get_num_threads()))
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    state = torch.load(a.model_path, map_location='cpu', weights_only=True)
    model = ModelLoader().load_from_state_dict(state['params_ema'] if 'params_ema' in state else state['params'])
    if not isinstance(model, ImageModelDescriptor) or model.scale != 2:
        p.error('Expected x2 image model')
    model.to(device).eval()
    with Image.open(a.input) as im:
        image = im.convert('RGBA')
    w,h=image.size
    if max(w,h)>2048:
        p.error('Image exceeds 2048 pixels per side')
    source = np.array(image.convert('RGB'))
    result = Image.new('RGB',(w*2,h*2))
    pad=16
    with torch.inference_mode():
        for y in range(0,h,a.tile):
            for x in range(0,w,a.tile):
                right,bottom=min(x+a.tile,w),min(y+a.tile,h)
                left0,top0=max(0,x-pad),max(0,y-pad)
                patch=source[top0:min(h,bottom+pad),left0:min(w,right+pad)]
                tensor=torch.from_numpy(patch.copy()).permute(2,0,1).unsqueeze(0).to(device=device,dtype=torch.float32)/255
                pred=model(tensor).clamp(0,1)
                if tuple(pred.shape[-2:]) != (patch.shape[0]*2,patch.shape[1]*2):
                    p.error('Unexpected model output shape')
                pixels=(pred[0].permute(1,2,0)*255).round().to(torch.uint8).cpu().numpy()
                tile=Image.fromarray(pixels).crop(((x-left0)*2,(y-top0)*2,(right-left0)*2,(bottom-top0)*2))
                result.paste(tile,(x*2,y*2))
    result.putalpha(image.getchannel('A').resize(result.size,Image.Resampling.LANCZOS))
    a.output.mkdir(exist_ok=True)
    result.save(a.output/(a.input.stem+'_rf.png'))
    print(f'RealESRGAN_x2plus {device=} {torch.__version__=} {w}x{h} -> {w*2}x{h*2}')

if __name__=='__main__':
    main()
