# GLM-5.3-Flash UD-IQ4_XS

Launcher: `variants/AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ4_XS.py`.
This launcher requires project-root `runtime/` alongside the `variants/` directory.

Uses the current shared Qubitz runtime and its variant-specific native backend.

## Current Startup And Verification

The default backend is the pinned official llama.cpp v1.1.1 build. Set
`QUBITZ_GLM53_RUNTIME=ik` in WSL before starting a new Qubitz session to use
ik_llama.cpp. MTP starts on for the standard Qubitz-owned launch and uses the
GGUF's embedded draft head. Use the MTP toggle to turn it off.

The official backend can show model-loading percentages when it reports them.
A completed loading stage does not mean the backend is ready to accept prompts.

New conversation records use local `[HH:MM] Role:` headers and retain full
emitted reasoning independently of the 12,000-character live tail. Final token
rates distinguish typical interval-median decoding from actual aggregate average.
Repeated drafting without a tool call or file write remains a known limitation;
steering is queued until a generation boundary, not applied immediately.

Online startup prepares missing essential dependencies and a pinned compatible
native backend automatically. Complete installed artifacts are reused after
manifest/hash validation. Downloads/builds stay under the project root; unknown
or mixed stack profiles fail instead of changing the active environment. Offline
startup requires complete local artifacts. First-time native preparation can
require substantial disk space and several minutes.

## Configuration

- Model: `unsloth/GLM-5.3-Flash-GGUF`, pinned revision `a38483c8cd5df544f53d70fb281afe97369d5ab6`.
- Five `UD-IQ4_XS` shards, totaling 156,822,111,200 bytes (about 146.1 GiB).
- Default context: 202752; architectural ceiling: 1048576; output limit: 16384.
- Tier: `72 GB VRAM+`; automatic visible CUDA GPU selection (one or more), layer splitting,
  CPU overflow, 1536 MiB fit reserve per GPU. VRAM remains separate allocations,
  not one unified buffer; this label does not imply the model fits entirely in VRAM.
- F16 K/V caches; batch 512; microbatch 128; prompt-cache budget 1024 MiB; four checkpoints.
- Sampling: temperature 1.0, top-p 0.95, top-k 0, min-p 0.0, repeat penalty 1.0, presence penalty 0.0.
- Semantic retrieval defaults to the CPU Qwen3 embedding and reranking pair
  described in the [user guide](README.md#repository-retrieval).
- Qubitz selects the isolated WSL backend for the active supported CUDA stack and validates the built artifacts.
- Startup allowance: 7200 seconds; response read timeout: 1800 seconds.
- The default official backend keeps CPU overflow mmap-backed and uses a
  child-only pageable-buffer policy. The `ik` override uses its own
  `--defer-experts` support. The official backend does not use this flag.
- Windows physical/commit and WSL memory counters are required: 4 GiB admission
  floor, 2 GiB runtime reserve. An unknown/low-memory stop latches the session;
  it does not silently relaunch or replay generation.

The full context ceiling is not a hardware fit guarantee. No model load or performance measurement was performed for the default-on MTP change.
