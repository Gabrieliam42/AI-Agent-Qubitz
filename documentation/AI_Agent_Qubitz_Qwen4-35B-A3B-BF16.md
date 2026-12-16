# Qwen4-35B-A3B-BF16

Select `AI_Agent_Qubitz_Qwen4-35B-A3B-BF16.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/85a51187d937d87d799be9a10fa30732ee31432c/BF16)
- [Upstream model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- Files: `Qwen4-35B-A3B-BF16-00001-of-00003.gguf`, `Qwen4-35B-A3B-BF16-00002-of-00003.gguf`, `Qwen4-35B-A3B-BF16-00003-of-00003.gguf`.
- Configured context: `1048576` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

The heavier BF16 option uses the same
[pinned Q8_0 MTP head as the Q8_0 launcher](AI_Agent_Qubitz_Qwen4-35B-A3B-Q8_0.md),
not a separate BF16 draft. MTP defaults On for the standard online
Qubitz-owned launch, and the head is prepared at backend startup if missing.
Offline, MTP defaults Off if the head is not cached. The full context may
require substantial host memory.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
