# Qubitz Documentation And User Guide

## Purpose

Qubitz is a WSL2 AI coding agent built around local GGUF inference, with [model launchers](qubitz_variants_list.md) for different VRAM budgets. Shared GUI, CLI, retrieval, MCP/tool, editing, and verification code lives in `runtime/`; each launcher keeps its model-specific settings and an isolated runtime namespace.

The [GLM-5.3-Flash IQ4 launcher](AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ4_XS.md)
targets the 72 GB VRAM+ tier using visible compatible GPUs plus system-RAM overflow and
can acquire/build its pinned isolated backend online when missing. Compatible
cached artifacts are reused, and offline or unsupported-stack failures remain
explicit. Weights are not shipped in Git.

The public Qwen3.8-Flash-Next options are [UD-IQ4_XS](AI_Agent_Qubitz_Qwen3.8-Flash-Next-125B-A6B-IQ4.md)
and [UD-Q4_K_XL](AI_Agent_Qubitz_Qwen3.8-Flash-Next-125B-A6B-Q4_K_XL.md).

New standard-picker options include [Agents-A1 Q8_0](AI_Agent_Qubitz_Agents-A1-Q8_0.md),
[NousCoder-14B Q8_0](AI_Agent_Qubitz_NousCoder-14B-Q8_0.md),
[Gemma 4 26B-A4B IT Q8_0](AI_Agent_Qubitz_Gemma-4-26B-A4B-IT-Q8_0.md), and
[Laguna-S-2.1 IQ4_XS](AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-IQ4_XS.md).
They use pinned stock llama.cpp with GPU-first fitting and a physical-RAM
check. Model-free checks do not establish live fit, performance, or output
quality. The Gemma variant's separate MTP assistant is not yet enabled.

The project supports private local inference without requiring an API, cloud account, subscription, or paid hosted inference service. Optional online research and configured MCP providers are available when enabled and relevant to the task. Windows-hosted and WSL-hosted workspaces are supported through the existing WSL-to-Windows execution paths.

## Current Structure

- `AI Agent Qubitz.py`: normal Tk GUI launcher; loads only the selected variant.
- `variants/AI_Agent_Qubitz_*.py`: model launchers; private and local comparison launchers are not shipped.
- `runtime/`: required shared runtime source and loader; local development/export tools are not shipped.
- `documentation/`: public model/context catalog and user-facing model guides.
- `HARNESS.enc`: runtime harness artifact loaded by variants.
- `runtime/policy_bundle.json` and `_policy_runtime` binaries: version-bound native harness loader; no user key file is required.
- `.cache/`: project-local model, llama.cpp, and retrieval caches.
- `backup/`: local project backups and recovery copies; not shipped.

For a conservative user runtime bundle, retain the normal root launcher (unless launching
one selected variant directly), the selected public launcher, the complete
`runtime/` package including its `.py.in` source, native loader binaries and bundle manifest,
and `HARNESS.enc`. Use a CPython 3.12 x86-64 environment and applicable dependencies. Users do not
need a harness key, Cython, or a compiler for the policy loader. GLM native backend
preparation acquires its separate compiler toolchain when needed. Plaintext `HARNESS.txt`, the authoring key and
private native build sources are not shipped. Model weights, downloaded runtimes,
and caches are not shipped in Git. Keep the published runtime package together.

## Environment

- Primary runtime: WSL2 project environment `.venv/bin/python`.
- Default Python target: Python 3.12.
- All tiers select the compatible GPUs visible to the backend, respecting explicit
  restrictions and per-device headroom. The 12 GB profiles divide one 12 GiB
  fitting budget across the selected devices, not 12 GiB per card. Tiers do not
  prescribe a fixed card count. CPU offload still needs sufficient system RAM.
- Smaller VRAM profiles are available for compact models. A configured context limit is not a guarantee that every model or workload fits in memory.
- GPU generation uses the project-managed llama.cpp GGUF runtime. Default
  semantic retrieval uses a separate CPU embedding and reranking pair.
- GPU selection, context limits, and runtime flags vary by model. More GPUs can increase available memory but do not guarantee higher throughput.

## Dependencies

`requirements.txt` lists the pinned CUDA/ML, retrieval, MCP, and document dependencies. Developer test and lint tooling is not required for normal use.

Package installation targets the active workspace environment and follows the harness approval and compatibility rules. A package requested for a specific workspace is not implicitly treated as a request to install every entry in a repository requirements file.

## Runtime

