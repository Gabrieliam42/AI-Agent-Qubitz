# Inkling-2-Mini-UD-Q8_K_XL

Select `AI_Agent_Qubitz_Inkling-2-Mini-UD-Q8_K_XL.py` under **48 GB VRAM+**. The launcher
uses the shared `runtime/` package from the project root.

- [Pinned GGUF source](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/blob/8078d149286eec7193795413b9e0643da6d11fa1/Inkling-2-Mini-UD-Q8_K_XL.gguf)
- [Upstream model card](https://huggingface.co/thinkingmachines/Inkling-2-Mini)
- Files: `Inkling-2-Mini-UD-Q8_K_XL.gguf`.
- Configured context: `1048576` tokens.
- Managed backend: [stock llama.cpp b12937](https://github.com/ggml-org/llama.cpp/releases/tag/b12937).

Qubitz uses a pinned Unsloth GGUF of Thinking Machines' looped model. The configured window is a ceiling; fitting can load a smaller window. This launcher is text/tool only and does not use a vision projector.

The tier is a picker label, not a memory guarantee. Qubitz uses compatible
visible GPUs and can offload overflow to system RAM. Context fit and
performance depend on the machine and have not been established by the catalog.
