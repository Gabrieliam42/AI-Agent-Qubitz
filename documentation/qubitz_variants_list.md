# Qubitz Variant Catalog

This catalog lists the shipped model launchers.
Launch with `AI Agent Qubitz.py` or run a variant directly using the
project's `.venv/bin/python`. Both require the project-root `runtime/`.

Tiers describe a memory profile, not a fixed number of GPUs. Qubitz uses
compatible devices visible to the backend and respects explicit device
restrictions and per-device headroom. The 12 GB profiles share one fitting
budget across selected GPUs. Available RAM, cache size, and runtime overhead
determine actual fit. See [context defaults](num_ctx_values.md) and
[multi-GPU fitting](multiGPU_tier_48gb.md).

## 12 GB VRAM

- [Gemma-4-12B-IT-Q4_12G](AI_Agent_Qubitz_Gemma-4-12B-IT-Q4_12G.md)
- [Ministral-3-8B-Instruct-2512-Q5_12G](AI_Agent_Qubitz_Ministral-3-8B-Instruct-2512-Q5_12G.md)
- [Qwen3.5_9B_Q5_12G](AI_Agent_Qubitz_Qwen3.5_9B_Q5_12G.md)

## 24 GB VRAM

- [AgenticQwen-30B-A3B.i1-Q4](AI_Agent_Qubitz_AgenticQwen-30B-A3B.i1-Q4.md)
- [AREX-2-27B.i1-Q6](AI_Agent_Qubitz_AREX-2-27B.i1-Q6.md)
- [CalibForge-35B-A3B.i1-Q4](AI_Agent_Qubitz_CalibForge-35B-A3B.i1-Q4.md)
- [Devstral-Small-2-24B-Q4](AI_Agent_Qubitz_Devstral-Small-2-24B-Q4.md)
- [Gemma-4-31B-IT_QAT-Q4](AI_Agent_Qubitz_Gemma-4-31B-IT_QAT-Q4.md)
- [GLM_4.7_Flash-30B-A3B-Q4](AI_Agent_Qubitz_GLM_4.7_Flash-30B-A3B-Q4.md)
- [GPT-OSS-20B_F16](AI_Agent_Qubitz_GPT-OSS-20B_F16.md)
- [Granite-4.2-30B_Q5](AI_Agent_Qubitz_Granite-4.2-30B_Q5.md)
- [Granite-4.2-8B.i1-Q6](AI_Agent_Qubitz_Granite-4.2-8B.i1-Q6.md)
- [Holo4-27B-Q4](AI_Agent_Qubitz_Holo4-27B-Q4.md)
- [KAT-Coder-V2.5-Dev-35B-A3B-Q4](AI_Agent_Qubitz_KAT-Coder-V2.5-Dev-35B-A3B-Q4.md)
- [Laguna-XS-2.1-33B-A3B_Q4](AI_Agent_Qubitz_Laguna-XS-2.1-33B-A3B_Q4.md)
- [LFM2.5-24B-A2B-Q5](AI_Agent_Qubitz_LFM2.5-24B-A2B-Q5.md)
- [Macaron-V1-Tall-35B-A3B.i1-Q4](AI_Agent_Qubitz_Macaron-V1-Tall-35B-A3B.i1-Q4.md)
- [Mellum2.1-12B-A2.5B-Thinking-Q6](AI_Agent_Qubitz_Mellum2.1-12B-A2.5B-Thinking-Q6.md)
- [MiniCPM-V-4.7-35B-A3B-Q4_1](AI_Agent_Qubitz_MiniCPM-V-4.7-35B-A3B-Q4_1.md)
- [Muse Glimmer 1.5 30B Q5](AI_Agent_Qubitz_Muse-Glimmer-30B_Q5.md)
- [Nemotron-3.5-Lightning-30B-A3B-IQ4](AI_Agent_Qubitz_Nemotron-3.5-Lightning-30B-A3B-IQ4.md)
- [Nemotron-Cascade-2-30B-A3B-IQ4](AI_Agent_Qubitz_Nemotron-Cascade-2-30B-A3B-IQ4.md)
- [Nex-N2.5-mini-35B-A3B.i1-Q4](AI_Agent_Qubitz_Nex-N2.5-mini-35B-A3B.i1-Q4.md)
- [North-Mini-Code-1.0-30B-A3B-Q4](AI_Agent_Qubitz_North-Mini-Code-1.0-30B-A3B-Q4.md)
- [NousCoder-14B-Q8_0](AI_Agent_Qubitz_NousCoder-14B-Q8_0.md)
- [Occamy-1.0-35B-A3B-Q4](AI_Agent_Qubitz_Occamy-1.0-35B-A3B-Q4.md)
- [Ornith-1.5-35B-A3B-Q4](AI_Agent_Qubitz_Ornith-1.5-35B-A3B-Q4.md)
- [Qwen3.6-35B-A3B_MTP_Q4](AI_Agent_Qubitz_Qwen3.6-35B-A3B_MTP_Q4.md)
- [Qwen3.8-27B_Q4](AI_Agent_Qubitz_Qwen3.8-27B_Q4.md)
- [SERA-32B.i1-Q5](AI_Agent_Qubitz_SERA-32B.i1-Q5.md)
- [Tiel-Coder-35B-A3B-MTP-Q4](AI_Agent_Qubitz_Tiel-Coder-35B-A3B-MTP-Q4.md)

