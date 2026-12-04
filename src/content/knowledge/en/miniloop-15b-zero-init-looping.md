---
title: "MiniLoop-15B-A2.5B: Zero-Init Looped-Depth Conversion on a Single Consumer GPU"
description: "Converting openbmb/MiniCPM5-15B-A2.5B into a T=2 looped MoE with an 18.95M FP32 LingLoop cross-pass bridge, native llama.cpp minicpm5_moe_loop runtime, 6.15h training on a single 16 GB RTX 4070 Ti SUPER, and +12.0/+15.4 pts IFBench lift with -34% shorter GPQA reasoning."
category: "Papers"
format: "Write-up"
date: 2026-12-04
order: 1
---

**MiniLoop-15B-A2.5B** is an open, end-to-end engineering validation of converting a standard non-looped Mixture-of-Experts model (`openbmb/MiniCPM5-15B-A2.5B`, `28L`, `160` experts, `top-k = 16`, pure GQA) into a **`T=2` recurrent-depth looped MoE** using only **`18.95M` FP32 trainable parameters (`0.12%` of total weights)** on a single **16 GB consumer GPU** (`RTX 4070 Ti SUPER`).

---

## 1. Architecture: Zero-Init `LingLoopLayerBridge`

Following the `inkling2_loop` / `WebBrain-LingLoop` cross-pass bridge design, all base weights of `MiniCPM5-15B-A2.5B` remain **100% frozen**. We partition the 28 layers into:

- **Prelude (`L0–L4`, 5 layers):** `L0` (dense `n_ff=8192`) + `L1–L4` (MoE) — executed **once**, producing anchor `h_prelude`.
- **Recurrent Core (`L5–L22`, 18 MoE layers):** Executed **twice** (`T=2`) using isolated virtual KV slots `28..45` (because `n_kv_heads = 2`, the pass-1 KV overhead is minimal).
- **Coda (`L23–L27`, 5 MoE layers):** Executed **once** into `output_norm` + `lm_head`.

On pass 1, each of the 18 core layers attaches a lightweight FP32 bridge (`rank = 64`):
- A depth-attention query (`msg_query [2, 2048]`) reads `m_attn` and `m_ffn` from the RMS-normalized bank of all 18 pass-0 core layer outputs.
- Two zero-init forget/gain gates (`attn_ctrl`, `ffn_ctrl`) act strictly on the **sub-layer inputs** (leaving the residual stream ungated, matching `llama.cpp` `graph::control` bit-for-bit):
  - `r = W_down · [RMSNorm(h); RMSNorm(m)]`
  - `h_gated = h - tanh(W_forget · r) ⊙ h + tanh(W_gain · r) ⊙ m`
- **Total trainable parameters:** `18 × 1,052,672` = **`18,948,096` (`75.8 MB` in FP32)**.
- **Zero-init identity guarantee:** Because `W_forget = W_gain = 0` at step 0, `T=2` is mathematically identical to `T=1` at initialization — zero degradation of base capabilities.

---

## 2. Verification Gates (PyTorch & Native `llama.cpp`)

Before training, we verified both the PyTorch trainer and a new native `minicpm5_moe_loop` architecture in `llama.cpp` (~155 lines mirroring `bailingmoe2_loop` / `bailingmoe3_loop`, with `.loop_` tensors pinned `F32` and `LLAMA_LOOP_COUNT=N` for depth toggling):

| Gate | Check | Measured Result |
|---|---|---|
| **Gate 0 (PyTorch)** | Step-0 identity (`T=2` vs. `T=1`, 512 tok) | **Bitwise `0.0` max-abs diff** (`100%` argmax; perturbation moves logits by `9.56`) |
| **Gate 0 (NF4 Base)** | NF4-experts-only (`9.95 GB`) vs. NF4-everything (`8.66 GB`) | **`+0.8%` PPL** (`KL 0.022`, `95.2%` top-1) vs. `+11.3%` PPL (`KL 0.175`) |
| **Gate 1 (`llama.cpp`)** | `test-llama-archs -a loop` (CUDA0 + CPU + Meta) | **10/10 passed** (zero regressions on `bailingmoe2/3_loop` & `inkling2_loop`) |
| **Gate 1 (Step-0 GGUF)** | `LLAMA_LOOP_COUNT=1` vs. `=2` (466 MB logit dump) | **Byte-identical MD5** (`PPL 4.2230` at both; stock `minicpm5_moe` == `T=1` byte-exact) |
| **Gate 1 (Cross-Engine)** | Trained step-20 `PyTorch T=2 ‖ llama.cpp T=2` | **`KL = 0.0258` (`92.0%` top-1)** — tighter than `T=1` base-quant floor (`0.0378`) |

