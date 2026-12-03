---
title: "Where Qwen3.5-9B Needs More KV Cache Precision"
description: "A 32-probe sensitivity map for Qwen3.5-9B, with uniform Q8 and Q4 baselines and four mixed-precision KV recipes tested at 2K and 8K."
category: "Papers"
format: "Write-up"
date: 2026-12-03
draft: true
order: 3
---

On Qwen3.5-9B, the two most Q4-sensitive keys were in attention layers 3 and 7. The most Q4-sensitive value was in the final attention layer, 31. Protecting those parts of the cache gave us an 8K recipe of **91.5 MiB**, down from **256 MiB** at FP16. We then used IQ4_NL, Q6_K, and selective Q2_K to bring the mixed recipes down to **78.25–87.75 MiB** and compared them with uniform Q8 and Q4.

Our [Broot weight quantization work](/knowledge/broot-65b-looped-quant/) asks which tensors deserve more bits. We applied the same idea to the key and value activations saved for attention during inference. We started with a standard Qwen checkpoint so we could measure the cache separately from Broot's loop adapter and weight recipe. The model was Qwen3.5-9B in Unsloth's [Q6_K GGUF with embedded multi-token prediction (MTP)](https://huggingface.co/unsloth/Qwen3.5-9B-MTP-GGUF/tree/9716a636ee4bddc3fed678220b7a33dd2a4160ae).

## Mapping the eight attention layers

Qwen3.5-9B interleaves three Gated DeltaNet blocks with one full-attention block. That gives us eight main-model KV caches, at zero-based layers **3, 7, 11, 15, 19, 23, 27, and 31**. The recurrent state and the MTP head's separate cache were outside the precision sweep. [Qwen3.5-9B model card](https://huggingface.co/Qwen/Qwen3.5-9B)

We fixed the Q6_K weights and used the same model with FP16 KV as the reference. Then we changed one key or value tensor at a time to llama.cpp's `q8_0` or `q4_0`. Eight layers, two tensors per layer, and two formats gave us 32 probes. We ranked them by the mean KL divergence from the FP16 next-token distribution on 2K WikiText-2 validation chunks.

<img src="/research/qwen35-9b-kv/sensitivity.png" alt="Heatmap of the 32 cache probes. At Q4, keys in layers 3 and 7 and values in layer 31 cause the largest mean KL divergence from FP16." width="1005" height="870" loading="lazy" decoding="async" style="display:block;max-width:100%;height:auto;" />

*Each cell shows mean KL divergence in thousandths of a nat. All other KV tensors were FP16 in each probe. [Download the 32 probe results](/research/qwen35-9b-kv/sensitivity.csv).*

The last attention layer is the strongest reason to score keys and values independently. Its Q4 key was the least sensitive Q4 key in the sweep. Its Q4 value was the most sensitive Q4 value, and raising that value to Q8 brought its mean KL divergence from 0.000633 to 0.000062.

## From the map to a recipe

For each cache budget, we used the sum of the isolated KL scores to pick candidate formats. Then we ran each assembled mix because changing several tensors together can produce a different result from adding their individual effects. We selected the smallest mixed recipe that cleared the calibration gates and evaluated it on the 8K WikiText-2 test split.

| Zero-based layer | Initial key format | Initial value format |
| --- | --- | --- |
| 3 | FP16 | Q4_0 |
| 7 | Q8_0 | Q4_0 |
| 11, 15, 19, 23, 27 | Q4_0 | Q4_0 |
| 31 | Q4_0 | Q8_0 |

At the same 104 MiB budget, Q8 keys with Q4 values showed about one-third the mean KL divergence of Q4 keys with Q8 values. The initial layer-wise recipe spent 19.5 MiB more than uniform Q4 and roughly halved mean KL divergence. These results motivated separate precision choices for each key and value.

## Extending the recipe with IQ4, Q6, and Q2

We tested three substitutions against the initial layer-wise recipe. On the 2K test chunks, replacing the Q4 keys with IQ4_NL lowered mean KL from 0.003731 to 0.002254 at the same cache size, while mean next-token loss rose slightly. At 8K, replacing the two Q8 slots with Q6_K saved 3.875 MiB and moved mean KL from 0.004419 to 0.004431. At 2K, Q2_K passed the pilot gates both for layer 23's complete K/V pair and for the values in layers 15, 19, 23, and 27 tested together. [Follow-up measurements](/research/qwen35-9b-kv/extra-format-measurements.json) · [Q2_K probe results](/research/qwen35-9b-kv/q2-sensitivity.csv)

We assembled two presets from those measurements. **Quality** uses Q2_K for values at layers 23 and 27. **Compact** adds Q2_K for values at layers 15 and 19 and the key at layer 23. Both use IQ4_NL for the remaining original Q4 slots and FP16 for the layer 3 key. Each preset was tested with either Q6_K or Q8_0 for the layer 7 key and layer 31 value. [Download the final presets](/research/qwen35-9b-kv/final-presets.json)

## Final 8K comparison

<div role="region" aria-label="8K benchmark results" tabindex="0" style="overflow-x:auto;">

| Main-model KV | KV at 8K | Mean KL ↓ | p99 KL ↓ | Top-1 agreement ↑ |
| --- | ---: | ---: | ---: | ---: |
| FP16 | 256 MiB | ≈0 | 0.00004 | 100.00% |
| Q8 keys / Q8 values | 136 MiB | 0.00059 | 0.00349 | 99.17% |
| Q8 keys / Q4 values | 104 MiB | 0.00293 | 0.01125 | 98.55% |
| Q4 keys / Q8 values | 104 MiB | 0.00855 | 0.01835 | 97.85% |
| Initial layer-wise recipe | 91.5 MiB | 0.00442 | 0.01949 | 98.16% |
| Quality with Q8 | 87.75 MiB | 0.00465 | 0.03135 | 97.92% |
| Quality with Q6 | 83.875 MiB | 0.00495 | 0.03264 | 97.90% |
| Compact with Q8 | 82.125 MiB | 0.00842 | 0.06996 | 96.81% |
| Compact with Q6 | 78.25 MiB | 0.00840 | 0.06062 | 96.89% |
| Q4 keys / Q4 values | 72 MiB | 0.00863 | 0.02578 | 97.79% |

</div>

Uniform Q8 delivered the closest match to FP16 among the compressed settings. Quality with Q8 used 48.25 MiB less cache than uniform Q8 and stayed below 0.005 mean KL. Uniform Q4 used less cache and kept higher top-1 agreement than either Compact variant. The Compact variants had slightly lower mean KL than uniform Q4 and higher p99 KL. The resulting preference depends on which quality metric matters to the workload. [Final 2K and 8K measurements](/research/qwen35-9b-kv/final-measurements.json)

## MTP acceptance and greedy output

We tested the final presets and uniform Q8 on two fixed prompts of 14 and 836 tokens. Each request generated 128 tokens. The embedded MTP head used FP16 draft KV and proposed up to two tokens per step. We measured draft acceptance and compared the exact greedy tokens generated with drafting on and off.

| Main KV | Accepted drafts | Identical outputs with MTP on and off |
| --- | ---: | ---: |
| Uniform Q8 | 158 / 189 (83.6%) | 0 / 2 |
| Quality with Q8 | 158 / 190 (83.2%) | 2 / 2 |
| Quality with Q6 | 149 / 207 (72.0%) | 2 / 2 |
| Compact with Q8 | 151 / 204 (74.0%) | 2 / 2 |
| Compact with Q6 | 142 / 222 (64.0%) | 2 / 2 |

Restoring Q8 raised draft acceptance by about ten percentage points in each mixed preset on these two prompts. Uniform Q8 had the highest acceptance and produced different greedy tokens with drafting enabled on both prompts. Draft acceptance measures how many proposed tokens the verifier keeps. End-to-end speed needs its own timing on a common backend. [Final MTP measurements](/research/qwen35-9b-kv/final-measurements.json)

## What the pilot measures

The quality sweep used the first two full chunks of each WikiText-2 split and scored next-token predictions in the second half of each chunk. Top-1 agreement compares the most likely token against the FP16 cache reference on the same input prefix. The pilot gates were mean KL at most 0.01 nats, p99 KL at most 0.15 nats, an increase in mean negative log-likelihood of at most 0.01 nats, and top-1 agreement of at least 95%. The memory figures cover the main-model K/V buffers. Weights, recurrent state, the draft cache, and scratch buffers have their own allocations.

We ran on an RTX 4070 Ti SUPER at a 285 W power limit using llama.cpp b9509. Uniform Q8 and Q4 used CUDA attention. The mixed-format runs used the research patch and CPU fallback for affected attention paths, including IQ4_NL. Pairs containing Q6_K or Q2_K also used CPU storage. Restoring Q8 increased total KV by 3.875 MiB per preset and GPU-resident KV by 26 MiB because both affected pairs moved to GPU storage. The quality comparisons include these backend choices. [llama.cpp CUDA kernel selection](https://github.com/ggml-org/llama.cpp/blob/6f3a9f3de/ggml/src/ggml-cuda/fattn.cu)

## What carries over to Broot

KVTuner established the approach of measuring layer sensitivity and allocating mixed cache precision offline. Our next question is specific to Broot. Its second loop pass has its own attention cache slots, so we can sweep **layer, loop pass, and K or V** independently and check whether a cache that tolerates Q4 on the first pass needs more precision on the second. [KVTuner](https://proceedings.mlr.press/v267/li25dd.html) · [Broot loop quantization](/knowledge/broot-65b-looped-quant/)

**Reproduce the pilot.** Use the [pinned Q6_K MTP GGUF](https://huggingface.co/unsloth/Qwen3.5-9B-MTP-GGUF/tree/9716a636ee4bddc3fed678220b7a33dd2a4160ae) and build `llama-perplexity` and `llama-server` from llama.cpp commit `6f3a9f3dee3c27545371044a3a38005721ac8a8e`. Uniform Q8 uses the native flags `-ctk q8_0 -ctv q8_0`. For the mixed presets, apply the [extended layer override patch](/research/qwen35-9b-kv/llama-b9509-kv-extra-formats.patch) and use the preset's `layer_types_env` field for `LLAMA_KV_LAYER_TYPES` with FP16 as the main context's default.

[Final recipes](/research/qwen35-9b-kv/final-presets.json) · [Final measurements](/research/qwen35-9b-kv/final-measurements.json) · [Initial recipe](/research/qwen35-9b-kv/recipe.json) · [Initial measurements](/research/qwen35-9b-kv/measurements.json) · [Sweep script](/research/qwen35-9b-kv/sweep.py) · [MTP check script](/research/qwen35-9b-kv/mtp_check.py)
