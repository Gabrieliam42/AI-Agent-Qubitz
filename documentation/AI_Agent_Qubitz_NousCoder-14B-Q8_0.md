# NousCoder-14B-Q8_0

Select `AI_Agent_Qubitz_NousCoder-14B-Q8_0.py` under **24 GB VRAM**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/bartowski/NousResearch_NousCoder-14B-GGUF/blob/d65069f866af4df2b81ad979c846b409c72ebb2a/NousResearch_NousCoder-14B-Q8_0.gguf)
- [Upstream model card](https://huggingface.co/NousResearch/NousCoder-14B)
- Files: `NousResearch_NousCoder-14B-Q8_0.gguf`.
- Configured context: `81920` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

Dense Qwen3-derived coding model. Defaults: temperature `0.6`, top-p `0.95`, top-k `20`. The GGUF uses YaRN to extend `40960` to `81920` tokens. Qubitz uses a Q8_0 KV cache; the full window can still require RAM offload on a single 24 GiB GPU. No embedded MTP.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