## 48 GB VRAM+

- [Agents-A1-Q8_0](AI_Agent_Qubitz_Agents-A1-Q8_0.md)
- [DeepSeek-V4-Flash-0731-IQ4](AI_Agent_Qubitz_DeepSeek-V4-Flash-0731-IQ4.md)
- [Gemma-4-26B-A4B-IT-Q8_0](AI_Agent_Qubitz_Gemma-4-26B-A4B-IT-Q8_0.md)
- [GPT-OSS-120B_F16](AI_Agent_Qubitz_GPT-OSS-120B_F16.md)
- [Hypernova-60B-2605-Q5](AI_Agent_Qubitz_Hypernova-60B-2605-Q5.md)
- [Inkling-2-Mini-UD-Q8_K_XL](AI_Agent_Qubitz_Inkling-2-Mini-UD-Q8_K_XL.md)
- [Kimi-Linear-48B-A3B-Instruct.i1-Q6](AI_Agent_Qubitz_Kimi-Linear-48B-A3B-Instruct.i1-Q6.md)
- [Ling-3.0-Flash-124B-A5.1B-Q5](AI_Agent_Qubitz_Ling-3.0-Flash-124B-A5.1B-Q5.md)
- [Llama-3_3-Nemotron-Super-49B-v1_5_Q6](AI_Agent_Qubitz_Llama-3_3-Nemotron-Super-49B-v1_5_Q6.md)
- [Nemotron-3.5-Super-VL-120B-A12B-UD-Q6_K_XL](AI_Agent_Qubitz_Nemotron-3.5-Super-VL-120B-A12B-UD-Q6_K_XL.md)
- [Ornith-1.5-122B-UD-Q5_K_XL](AI_Agent_Qubitz_Ornith-1.5-122B-UD-Q5_K_XL.md)
- [Qwen3-Coder-Next-80B-A3B-Q4](AI_Agent_Qubitz_Qwen3-Coder-Next-80B-A3B-Q4.md)
- [Qwen3.8-Flash-Next-125B-A6B-IQ4](AI_Agent_Qubitz_Qwen3.8-Flash-Next-125B-A6B-IQ4.md)

## 72 GB VRAM+

- [Comet-60B-A12B-Q8_0](AI_Agent_Qubitz_Comet-60B-A12B-Q8_0.md)
- [Devstral-2-123B-Instruct-2512-IQ4_XS](AI_Agent_Qubitz_Devstral-2-123B-Instruct-2512-IQ4_XS.md)
- [GLM-5.3-Flash-UD-IQ3_XXS](AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ3_XXS.md)
- [GLM-5.3-Flash-UD-IQ4_XS](AI_Agent_Qubitz_GLM-5.3-Flash-UD-IQ4_XS.md)
- [Hermes-4-70B-UD-Q4_K_XL](AI_Agent_Qubitz_Hermes-4-70B-UD-Q4_K_XL.md)
- [Hermes-4.3-36B-Q8_0](hermes_ripple_variants.md)
- [Laguna-S-2.1-118B-A8B-IQ4_XS](AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-IQ4_XS.md)
- [Laguna-S-2.1-118B-A8B-Q8_0](AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-Q8_0.md)
- [Laguna-S-2.1-118B-A8B-UD-Q4_K_XL](AI_Agent_Qubitz_Laguna-S-2.1-118B-A8B-UD-Q4_K_XL.md)
- [Ling-3.2-Air-124B-i1-IQ4_XS](AI_Agent_Qubitz_Ling-3.2-Air-124B-i1-IQ4_XS.md)
- [Ling-3.2-Air-124B-IQ4_XS](AI_Agent_Qubitz_Ling-3.2-Air-124B-IQ4_XS.md)
- [Nanbeige4.3-33B-BF16](AI_Agent_Qubitz_Nanbeige4.3-33B-BF16.md)
- [Nanbeige4.3-33B-Q8_0](AI_Agent_Qubitz_Nanbeige4.3-33B-Q8_0.md)
- [Ornith-1.5-397B-IQ3_XXS-UD](AI_Agent_Qubitz_Ornith-1.5-397B-IQ3_XXS-UD.md)
- [Qwen3.8-Flash-Next-125B-A6B-Q4_K_XL](AI_Agent_Qubitz_Qwen3.8-Flash-Next-125B-A6B-Q4_K_XL.md)
- [Qwen4-35B-A3B-BF16](AI_Agent_Qubitz_Qwen4-35B-A3B-BF16.md)
- [Qwen4-35B-A3B-Q8_0](AI_Agent_Qubitz_Qwen4-35B-A3B-Q8_0.md)
- [Ripple-65B-Preview-AD-Q6_K](AI_Agent_Qubitz_Ripple-65B-Preview-AD-Q6_K.md)
