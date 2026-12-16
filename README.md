# AI Agent Qubitz

Qubitz helps you work on code with an AI model running on your own computer.
Open a workspace, ask it to explain or change code, and review what it changed
and which checks actually ran. Use the desktop app or the command line, and
choose a [GGUF model](documentation/qubitz_variants_list.md) that fits your hardware.

Qubitz runs inference locally through llama.cpp on Windows with WSL2. You don't
need a hosted AI account, API key, or subscription. Model downloads, optional
web research, and enabled MCP integrations can use the network.

See the [user guide](documentation/README.md) for setup, tool use, conversation
logs, and how to interpret verification and token-speed results.

For follow-up edits, Qubitz can reuse a verified file reference, but checks the
current file before changing it. See [how to review draft, saved, and verified work](documentation/README.md#review-changes-and-progress).

When you ask Qubitz to use a project's own workflow, it can look for a declared
command and check its prerequisites before asking you to confirm it. Finding a
workflow or seeing it exit successfully does not prove that it achieved your goal.
For links saved in a workspace file, Qubitz can send the batch to your
[desktop browser](documentation/README.md#open-links-in-your-browser)
without loading a model. It reports the handoff separately from verified tabs.

## Requirements

- Windows 11 with WSL2 and a Python 3.12 project environment. Install the
  applicable dependencies from [requirements.txt](requirements.txt) into that
  environment before launch.
- A compatible GPU, with enough VRAM (at least 12 GB) and RAM, and free disk space for the selected
  model.
- All tiers automatically select the compatible GPUs visible to their backend,
  whether one or several. The 12 GB tier shares one fitting budget across the
  selected GPUs; adding cards does not multiply that budget. Each GPU retains
  memory headroom. Larger models may still need CPU offload and sufficient RAM.
- Network access for a first run with missing model weights or llama.cpp
  runtimes. The selected variant prepares its supported missing artifacts on
  demand; offline mode requires complete local artifacts. Download success does
  not guarantee hardware fit or successful inference.

Model weights, downloaded runtimes, indexes, and other caches are stored under
the project root and are not shipped in Git.

Semantic retrieval defaults to Qwen3-Embedding-0.6B Q8 and
Qwen3-Reranker-0.6B Q8 on CPU, independent of GPU model generation. Qubitz
downloads missing retrieval assets on the first online lookup that needs them
(about 1.28 GB for both GGUF files). Exact-file requests do not need those
downloads. BGE is an optional cache-only override.

## Launch

From the project root in WSL, using the prepared environment:

```text
.venv/bin/python "AI Agent Qubitz.py"
.venv/bin/python "AI Agent Qubitz.py" --list-variants
.venv/bin/python "AI Agent Qubitz.py" --variant AI_Agent_Qubitz_Qwen3.8-Flash-Next-125B-A6B-IQ4.py
.venv/bin/python variants/AI_Agent_Qubitz_GLM_4.7_Flash-30B-A3B-Q4.py --help
```

The root launcher opens a chooser with no variant selected. Selecting a variant
starts it immediately, or you can pass `--variant` to skip the chooser. CLI and MCP
launches through the root launcher require `--variant`. An explicit
`--workspace` is forwarded unchanged; otherwise the project root is used.

On WSL, the window opens at normal size and requests maximization once after
four seconds. Interacting with the window or minimizing it cancels the request.
Set `QUBITZ_START_MAXIMIZED=0` for a normal-sized launch. If input becomes
unresponsive, note whether it happened before or after the window maximized.

The desktop header includes an independent **N-gram** selector, on by default
for compatible Qubitz-owned backends. It can speed up repeated text and can
stay on with MTP when the backend supports the combination. See
[decoding and session controls](documentation/README.md#decoding-and-session-controls).

On default local launches, Qwen3.8-Flash-Next uses Shared MTP, GLM-5.3-Flash
uses its embedded MTP head, and DeepSeek V4 Flash 0731 uses its Q8_0 DSpark
draft. Qwen4-35B uses a separate pinned Q8_0 MTP head, prepared when online or
reused from cache. Turn MTP Off in the desktop header to disable the variant's
draft.

## Models and Files

Use the [variant catalog](documentation/qubitz_variants_list.md) to choose a
model and see its memory requirements. For long prompts, check the
[configured context limits](documentation/num_ctx_values.md); a configured
limit does not guarantee the model will fit at that size on your hardware.

Keep the launcher, `variants/`, `runtime/`, and `HARNESS.enc` from the same
release together. You do not need a harness key or developer tools. This
repository ships the app and user guides, not model weights, downloaded
backends, evaluation files, or conversation history.
