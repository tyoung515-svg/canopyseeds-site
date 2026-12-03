---
title: "Where Qwen3.5-9B Needs More KV Cache Precision"
description: "A 32-probe sensitivity map for Qwen3.5-9B and a layer-wise recipe that cuts the main-model KV cache from 256 MiB to 91.5 MiB at 8K."
category: "Papers"
format: "Write-up"
date: 2026-12-03
draft: true
order: 3
---

On Qwen3.5-9B, the two most sensitive keys were in attention layers 3 and 7. The most sensitive value was in the final attention layer, 31. Keeping those three tensors at higher precision gave us an 8K main-model KV cache of **91.5 MiB**, down **64.3%** from FP16. On held-out WikiText-2, the recipe retained **98.16% top-1 agreement** with FP16 and cut mean KL divergence by **49%** relative to uniform Q4.

Our [Broot weight quantization work](/knowledge/broot-65b-looped-quant/) asks which tensors deserve more bits. We applied the same idea to the key and value activations saved for attention during inference. We started with a standard Qwen checkpoint so we could measure the cache separately from Broot's loop adapter and weight recipe. The model was Qwen3.5-9B in Unsloth's [Q6_K GGUF with embedded multi-token prediction (MTP)](https://huggingface.co/unsloth/Qwen3.5-9B-MTP-GGUF/tree/9716a636ee4bddc3fed678220b7a33dd2a4160ae).

## Mapping the eight attention layers

Qwen3.5-9B interleaves three Gated DeltaNet blocks with one full-attention block. That gives us eight main-model KV caches, at zero-based layers **3, 7, 11, 15, 19, 23, 27, and 31**. The recurrent state and the MTP head's separate cache were outside the precision sweep. [Qwen3.5-9B model card](https://huggingface.co/Qwen/Qwen3.5-9B)

We fixed the Q6_K weights and used the same model with FP16 KV as the reference. Then we changed one key or value tensor at a time to llama.cpp's `q8_0` or `q4_0`. Eight layers, two tensors per layer, and two formats gave us 32 probes. We ranked them by the mean KL divergence from the FP16 next-token distribution on 2K WikiText-2 validation chunks.

<img src="/research/qwen35-9b-kv/sensitivity.png" alt="Heatmap of the 32 cache probes. At Q4, keys in layers 3 and 7 and values in layer 31 cause the largest mean KL divergence from FP16." width="1005" height="870" loading="lazy" decoding="async" style="display:block;max-width:100%;height:auto;" />

*Each cell shows mean KL divergence in thousandths of a nat. All other KV tensors were FP16 in each probe. [Download the 32 probe results](/research/qwen35-9b-kv/sensitivity.csv).*

The last attention layer is the strongest reason to score keys and values independently. Its Q4 key was the least sensitive Q4 key in the sweep. Its Q4 value was the most sensitive Q4 value, and raising that value to Q8 brought its mean KL divergence from 0.000633 to 0.000062.

## From the map to a recipe

For each cache budget, we used the sum of the isolated KL scores to pick candidate formats. Then we ran each assembled mix because changing several tensors together can produce a different result from adding their individual effects. We selected the smallest mixed recipe that cleared the calibration gates and evaluated it on the 8K WikiText-2 test split.

| Zero-based layer | Key | Value |
| --- | --- | --- |
| 3 | FP16 | Q4_0 |
| 7 | Q8_0 | Q4_0 |
| 11, 15, 19, 23, 27 | Q4_0 | Q4_0 |
| 31 | Q4_0 | Q8_0 |

<div role="region" aria-label="8K benchmark results" tabindex="0" style="overflow-x:auto;">

| Main-model KV | KV at 8K | Mean KL ↓ | p99 KL ↓ | Top-1 agreement ↑ |
| --- | ---: | ---: | ---: | ---: |
| FP16 | 256 MiB | ≈0 | 0.00004 | 100.00% |
| Q8 keys / Q8 values | 136 MiB | 0.00059 | 0.00349 | 99.17% |
| Q8 keys / Q4 values | 104 MiB | 0.00293 | 0.01125 | 98.55% |
| Q4 keys / Q8 values | 104 MiB | 0.00855 | 0.01835 | 97.85% |
| **Layer-wise recipe** | **91.5 MiB** | **0.00442** | **0.01949** | **98.16%** |
| Q4 keys / Q4 values | 72 MiB | 0.00863 | 0.02578 | 97.79% |

</div>

The equal-size 104 MiB baselines make the overall asymmetry visible. Q8 keys with Q4 values showed about one-third the mean KL divergence of Q4 keys with Q8 values. The layer-wise recipe fits between that 104 MiB setting and uniform Q4. It spends an extra 19.5 MiB over uniform Q4 and roughly halves mean KL divergence. Uniform Q8 had the lowest KL divergence among the compressed settings.

## MTP and what the pilot measures

We also ran the assembled recipe with the embedded MTP drafter enabled, holding the draft cache at FP16 with a maximum of two draft tokens per step. Across three greedy prompts, the drafter accepted **222 of 313 tokens (70.9%)** with the recipe and **215 of 328 (65.5%)** with the FP16 main cache. Enabling MTP changed the exact token sequence on two of three prompts under each cache setting. Three prompts give us a smoke test for the draft path and too little evidence to establish an improvement in acceptance.

The quality sweep used the first two full chunks of each WikiText-2 split and scored next-token predictions in the second half of each chunk. The pilot gates were mean KL at most 0.01 nats, p99 KL at most 0.15 nats, an increase in mean negative log-likelihood of at most 0.01 nats, and top-1 agreement of at least 95%. The memory figures cover the main-model K/V buffers. Weights, recurrent state, the draft cache, and scratch buffers have their own allocations.

We ran on an RTX 4070 Ti SUPER at a 285 W power limit, using a patched llama.cpp b9509 build. The matching CUDA backend sent attention to CPU wherever a layer used different K and V formats. The KL comparisons therefore include the effects of that backend path. GPU deployment speed and quality on a CUDA build with mixed-format Flash Attention remain to be measured. [llama.cpp CUDA kernel selection](https://github.com/ggml-org/llama.cpp/blob/6f3a9f3de/ggml/src/ggml-cuda/fattn.cu)

## What carries over to Broot

KVTuner established the approach of measuring layer sensitivity and allocating mixed cache precision offline. Our next question is specific to Broot. Its second loop pass has its own attention cache slots, so we can sweep **layer, loop pass, and K or V** independently and check whether a cache that tolerates Q4 on the first pass needs more precision on the second. [KVTuner](https://proceedings.mlr.press/v267/li25dd.html) · [Broot loop quantization](/knowledge/broot-65b-looped-quant/)

**Reproduce the pilot.** Use the [pinned Q6_K MTP GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-MTP-GGUF/tree/9716a636ee4bddc3fed678220b7a33dd2a4160ae) and apply the [layer override patch](/research/qwen35-9b-kv/llama-b9509-kv-layer-types.patch) to llama.cpp commit `6f3a9f3dee3c27545371044a3a38005721ac8a8e`. Build the `llama-perplexity` and `llama-server` tools. The recipe's `layer_types_env` field supplies the value for `LLAMA_KV_LAYER_TYPES` with the main context's default K and V types set to FP16.

[Recipe JSON](/research/qwen35-9b-kv/recipe.json) · [All measurements](/research/qwen35-9b-kv/measurements.json) · [Sweep script](/research/qwen35-9b-kv/sweep.py) · [MTP check script](/research/qwen35-9b-kv/mtp_check.py)
