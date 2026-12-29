# A mod in the folder of a game, and out again (4.6.0)

In the Studio: **Mods & jogos → Biblioteca de mods**, **Instalar no jogo** or **Instalar um arquivo do projeto**. The mod is a file of the project (ZIP, 7z, RAR, JAR or a single file), the game is linked and indexed. `reverseforge/modinstall.py`, `studio/ui/installs.js`.

## What happens
1. **The exact list.** Every path, what is new, what is replaced and how large, before anything is written. The list has a code; if the game or the mod changes, the approval no longer counts.
2. **Unpack and save.** The files of the mod, and a copy of every file of the game that will be replaced, go to `private/installs/I-…/` of the project. Both are checked with SHA-256.
3. **Trial.** The same code puts the mod in and takes it out in a folder that is thrown away. The result must be equal, byte for byte.
4. **The game.** One whole file after the other. A stop or an error brings everything back. If the computer goes off in the middle, the record is enough to take it back later.

**Tirar do jogo** removes the files of the mod and brings the originals back. A file that changed since then, for example a setting or an update of the store, stays unless the person says otherwise; then the changed version is kept in the project first. A damaged backup stops it before anything changes. **Conferir** compares the game with the list, which is useful after an update.

## Which place
The suggestion comes from the package and the index of the game; every other place, and a folder of your own, can be chosen.

| Package | Place |
| --- | --- |
| Has `BepInEx/` or `MelonLoader/` | folder of the game |
| Says that it needs BepInEx | `BepInEx/plugins/NAME/`; its `plugins`, `patchers`, `config`, `core` and `monomod` go to the folders of the same name |
| Plugin of MelonLoader | `Mods/` |
| `.pak`, `.ucas`, `.utoc` and a game with `Content/Paks` | `Content/Paks/~mods/` |
| Paths that the game has too | folder of the game |
| JAR | `mods/` |

## What is refused
- A game with an anti-cheat program that the index found, a game without an index, one that its store is updating, and one that is running.
- Links in the folder of the game, paths that leave it, and names that Windows does not accept.
- Taking a mod out while a newer one lies over its files, and unlinking a game while mods of the project are in it.

## Limits
- Nobody runs the game here. Whether a mod works is only known after the person tries it, and **Funcionou no meu jogo** records that.
- An anti-cheat program is recognised by names. A game can have one that is not recognised.
- No mod manager is asked. Vortex, Mod Organizer, r2modman or Steam Workshop do not know what was installed here, and load orders (for example `plugins.txt`) are not written.
- Saved games are not part of the backup, because they often lie outside the folder of the game.
- Agents cannot install anything; there is no tool for it.

**Tested:** `tests/test_v461.py` and one test of the window, with real files in a folder made for the test: errors, a stop, a crash in the middle, damaged backups, changed files, links. **Not tested:** a real game.

## Repair a mod (4.6.0)
**Mods & jogos**, **Importar mod existente**, or **Diagnosticar** on an installed mod. Needs a linked game and a .NET mod; other kinds get only the checks of files and dependencies.
1. **Diagnosis**, read only: classes, methods and fields that the game does not have any more, Harmony targets, missing or older dependencies, changed files and errors in the log of the loader. Each finding shows what it stands on, and says when it is a hint and no proof.
2. **Ways out:** a newer file of the mod, a missing dependency, or a repair by agents. The findings go to the agents as data, not as instructions, and the plan still needs a yes. The compiler of the engine decides whether the code compiles, not an agent.
3. **The same check again** on the new file: solved, still there, new. Nothing counts as repaired because somebody said so.
4. **Installation** with the exact list and backup from above, and the way back.
5. **Speed**, only from captures, see [FRAME_METRICS.md](FRAME_METRICS.md).

A mod without findings can still fail in the game. Only the person can say that it works there.

**Tested:** `tests/test_v463.py` and one test of the window, with DLLs from the real C# compiler, made for the test. **Not tested:** a real mod in a real game.
