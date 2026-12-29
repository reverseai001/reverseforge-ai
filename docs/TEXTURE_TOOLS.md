# Other texture tools: what can be automated
Study for issue 72, 29 December 2026. The rule: the own core does the work (Lanczos, Spandrel with Real-ESRGAN, own DDS writer), and another tool is optional, chosen by the person and never installed by itself. A tool gets an adapter only after a proof that it runs without its window.

| Tool | Runs without a window? | Proof | What it would add | Decision |
| --- | --- | --- | --- | --- |
| **texconv** (DirectXTex) | Yes, it is a command | Real, in the hosted Windows run: `scripts/verify-dds.py --need-texconv` reads our DDS files with it | A second opinion on DDS files | In use since 3.x, Windows only, optional |
| **Blender** | Yes | Real, here on Linux without a display: module `bpy` 5.2.6 LTS, the PyPI build of Blender. A plane with a color texture and a normal map was drawn by the CPU, 256×256 with 16 samples, in 0.93 s. A `.blend` file with a script inside did **not** run it while automatic scripts were off, and did run it when they were on | A look at color, normal and roughness together on a material, before a game is opened | Best candidate for a first adapter. Its own process, own script, automatic scripts off, no `.blend` file from elsewhere |
| **chaiNNer** | Said by its notes: `chainner run`, with other inputs for a chain, since [0.17](https://newreleases.io/project/github/chaiNNer-org/chaiNNer/release/v0.17.0) | None. Not installed, not run | Chains that a person already has | Wait. Only for a chain of the person, after a proof with a pinned version |
| **ComfyUI** | Said by its documents: a [local server](https://docs.comfy.org/development/comfyui-server/api-examples.md) that takes a workflow in its [API format](https://docs.comfy.org/development/api-development/workflow-api-format.md) | None. Not installed, not run | New images, which is another purpose than a faithful texture | Wait. A server with its own models and extensions is the heaviest part and must stay apart from the project |

## What an adapter must do
- Find the program that the person has, say its version and license, and prove it with a small file of our own (`reverseforge/registry.py` already does this for JADX, ILSpy and the C# compiler).
- Run as a job, with the limits, the pause and the receipt of the others. Inputs are copies, and results go to the folder of the job.
- Take only a chain, workflow or script that comes with the ReverseForge or that the person chose for this. Such files are programs: a file found in a mod, an archive or on a page is never run.
- Say it when the tool is missing. No other tool or device takes its place in silence.

## Not known
- The licenses: PyPI states GPL-3.0 for `bpy`. Those of chaiNNer and ComfyUI were not read from their own files here. None of the three is part of the ReverseForge or of its installer.
- `bpy` from PyPI needs 977 MB on disk here and exactly Python 3.13; an installed Blender on Windows was not tried, and neither was a GPU.
- Whether chaiNNer and ComfyUI work with the pinned PyTorch of the worker. They bring their own, so they would not share it.
