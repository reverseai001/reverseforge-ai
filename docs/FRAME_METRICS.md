# Frame times before and after a change

Reads captures of [PresentMon](https://github.com/GameTechDev/PresentMon) (MIT license) and compares them. The engine starts no game, injects nothing and changes no setting. **Only synthetic captures and a stand-in for PresentMon were tested so far, no real recording.**

## In the Studio (4.6.0)
**Gráficos & GPU**, card **Comparar antes e depois**, and the page of a mod repair:
1. **Gravar** looks for PresentMon in the PATH and the usual folders, or takes the file that the person chooses. It is not downloaded. Only a file that holds the options of the console program is accepted.
2. The person chooses a program that is already open (those of the linked game come first), the side, the time and a wait. The recording shows its real seconds, goes on when the dialog is closed, and can be stopped; what was recorded until then stays.
3. The capture enters the project as `game-antes-1.csv` or `game-depois-1.csv`. A file with fewer than 30 frames or without known columns is refused and not kept.
4. **Comparar capturas** already knows the side of those files. The answer is `better`, `worse` or no clear difference, by the rules below.

Windows only lets administrators and the group *Performance Log Users* record. The Studio never raises its rights: it says how to join that group (`S-1-5-32-559`). Code: `reverseforge/framecapture.py`, `modrepair.frames`, `studio/ui/repairs.js`. The options come from the [documentation of PresentMon 2.6.0](https://github.com/GameTechDev/PresentMon/blob/v2.6.0/README-ConsoleApplication.md); one that a version does not have is left out, or refused when it is needed.

## With commands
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
