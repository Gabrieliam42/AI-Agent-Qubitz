# AI_Agent_Qubitz_DeepSeek-V4-Flash-0731-IQ4.py

## Latest Partial Evaluation

The November 5 remaining matrix recorded a passed multi-module revision and a
turn-one HTML-generation timeout without a verified artifact. Later HTML turns
were not reached. This is not a whole-suite pass or proof of a backend hang.

## Shared Runtime

The normal launcher is `variants/AI_Agent_Qubitz_DeepSeek-V4-Flash-0731-IQ4.py` and requires project-root `runtime/`. Use `AI Agent Qubitz.py --variant AI_Agent_Qubitz_DeepSeek-V4-Flash-0731-IQ4.py` or run the variant directly. Universal source is shared; specific source and mutable runtime state remain isolated. See [packaging and standalone export](../runtime/README.md). Model settings are unchanged.

Local-inference Qubitz variant for DeepSeek-V4-Flash-0731 UD-IQ4_XS.

## Model

- Served alias and GGUF repo: `unsloth/DeepSeek-V4-Flash-0731-GGUF`
- GGUF directory: `UD-IQ4_XS`
- Launch shard: `DeepSeek-V4-Flash-0731-UD-IQ4_XS-00001-of-00004.gguf`
- Required siblings: shards `00002-of-00004` through `00004-of-00004`
- Embeddings: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`

## Runtime

- The 48 GB VRAM+ tier is a hardware target. The launcher uses all compatible GPUs visible to its backend and needs substantial host RAM for model-weight overflow.
- Requests `262144` context, below the model configuration's `1048576` architectural ceiling; automatic fitting retains a `131072` minimum target when feasible.
- Downloads and verifies all four GGUF shards and calculates placement from their aggregate size.
- Uses all backend-visible compatible GPUs, layer splitting, correctness-first `f16` KV cache, automatic fit, and a 1536 MiB safety margin per GPU. Quantized K cache remains an explicit benchmark override because affected upstream DeepSeek-V4 builds can silently produce corrupted output with it.
- Uses isolated official llama.cpp `b10982` for DeepSeek-V4 architecture support.
- `UD-IQ4_XS` is selected instead of `UD-IQ4_NL` to reduce RAM and transfer pressure on this 48 GB VRAM plus 128 GB RAM host.
- DSpark is off by default. **MTP On** selects [DSpark](https://huggingface.co/unsloth/DeepSeek-V4-Flash-0731-GGUF/blob/main/dspark/README.md), not an embedded MTP head. The separate **N-gram** preference is applied only when the selected runtime supports it.
- With DSpark selected, Qubitz checks the target shards and available memory before acquiring the pinned 11.31 GB BF16 draft. It verifies the draft checksum, adds 2 GiB of fit margin per GPU, and places the draft's routed experts in host RAM. The draft follows the target's device selection.
- DSpark needs a fresh Qubitz-owned backend. It may make CPU-offloaded inference slower, and outputs may differ from target-only inference.

## Qubitz Behavior

- Remains independently runnable with its own GUI, CLI, retrieval, MCP/tool, transaction, completion-verification, routing, and thermal behavior.
- Uses local GGUF inference only and requires no paid service.

## Verification

- Model identity, profile, shard manifest, aggregate-size placement, syntax, and Ruff are checked statically.
- The model download, live dual-GPU/RAM load, effective context, and generation behavior require separate runtime verification.

## Current Source-Verified Profile

- Model alias and GGUF repository: `unsloth/DeepSeek-V4-Flash-0731-GGUF`.
- Launch shard: `DeepSeek-V4-Flash-0731-UD-IQ4_XS-00001-of-00004.gguf`; all four shards are required.
- Requested context ceiling: `262144` tokens; default maximum output: `16384` tokens.
- Embedding model: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`.
- Uses isolated llama.cpp `b10982`, automatic multi-GPU layer fitting, a `131072` fit minimum, and `f16` K/V cache. There is no embedded MTP head or background prewarm; the optional DSpark BF16 draft is separate.
- This profile block reflects current source metadata; live download, load, effective context, and quality still require runtime verification.

## Behavioral Compatibility Evidence

The shared wrapper distinguishes API/signature compatibility from behavioral compatibility. Claims about prior numeric types, precision, overflow, exception behavior, or omitted-argument defaults must be limited to behavior verified by same-input comparisons or tests; otherwise state what remains unverified. Passing a narrow fixture or run does not establish untested edge cases.
