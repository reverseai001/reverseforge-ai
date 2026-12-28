# DDS textures with mipmaps

Writes DDS files with embedded mipmaps, alone or as the last step of enlarging. Works on Windows and Linux.

```bash
$rf texture-dds stone_normal.png --out runs/stone --class normal --format bc5 --authorized
$rf texture-dds-info game_texture.dds --png level2.png --level 2 --authorized
$rf job-start $P texture-upscale --id A-... --param class=color --param scale=2 --param backend=realesrgan --param format=bc7 --authorized
$rf job-start $P texture-upscale --id A-... --param class=normal --param scale=1 --param format=bc5 --authorized    # only converts
```
| Format | For | Compressed by |
| --- | --- | --- |
| `bc1` | opaque colors, also old engines | Pillow |
| `bc3` | colors with alpha, also old engines | Pillow |
| `bc4` | one channel, such as roughness | Pillow |
| `bc5` | normal maps; the game must calculate Z itself | Pillow |
| `bc7` | best quality for colors, alpha and normal maps; needs DirectX 11 | etcpak, or texconv on Windows |
| `rgba8` | uncompressed | |

Check first which format the original file of the game has: `texture-dds-info` shows it. Use the same one unless you know that the game accepts another.

- `--header legacy` is the default for `bc1` and `bc3`; `dx10` also stores whether the colors are sRGB. The other formats always use `dx10`.
- `--encoder texconv` uses the pinned [DirectXTex](https://github.com/microsoft/DirectXTex) program (MIT license). `texture-models --download --authorized` fetches it on Windows. A changed file is refused.
- `pip install -e ".[textures,bc7]"` installs etcpak. The worker setup includes it.

## Mipmaps
| Class | Rule |
| --- | --- |
| `color`, `ui` | averaged as light, not as sRGB numbers; alpha on its own |
| `cutout` | invisible pixels do not count; each level keeps about the same covered area, so leaves and fences do not vanish in the distance |
| `normal`, `normal-xy` | averaged vectors with unit length |
| `data` | plain average of each channel |

## Checks
Each file is read again, decoded and compared with the texture. The receipt has the mean and largest error, the error of each level, the angle for normal maps and the memory the texture needs on the card. A result that is further away than one flat color would be is refused, for example after a wrong channel order. The tests also decode BC1, BC4 and BC5 with a second decoder; BC7 is compressed by etcpak and decoded by Pillow.

## Limits
- One 2D texture. Cube maps, arrays, volumes, HDR (BC6H) and uncompressed files without a DX10 header are refused, not guessed.
- Block formats need sides that are a multiple of 4.
- Nothing was tested in a game.
