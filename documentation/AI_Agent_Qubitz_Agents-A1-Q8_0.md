# Agents-A1-Q8_0

Select `AI_Agent_Qubitz_Agents-A1-Q8_0.py` under **48 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/InternScience/Agents-A1-Q8_0-GGUF/blob/77f907dfdeb2c2be083abfc8a712d988a0a259b2/Agents-A1-Q8_0.gguf)
- [Upstream model card](https://huggingface.co/InternScience/Agents-A1)
- Files: `Agents-A1-Q8_0.gguf`.
- Configured context: `262144` tokens.
- Managed backend: [stock llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).

InternScience's official Qwen-family MoE conversion. Defaults: temperature `0.85`, top-p `0.95`, top-k `20`, presence penalty `1.1`. The selected GGUF has no embedded MTP; no community head or vision projector is loaded.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
