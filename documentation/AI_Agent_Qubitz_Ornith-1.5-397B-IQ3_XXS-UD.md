# Ornith 1.5 397B IQ3_XXS-UD

This variant is based on the Ornith 1.5 122B launcher: both use the same
Qwen3.5 MoE family. The [Ornith 397B model card](https://huggingface.co/ornith-ai/Ornith-1.5-397B)
recommends temperature `0.6`, top-p `0.95`, and top-k `20` for general use.
The launcher requests the native `262144` context and allows `16384` output tokens per pass.

- Model: [cdanis IQ3_XXS-UD](https://huggingface.co/cdanis/Ornith-1.5-397B-GGUF-imatrix/blob/ba785b50043a360cb74b992a8ceec5e5d77099d8/Ornith-1.5-397B-IQ3_XXS-UD.gguf),
  one GGUF, 162.71 GB (151.54 GiB).
- Runtime: pinned stock [llama.cpp b12992](https://github.com/ggml-org/llama.cpp/releases/tag/b12992).
  Text and tools only; the vision projector is not configured.
- MTP: the GGUF metadata and tensors include one NextN block. Turn **MTP On**
  to use the embedded head through `draft-mtp`; no sidecar is needed. It is
  off by default. Live MTP stability and speed have not been verified.

The 72 GB VRAM+ profile uses all selected compatible GPUs with 1.5 GiB
headroom per device and allows CPU-resident weights. Q8_0 attention KV
payload is about 4 GiB at the full context, before recurrent state,
scratch buffers, allocator overhead, and the optional draft cache.
On three 24 GiB cards, expect substantial host RAM use; Qubitz does not count
pagefile capacity as physical memory. If startup reports insufficient memory,
free RAM or lower the requested context. Passing the estimate does not
guarantee that the backend can load the model or generate at a useful speed.