Keep the selected launcher, complete `runtime/` package, encrypted harness,
and matching native runtime files from the same release together. Model weights
and downloaded runtime caches are stored locally and are not included in Git.

Launch from the project root with the project interpreter:

```text
.venv/bin/python "AI Agent Qubitz.py"
.venv/bin/python "AI Agent Qubitz.py" --list-variants
.venv/bin/python "AI Agent Qubitz.py" --variant AI_Agent_Qubitz_Qwen3.8-Flash-Next-125B-A6B-IQ4.py
.venv/bin/python variants/AI_Agent_Qubitz_GLM_4.7_Flash-30B-A3B-Q4.py --help
```

The root launcher opens a chooser with no variant selected. Selecting a row starts that variant immediately. Pass `--variant` to skip the chooser or to use the CLI or MCP server. Without `--workspace`, the root launcher uses the project root; an explicit workspace is forwarded unchanged. In-app variant switching stops the current owned runtime before replacing the process with the selected launcher.

On WSL, Qubitz makes one maximize request four seconds after the window appears.
Input or minimizing the window cancels the request. To disable it for one launch,
run `QUBITZ_START_MAXIMIZED=0 .venv/bin/python "AI Agent Qubitz.py"` in WSL.

Qubitz adds persistent workspace memory to `.memory/MEMORY.md` across sessions.
On startup it can import missing entries from older dated memory files.
It does not create new dated memory files or automatically delete old ones.

The startup chooser and the in-app Variant picker scan this installation's local
model cache in the background. White rows have the expected GGUF file set; gray
means missing, incomplete, or unverified. Gray rows remain selectable. The
in-app picker supports scrolling and keyboard navigation. Opening either picker
does not download weights. Starting a selected variant can
download missing model files when online, after checking their metadata and
available storage. Depending on the variant, managed files with an unexpected
size or invalid header are moved aside or rejected without changing the file.
An explicitly configured model path is not automatically replaced. Cache
indicators do not establish full file integrity or hardware fit.

## Decoding and Session Controls

`DynamicCtx` is On by default. Larger variant windows start at no more than
131,072 tokens unless the request already needs more, and can grow up to the
configured variant limit when the owned backend can fit the request. Eligible
short file-creation requests can start at 32,768 tokens or the configured
ceiling if lower. Set it
to Off, or pass `--no-dynamic-context` when launching a variant, to request the
configured window directly. Neither mode guarantees that the full window fits.

**N-gram** is on by default. A compatible llama.cpp backend proposes repeated
token sequences, then verifies them before returning them. This can speed up
repeated code or text; it does not guarantee faster tasks or better answers.
N-gram is independent of **MTP** and can run alongside it when the selected
backend supports both. If support is not confirmed, Qubitz keeps the existing
decoding settings. Changing the selection applies on the next compatible owned
server launch, after any existing owned backend is stopped. An external backend
is not reconfigured.

**MTP** is On by default for these Qubitz-owned launches. Qwen3.8-Flash-Next
prefers a cached Shared Q8 head, then cached Shared Q4. If neither is cached,
the next online launch prepares the pinned Shared Q8 head. GLM-5.3-Flash IQ3
and IQ4 use their embedded head, with no separate download.
[DeepSeek V4 Flash 0731 IQ4](AI_Agent_Qubitz_DeepSeek-V4-Flash-0731-IQ4.md)
uses its separate pinned Q8_0 DSpark draft.
[Qwen4-35B](AI_Agent_Qubitz_Qwen4-35B-A3B-Q8_0.md) uses a separate pinned Q8_0
head; it defaults Off offline if that head is not cached. Turn MTP Off to
disable the draft. These settings do not guarantee faster end-to-end tasks.

**LServer** starts the selected cached model's local backend without sending a
prompt. Wait for readiness before opening its localhost page. **CompactCtx**
shortens older assistant replies in the prompt for eligible new requests; it
does not edit the transcript, recent turns, or workspace memory.

## Repository Retrieval

