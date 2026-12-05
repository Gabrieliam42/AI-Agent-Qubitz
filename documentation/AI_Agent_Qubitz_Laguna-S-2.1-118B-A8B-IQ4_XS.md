# Laguna-S-2.1-118B-A8B-IQ4_XS

Select `AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-IQ4_XS.py` under **72 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/bartowski/Laguna-S-2.1-GGUF/tree/66e90acc3ff8d007a084c0360ae6ffcd3ede66e7/Laguna-S-2.1-IQ4_XS)
- [Upstream model card](https://huggingface.co/poolside/Laguna-S-2.1)
- Files: `Laguna-S-2.1-IQ4_XS-00001-of-00002.gguf`, `Laguna-S-2.1-IQ4_XS-00002-of-00002.gguf`.
- Configured context: `1048576` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

This two-shard quant is separate from the [UD-Q4_K_XL](AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-UD-Q4_K_XL.md) and [Q8_0](AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-Q8_0.md) variants. Defaults: temperature `1.0`, top-p `1.0`, top-k `20`. The full one-million-token request can require substantial RAM offload. Poolside's separate DFlash model is not native MTP and is not loaded.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
