# Gemma-4-26B-A4B-IT-Q8_0

Select `AI_Agent_Qubitz_Gemma-4-26B-A4B-IT-Q8_0.py` under **48 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/ggml-org/gemma-4-26B-A4B-it-GGUF/blob/1ca99aae748b4b01f609fa51eb23682ee5f00b85/gemma-4-26B-A4B-it-Q8_0.gguf)
- [Upstream model card](https://huggingface.co/google/gemma-4-26B-A4B-it)
- Files: `gemma-4-26B-A4B-it-Q8_0.gguf`.
- Configured context: `262144` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

This is the 26B MoE model, not the dense 31B QAT checkpoint. Defaults: temperature `1.0`, top-p `0.95`, top-k `64`. Qubitz runs text/tools only. The publisher's matching [Q8_0 MTP assistant](https://huggingface.co/ggml-org/gemma-4-26B-A4B-it-GGUF/blob/1ca99aae748b4b01f609fa51eb23682ee5f00b85/mtp-gemma-4-26B-A4B-it-Q8_0.gguf) is not enabled pending base-model qualification.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
