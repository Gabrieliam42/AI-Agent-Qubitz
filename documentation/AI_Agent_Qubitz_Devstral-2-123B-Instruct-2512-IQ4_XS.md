# Devstral 2 123B IQ4_XS

[Mistral's Devstral 2](https://docs.mistral.ai/models/devstral-2) is a dense
123B coding model. The launcher is based on Devstral Small 2 and uses the
shared pinned text runtime for the larger split model.

- Model: [Unsloth IQ4_XS](https://huggingface.co/unsloth/Devstral-2-123B-Instruct-2512-GGUF/tree/1f2bfbe35f7f9071d9b318374bf5eeffefab4459/IQ4_XS), two shards totaling 67.12 GB (62.51 GiB).
- Defaults: `262144` context tokens from the [model config](https://huggingface.co/mistralai/Devstral-2-123B-Instruct-2512/blob/main/config.json), up to `16384` generated tokens per pass, and temperature `0.15` from the [model card](https://huggingface.co/mistralai/Devstral-2-123B-Instruct-2512).
- Runtime: pinned stock [llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992). The actual GGUF declares the `llama` architecture.
- MTP: disabled. Neither shard contains a native draft head; Qwen MTP heads do not apply.

The 72 GB VRAM+ profile uses all selected compatible GPUs, leaves 1.5 GiB
of headroom per device, and allows CPU-resident layers when needed. Q8_0 KV
cache payload at the full context is about 46.75 GiB, before runtime overhead.
The loader checks physical RAM for overflow and does not rely on paging. The
requested context is retained; lower it manually if memory admission fails.
Loading, full-context fit, and performance have not been verified live.
