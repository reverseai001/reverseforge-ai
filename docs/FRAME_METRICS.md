# Frame times before and after a change

Reads captures of [PresentMon](https://github.com/GameTechDev/PresentMon) (MIT license) and compares them. The engine starts no game, injects nothing and changes no setting. Only synthetic captures were tested so far.

1. On Windows, record the same scene at least three times before the change and three times after it, for example `PresentMon.exe --process_name game.exe --timed 60 --terminate_after_timed --track_frame_type --output_file before1.csv`.
2. Compare them:
```bash
$rf frame-report before1.csv --skip-seconds 5
$rf frame-compare --before before1.csv before2.csv before3.csv --after after1.csv after2.csv after3.csv --skip-seconds 5
```
- Metrics of PresentMon 1.x, 2.x and the current version are read. With several programs in a file, the one with the most frames counts; `--application` selects another.
- A result is `better` or `worse` only with three captures on both sides whose values do not overlap. Everything else is `no clear difference`.
- Generated frames are not counted as rendered ones, if the capture names the types. Otherwise the report says that they cannot be told apart.
- `missing` lists what a capture does not contain. GPU memory is never in it. Nothing is estimated.
- `gpu_busy_95_percent_of_frame` is a hint that the graphics card is the limit, not a proof.
- Definitions, such as that of the 1 percent low, are in every report, because other programs calculate them differently.
