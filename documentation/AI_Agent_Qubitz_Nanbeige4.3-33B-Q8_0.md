# Nanbeige4.3-33B-Q8_0

Select `AI_Agent_Qubitz_Nanbeige4.3-33B-Q8_0.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/AtomicChat/Nanbeige4.3-33B-GGUF/blob/560e151e11dfdd4b008d394f6e16bf196a952bd0/Nanbeige4.3-33B-Q8_0.gguf)
- [Upstream model card](https://huggingface.co/Nanbeige/Nanbeige4.3-33B)
- Files: `Nanbeige4.3-33B-Q8_0.gguf`.
- Configured context: `524288` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

The dense Q8_0 model is the lighter option beside [BF16](AI_Agent_Qubitz_Nanbeige4.3-33B-BF16.md). Qubitz uses Q8_0 KV, temperature `1.0` for coding/tools and `0.6` for chat/reasoning. No native MTP head was found in the pinned GGUF. The full window needs RAM offload even with 72 GiB of VRAM.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