We also built `export_gguf.py --swap-only`, which hot-swaps any trained `75.8 MB` FP32 adapter `.safetensors` directly into an existing quantized GGUF (`Q8_0` or `LoopUD-Q6_v2`) in seconds without re-quantizing.

---

## 3. Single-GPU Overnight Training (6.15 Hours, `3.68M` Tokens)

Training ran unattended on PC 1 (`RTX 4070 Ti SUPER 16 GB`) with `NF4 experts-only` frozen base, `max_len = 1536`, `accum = 8`, `AdamW (lr = 2e-4, cosine)`, and `0` WDDM memory spill (`14.3 GiB` peak VRAM).

- **Volume:** `1,330` optimizer steps (`3.68M` assistant-labelled tokens, ~0.65 epochs of the `5.66M`-token multi-domain reasoning/coding/tool-calling pool, zero repeated sequences).
- **Held-out validation curve (32 unseen seqs, fixed `@768`):**
  - Step `0` (`T=1 == T=2`): **`0.72323`** (`PPL 2.061`)
  - Step `50` (`0.14M` tok): **`0.53830`** (`−0.1849`, `79.8%` of total gain)
  - Step `600` (`1.67M` tok): **`0.49945`** (`−0.2238`, `96.6%` of total gain)
  - Step `1300` (`3.61M` tok, **best**): **`0.49153`** (**−32.0% val NLL**, `PPL 1.635`)

---

## 4. Downstream `T=1` vs. `T=2` Evaluation (`LoopUD-Q6_v2`, `@4k`)

Hot-swapping the step-1300 adapter into `MiniLoop-15B-A2.5B-LoopUD-Q6_v2.gguf` (`11.28 GB`, 100% VRAM) and `Q8_0` (`16 GB`) and evaluating on zero-overlap **IFBench (`n=25`)**, **GPQA Diamond (`n=50`)** (`temp=0.6`, `top_p=0.95`, `max_tokens=4096`), and raw WikiText-2 / Python stdlib PPL:

| Metric | `T=1` (Frozen Base) | **`T=2` (6.15h SFT s1300)** | Delta / Flips |
|---|---:|---:|---|
| **IFBench Prompt-Strict @4k** | `11/25` (`44.0%`) | **`14/25` (`56.0%`)** | **+12.0 pts** (`both=8`, `+6 / −3`) |
| **IFBench Instruction-Strict** | `42.3%` | **`57.7%`** | **+15.4 pts** |
| **GPQA Diamond @4k** | `27/50` (`54.0%`) | `26/50` (`52.0%`) | `−2.0 pts` (`both=23`, `+3 / −4`, noise) |
| **GPQA Med. Reasoning Tok** | `3,120` (`21` cutoffs) | **`2,049`** (`19` cutoffs) | **−34.3% shorter thinking** |
| **Raw WikiText-2 PPL (`Q8_0`)** | `8.3600 ± 0.250` | **`8.2905 ± 0.245`** | Improved (zero forgetting) |
| **Raw Python PPL (`Q8_0`)** | `2.2594 ± 0.045` | `2.2731 ± 0.044` | Flat (`LoopUD-Q6_v2`: `2.2791`) |

---

## 5. Key Takeaways & Next Step (`Qwen4-35B-A3B-Loop`)

1. **Stage 1 SFT alone delivers strong instruction adherence & conciseness** (`+12–15 pts` IFBench, `−34%` GPQA thinking tokens, zero forgetting on raw prose/code) in just `~3–4M` tokens (~6h on a consumer 16 GB GPU, or **< 1h on an H200**).
2. **Hard STEM/GPQA gains need Stage 2 RLVR:** Plain SFT on general traces leaves GPQA accuracy flat (`54% → 52%`); adding a short verifier-rewarded **Stage 2 RLVR (GRPO)** pass on the `16–19M` bridge is the clean next step to drive pass-2 self-correction.
3. **Caveat:** No matched-capacity `T=1` adapter control was trained in this overnight run, so part of the IFBench/conciseness lift may reflect trace-distribution adaptation alongside extra depth.
4. **Next target:** Scaling this exact two-stage pipeline (`16.8M` `LingLoopLayerBridge` hooked right after `hc_read(R)` on `L12–L27` + `qwen4exp_loop` + **Anchor-First `LoopUD v2`**) onto **`Qwen/Qwen4-35B-A3B`**.

---

## Credits & Open-Source License

- **Base Model:** `openbmb/MiniCPM5-15B-A2.5B` (Apache-2.0).
- **Loop Precedents:** `inkling2_loop` and `webbrain-one/WebBrain-LingLoop-8B-A1.3B` (`esokullu` / `ggml-org/llama.cpp#33298`).
- **License:** Paper released under **CC BY 4.0**; code and patches under **Apache-2.0**.
