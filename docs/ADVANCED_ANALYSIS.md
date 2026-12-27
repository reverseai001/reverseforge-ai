# Advanced model analysis and real neural texture upscaling (1.2)

## Symbolic comparison
Install `python -m pip install -e '.[symbolic]'`. Create a JSON model of an authorized function, reviewed against evidence. Example original modular arithmetic:

```json
{"width":8,"baseline":{"op":"add","args":[{"var":"x"},{"const":255}]},"candidate":{"op":"sub","args":[{"var":"x"},{"const":1}]}}
```

Run `reverseforge symbolic-compare model.json --authorized`. `equivalent_in_model` means no different output exists for the supplied single bit-vector input. `different` includes an input and both outputs; `unknown` is not proof. Exit 0 only for equivalence, 1 for difference/unknown, 2 for invalid inputs. Width 8/16/32/64; operations add/sub/mul/and/or/xor and `ite_ult(a,b,c,d)` (unsigned a < b selects c, otherwise d); constants are unsigned; arithmetic wraps. There are no memory, floating point, pointer, syscall or instruction semantics. AST limited to 256 nodes, depth 24 and 5-second solver limit. Z3 does not infer the model from Ghidra, and model equivalence does not prove executable equivalence. Do not use this flow against unauthorized programs.

## Real x2 texture model
Use a trusted environment, original/authorized color textures and Python 3.12. The manual `advanced-smoke.yml` workflow gives the CPU dependency installation commands. The model is RealESRGAN_x2plus from the upstream [v0.2.1 release](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.1), with SHA-256 `49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb` corroborated by [mirror metadata](https://huggingface.co/Rennart/realesrgan-x2/blob/main/RealESRGAN_x2plus.pth). Download from upstream only and verify. The original adapter script uses Spandrel's RRDBNet architecture support with the real model weights; it is not the upstream inference CLI. Torch loads weights only, and inference is FP32. Alpha is resized with Lanczos separately, not GAN-generated. Tiling can cause seams; manually inspect visual quality, texture semantics, game-specific asset formats, UV layout, and licensing. CPU can be slow; CUDA is optional and not verified.

```bash
reverseforge texture-batch-init inputs/colors --out runs/x2 --backend realesrgan --script scripts/realesrgan-x2.py --weights /local/x2plus.pth --authorized
reverseforge texture-batch-run inputs/colors runs/x2 --script scripts/realesrgan-x2.py --weights /local/x2plus.pth --limit 10 --authorized
reverseforge texture-batch-status runs/x2
```

No weights or user textures belong in this public repository. Original 32x32 RGBA fixture tests dimensions, transparency, difference from Lanczos and resume. It does not establish upscaling quality, throughput or game integration. Batch receipt binds the runner and model hashes. Source textures remain untouched. Neither model nor credentials are fetched during an ordinary batch.

Verified cloud run: https://github.com/reverseai001/reverseforge-ai/actions/runs/52143876679 — 107 tests passed, genuine CPU x2plus inference, official weights hash matched, 32x32 to 64x64, alpha retained, result differs from Lanczos, resume verified. CUDA and visual quality on real game textures remain untested.
