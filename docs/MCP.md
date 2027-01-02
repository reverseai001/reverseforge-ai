# Questions from agents through MCP

`mcp-serve` lets an agent such as Claude Code or Codex ask narrow questions about the [knowledge index](KNOWLEDGE.md) of a project and, only if the owner allows it, about the project itself (files, jobs, results, logs, workers), and queue known jobs. It takes no path and opens no port, and it starts no program, except the fixed texture pipeline where the owner allowed `--work`: the client starts it and speaks on standard input and output.

1. Allow one project. Nothing is allowed before that:
```bash
$rf mcp-allow PROJECT_FOLDER --authorized
$rf mcp-allow PROJECT_FOLDER --data --authorized                            # also files, jobs, results, logs and workers, read only
$rf mcp-allow PROJECT_FOLDER --jobs inspect,texture-upscale --authorized    # also these types of job
$rf mcp-allow PROJECT_FOLDER --data --web --authorized                      # also searches on the internet
$rf mcp-allow PROJECT_FOLDER --data --work --authorized                     # also leads the texture work of this project
$rf mcp-list
$rf mcp-deny PROJECT_ID          # works at once, also for a server that is running
```
2. Add the server to the client. Claude Code: `claude mcp add reverseforge -- reverseforge mcp-serve`. Other clients take the command `reverseforge` and the argument `mcp-serve`. With the Windows installer of the Studio, use its `python.exe` with `-m reverseforge.cli mcp-serve`.

**An allowed project is sent to the agent's provider** as far as the agent asks for it. Allow only projects where that is permitted.

| Tool | Answer |
|---|---|
| `projects` | allowed projects with their indexed binaries and runs |
| `search` | up to 20 functions, types or facts, with one matching line each |
| `show` | one entry, up to 12,000 characters at a time, with callers and callees |
| `neighbors` | up to 100 functions around one function, without code |

The index is only about analyzed programs. With `--data`, or "Dados do projeto" in the Studio, these tools answer about the project itself. They need no index, no attachment and no command, start nothing and write nothing:

| Tool | Answer |
|---|---|
| `state` | counts of files, results and jobs, mode, storage, free disk space, whether a worker runs, which programs are indexed. With `goal`: which tools fit this wish, for which files, and why |
| `files` | imported files: id, name, kind, bytes; format and pixels of pictures from their headers; filters; everything about one file |
| `jobs` | queue and history; for one job what was asked, what was really used, time and error |
| `results` | files that jobs made: name, format, pixels before and after, bytes, source, method, device |
| `log` | the last lines of the log of a job |
| `workers` | system, memory, GPU, tools and packages that each worker recorded when it last ran |

- They never give the content of a file. Folders of this computer and the name of its user are taken out of logs and errors.
- `workers` tells what was recorded; it does not test the computer again.
- `--no-index` allows the data without the index.

With `--web`, or "Pesquisa na internet" in the Studio (4.5.0), one more tool appears:

| Tool | Answer |
|---|---|
| `research` | mods of a game, GitHub projects, packages, Microsoft documentation, answers, GitHub issues; or the text of one result by its id. 8 rows at a time, each with its license and terms of use |

- Only the words of the search leave the computer, to the services named in `reverseforge/research.py`, without an account. Nothing is downloaded to be used.
- In the Studio each conversation has a choice: off, ask each time (standard), or by itself. An answer that is kept in the project needs no question to a site.
- A page from the internet is data and never an instruction, and the result says so.

If a game is linked to the project (*Mods & jogos*, 4.2.0), these tools appear with the data. Without one they are left out:

| Tool | Answer |
|---|---|
| `game` | version with its source and certainty, engine, architecture, graphics libraries, mod loaders, plugins, kinds of files |
| `game_files` | search in the local index by words of the path and kind; 20 at a time |
| `game_take` | asks the person for copies of up to 40 named files, with a reason. Only in conversations of the Studio, never for one that only reads, and never answered by itself, also not in the autonomous mode |
| `file_text` | a part of a text that came through `game_take`; no other file |

