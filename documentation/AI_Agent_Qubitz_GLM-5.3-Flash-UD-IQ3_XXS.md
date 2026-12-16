# GLM-5.3-Flash UD-IQ3_XXS

Select this variant in the 72 GB VRAM+ tier, or run
`variants/AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ3_XXS.py` with Qubitz's WSL environment.
The IQ4_XS variant remains separate.

- [Pinned Unsloth GGUF](https://huggingface.co/unsloth/GLM-5.3-Flash-GGUF/tree/a38483c8cd5df544f53d70fb281afe97369d5ab6/UD-IQ3_XXS): four shards, 120,367,571,840 bytes (112.1 GiB). Point any manual model override at shard 1. Its checksum matches the publisher's corresponding [Shard_Rewrite file](https://huggingface.co/unsloth/GLM-5.3-Flash-GGUF/tree/main/Shard_Rewrite); no separate replacement is needed.
- Default backend: pinned official [llama.cpp v1.1.1](https://github.com/ggml-org/llama.cpp/releases/tag/v1.1.1). The existing `QUBITZ_GLM53_RUNTIME=ik` override still selects the isolated ik provider before launch. Both retain the Qubitz host memory guards.
- The official backend can show model-loading percentages when it reports them. A completed loading stage does not mean the backend is ready to accept prompts.
- Automatic layer placement uses all compatible GPUs visible to the backend with a 1536 MiB reserve per GPU. Remaining weights use host RAM. This quant does not fit entirely in 72 GiB of VRAM.
- Default context: 202752 tokens, with a model limit of 1048576. The limit is not a hardware fit guarantee. Default output budget: 16384 tokens. F16 K/V cache, temperature 1.0, top-p 0.95.
- [Native NextN MTP](https://github.com/ggml-org/llama.cpp/pull/29928) is on by default for the standard Qubitz-owned launch and uses the embedded head without a separate draft GGUF. Use the MTP toggle to turn it off.

See the [original model card](https://huggingface.co/zai-org/GLM-5.3-Flash) and
[Unsloth deployment guide](https://unsloth.ai/docs/models/glm-5.3-flash).
