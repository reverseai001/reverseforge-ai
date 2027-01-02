# Enlarging textures 2 or 4 times

Works on own or authorized textures, on Windows and Linux. Colors can use one of 16 AI models and normal maps one of three, on an NVIDIA card or on the CPU; everything else uses exact resampling.

**State.** What ran where, part by part: [TESTES_REAIS.md, section 7](TESTES_REAIS.md#em-que-pé-está-cada-parte).
- **On the owner's RTX 5070, and checked by somebody else (2027-01-01):** PBRify V4 and PBRify SPAN V4 at 2x and 4x, and six BC3 files. DAT took 1.03 s and 1.20 s with about 3,310 MiB reserved, SPAN 0.11 s and 0.27 s with about 470 MiB.
- **On that card before:** both models of Real-ESRGAN, `fp16`, recovery from a lack of memory and a job (2026-12-28).
- **Not yet on that card:** UltraSharp V2 and RealisticRescaler. They ran on a processor only.
- **Not in a game:** no enlarged texture of this engine was seen in one.

## Set up
```bash
pip install -e ".[textures]"                                       # without a model
python scripts/setup-worker.py --no-ghidra --upscale gpu           # shows what it would fetch: PyTorch for RTX cards, PBRify V4 and SPAN V4, about 7 GB
python scripts/setup-worker.py --no-ghidra --upscale gpu --authorized
rf texture-models                                                  # every model: author, license, hash, and whether it is here
rf texture-models --download --only ultrasharp-v2 realistic-rescaler --authorized
rf texture-models --import "C:\models\my-model.pth" --license "..." --name "My model" --scale 4 --authorized
```
Each file has a pinned SHA-256, and another file is refused. A model that you bring is copied to your own models folder and goes nowhere else: it is in no ZIP, no repository and no download. If the list knows its bytes, its license is known too; otherwise you name it. `REVERSEFORGE_MODELS` changes the folder.

**Models that you already have** are used where they lie, without a copy and without a download. Known files are found by their bytes, whatever their names are:
```bash
rf texture-models --folder "D:\models" --authorized                 # again for a second folder; --no-folder takes one off the list and its files stay
rf texture-models --import "D:\models\my.pth" --stay --license "..." --name "My model" --scale 4 --authorized
```

| Model | License | Own scale |
| --- | --- | --- |
| UltraSharp V2 | CC-BY-NC-SA-4.0: **not for commercial use** | 4x |
| PBRify Upscaler V4 (DAT) | CC0 | 4x |
| PBRify SPAN V4 | CC0 | 4x |
| RealisticRescaler | WTFPL | 4x |

PBRify Normal V3 enlarges nothing. It makes a normal map from a color and stands apart in the list (`maps_from_color`, command `texture-map`).

## Use
```bash
$rf texture-classify inputs/textures --authorized                  # suggests a class for each file
$rf texture-upscale stone_albedo.png --out runs/stone --class color --scale 4 --backend model --model pbrify-v4 --edges wrap --authorized
$rf job-start $P texture-upscale --id A-... --id A-... --param class=color --param scale=2 --param backend=model --param model=pbrify-v4 --param device=gpu --authorized
$rf work-here $P --probe-gpu --authorized                          # --probe-gpu is needed for device=gpu
```
Use the job for many files: it can be cancelled and continued, and with a store its result goes to Google Drive before the local cache is reduced ([WORKERS.md](WORKERS.md)). Each image gets a folder with `image.png` and `receipt.json`.

| Class | Method | Kept |
| --- | --- | --- |
| `color` | model or Lanczos; alpha on its own with Lanczos | alpha as an independent value |
| `cutout` | the same, after filling invisible pixels | covered area at alpha 128; no dark borders around holes |
| `normal`, `normal-xy` | vectors, bicubic, unit length again; or a model made for normal maps, if you ask for it | directions; `normal-xy` leaves blue as a separate value |
| `data` | bicubic for each channel; or a model for a map with one value, if a rule names it (below) | independence of packed masks |
| `ui` | Lanczos | |

A model is only taken for what it was made for: one for colors is refused for normal maps. No model touches a packed map, because its channels mean different things. A map with one value for each pixel can be tried with a model, as an experiment that you ask for. `texture-classify` gives a class only if name and pixels agree; you decide the rest.

| Parameter | Values |
| --- | --- |
| `scale` | `2` (default), `4` |
| `backend` | `model` (any of `texture-models`), `realesrgan` (`x4plus`, `x2plus`), or `lanczos`: the old name of everything without a model, and what a single task takes when nothing is named |
| `model` | an id of `texture-models`. Name it: a single task with `realesrgan` and no name takes `x4plus` |
| `tones` | `source` (default) brings back the original colors over areas of 8 pixels; `model` leaves them |
| `edges` | `mirror` (default), `wrap` for textures that repeat |
| `device`, `precision` | `auto`, `cpu`, `gpu`; `fp32`, or with `gpu` also `fp16`, `bf16` or `fast` |
| `memory_percent`, `tile` | share of the free GPU memory (80); largest tile |

## Which method for which texture
```bash
$rf texture-models                                                 # all models: author, license, origin, and what was measured of each
$rf texture-models --download --authorized --only pbrify-v4        # only the ones you name; the license stands in the list
$rf texture-advice wall.dds --goal detailed --authorized           # the method for this texture, why, and how sure that is
$rf texture-trial wall.png NEW-FOLDER --scale 2 --format bc3 --authorized   # all methods that are here, as the game stores them, on one lit surface
$rf normal-convention GAME/normals --authorized                    # does the green point up (OpenGL) or down (DirectX)?
```
- **Goals:** `remaster` takes the owner's order, chosen by eye: UltraSharpV2, PBRify V4, PBRify SPAN V4, RealisticRescaler. `faithful` is the model that changes the values least, `detailed` looks like a real surface of that size, `fast` is the cheapest that is clearly better than an exact method, `creative` adds the most detail, also detail that was not there.
- **Exact methods (Lanczos) are no remaster.** They are the control of the measurements (`--control`) and the method for data and normal maps when you ask for it. A color without a model keeps its original, and the plan says so. Neither Lanczos nor Real-ESRGAN takes its place.
- **UltraSharpV2 and V2 Lite** are CC-BY-NC-SA-4.0: not for commercial use, with credit, and the result keeps those terms in the texts of a mod.
- **How sure:** `confirmed` was measured on this computer, `inferred` on public textures of the same kind, `hypothesis` in the nearest case that was measured. After four comparisons of a kind here, your own numbers are taken. The public textures are stone, brick, concrete, ground, wood and fabric; for metal the advice is a `hypothesis`.
- **In short, from 27 public textures:** `detailed` is HDcube 3 at 2x (PBRify V4 is close behind and CC0), PBRify V4 at 4x from BC1, and UltraSharpV2 Lite at 4x from files without compression. `faithful` is UltraSharpV2 for BC1. `fast` is HDcube Compact at 2x and a PBRify SPAN at 4x. Wood and fabric have their own order. Normal maps: an exact method for true directions, Normal RG0 for fine bumps.
- **You decide the looks.** `preview.html` of `texture-trial` shows every result with the same light and zoom, and can hide the names. Numbers: [BENCHMARK.md](BENCHMARK.md), 38 and 39.

## A whole folder
A new folder gets the profile `remaster`. Colors go to the first model of the profile that is on this computer. Normal maps, data and writing stay as they are (`--maps keep`) until you say `--maps exact`. Every texture that stays has its reason in the plan:

| Reason | Meaning |
| --- | --- |
| `no_ai` | PyTorch or every model is missing |
| `no_model` | none of the models that the plan names is here |
| `map_kept` | a map that no model was made for |
| `map_unnamed` | `--maps ai`, and no rule names a model for this kind of map |
| `map_packed` | `--maps ai`, and the texture has several channels, or nobody knows which map it is |
| `kept_original`, `left_out` | you said so |

**2x from a 4x model:** all four calculate 4x. For 2x the engine reduces that by the mean of 2 x 2 pixels, and the plan says it: `native_scale` is 4, `scale` is 2, and `by` tells it in words. So 2x needs the same memory as 4x and nearly the same time.

**The file before decides:** with `--format same` a DDS keeps its compression, its kind of header, its sRGB or linear mark, and its habit of mipmaps (none, some, or all).
```bash
$rf texture-set add $P /path/to/textures --authorized              # the folder is only read; prints the ID
$rf texture-set scan $P T-... --authorized                         # classes with their certainty; goes on after a stop
$rf texture-set plan $P T-...                                      # groups, and what stays out
$rf texture-set run $P T-... --sample --device gpu --authorized    # a few of each group; then the same without --sample
$rf texture-set files $P T-... --only ready --find wall             # one row for each texture, with its results
$rf texture-set methods $P T-...                                   # what a test of the models would make; --control adds the exact method
$rf texture-set run $P T-... --compare --models pbrify-v4 ultrasharp-v2 --device gpu --authorized
$rf texture-set clean $P T-... --kinds old comparisons              # lists what is only in the way, with a code; --approve CODE --authorized removes it
$rf texture-set clean $P T-... --kinds packed --zips PACK.zip       # results that lie in a finished ZIP, after the ZIP was checked
$rf texture-versions $P                                            # every result, with its original, method and time
$rf file-remove $P --texture J-.../files/... --authorized          # one result; the original and the others stay
$rf texture-set status $P T-...                                    # what is ready, failed or missing, and the time as a range
```
`texture-pipeline` does all of this from one recipe and goes on after a stop ([TEXTURE_PACKS.md](TEXTURE_PACKS.md)). `texture-set pause`, `continue` and `check` work without the window too. Every result, log, receipt and manifest names the model that really made it, or says that it was a calculation without AI.

The page Texturas IA of the Studio does all of this without a command: **Usar uma pasta inteira**. There you also settle what was not recognized, change the plan, compare and copy the results. Results keep the relative places of the textures. The plan file in `inputs/texture-plans/` names only a folder that you chose; the job refuses another one, and a texture that changed since the plan.

## Maps of values with a model: an experiment
`--maps ai` lets a model near roughness, AO, height and metalness. Three things have to be true: a rule names a model for that kind of map, the map is known, and it has one channel. Without `--maps ai`, only a rule for one single texture (`path`) does it. The profile `remaster` already has such rules from the eyes of the owner of this project; other rules are yours.
```bash
$rf texture-set settle $P T-... --maps ai
$rf texture-set run $P T-... --compare --subject values --models pbrify-v4 ultrasharp-v2 --device gpu --authorized   # side by side first
```
- The result is **held to the original**: the model adds only what is finer than a pixel of the map. The mean of the new pixels is pulled back to the old pixel, and no new pixel leaves the range that the map has around it. What still differs by more than 2 of 255 on the average is refused, and the original stays.
- The receipt says it under `values`: the range before and after, and the mean difference after shrinking. It says nothing about the physics: whether the surface shines as it should is seen only in a light.
- A gray map from BC1 or BC3 has channels that differ by up to 4. That is the compression and counts as gray; more is a packed map.
- Normal maps are apart. They keep the original, or are enlarged by vectors with `--maps exact`, or take a model made for normals with `--normal-model`. No plan makes a normal map from a color.
- Measured: [BENCHMARK.md](BENCHMARK.md), section 43.

## Your own profiles
```bash
$rf texture-profile list
$rf texture-profile edit remaster --where object=walls stuff=stone --models realistic-rescaler pbrify-v4 --note "looked best on stone" --authorized
$rf texture-profile edit remaster --where object=ground --scale 4 --authorized
$rf texture-profile edit remaster --where object=skin --keep --authorized
$rf texture-profile remove remaster --rule 2 --authorized          # one rule; without --rule the profile of the engine is back
$rf texture-set settle $P T-... --profile remaster
```
- `--where` takes content (`object`), material (`stuff`), purpose (`map`, also `albedo`, `diffuse`, `metalness`), `group` and `path`.
- The order of `--models` is yours. The first one that is here is used, and **no other model takes the place** when none of them is.
- What your eyes said stands above every measurement: no number changes a profile.
- `copy remaster --name "My game"` makes one of your own, and the one of the engine stays as it is. In the Studio: **Perfis e regras**.
- A folder keeps a copy of the profile. A later change reaches it only when you settle it again.

## Is the result better?
Look at it before you use it. The model draws plausible details, not recovered ones. Four original materials were halved and enlarged again on a CPU; higher is closer to the original (PSNR in dB):

| Material | Lanczos | `x4plus` halved | `x2plus` |
| --- | --- | --- | --- |
| Stone | 51.1 | 37.5 | 34.6 |
| Wood | 51.0 | 38.8 | 38.1 |
| Brushed metal | 46.8 | 12.9 | 10.7 |
| Shapes with noise | 27.3 | 23.9 | 20.7 |

That was before the other models were in the list. **Newer and wider measurements say otherwise:** on 27 public materials stored as BC1, other models of `texture-models` look much more like a real surface ([BENCHMARK.md](BENCHMARK.md), section 38); `texture-advice` names them. Since 2027-01-01 no plan takes `x4plus` unless you name it. These four are smooth, computed textures, where exact resampling has an advantage; photographs and compressed game textures were not compared. Fine regular stripes, as in the metal, are a bad case for the model.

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

## Faster numbers on the card
`fp32` is the standard and the reference for quality. `texture-set run --device gpu --precision fp16`, `bf16` or `fast` (in a recipe: `"precision"`) asks for 16-bit numbers. `fast` takes for each model the ones that it was made for: `fp16` for PBRify SPAN V4 and RealisticRescaler, `bf16` for UltraSharp V2 and PBRify Upscaler V4, which cannot use `fp16`.
- Nothing has to be installed: no TensorRT, no ONNX, no CUDA Toolkit.
- With `bf16` the weights and the last layer stay `fp32`, because a number of 8 bits is too coarse to write a picture with. Nothing goes back to `fp32` by itself: `fp16` is refused before the start if a texture needs UltraSharp V2 or PBRify V4, and a texture whose numbers run over (NaN or infinite) gets that as its problem and no picture.
- Every result names the numbers it was made with. What is ready is not made again for another precision.
- `python scripts/verify-engine.py --device gpu --only speed --authorized` compares time, memory and picture for the four models. **How much faster it is on the RTX 5070 is not measured yet**, so it is no standard. How little the picture changes: BENCHMARK 46.

## Limits
- 8 bits per channel; up to 4096 pixels per side before and 8192 after enlarging. No HDR, arrays, cube maps or color profiles.
- `format` gives DDS with mipmaps instead of PNG, see [DDS.md](DDS.md).
- Normal maps with X in the alpha channel (DXT5nm) are not recognized.
- Memory of the computer itself is checked before the start, not limited.
