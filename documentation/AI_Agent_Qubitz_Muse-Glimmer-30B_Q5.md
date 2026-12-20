# Muse Glimmer 1.5 30B Q5

Select this model in Qubitz or pass `--variant AI_Agent_Qubitz_Muse-Glimmer-30B_Q5.py` to `AI Agent Qubitz.py`. The launcher filename has not changed.

## Model
- Served alias: `unsloth/Muse-Glimmer-1.5-30B-GGUF`
- GGUF file: [`Muse-Glimmer-1.5-30B-UD-Q5_K_XL.gguf`](https://huggingface.co/unsloth/Muse-Glimmer-1.5-30B-GGUF/blob/main/Muse-Glimmer-1.5-30B-UD-Q5_K_XL.gguf)
- Project cache: `.cache/models/unsloth/Muse-Glimmer-1.5-30B-GGUF/`. The prior Muse Glimmer checkpoint is not reused for this model.
- Embeddings: `Qwen3-Embedding-0.6B Q8 + Qwen3-Reranker-0.6B Q8`

## Runtime
- Requests a context ceiling of `131072` tokens and a maximum output of `16384` tokens. Runtime fitting may lower the loaded context.
- Qubitz sampling defaults are temperature `1.0`, top-p `0.95`, and top-k `64`.
- Uses the shared llama.cpp Windows CUDA runtime and GPU-first fit policy with a 1536 MiB safety margin.
- This launcher supports text input; it does not wire Muse's optional image input.
