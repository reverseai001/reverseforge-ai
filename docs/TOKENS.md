# What an agent reads, and what the Studio adds to it

Measured on 2026-12-28 with Claude Code 2.1.358 and Codex 0.180.0 on Linux, by `scripts/measure-context.py`. The real programs talk to a small server on the same computer that writes down each request and gives a fixed answer: no account, quota or network. Same message, same empty home folder. Sizes are bytes of JSON. **It measures size, not the quality of answers**, and an account can add more of its own (connectors, skills, plugins, own instructions).

## The numbers of the owner
| Reported | Explanation | Certainty |
|---|---|---|
| Codex: 9,971 read, 12 written, for a test message | The first request was about 38 KB with project data. At roughly 4 bytes per token that is 9,000 to 10,000. About 35 KB is Codex itself (instructions, own tools), about 3 KB the Studio | fits the measurement; the exact tokens of that message were not split |
| Claude: 23,488 read, 15,275 of it from the cache, 1,037 written | A sum of several calls: a question about the project needs at least one tool, and each call reads everything again. 8,213 were not read from the cache | how many calls and how large their answers were was not recorded then; now it is |

**A mistake of the Studio:** for Codex it showed only the last call of an answer, for Claude all of them. The two numbers could not be compared, and Codex answers with tools looked cheaper than they were. Since 4.1.0 both are sums of all calls.

## Where the bytes come from (first request)
| Part | Claude, project data | Codex, project data |
|---|---|---|
| Instructions and context of the program | 6,675 | 18,323 |
| Own tools of the program | 204 | 3,690 (16,729 used directly) |
| Tools of ReverseForge | 2,671 | 2,595 |
| Instructions of the Studio | 596 | 596 |
| Message | 37 | 37 |

History and answers of tools are nothing in the first request and grow with every call. Notes of the project are in the instructions of the Studio, up to the limit of the profile. Attached texts are files that the agent reads when it needs them; attached pictures are sent.

## Direct and through the Studio
| First request, bytes | Direct | Studio 4.0.0 | Studio 4.1.0, balanced | Change |
|---|---|---|---|---|
| Codex, no project data | 39,310 | 33,674 | 20,489 | −39% |
| Codex, project data | | 38,329 | 25,241 | −34% |
| Codex, project data, index and files | | 38,465 | 25,377 | −34% |
| Claude, no project data | 49,272 | 6,679 | 6,679 | 0 |
| Claude, project data | | 10,086 | 10,183 | +1% |
| Claude, project data, index and files | | 17,988 | 18,085 | +1% |

Claude was already small, because the Studio starts it without the tools that a conversation cannot use. The 97 bytes more are one line with the state of the project, which can save a call. What went away in Codex are tools for its own subagents (9.2 KB) and goals (3.3 KB), which the Studio replaces with its teams, and texts about skills (0.6 KB). Its instructions (about 18 KB) belong to the program and stay.

## Profiles
| | Economy | Balanced (standard) | Deep |
|---|---|---|---|
| Largest answer of one tool of ReverseForge | 8,000 bytes | 24,000 | the limit of the server |
| Notes of the project in the first message | 1,500 characters | 4,000 | 6,000 |
| Search tools of Claude in its folder | off | on | on |
| Subagents, goals, apps and plugins of Codex | off | off | as shipped |

An answer that is too long gets fewer rows and says where the next page starts; nothing is lost. The profile can change between messages. "Economy" can need more calls, so it is not always cheaper: the row below each answer tells.

## Limits and numbers
- **Limit for one answer:** counts what was not read from the cache plus what was written. The program reports a call after it happened, so the answer stops after the call that passed the limit, not before.
- **Below each answer:** new, from the cache, written, calls, the largest call, and the bytes that the Studio itself added. **Consumo do projeto** adds them up by account, team task and conversation. Rows from before 4.1.0 are marked as incomplete.
- **Warnings:** above 60,000 new tokens, or when one call fills over 60% of the window. **Continuar em conversa nova** starts one with a short extract made on this computer: first wish, last wishes, last answer, files. It costs no tokens and is not a summary by a model, so details can be missing.
- Tokens from the cache are not new input. No number is the quota of a subscription; only the provider knows how it counts.

## What repeats less
The index, inspections and results stay in the project, so agents ask for them instead of making them again. Accepted notes are shared by all agents. The first text of the Studio is sent once for each conversation. Since 4.5.0 searches on the internet are kept too, so a second agent gets the same answer without asking a site. The files of a linked game are indexed once and only changed ones are read again.

## A linked game (4.2.0)
The four tools for a game add about 3,000 bytes to the list of tools, and one line to the first text, **only** in a project with a linked game. The reason: an agent finds the files by a search of 20 short rows, instead of getting a tree of up to 400,000 names, and reads a text in parts of 4,000 characters. A test holds the size and checks that nothing is added without a game.

