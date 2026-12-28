# Questions from agents through MCP

`mcp-serve` lets an agent such as Claude Code or Codex ask narrow questions about the [knowledge index](KNOWLEDGE.md) of a project. It only reads. It starts no program, takes no path and opens no port: the client starts it and speaks on standard input and output.

1. Allow one project. Nothing is allowed before that:
```bash
$rf mcp-allow PROJECT_FOLDER --authorized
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

- The permission is in `ReverseForge/mcp.json` in the home folder, or below `REVERSEFORGE_HOME`, not in the project. A project cannot allow itself. A folder that now holds another project is not served.
- Unknown arguments are refused. An answer has at most 48 KB.
- Text from an analyzed program can contain instructions for an agent. The server says that such text is data, but this cannot stop every agent. Use a client that asks before it changes anything.
- Protocol revisions 2026-07-28, 2025-11-25 and 2025-06-18. `scripts/verify-mcp.py` checks the server with the official Python client 2.4.1 in both kinds of connection. The server itself needs no package.

## Why an own server
Compared by their documentation on 2026-12-28; neither was run.

| | [GhidrAssistMCP](https://github.com/symgraph/GhidrAssistMCP) 3.4.0 | [REA](https://github.com/morluto/rea) | this server |
|---|---|---|---|
| Works on | a program open in Ghidra | files, through Hopper, Ghidra, IDA or Kuna | the checked index of a project; Ghidra need not run |
| Tools | 109, 102 on by default, many of them write | a large catalog of tools | 4, only reading |
| Connection | HTTP, `localhost:8080` by default | local server, Node.js | standard input and output |
| Permission per project | not described | not described | yes |

GhidrAssistMCP fits interactive work in Ghidra better, and both know much more than this index. They stay optional tools for the owner and are not installed by ReverseForge.
