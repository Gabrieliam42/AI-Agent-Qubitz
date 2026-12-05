# Nanbeige4.3-33B-BF16

Select `AI_Agent_Qubitz_Nanbeige4.3-33B-BF16.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/bartowski/Nanbeige_Nanbeige4.3-33B-GGUF/tree/9beb68421fdf7be095093a6888325fa2c83ddd38/Nanbeige_Nanbeige4.3-33B-bf16)
- [Upstream model card](https://huggingface.co/Nanbeige/Nanbeige4.3-33B)
- Files: `Nanbeige_Nanbeige4.3-33B-bf16-00001-of-00002.gguf`, `Nanbeige_Nanbeige4.3-33B-bf16-00002-of-00002.gguf`.
- Configured context: `524288` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

The two-shard BF16 model is separate from the lighter [Q8_0](AI_Agent_Qubitz_Nanbeige4.3-33B-Q8_0.md) launcher. Qubitz uses Q8_0 KV, temperature `1.0` for coding/tools and `0.6` for chat/reasoning. No native MTP head was found in the pinned GGUF. Expect significant host-memory use at the full window.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