## Searches and the choice of tools (4.5.0)
| Added | Characters | When |
|---|---|---|
| Tool `research` | 1,341 | in each request, unless the search is off for the conversation. Before: 3,736 for the tools of a project with data |
| One line in the first text | about 230 | once, with the same condition |
| Instructions of the server | 4 fewer than before | one sentence says that only `research` asks the internet |
| `goal` in the tool `state` | a few words | the answer comes only when an agent asks for it |

- **Reason:** without the tool, an agent guesses what exists, or uses the search of its own program, whose pages are long and are read again by the next agent. An answer has 8 short rows; six real questions gave 135 to 3,132 bytes. `read` gives one page in parts.
- **The choice of tools** uses rules, so it costs no tokens. The map of a program (`outline`) lets an agent ask for one class instead of reading decompiled files.
- The totals above were measured with 4.1.0 and not again with the real programs.

## The compiler in a team (4.6.0)
- One text of 286 characters for the agent that builds, once for each conversation, and 142 characters plus at most ten lines for a review, **only** in a task that compiles against a linked game.
- **Reason:** without it, a reviewer reads source that does not even compile, and a whole round is paid for that. Errors go back to the builder directly, at most 40 lines, without a review and without telling the task again. It stops after three corrections, or at once if the source did not change.

## A team does not read the same thing twice (4.8.0)
Until 4.7.0 each round of a team without steps sent the task, the plan and **every file, whole**, again. All of that is new input each time, whatever is in the cache. Now an agent gets what its conversation does not have yet:

- The task and the plan once. Later one sentence says that they are the same.
- For a reviewer: new files whole, small changes as a change against the version it saw last, and the names of files that did not change or went away. The approval still covers every file.
- **Everything whole again in doubt:** a new conversation or session, after a cut answer, after a backup came back, when the last answer filled over 60% of the window (the program may have shortened its memory), when the old version is not in the checkpoints, or when the change is more than half of the file.

Measured with `scripts/measure-team.py`, for both versions of the engine: the same made task (three source files, about 12 KB each), the same answers, and stand-ins for the agents.

| Bytes that the Studio sent | 4.7.0 | 4.8.0 | Files at the end |
|---|---|---|---|
| One round, 3 answers | 49,373 | 49,373 | the same |
| Three rounds, 7 answers | 140,150 | 52,882 | the same |
| Two steps, one with a correction, 7 answers | 52,601 | 40,885 | the same |

**These are bytes, not tokens, and the answers are fixed.** Whether a real reviewer judges as well with a change as with the whole file is **not tested**. The numbers depend on the task: with one round nothing changes.

## Parts of a function (engine 5.2)
- The tool `show` got three optional arguments (`part`, `at`, `find`) and a longer description. **No new tool**, and nothing is added to an answer that does not ask for a part, except one line `method_of` for a virtual function of a C++ class.
- **Reason:** without it, an agent that doubts the pseudo-C has to read all of it again or guess. Machine code, blocks, data flow, calls with arguments, callers and variables come one part at a time, with `at` and `find` to cut further, in pages of at most 6,000 characters unless more is asked.
- The packet format has the same rule: only `method_of` is new, and only where the program itself says so.

## Only what changed (engine 5.2)
- The tool `show` got one more optional argument, `since`: the start of the hash of an earlier program. `changes` then lists only the functions that are not the same any more, and one function shows only its changed lines. **No new tool**, and no answer without `since` grows.
- **Reason:** after an update of a program, an agent has no way to know which of its notes still hold, so it reads everything again. The size that is saved is measured in [BENCHMARK.md](BENCHMARK.md), section 8. It is text not read, not tokens of a real conversation.
- An answer with `since` also names the analysis (`run`, and `since_run` in the list), about 30 to 60 characters. **Reason:** the ID of an entry counts only inside one analysis. The rows of `search` do not repeat it; only the window gets that.

## A question that the records answer (after 5.1.0)
In the test of the owner, one question of 274 bytes about a note that was already saved took **33,354 new tokens, 72,501 from the cache and 5 calls**, because a team of two was proposed for its length.
- **No agent:** `localask.py` reads the wish with rules, in Portuguese and English. If it only asks for notes, files or jobs that are kept, the Studio lists them with file, function, index and run. The person may still ask an agent. A wish with a word that the rules do not know, or that asks to compare, explain, find out or change something, is not taken for a look.
- **Only the notes:** one call with at most the records that fit, no project tools, no internet and no engine. With the short notes of the test the Studio sends 1,303 bytes in place of 1,410; the larger difference is that no list of tools goes with the call and there is no second call. That is the size of a text with stand-ins, **not a measured saving of tokens**. The programs of the providers still add their own text.
- **A team for a question** is one agent, one round, 15 minutes and a limit of 50,000 tokens. Limits that the person writes, such as "without the internet", are applied to the choices of the task.
- **What was added:** a note about a function now says its place (`index entry E of SHA, run R: function in file`), about 100 bytes for each such note, in the first text and in the tool `notes`. **Reason:** without it, an agent had to call `find` and `show` to name the source of a note, and each call reads the whole conversation again.
- **Not measured:** tokens and quality with a real account. Step 5t of [TESTES_REAIS.md](TESTES_REAIS.md) repeats the question of the owner.

