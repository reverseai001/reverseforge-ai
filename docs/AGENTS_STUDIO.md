# Claude Code, Codex and Antigravity inside the Studio

The Studio starts the programs that Anthropic, OpenAI and Google publish, with the sign-in that they already have. `reverseforge/agents.py` is this layer. It extends [AGENT_WORKSPACE_PLAN.md](AGENT_WORKSPACE_PLAN.md). Sources were read on 2026-12-28 and, for Antigravity, on 2026-12-29.

## Decisions
| Question | Decision | Why |
|---|---|---|
| Claude | The installed, unchanged `claude` program with `-p` and JSON lines | Third parties may not offer a Claude.ai sign-in or handle its tokens, but a person may sign in to the unchanged program ([legal](https://code.claude.com/docs/en/legal-and-compliance), [headless](https://code.claude.com/docs/en/headless)) |
| Codex | The installed `codex app-server` | It is the documented interface for own windows ([app server](https://learn.chatgpt.com/docs/app-server)) |
| Antigravity | The installed `agy acp` (Agent Client Protocol, `reverseforge/antigravity.py`) | The [terms](https://antigravity.google/terms) allow the unchanged program behind the window of another program, and forbid the use of its sign-in inside of other software |
| Cost | Only a subscription sign-in is accepted. Keys, tokens and provider settings in the environment are not passed on | An API key in the environment would win over the subscription and cost money for each use |
| Sign-in | The provider's program opens the provider's page. We never read, store or pass on a password, token or e-mail address | |
| More accounts | One folder of settings per account (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`). The person changes the account by hand. Of Antigravity, one account only: its terms forbid to pool accounts, and where it keeps its sign-in is not documented | No change by itself, also not at a limit |
| Working folder | One folder per conversation inside the private project, never the project folder itself | An agent cannot overwrite inputs, records or results |

**Terms.** OpenAI says that sign-in through the app server has never been permitted for commercial or hosted services ([README](https://github.com/openai/codex/blob/main/codex-rs/app-server/README.md)). This integration is for the owner's own use on the owner's own computer. Before the Studio is given to others as a product, both terms need a new look.

## What an agent may do
| Mode | Files in the working folder | Commands |
|---|---|---|
| `chat` | none | none |
| `assisted` | each change is asked, with the text before and after; "yes to all" holds until the turn ends | off by default; if on, each one is asked |
| `autonomous` | changes without a question. One outside of the folder is refused by Claude Code itself; from Codex it is always asked | off by default; if on, Claude Code asks for each one, Codex for each one that must leave its sandbox |

- The Studio gives every yes itself. The mode `acceptEdits` of Claude Code is not used: a test with the real program showed that it also runs some commands without a question.
- No answer means no. A question closes after one hour, or when the turn ends.
- Limits of time and steps end a turn. Stopping also ends every program that the agent started.
- Jobs: only through our MCP server ([MCP.md](MCP.md)), for one project, with the types that the owner allowed. It never uses the cloud, so `LOCAL`, `CLOUD` and `HYBRID` keep their meaning.
- Claude Code starts without the settings, plugins, hooks and other MCP servers of the person (`--restricted`, `--strict-mcp-config`). Codex refuses a working folder that holds `.codex`.

**Limits of this protection**
- Everything that an agent reads goes to its provider. The Studio asks once for each project and provider.
- Codex with commands can read other files of this computer inside its sandbox. Claude Code runs an approved command with the rights of the person. Leave commands off if this is not acceptable.
- A question holds everything that a yes allows: the whole command, every line of a change, every file with its new place, and every option without a place of its own. More than 200,000 characters or 5,000 lines is refused, and the agent is told to work in smaller steps. What cannot be shown is refused too. Characters that a window hides are written out. Only the list of what happened may be cut, and it says by how much.
- If the disk is full, the answer stops and says so. What could not be saved stays in the window. It is saved before your next message or when the window closes; if there is still no room then, that part is lost.
- The end of an answer is told only when the program and everything that it started have ended, also if the program ended by itself. Windows uses a job object for this, Linux the process group: there, a helper that moves to a group of its own is not found, and an engine that is killed does not end the agent. If Windows itself refuses a call for the job, the answer ends with an error and the end of all helpers is not confirmed. A sign-in is left out, because it may open your browser. A program that does not react to a stop is forced to end after some seconds.
- After a stop there is no yes any more. A wrong answer does not use up a question.
- Codex asks for a tool of our server without saying what it gets ([source](https://github.com/openai/codex/blob/main/codex-rs/core/src/mcp_tool_call.rs)). It is taken from the call that Codex announces just before; if that is not clear, the answer is no. A job that needs no question is the same for both programs, and nothing else is.
- Text from an analyzed file can contain instructions for an agent. That is why changes and commands are asked.

## Antigravity
What was seen with the real program 1.6.5, without an account and with a local stand-in for the model (`scripts/verify-antigravity.py`):
- **With its usual settings it changed files without a question, also outside of the working folder.** So the Studio gives it a folder of settings of its own (`--gemini-dir`, in `agents/antigravity`): each change and command is asked, nothing outside of the working folder is allowed, and extra credits are off. The settings of the person in `~/.gemini` were not used then.
- The tools of a conversation come from an [agent file](https://antigravity.google/docs/custom-agents/): none in `chat`, only reading for a reviewer, no commands while they are off. It has no search of its own here; the search of the Studio can be asked for as with the others.
- A folder `.agents`, `.agent`, `_agents` or `_agent` in the working folder, or in the repository around it, started programs without a question. An answer is refused while one is there, and nobody can agree to a change inside of one.
- A yes is always for one time. The answers "always" of the program are not used.
- An error of the service comes as text of a normal answer. The Studio takes an answer without any call of the model as failed, or as the limit if the text names it. At a limit the program tries again by itself without a word; the time limit of the conversation ends that.
- The model and the effort are given for each message, because the program forgets them when a conversation goes on.
- **Limits of the plan are unknown here.** The interface tells no numbers, and its own `agy usage` is not read, because its form with a real account was never seen. The page of the [plans](https://antigravity.google/docs/plans/) is linked.
- Google says that what is sent with a personal account may be used to improve its products. The window says so before the first yes for a project.
- **Gemini CLI** was looked at and not added. Since 18 June 2026 it serves no personal account; it goes on for companies with Gemini Code Assist Standard or Enterprise, and with paid keys ([Google](https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/), [page of the change](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals)). For a personal subscription, Antigravity is the official way.

## Usage of the subscription
| Program | Source | What it gives |
|---|---|---|
| Codex | `account/rateLimits/read` | used percent, length of each window, time of the reset |
| Claude Code | `rate_limit_event` during a turn ([types](https://code.claude.com/docs/en/agent-sdk/typescript)) | the window that the event is about; a percentage only if the event has one |

There is no documented question for the five-hour and weekly numbers of Claude outside of its own window. So the Studio shows the last one it was told, with its time, and a link to the usage page of the provider. Nothing is estimated from tokens, and no private address is used.

The numbers belong to who was signed in when they were told. They are kept with a keyed hash of the account name, not with the name, and are not shown for anybody else. If the program does not tell who is signed in, nothing is kept: then only a direct question to Codex shows numbers. An answer that comes after a sign-in or sign-out is thrown away. Each change also leaves a new mark on the disk, so another window of the Studio notices it: its engine at the next question, its open page within a few seconds. Signing in or out removes them. If the person is changed in a terminal, the Studio notices it within a minute, or at the next answer. A limit counts for its own window, and only until that window starts again.

The page **Contas de IA** shows both, with the source, the time of each number and the time until the reset. A window whose reset has passed is marked and its old number is not shown. From 75% and 90% on, the color and a label change. At a limit the answer stops; the conversation goes on after the reset.

## Tokens
Each conversation has a context profile and, if the person wants, a limit of new tokens for one answer. Below each answer the window shows what the program reported. What is sent, measured, and what the numbers do not say: [TOKENS.md](TOKENS.md).

## Accounts
- The first two are the sign-ins that the installed programs already have. Signing out there also signs out the program outside of the Studio.
- More accounts get a folder of their own in `ReverseForge/agents/`. Taking one from the list keeps its folder, with the sign-in; sign out first to end it.
- Only the person changes the account, for a new conversation. There is no change at a limit. More accounts are for people who really have more, such as a private one and one from work. They are not a way around the limits of a provider.
- An account does not change during an answer. Signing in, signing out and taking an account from the list need it for themselves, and an answer needs it to stay, also between two windows of the Studio. Whoever comes second is refused. An answer gives the account back only when its program has ended. Signing out ends a sign-in that still waits. A program that is used in a terminal does not take part in this.

## Conversations
`reverseforge/chats.py` keeps them; the page **Chat com IA** shows them.
- `private/agents/C-…/` in the project holds the title, the settings and everything that was said and done. Lines are only added. `runs/agents/C-…/` is the working folder. Google Drive is not used.
- Conversations can be renamed, archived, restored, searched (title and what was said, without regard to accents), filtered by account, agent and state, and handled together.
- **Deleting** needs a list and a yes. It takes the history and the copies of attached files of this conversation. Files of the project, results, accepted notes, sign-ins and files that the agent wrote stay; the window tells the folder of the last. It is refused while an answer runs in any window and while a task of a team that has not ended uses the conversation. If a file is open in another program, the next removal finishes it.
- Deleting here deletes nothing at the maker of the agent, and not the own history that Claude Code or Codex may keep on this computer. The window says so before.
- Every account can be renamed, the two main ones too. Only the shown name changes. Names of the main accounts are in `agents/names.json` of the home of the Studio, so they survive a restart and an update, and an older Studio still reads its list.
- Before the first message, the person allows this project to be sent to this provider. The permission can be taken back at any time, also during an answer: every answer of this provider in this project stops at once, without a polite end, and no question can be answered with yes any more. Another window notices it within about a second. The page says that the answers have ended only if every program of this provider in the project, in any window, has ended. If that takes more than ten seconds, it says how many are still open. A later permission is a new one: it does not revive an answer that began under the older one. What was sent before cannot be undone, and the page says so.
- Attached pictures are shown to the agent (large ones and DDS, TGA, BMP as a smaller PNG). Text is copied to a new folder in `attachments/` for each message. The agent can write there, so a copy is never used twice, and each one is made from bytes with the recorded SHA-256. A file that changed since then is refused. The turn is reserved first, so a refused message changes nothing. Of other files it learns only the name and the size.
- "Dados do projeto" lets the agent ask for files, jobs, results, logs and workers of this project, "Consultar o motor" for the index of its analyzed programs. Both only read, through [MCP](MCP.md). A permission to send that was given before 3.6 did not name this data, so it is asked again once; without a yes, take the mark away and go on as before. The permission lies in the conversation, so other MCP clients get nothing from it.
- The first message of a conversation starts with a short text between `<reverseforge>` tags: name of the project, where to write, that text in files is data, and to say what was not tested. It is in `chats._start`.
- Jobs: the person marks the types that this conversation may queue. Each one is asked, or not in the mode `autonomous` if the person wants that. They run only on this computer.
- A conversation stays with its account. Closing the window stops the answer; the text so far is kept, and the next message goes on.
- Up to three conversations can run at once. One conversation cannot run in two windows.

### Conversations of no project
**Sem projeto** on the page Chat opens conversations that belong to no project. They live in `general` inside the folder of the Studio (`REVERSEFORGE_HOME`), which is a normal private project folder that never appears in the list of projects. The same permissions, modes, limits, counts and yes for each provider hold; the yes of a project does not count here. The engine takes the name `general` only in the methods of conversations, in `files.list`, `files.import` and `places.open`, and always turns off the index of programs and the queue. The tools of the agent see only this folder.

**Limits:** the backup of a project does not hold these conversations, and one cannot be moved into a project. An approved command still runs with the rights of the person, and Codex with commands can read other files of this computer, as said above.

## Installing the programs
Nothing is installed by the Studio. The owner decides, after reading the source:
- Claude Code: https://code.claude.com/docs/en/setup
- Codex: https://github.com/openai/codex
- Antigravity: https://antigravity.google/docs/install/ (it updates itself in the background)

## Checked
- **Stand-ins** for both programs, written from the documentation and the published schema: `tests/test_v310.py`, on Linux and Windows.
- **The real Claude Code 2.1.358 on Linux**, with a stand-in for its service on the same computer: text in parts, a second message, questions before a change, a command and anything outside of the folder. Run `python studio/tests/real-claude.py`.
- **The page** with the real engine and the stand-ins: `studio/tests/ui.test.js`, `tests/test_v311.py`.
- **For the real programs** there is `scripts/agents-pilot.py`, and the order of all real tests is in [TESTES_REAIS.md](TESTES_REAIS.md) (Portuguese).
- **The real Antigravity 1.6.5**, driven by the code of the Studio, with a local stand-in for the model: 20 checks in `scripts/verify-antigravity.py`, passed on Linux. The hosted check `agent-setup` repeats them on Windows after a real installation; its result is in [STATUS.md](STATUS.md) once it ran. The stand-in of the program is in `tests/test_v520.py`.
- **Not tested:** a real sign-in, the real models of Google and their limits, a real subscription and its limits, the real Codex, the real Claude Code on Windows.
