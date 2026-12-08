# AI_Agent_Qubitz_Granite-4.2-30B_Q5.py

## Shared Runtime

The normal launcher is `variants/AI_Agent_Qubitz_Granite-4.2-30B_Q5.py` and requires project-root `runtime/`. Use `AI Agent Qubitz.py --variant AI_Agent_Qubitz_Granite-4.2-30B_Q5.py` or run the variant directly. Universal source is shared; specific source and mutable runtime state remain isolated. See [packaging and standalone export](../runtime/README.md). Model settings are unchanged.

Local-inference Qubitz variant for IBM Granite 4.2 30B Q5_K_M.

## Model

- Served alias and GGUF repository: `ibm-granite/granite-4.2-30b-GGUF`
- GGUF file: `granite-4.2-30b-Q5_K_M.gguf`
- GGUF label: `Granite-4.2-30B-Q5_K_M`
- Embeddings: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`

## Runtime

- Single-RTX-3090 24 GB variant with a configured `131072`-token context ceiling.
- Maximum output defaults to `8096` tokens, and llama.cpp uses a `q8_0` KV cache. Default semantic retrieval runs on CPU.
- Uses the shared project llama.cpp runtime and keeps the variant independently runnable.

## Current Source-Verified Profile

These are the variant defaults before runtime fitting or user overrides.
- Model alias: `ibm-granite/granite-4.2-30b-GGUF`
- GGUF repository: `ibm-granite/granite-4.2-30b-GGUF`
- GGUF file: `granite-4.2-30b-Q5_K_M.gguf`
- GGUF label: `Granite-4.2-30B-Q5_K_M`
- Requested context ceiling: `131072` tokens; the effective loaded context may be lower when llama.cpp fitting must preserve memory headroom.
- Default maximum output: `8096` tokens.
- Embedding model: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`.
- This variant uses the shared project llama.cpp runtime unless its script-level model compatibility logic selects another runtime.
- No additional profile-level exception is recorded; model-specific constants and launch logic remain in this variant's launcher.
- All variants now include the common exact named-file operation route for explicit create, edit, copy, rename/move, and delete requests, with operation-specific verification; the model and hardware-specific sections remain in each launcher.
