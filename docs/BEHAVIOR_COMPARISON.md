# v2.1: isolated behavior comparison

`session-behavior` compiles two imported C or C++ proposals and runs both on the same inputs. It is the only command that runs proposal code. It never runs the analyzed binary.

## Before you use it
Review both proposals first. Use a disposable VM with a snapshot, as AGENTS.md asks: containers share the host kernel, so Docker alone is not a VM. `--allow-execution` is your confirmation of both points. There is no host fallback.

```sh
docker pull gcc:14
reverseforge session-behavior runs/session gpt claude cases.json --image gcc:14 --out runs/behavior.json --authorized --allow-execution
```
```json
{"schema_version": 1,
 "cases": [{"id": "negative", "args": ["-3"], "stdin": "", "expected": {"exit": 0, "stdout": "0\n", "stderr": ""}}],
 "harness": {"path": "rf_harness.c", "content": "int main(void) { ... }"}}
```
`expected` and `harness` are optional. The harness is your own `main`, compiled with each proposal when they only contain functions.

## What isolates it
Compilation and every single run get a new container: no network, no shared memory, read-only root, no capabilities, no new privileges, default seccomp profile required, user 65534, 256 MiB, one CPU, 64 processes, no executable files in `/tmp`. The image must already be on the machine and is pinned by ID. Sources and binary are mounted read-only, and the compiled file leaves its container through stdout, so no host folder is writable from inside. Output is cut at 64 KiB and time at 10 seconds by default; the container is then removed.

## Reading the result
Each case runs twice or more (`--repeats`).

| Case | Meaning |
| --- | --- |
| match | Same exit code, stdout and stderr |
| difference | At least one of them differs |
| unstable | A proposal did not repeat its own result, for example because of time or addresses |
| inconclusive | Timeout, too much output or a runner failure |

The report is `observed_match` only when every case matches. That covers the listed inputs only. It is not proof of equivalence, and it says nothing about the analyzed program unless the expected results came from it.
