# Ling-3.2-Air-124B-i1-IQ4_XS

Select `AI_Agent_Qubitz_Ling-3.2-Air-124B-i1-IQ4_XS.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/mradermacher/Ling-3.2-air-i1-GGUF/blob/f4138bb619a7c944bd213dc20c340342acfd9336/Ling-3.2-air.i1-IQ4_XS.gguf)
- [Upstream model card](https://huggingface.co/inclusionAI/Ling-3.2-air)
- Files: `Ling-3.2-air.i1-IQ4_XS.gguf`.
- Configured context: `262144` tokens.
- Managed backend: [stock llama.cpp b12937](https://github.com/ggml-org/llama.cpp/releases/tag/b12937).

This mradermacher imatrix conversion is separate from the [two-shard Bartowski variant](AI_Agent_Qubitz_Ling-3.2-Air-124B-IQ4_XS.md). Defaults: temperature `1.0`, top-p `0.95`, top-k `20`. Native MTP is disabled.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