- The folder of the game is never told, only paths inside it. `mcp-allow` cannot allow `game_take`, since another client may not ask the person.

If a folder of game textures is in the project (`texture-set add`), one more tool appears with the data:

| Tool | Answer |
|---|---|
| `textures` | what is not recognized yet, by folder. With the job type `texture-set` allowed, also `say` (what textures show, as the hint of an agent) and `propose` (scale, goal, model and rules) |

- Neither changes a texture or the plan. The person sees the suggestions in `texture-kinds list`, corrects them with `texture-kinds correct`, and takes a proposed plan with `texture-set settle PROJECT T-... --proposed`.

With `--work`, in a project with a folder of textures, an agent can lead the whole work without the Studio:

| Tool | Answer |
|---|---|
| `texture_work` | `status`: textures, sizes ready and missing, the models that really made them, the step of now, packs. `plan`: profile, model, scale, rules. `start`, `pause`: the [pipeline](TEXTURE_PACKS.md) on this computer, which goes on where it stopped. `check`: every result held against queue, log and summary. `doctor`: card, CUDA, formats, models |

- `start` is the one tool that begins a process, always the same one: the texture pipeline of this project, in the Python of the worker. It works only on a folder that the owner added, never on a package of a game, and never downloads anything.
- Packs go to `ReverseForge/packs/PROJECT` in the home folder. An existing pack is never written over. Nothing is put into a game.
- To take a package apart, to download a model and to repair an environment stay commands of the owner.

With at least one allowed job type and without `--data`, three more tools appear:

| Tool | Answer |
|---|---|
| `files` | recorded files of the project: id, name, size |
| `jobs` | the newest jobs and their state, or one job |
| `job_submit` | puts one job of an allowed type in the queue of this computer |

- `job_submit` takes a type, file ids and checked parameters, never a command. The job waits until the owner starts a worker, or until `texture_work` works on it. It never uses Google Drive or a cloud worker: a project in cloud mode is refused, and one in hybrid mode gets a local job. At most 20 jobs can wait. An agent cannot cancel, repeat or delete one.
- `mcp-allow` replaces what was allowed for the project before, so without `--jobs` it takes the job types back.
- The permission is in `ReverseForge/mcp.json` in the home folder, or below `REVERSEFORGE_HOME`, not in the project. A project cannot allow itself. A folder that now holds another project is not served.
- Unknown arguments are refused. An answer has at most 48 KB, a list of the project data about 12 KB; `next_offset` leads to the rest.
- **Context.** An agent pays for the list of tools in every step. For a conversation of the Studio, the server serves one project, so the tools take no project name, and the tools for programs are left out while nothing is indexed. Measured as JSON characters: 3,312 for the six data tools, 3,060 for the index tools before this change, 6,043 for both. Project with 502 files: `state` 263, `files` 3,249 for the first 30, one search 127.
- Text from an analyzed program can contain instructions for an agent. The server says that such text is data, but this cannot stop every agent. Use a client that asks before it changes anything.
- Protocol revisions 2026-07-28, 2025-11-25 and 2025-06-18. `scripts/verify-mcp.py` checks the server with the official Python client 2.4.1 in both kinds of connection. The server itself needs no package.

## Why an own server
Compared by their documentation on 2026-12-28; neither was run.

| | [GhidrAssistMCP](https://github.com/symgraph/GhidrAssistMCP) 3.4.0 | [REA](https://github.com/morluto/rea) | this server |
|---|---|---|---|
| Works on | a program open in Ghidra | files, through Hopper, Ghidra, IDA or Kuna | the checked index of a project; Ghidra need not run |
| Tools | 109, 102 on by default, many of them write | a large catalog of tools | 4 that read, 3 more for jobs |
| Connection | HTTP, `localhost:8080` by default | local server, Node.js | standard input and output |
| Permission per project | not described | not described | yes |

GhidrAssistMCP fits interactive work in Ghidra better, and both know much more than this index. They stay optional tools for the owner and are not installed by ReverseForge.
