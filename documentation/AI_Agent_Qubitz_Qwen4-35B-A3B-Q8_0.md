# Qwen4-35B-A3B-Q8_0

Select `AI_Agent_Qubitz_Qwen4-35B-A3B-Q8_0.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/85a51187d937d87d799be9a10fa30732ee31432c/Q8_0)
- [Upstream model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- Files: `Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf`, `Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf`.
- Configured context: `1048576` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

This sharded Q8_0 launcher's MTP toggle is off by default. Selecting On uses the embedded head on a fresh owned backend; no separate draft download is needed. The full context may require CPU offload. Compare with [BF16](AI_Agent_Qubitz_Qwen4-35B-A3B-BF16.md) only after measuring actual fit.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