## The history of the use (4.6.0)
- **One row for one answer** in `private/usage/answers.jsonl` of the project (`reverseforge/usagelog.py`): time, conversation, task, phase, account, model that answered and model that was asked for, effort, time taken, and the numbers of the program. **No text and no title.** It never leaves the computer by itself.
- The rows come from the events of a conversation and have a fixed name (conversation and number of the answer), so reading twice counts nothing twice. Older conversations are taken over the first time. Rows from before 4.1.0 have the last call only and stay marked as incomplete; a phase that was not recorded is called that.
- **A deleted conversation keeps its numbers**, nothing else. **Apagar estes números** deletes them too. Conversations that still exist stay in the count. Nothing is deleted by age.
- **Consumo do projeto** shows phase, model, agent, task, conversation and day. **Exportar tabela** writes a CSV without texts and never replaces a file. While an agent works, its new tokens are shown as soon as the program tells them.
- **A limit for a whole task** is checked before each answer, so the answer that passes it is still finished. A limit for one answer also stops inside it. The quota of the subscription is a different number and is shown apart, with its source and time.
- **What this costs in tokens:** nothing. No agent sees these numbers.

## The calculator of the owner, as a regression
In 4.4.0 a team was asked for `calculadora.py` and its test. It used **24,601 new and 86,907 cached tokens** in repeated rounds, because nobody could run the test. Since 4.6.0 the engine runs it. `tests/test_v469.py` plays the same task with stand-ins for the agents and real files and tests: **three answers (plan, build, review), one round**. This proves the number of answers, **not** the number of real tokens. Only a run with real accounts can, see step 5j of [TESTES_REAIS.md](TESTES_REAIS.md). No saving in percent is claimed.

## Checked
- `tests/test_v469.py`: rows without text, no double count, deletion of a conversation and of the history, export, a damaged line, phases of a team, the limit of a task.
- `tests/test_v410.py`: limits for the texts and tools of the Studio, pages without a loss, sums over several calls, stopping at a limit, use per project. If the size test fails, the text or tool needs a reason here first.
- `tests/test_v491.py`: what a second round gets, that the approval covers all files, and each case of doubt.
- `tests/test_v641.py`: what is a look and what is not, the place of each row, no call for a local answer, one call without tools for only the notes.
- `scripts/measure-context.py` with both real programs: the tables above.
- **Not checked:** quality and real tokens with an account before and after. The owner can compare with step 5d of [TESTES_REAIS.md](TESTES_REAIS.md).

## The plan of a mod in the task of a team (after 5.1.0)
A team that carries out a plan of the workshop reads the plan once, inside its task: behaviour, limits, settings, tests and open questions, at most 2,500 characters for the example of `tests/test_v643.py` and usually about 1,500. The parts for the person (tools, files, how to undo) are not sent. The rules that write the plan use no agent.

## The quick map and evidence packets (31/12/2026)
- **The job type `map` adds no tool.** Its functions enter the index that `search`, `show` and `neighbors` already read. The description of `job_submit` got 85 characters, only in projects that allow jobs. **Reason:** the name alone does not say that it takes seconds and that `decompile` is the one that writes code.
- **Choosing functions and going deeper add no tool** either. They are two parameters of `job_submit`, whose descriptions got about 150 characters more, only in projects that allow jobs. **Reason:** without them an agent cannot know that Ghidra can read a few functions of a program that is too large for a whole analysis. `show` of a function names the other tool only when the two differ.
- **Evidence packets are not offered.** A packet brings no more of what a question needs than `search` and `show` do with the same bytes, and an average one is over the limit of the balanced profile: [BENCHMARK.md](BENCHMARK.md), section 14. No model took part in that measurement.

## Packages of games as jobs (31/12/2026)
**No new tool.** `job_submit` got two job types, `package-study` and `package-change`, and its description grew by 225 characters, only in projects that allow jobs. **Reason:** without them an agent can only ask the person to run a command, and without the names of the parameters it cannot say which file goes where. The answer stays small: the job writes `study.json`, and the tool `log` shows the sums and the last rows in place of the whole list, up to the lines that the agent asks for.

