# Ling-3.2-Air-124B-IQ4_XS

Select `AI_Agent_Qubitz_Ling-3.2-Air-124B-IQ4_XS.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/bartowski/Ling-3.2-air-GGUF/tree/2073edb5da4296cb37b334584b858aa6141e352f/Ling-3.2-air-IQ4_XS)
- [Upstream model card](https://huggingface.co/inclusionAI/Ling-3.2-air)
- Files: `Ling-3.2-air-IQ4_XS-00001-of-00002.gguf`, `Ling-3.2-air-IQ4_XS-00002-of-00002.gguf`.
- Configured context: `262144` tokens.
- Managed backend: [stock llama.cpp b12937](https://github.com/ggml-org/llama.cpp/releases/tag/b12937).

This Bartowski conversion is separate from the [mradermacher imatrix variant](AI_Agent_Qubitz_Ling-3.2-Air-124B-i1-IQ4_XS.md). Defaults: temperature `1.0`, top-p `0.95`, top-k `20`. Native MTP is disabled.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
