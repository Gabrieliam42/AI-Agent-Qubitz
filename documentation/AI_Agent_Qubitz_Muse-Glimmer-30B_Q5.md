# AI_Agent_Qubitz_Muse-Glimmer-30B_Q5.py

## Shared Runtime

The normal launcher is `variants/AI_Agent_Qubitz_Muse-Glimmer-30B_Q5.py` and requires project-root `runtime/`. Use `AI Agent Qubitz.py --variant AI_Agent_Qubitz_Muse-Glimmer-30B_Q5.py` or run the variant directly. Universal source is shared; specific source and mutable runtime state remain isolated. See [packaging and standalone export](../runtime/README.md). Model settings are unchanged.

Local-inference Qubitz variant for Muse Glimmer 30B Q5.

## Model
- Served alias: `unsloth/Muse-Glimmer-30B-GGUF`
- GGUF repo: `unsloth/Muse-Glimmer-30B-GGUF`
- GGUF file: `Muse-Glimmer-30B-UD-Q5_K_XL.gguf`
- GGUF label: `Muse-Glimmer-30B-UD-Q5_K_XL`
- Embeddings: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`

## Runtime
- Uses shared Qubitz runtime source without importing another variant's mutable module.
- Default context ceiling: `131072` tokens, matching the model card's documented context length.
- Uses Muse's documented sampling defaults: temperature `1.0`, top-p `0.95`, and top-k `64` unless the GUI temperature override is active.
- Uses the shared llama.cpp Windows CUDA runtime and GPU-first fit policy with a 1536 MiB safety margin.
- Supports GUI, CLI, and stdio MCP server modes without importing another variant at runtime.
- The current Qubitz interface is text-oriented; Muse's optional image-input path is not wired by this variant.

## Current State
- Registered in `qubitz_variant_profiles.json` and discovered automatically by the GUI variant selector and evaluation tooling.
- Loads `HARNESS.enc` at runtime; the editable plaintext harness is not a runtime input.
- Live model download, load, and behavior tests have not yet been run for this new variant.
## Current Source-Verified Profile

These are the variant defaults before runtime fitting or user overrides.
- Model alias: `unsloth/Muse-Glimmer-30B-GGUF`
- GGUF repository: `unsloth/Muse-Glimmer-30B-GGUF`
- GGUF file: `Muse-Glimmer-30B-UD-Q5_K_XL.gguf`
- GGUF label: `Muse-Glimmer-30B-UD-Q5_K_XL`
- Requested context ceiling: `131072` tokens; the effective loaded context may be lower when llama.cpp fitting must preserve memory headroom.
- Default maximum output: `16384` tokens.
- Embedding model: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`.
- This variant uses the shared project llama.cpp runtime unless its script-level model compatibility logic selects another runtime.
- No additional profile-level exception is recorded; model-specific constants and launch logic remain in this variant's launcher.
- All variants now include the common exact named-file operation route for explicit create, edit, copy, rename/move, and delete requests, with operation-specific verification; the model and hardware-specific sections remain in each launcher.
