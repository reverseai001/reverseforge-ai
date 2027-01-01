# Enlarging textures 2 or 4 times

Works on own or authorized textures, on Windows and Linux. Colors can use one of 16 AI models and normal maps one of three, on an NVIDIA card or on the CPU; everything else uses exact resampling.

**State:** the real models were tested on a CPU. Memory control was tested with a stand-in that has a memory limit. On the owner's RTX 5070 the whole check passed on 2026-12-28 (`UPSCALE_OK (gpu)`): both models, `fp16`, recovery from a lack of memory and a job; times and memory are in [STATUS.md](STATUS.md). On 2027-01-01 the owner enlarged a real texture of FINAL FANTASY XII there too: Lanczos 1.14 s, `x2plus` 7.22 s, `x4plus` 10.85 s. **Still open:** the other models on that card, and which result people prefer.

## Set up
```bash
pip install -e ".[textures]"                                       # without the model
python scripts/setup-worker.py --no-ghidra --upscale gpu           # shows PyTorch for RTX cards and both models, about 7 GB
python scripts/setup-worker.py --no-ghidra --upscale gpu --authorized
rf texture-models                                                  # where the models are, with hashes and license
```
The models come from the [Real-ESRGAN releases](https://github.com/xinntao/Real-ESRGAN/releases) (BSD-3-Clause) with pinned SHA-256. Another file is refused. `REVERSEFORGE_MODELS` changes the folder.

## Use
```bash
$rf texture-classify inputs/textures --authorized                  # suggests a class for each file
$rf texture-upscale stone_albedo.png --out runs/stone --class color --scale 4 --backend realesrgan --edges wrap --authorized
$rf job-start $P texture-upscale --id A-... --id A-... --param class=color --param scale=2 --param backend=realesrgan --param device=gpu --authorized
$rf work-here $P --probe-gpu --authorized                          # --probe-gpu is needed for device=gpu
```
Use the job for many files: it can be cancelled and continued, and with a store its result goes to Google Drive before the local cache is reduced ([WORKERS.md](WORKERS.md)). Each image gets a folder with `image.png` and `receipt.json`.

| Class | Method | Kept |
| --- | --- | --- |
| `color` | model or Lanczos; alpha on its own with Lanczos | alpha as an independent value |
| `cutout` | the same, after filling invisible pixels | covered area at alpha 128; no dark borders around holes |
| `normal`, `normal-xy` | vectors, bicubic, unit length again; or a model made for normal maps, if you ask for it | directions; `normal-xy` leaves blue as a separate value |
| `data` | bicubic for each channel | independence of packed masks |
| `ui` | Lanczos | |

A model is only taken for what it was made for: one for colors is refused for normal maps, and no model is taken for data, because it would invent wrong values. `texture-classify` gives a class only if name and pixels agree; you decide the rest.

| Parameter | Values |
| --- | --- |
| `scale` | `2` (default), `4` |
| `backend` | `lanczos` (default), `realesrgan` (`x4plus`, `x2plus`), `model` (any other of `texture-models`) |
| `model` | `x4plus` (default; halved for scale 2), `x2plus` (faster, only scale 2), or an id of `texture-models` |
| `tones` | `source` (default) brings back the original colors over areas of 8 pixels; `model` leaves them |
| `edges` | `mirror` (default), `wrap` for textures that repeat |
| `device`, `precision` | `auto`, `cpu`, `gpu`; `fp32`, or `fp16` with `gpu` for less memory |
| `memory_percent`, `tile` | share of the free GPU memory (80); largest tile |

## Which method for which texture
```bash
$rf texture-models                                                 # all models: author, license, origin, and what was measured of each
$rf texture-models --download --authorized --only pbrify-v4        # only the ones you name; the license stands in the list
$rf texture-advice wall.dds --goal detailed --authorized           # the method for this texture, why, and how sure that is
$rf texture-trial wall.png NEW-FOLDER --scale 2 --format bc3 --authorized   # all methods that are here, as the game stores them, on one lit surface
$rf normal-convention GAME/normals --authorized                    # does the green point up (OpenGL) or down (DirectX)?
```
- **Goals:** `remaster` takes the owner's order, chosen by eye: UltraSharpV2, PBRify V4, PBRify SPAN V4. `faithful` is the model that changes the values least, `detailed` looks like a real surface of that size, `fast` is the cheapest that is clearly better than an exact method, `creative` adds the most detail, also detail that was not there.
- **Exact methods (Lanczos) are no remaster.** They are the control of the measurements, and the method for data, interface and normal maps. For colors they are left only when no model is here.
- **UltraSharpV2 and V2 Lite** are CC-BY-NC-SA-4.0: not for commercial use, with credit, and the result keeps those terms in the texts of a mod.
- **How sure:** `confirmed` was measured on this computer, `inferred` on public textures of the same kind, `hypothesis` in the nearest case that was measured. After four comparisons of a kind here, your own numbers are taken. The public textures are stone, brick, concrete, ground, wood and fabric; for metal the advice is a `hypothesis`.
- **In short, from 27 public textures:** `detailed` is HDcube 3 at 2x (PBRify V4 is close behind and CC0), PBRify V4 at 4x from BC1, and UltraSharpV2 Lite at 4x from files without compression. `faithful` is UltraSharpV2 for BC1. `fast` is HDcube Compact at 2x and a PBRify SPAN at 4x. Wood and fabric have their own order. Normal maps: an exact method for true directions, Normal RG0 for fine bumps.
- **You decide the looks.** `preview.html` of `texture-trial` shows every result with the same light and zoom, and can hide the names. Numbers: [BENCHMARK.md](BENCHMARK.md), 38 and 39.

## A whole folder
```bash
$rf texture-set add $P /path/to/textures --authorized              # the folder is only read; prints the ID
$rf texture-set scan $P T-... --authorized                         # classes with their certainty; goes on after a stop
$rf texture-set plan $P T-...                                      # groups, and what stays out
$rf texture-set run $P T-... --sample --device gpu --authorized    # a few of each group; then the same without --sample
$rf texture-set files $P T-... --only ready --find wall             # one row for each texture, with its results
$rf texture-set methods $P T-...                                   # what a test of the methods would make
$rf texture-versions $P                                            # every result, with its original, method and time
$rf file-remove $P --texture J-.../files/... --authorized          # one result; the original and the others stay
$rf texture-set status $P T-...                                    # what is ready, failed or missing, and the time as a range
```
The page Texturas IA does the same, and there you settle what was not recognized, change the plan, compare and copy the results. Results keep the relative places of the textures. The plan file in `inputs/texture-plans/` names only a folder that you chose; the job refuses another one, and a texture that changed since the plan.

## Is the result better?
Look at it before you use it. The model draws plausible details, not recovered ones. Four original materials were halved and enlarged again on a CPU; higher is closer to the original (PSNR in dB):

| Material | Lanczos | `x4plus` halved | `x2plus` |
| --- | --- | --- | --- |
| Stone | 51.1 | 37.5 | 34.6 |
| Wood | 51.0 | 38.8 | 38.1 |
| Brushed metal | 46.8 | 12.9 | 10.7 |
| Shapes with noise | 27.3 | 23.9 | 20.7 |

So `x4plus` stayed the default for scale 2 as well. **Newer and wider measurements say otherwise:** on 27 public materials stored as BC1, other models of `texture-models` look much more like a real surface ([BENCHMARK.md](BENCHMARK.md), section 38); `texture-advice` names them. The default stays until they ran on the owner's card and somebody looked at the results. These four are smooth, computed textures, where exact resampling has an advantage; photographs and compressed game textures were not compared. Fine regular stripes, as in the metal, are a bad case for the model.

On 16 public materials, also stored as BC1 first as games do, no model came closer to the original on average than Lanczos ([BENCHMARK.md](BENCHMARK.md), section 26). A model is worth it only when your eyes prefer the result.

**Defects.** When a model was used, or the texture has holes, the receipt lists what is wrong under `defects`: changed colors, blur, invented detail on flat areas, halos, seams, borders that no longer repeat, blank blocks, turned normals. An empty list is no proof of a good picture, and a named defect is no proof of a bad one: real fine detail that the small texture never had is named as a halo, a seam or invented detail too.

**The same comparison on your card** (public CC0 textures, about 1 GB of models and textures; nothing of a game):
```bash
python scripts/textures.py get textures-cc0
python scripts/bench-upscale.py methods textures-cc0 --device gpu --side 1024 --out methods-gpu.json
python scripts/bench-upscale.py methods textures-cc0 --device gpu --side 1024 --what color --stored --out methods-gpu-bc1.json
```
Expected: the same order as in section 26, much faster. Another order, or defects that the processor did not have, means that the card calculates something else; keep both files. To undo it, delete the folder `textures-cc0` and `.cache/reverseforge-bench` in your home folder.

**Other tools.** ONNX Runtime and TensorRT only make the same model faster, and need it converted for each size; that is worth a look once the card shows that time is the problem. chaiNNer (GPL-3.0) is a program for doing this by hand and uses the same Spandrel. ESRGAN is the older form of Real-ESRGAN.

## Memory
- One small patch is measured first. Tile and batch size start from that and from the free memory of the card.
- After an out-of-memory error the batch is halved, then the tile gets smaller, down to 32 pixels. The lower values stay for the rest of the job, also after a restart.
- Finished strips are kept, so an interrupted image continues where it stopped.
- Tiles overlap by 32 pixels, and no step was measurable at their borders. The result still depends slightly on the tile size, mostly with `x2plus`. The receipt records it.

## Limits
- 8 bits per channel; up to 4096 pixels per side before and 8192 after enlarging. No HDR, arrays, cube maps or color profiles.
- `format` gives DDS with mipmaps instead of PNG, see [DDS.md](DDS.md).
- Normal maps with X in the alpha channel (DXT5nm) are not recognized.
- Memory of the computer itself is checked before the start, not limited.
