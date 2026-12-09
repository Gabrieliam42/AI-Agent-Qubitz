# Comet 60B A12B Q8_0

Start `AI_Agent_Qubitz_Comet-60B-A12B-Q8_0.py` from the standard picker under **72 GB VRAM+**. This is a text-only conversion of Multiverse Computing's Nemotron 3.5 Super VL-derived hybrid Mamba2/latent-MoE checkpoint. It does not load a vision projector.

The [pinned Felladrin GGUF](https://huggingface.co/Felladrin/gguf-Q8_0-Comet-60B-A12B/blob/927789b886647961bef3cfd8c60eb387ac78baf1/Comet-60B-A12B-Q8_0.gguf) is one file, 64.19 GB (59.78 GiB). Qubitz uses upstream llama.cpp `v1.1.1`, layer splitting across compatible visible GPUs, and 1,536 MiB of headroom per GPU. Automatic fitting can leave layers in host RAM; paging-file capacity does not count as available RAM. A pinned checksum is checked before loading.

Defaults are `num_ctx=262144`, `num_predict=16384`, `temperature=1.0`, and `top_p=0.95`. The [official model card](https://huggingface.co/MultiverseComputingCAI/Comet_60B_A12B_BF16) evaluated 262,144 tokens and recommends those sampling values. `--num-ctx` can request up to the GGUF's declared 1,048,576 positions, subject to memory checks; the publisher did not evaluate that full window. When enabled, DynamicCtx starts at 131,072 and grows only if needed and admitted by the backend.

The [GGUF publisher](https://huggingface.co/Felladrin/gguf-Q8_0-Comet-60B-A12B) documents the embedded MTP head. The MTP toggle defaults On for an owned default-model launch and needs no separate download. It can be turned Off independently of N-gram. Actual loading, residency and decode speed on RTX 3090 were not measured.