**`package-graphics`** (later the same day) is a third job type, with about 170 characters more in the same description. **Reason:** without it an agent has to list a package, take each texture out, choose a method and write every path into `put`; now it sends one sentence, and the plan, the choice of methods and the checks cost it nothing. The answer has 13 short lines and the reasons for what is not possible. No model took part in a measurement of this. Its `put` (also 31/12/2026) added about 60 characters: with it one job makes one package out of a changed model and larger textures, where before the second job had to start from the result of the first.

**Containers of Unreal 5** (01/01/2027) added about 20 characters: a `.utoc` is used together with its `.ucas`. **Reason:** without these words an agent sends the one file alone, is refused, and has to ask the person for a second copy. In the same way `state` now names the other files to take (`take_too`).

Who allows it: the owner allows each type for each project, and the agent sees no other. A change only makes a new package and its receipt in the folder of the job. The imported one is not touched, and putting the result into a game stays a step of the person.

## The way in the game (01/01/2027)
**No new tool, and no longer description.** `state` with a wish adds `in_the_game`, at most 900 characters in the test, only in a project with one linked game and only for a wish about textures, models, movements or pictures. It names the package that holds them, a few paths, and the one job to ask for. **Reason:** without it an agent searches the index of the game, asks for copies of packages to see what lies in them, and may pick one that holds none; a copy can have gigabytes. Only the lists of the packages are read, for at most five seconds. No model took part in a measurement of this.

**What came out (01/01/2027).** `jobs` with the id of a finished job on a package adds `outcome`, less than 1,500 characters in the test: what was found, how much is ready, what was not possible and why, and how the person installs it. **Reason:** a test in which an agent leads a whole case by its tools alone ended with names of files. It could not say whether anything had worked, and no tool reads those files. Nothing is added to the descriptions.

**Texture folders (01/01/2027).** **No new tool, and no longer description.** `state` with a wish about textures adds `texture_folders`: for at most three folders, counts by kind of object, how many are open, scale, model and number of rules, under 400 characters each in the test, without a path. **Reason:** without it an agent would propose one setting for everything, or ask the person what the folder holds. Packs stay commands of the person ([TEXTURE_PACKS.md](TEXTURE_PACKS.md)).

**Textures (01/01/2027): one new tool, `textures`, about 1,300 characters.** It is listed only in a project with a folder of textures, so nobody else pays for it. **Reason:** an agent often knows what `chr/c1004` means in a game, and the engine does not; before, it could only see a number of open textures. One answer groups them by folder with each digit as `#`, under 500 characters for the folder in the test, and one call answers for hundreds of files. What it says is a hint with its name on it, and its plan changes nothing until the person takes it. No model took part in a measurement of this.

## Depths, versions and the memory of the engine
No new tool. The description of `job_submit` grew by about 230 characters: the four depths and `since`. The reason: one word replaces a choice of job and settings that the agent would have to read about, and `since` keeps it from asking for a whole second analysis. `job_submit` answers `known` without a job when the program was read whole by the same tool already. What else it adds, and only when there is something: the expected seconds and memory, and at most three facts of the memory. `state` tells for at most five programs how far each one was read; with a wish it adds at most three facts. `show` adds one line when an older version has the same function, so its notes and code need not be worked out again.

### Measured: the same questions with the memory and without
`scripts/measure-memory.py OLD NEW` asks the real tools of the MCP server by fixed rules, without a model, and counts calls and bytes of the answers. Measured on 2026-12-31 with two versions of lz4 (`benchmarks/results/memory-1.json`):

| Question | Without | With the memory |
| --- | --- | --- |
| Read a program that was read already | 2 calls, 697 bytes, and the whole analysis again | 1 call, 333 bytes, no analysis |
| Which findings about 30 functions are still right in a new version | 60 calls, 196,319 bytes | 50 calls, 95,738 bytes (−51%); 20 of the 30 were the same |

What this does not say: it is one pair of programs, and the gain depends on how much changed. The script tells the agent without the memory for nothing which function is which, so that side is too cheap. Nearly all bytes that are left are the code of the 10 changed functions, read in both versions. `show` with `since` answers those with the changed lines alone; that was not counted here. How well a model works with either was not measured.

**Texture work (02/01/2027): one new tool, `texture_work`, about 1,350 characters.** It is listed only where the owner allowed `--work` and a folder of textures exists; nobody else pays for it. **Reason:** the owner wants agents to lead a whole project without the window. Before, an agent could queue a job but could not start, pause or check one, and had to ask the person for each step. Six actions in one tool cost less than six tools. The instructions of the server became shorter at the same time, 350 characters. No model took part in a measurement of this.