When a request identifies an exact workspace path, Qubitz can read it without a
repository-wide index. Requests that need broader context use bounded retrieval.
Reads past the end of a file report its last line instead of returning a
nonexistent range.
For semantic ranking, Qubitz defaults to
[Qwen3-Embedding-0.6B Q8](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/blob/370f27d7550e0def9b39c1f16d3fbaa13aa67728/Qwen3-Embedding-0.6B-Q8_0.gguf)
and [Qwen3-Reranker-0.6B Q8](https://huggingface.co/ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF/blob/a02f48bb4f057028298c21fa033da2b30d7742d5/qwen3-reranker-0.6b-q8_0.gguf).
They run in an isolated CPU worker using exact vector search, not CUDA
FAISS/cuVS. The reranker scores only the bounded candidate shortlist. The first
online semantic lookup downloads missing pinned weights and, if needed, a
project-local CPU backend. With Offline selected or setup unavailable, Qubitz
can still use cached assets or return bounded lexical results. Exact-path
lookups do not need the pair. A limited search is not exhaustive.

To select an already cached BGE model instead, pass
`--embed-model BAAI/bge-code-v1` when launching a variant. This defaults to
CPU and never downloads BGE files automatically.

## Run a Project Workflow

When you ask Qubitz to use the active project's own workflow, it looks for
supported commands in declarations such as `package.json`, documented usage,
or `.qubitz/workflows.json`. This check does not run scripts or index the whole
workspace. If there is no match, name the entrypoint or provide the documented
command. If there are several matches, choose the one you want to inspect.

Review the proposed command and working directory, then use the displayed
`Run workflow <name>` confirmation. Missing declared prerequisites, a changed
entrypoint, or an access or network restriction can block the run. Discovery
supports direct script commands, not arbitrary shell pipelines or package hooks.
Qubitz does not retry an uncertain execution automatically. An exit code and
observed output are evidence of execution, not proof of the requested result.

`DraftPanel`, beside the token-rate controls, is off by default. Enable it to
see provisional file changes. Expand a truncated preview to see the retained
draft; very large drafts can still hit a capture limit. A draft is not a write
receipt or a test result.

The public package is the normal-user runtime, not the maintenance checkout.
Keep the shipped runtime package together with the encrypted policy bundle.

Documentation is stored in this directory. Commands and code paths in these documents are relative to the project root, not the documentation directory. See the [variant catalog](qubitz_variants_list.md) and [context values](num_ctx_values.md).

## Open Links in Your Browser

With full access and online mode, ask Qubitz to open links from a supported
text file, for example `Open all URLs from notes/links.md in a browser window`.
Use an exact workspace-relative path (quote it if it contains spaces). This
does not load a model. Qubitz sends up to 64 distinct HTTP or HTTPS links to
Firefox, Chrome, Edge, or a supported default browser. If the file contains
more links, it sends none rather than opening a partial batch.

A successful handoff means Qubitz sent a launch request to the browser, not that
tabs were observed or pages loaded. An uncertain handoff is not retried
automatically. Check the browser before asking to resend the links.

## Review Changes and Progress

When Qubitz asks whether to replace an existing named file, a standalone `yes`
confirms only that pending file. Qubitz rechecks the file before continuing and
uses a snapshot-based patch instead of searching the repository. If the file or
workspace changed, ask for the replacement again.

For an edit such as `change the file you just created`, Qubitz can resolve one
verified prior artifact or one file it verified in the immediately preceding
inspection in the same workspace session. It checks the current file before
editing, and asks for a path if the reference is missing or ambiguous. Name the
file explicitly when more than one file could match.

Large files may be drafted in parts. The staged draft is not the destination
file, and the destination is not written until the complete draft passes its
applicable checks. A follow-up about a previously verified source can use the
existing evidence; ask for a fresh check if you need current information.

Saving a file and testing its behavior are different. Read both the completion
and behavior status before relying on generated code. A draft, reasoning text,
or an unavailable diagnostic does not count as a passed test. For supported
Python edits, Qubitz can check bounded numeric cases against the saved revision
without running the module. These checks cover only the stated cases. Steering takes
effect at a generation boundary, not the instant you send it.

The live `tok/s` display measures decoding, not total task speed. `-- tok/s`
means a rate is not available yet. The displayed generation elapsed time is
measured on the client and is distinct from the backend's decode timing. The
final rate is labeled with its timing basis: when backend timing is available,
the summary reports an average and, with enough samples, a typical rate based on
a token-weighted median. Backend decode rates exclude model startup, prompt
processing, retrieval, and tools.

## Conversations

The application stores conversation history locally. It may contain prompts,
reasoning, code, and tool output; review it before sharing. The reasoning view
is informational and does not by itself indicate that code was executed or
verified.

New text transcripts use local-time `[HH:MM] Role:` headers and retain the full
emitted reasoning even when the live view shows only a 12,000-character tail.
The adjacent `.events.jsonl` preserves precise timestamps and event order.
Existing transcripts are not rewritten.
