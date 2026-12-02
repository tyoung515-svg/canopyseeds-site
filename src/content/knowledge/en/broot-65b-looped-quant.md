---
title: "Broot-65B-A6B: Zero-Shot Recurrent-Depth Looping & Loop-Aware Quantization on a 16 GB GPU"
description: "How we recovered an exact 48-layer router mapping (min_cos = 1.00000) to zero-shot transfer a T=2 recurrent-depth loop adapter onto pruned Groot-65B-A6B, designed a loop-aware dynamic IQ3_XXS quant, and hit 60–77 tok/s with 0% SSD paging on a single RTX 4070 Ti SUPER."
category: "Papers"
format: "Write-up"
date: 2026-12-02
order: 1
---

**Broot-65B-A6B** (*Bob + Groot*) is a local-first, loop-aware quantization of [`GrootTeam/Groot-65B-A6B-261023`](https://huggingface.co/GrootTeam/Groot-65B-A6B-261023) paired with a zero-shot sliced **`T=2` recurrent-depth loop adapter** from [`alesha-pro/Looped-Qwen3.8-Flash-Next`](https://huggingface.co/alesha-pro/Looped-Qwen3.8-Flash-Next).

- **Download weights, loop adapter & recipe:** [thestashthai/Broot-65B-A6B-GGUF on Hugging Face](https://huggingface.co/thestashthai/Broot-65B-A6B-GGUF)

The goal was practical: get full-125B-class agentic reasoning, tool calling, and long-context synthesis inside a **~24 GiB MoE expert footprint** on a single **16 GB VRAM consumer GPU + 64 GB RAM** (with zero SSD paging), challenging smaller 35B-A3B and Inkling-class models while keeping the full 51B PLE n-gram table and 1.4B MTP speculative drafter.

---

## 1. The Zero-Shot `512 → 256` Router Discovery

`Groot-65B-A6B-261023` is a 256-expert pruned sibling of `Qwen3.8-Flash-Next` (`512` experts). Both share the exact `qwen4_exp` geometry:

- **48 transformer layers** (`36` Gated DeltaNet + `12` sparse attention QSA, full attention every 4th layer)
- **`N = 2560`**, **`hc = 4`** (`hc_lr = 320`), **`n_ff = 640`**, **`K = 10`** active experts per token
- **51B PLE n-gram lookup table** + **1.4B `blk.48` Multi-Token Prediction (MTP)** drafter

Because Groot was pruned from QFN with minimal post-training (`< 0.1B` tokens), we tested whether Groot's `mlp.gate.weight [256, 2560]` rows could be matched 1-to-1 back to QFN's `[512, 2560]` router rows using HTTP Range reads directly against both Hugging Face repos.

**Result:** Every single layer (`L00` through `L47`) matched a unique 256-row subset of QFN's 512 experts with a **global `min_cos = 1.00000`** (`rel_L2 = 0.0003–0.0005`).

Using that exact 48-layer index map (`groot256_expert_map.json`), we performed a pure zero-shot slice of the recurrent-depth overlay:

1. **Loop Adapter (`ckpt_final.safetensors` → `ckpt_final_groot256.safetensors`):** Sliced all 24 router LoRA tensors (`core_steps.*.layer.mlp.gate.lora_b` and `coda.*.mlp.gate.lora_b`) from `[512, 16]` → `[256, 16]` along the recovered per-layer indices. All other LoRA and `gated_workspace` hooks (`210` hooks across core `[16, 32)` and coda `8` layers) transferred unmodified.
2. **Expert Hotness Profile (`qwen4exp-48x512.prof` → `qwen4exp-48x256.prof`):** Sliced and re-ranked the `48×512` expert frequency table into `12,288` ranked `48×256` pairs so the VRAM expert cache pins the hottest Groot experts first.

Zero retraining, zero base-weight edits.

---

## 2. Engine Port (`Adamant`, `sm_89`)

To run `T=2` looping natively on Windows with a 16 GB RTX 4070 Ti SUPER (`sm_89`), we ported the full `loop_adapter` stack into **Adamant** (our `sm_89` Windows fork of Basalt/Strata):

- **CUDA kernels & hooks:** Ported `loop_adapter.{hpp,cu}` and shared-expert hooks for both decode and prefill (`gated_workspace` mode, `kQsaCommitMaxLayers` bumped `16 → 32` for looped QSA commits).
- **`NE == 256` router-LoRA decode path:** Upstream's fused decode router assumed `NE == 512`; we added a clean `NE != 512` path (`bf16_gemv_fp32_mmvf_multi` + `loop_lora_add(..., kMoeGate)` + `router_top10`) so `256`-expert Groot runs with full LoRA-adjusted routing on every loop pass.
- **Bundled `-MTP.gguf` support:** Updated the converter and loader to cleanly skip trailing `blk.48.*` MTP tensors when packing standalone `-MTP.gguf` files into `.basalt` containers.

---

## 3. Quantization Study: ISTA (`GSQ-RCO`) vs. Unsloth (`UDv3.1`) vs. Uniform `FIQ`

Before building our own quant, we inspected the per-layer tensor allocations of [`ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF`](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF), [`unsloth/Qwen3.8-Flash-Next-GGUF`](https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF) (`UD-Q2_K_XL` and `UD-IQ3_XXS`), and `BoxyFit/Groot-65B-A6B-8V32D-FIQ`.

Two findings shaped **Broot `LoopUD-IQ3_XXS`**:

1. **The `n_ff = 640` block constraint:** `ffn_gate_exps` and `ffn_up_exps` (`K = 2560 = 10 × 256`) accept any 256-block i-quant (`IQ2_S`, `IQ3_XXS`, `IQ3_S`, `IQ4_XS`), while `ffn_down_exps` (`K = 640`, not divisible by 256) is restricted to block-32/64 types (`Q2_0`, `IQ4_NL`, `Q5_0`, `Q8_0`).
2. **Exact overlap with our `T=2` loop core:** Both ISTA's gradient-based `RCO` and Unsloth's `UDv3.1` independently flag **`L16–L31`** (our exact `T=2` recurrent-loop core) and **`L37–L47`** (our `T=2` coda and final readout) as the most sensitive layers in the network, while `L08–L13` are the least sensitive.

### The `LoopUD-IQ3_XXS` Recipe

Starting from `mradermacher`'s lossless `Q8_0` base (`1,256` tensors) and calibrating with **`IsValorum`'s 1.25M-token Groot importance matrix** (`927/927` entries, 611 chunks):

- **Dense, Attention, Shared Experts, HyperConnections, SSM, Indexer, Embeddings, Output & `blk.48` MTP:** **100% bit-exact `Q8_0`** (zero requantization loss; ~1.4 GiB total).
- **51B PLE n-gram table (`per_layer_token_embd.weight`):** **`IQ4_NL`** (`26.82 GiB`).
- **MoE `gate`/`up` (zero `IQ2_XXS` anywhere):**
  - **100% of the `T=2` loop core (`L16–L31`)** + sensitive early/coda layers (`L14, L33, L35, L37–L38, L40–L42, L45–L46`) → **`IQ3_XXS`** (26 layers)
  - **Final readout (`L47`)** → **`IQ4_XS`** (1 layer)
  - Remaining insensitive layers → **`IQ2_S`** (21 layers)
- **MoE `down`:** **`IQ4_NL`** on 45/48 layers; **`Q2_0`** only on the 3 least-sensitive layers (`L08, L10, L13`).
- **Final size:** **`56.81 GiB`** GGUF (`23.66 GiB` MoE experts, `3.37 bpw` average expert width).

---

## 4. Live Head-to-Head Benchmarks (Single 16 GB GPU + 64 GB RAM)

All three models were tested on the exact same multi-turn live agentic web-research prompt in Unsloth Studio on an **RTX 4070 Ti SUPER (16 GB VRAM) + Ryzen 9 9950X + 64 GB RAM** (`65536` context, `q4_0` KV, `T=2` recurrent depth, `1.4B` MTP drafter):

| Metric | **Broot `LoopUD-IQ3_XXS` (`T=2`)** | Groot `8V32D-FIQ` (`T=2`) | Full QFN-125B `UD-IQ2_XS` (`T=2`) |
|---|---:|---:|---:|
| **MoE Expert Pool** | **23.8 GiB** (`0%` SSD) | 20.2 GiB (`0%` SSD) | 38.8 GiB (`0%` SSD) |
| **Decode Speed** | **60.4 – 77.1 tok/s** | 76.9 – 97.6 tok/s | 60.4 – 84.2 tok/s |
| **Peak Prefill** | **2,388.5 tok/s** (10.7K tok) | 1,776.8 tok/s (5.3K tok) | — |
| **VRAM Expert Hit Rate** | **72.1% – 74.6%** (`31.0%` in VRAM) | 79.8% – 85.5% (`36.4%` in VRAM) | 67.5% – 72.9% |
| **MTP Draft Acceptance** | **67.8%** (peak **82.9%**) | 67.5% | 71.2% |
| **Turn-1 Wall-Clock** | **88.5 s** (10 tool calls) | 128.4 s (16 tool calls) | 294.3 s (22 tool calls) |
| **Follow-up @ 24K ctx** | **60.4 tok/s** (1,307 tok) | — | 72.3 tok/s (1,564 tok) |
| **Free System RAM** | **14.5 GB free** / 64 GB | 25.6 GB free / 64 GB | 7.4 GB free / 64 GB |

In practice, `LoopUD-IQ3_XXS` finished Turn 1 **3.3× faster** than full QFN-125B while synthesizing multi-lingual sources cleanly up to 24.2K context at **60+ tok/s**, with zero tool-call failures or repetition.

---

## 5. Download & Credits

Everything — the `56.81 GiB` standalone GGUF, the sliced `ckpt_final_groot256.safetensors` loop adapter, the 48-layer router index map, the `48×256` expert profile, and the exact `llama-quantize` recipe — is published at:

- **[https://huggingface.co/thestashthai/Broot-65B-A6B-GGUF](https://huggingface.co/thestashthai/Broot-65B-A6B-GGUF)**

Built on work from `GrootTeam`, `alesha-pro`, `IsValorum`, `mradermacher`, `Unsloth`, and `ISTA-DASLab`.
