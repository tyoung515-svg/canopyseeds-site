---
title: "LoopUD v2: Anchor-First Dynamic Quantization for Looped Mixture-of-Experts Models"
description: "How a 46-probe GGUF tensor-splicing sweep overturned our v1 looped-quantization heuristic, revealed a 10x prelude-anchor sensitivity gradient, cut KLD in half on WebBrain-LingLoop-8B (-17.5% smaller and +14.6% faster than stock Q6_K), and transferred zero-shot to MiniCPM5-15B (-38% KLD vs. stock Q6_K)."
category: "Papers"
format: "Write-up"
date: 2026-12-04
order: 0
audioSrc: "/media/loopud-v2-anchor-first-podcast.m4a"
---

**LoopUD v2** (*Loop-Aware Dynamic Quantization, Anchor-First*) is an empirical quantization methodology for looped-depth Mixture-of-Experts (MoE) transformers, validated across three distinct architectures: `Broot-65B-A6B` (`48L`, `qwen4_exp`), `WebBrain-LingLoop-8B-A1.3B` (`24L`, hybrid `3 KDA + 1 MLA`), and `MiniCPM5-15B-A2.5B` (`28L`, pure GQA).

- **Published GGUFs, recipes, imatrix, `bailingmoe3_loop` patch & raw sweep TSV:** [thestashthai/WebBrain-LingLoop-8B-A1.3B-LoopUD-GGUF on Hugging Face](https://huggingface.co/thestashthai/WebBrain-LingLoop-8B-A1.3B-LoopUD-GGUF)
- **Prior Broot-65B-A6B v1 lineup:** [thestashthai/Broot-65B-A6B-GGUF on Hugging Face](https://huggingface.co/thestashthai/Broot-65B-A6B-GGUF)

> **Open Experiment Note:** The LingLoop and MiniCPM5 quantization numbers below are logit-level measurements (KLD and top-1 agreement vs. uncompressed `BF16` or `Q8_0`) on held-out text slices (~8k–16k tokens per corpus), paired with downstream task evaluations on `Broot-65B-A6B` and `MiniLoop-15B-A2.5B`. All recipes, patches, and raw sweep logs are published openly for review and reproduction.

---

## 1. The Flaw in LoopUD v1

Looped-depth MoE models execute a core block of layers twice (`T=2`) using isolated per-pass caches and a lightweight cross-pass adapter (`12.6M–19.0M` FP32 parameters, `< 0.2%` of total weights).

In **LoopUD v1**, we followed an intuitive heuristic: *only the recurrent core runs twice, so protect 100% of the loop core and final readout layer, and compress the single-pass prelude and coda.*

On `Broot-65B-A6B` (`48L`, 256 experts), v1 delivered a strong task-level win — doubling the `T=2` Python coding lift (`+4` vs. `+2` `pass@1` tasks over uniform `8V32D-FIQ`, reaching `25/26` overall and `8/8` coding on `LoopUD-IQ4_XS`). However, when we ported v1 to `WebBrain-LingLoop-8B-A1.3B` (`24L`: `L0` dense, `L1–L3` prelude, `L4–L19` `T=2` core, `L20–L23` coda) where we could measure exact KLD against official `BF16` logits, **v1 stalled at ~2× the KLD of stock `Q6_K`** (`0.0404` vs. `0.0204` Wiki KLD).

### Infrastructure Waste in Stock Quants
Inspecting official `WebBrain-LingLoop-8B-A1.3B` `Q4_K_M` (`5.62 GB`) and `Q6_K` (`7.32 GB`) revealed a separate issue: `output.weight` (`[1536, 157184]`) was left in `F32` (`~965 MB`), while `token_embd`, `attn_*`, `ssm_*`, and `ffn_*_shexp` were quantized down to `Q4_K`/`Q6_K`. Moving `output.weight` from `F32 → Q8_0` immediately frees **`~709 MB`**, allowing LoopUD to pin **every** non-expert matrix to `Q8_0` while keeping `loop_*`, routers (`ffn_gate_inp`), and norms untouched in `F32`.

---

## 2. The 46-Probe Sensitivity Sweep & Anchor-First Discovery

To find where the remaining KLD came from without re-quantizing 46 full models, we built a **zero-reencode GGUF V3 tensor splicer** (`sweep_sensitivity.py`). We quantized two donor GGUFs once (`Base_Q6_K`: `Q8_0` infrastructure + all 23 MoE layers `Q6_K`, `wiki KLD = 0.01387`, `code KLD = 0.00763`; and `Donor_IQ3_S`: all 23 MoE layers `IQ3_S`), then spliced one layer's `ffn_gate+up_exps` (`−78.6 MB`) or `ffn_down_exps` (`−39.3 MB`) at a time into `Base_Q6_K` (~2s/splice, 13.4 minutes total for all 47 runs on `wiki32` + `code32`).

### Looped-Anchor Error Propagation

```text
Input Tokens
     │
     ▼
┌──────────────────────────────────────────────────────────┐
│  PRELUDE ANCHOR (L1–L3)  ──  #1 Most Sensitive (~355)    │
│  Builds h_prelude consumed by BOTH Pass 0 AND Pass 1     │
└──────────────┬─────────────────────────────┬─────────────┘
               │ h_prelude (Pass 0)          │ h_prelude reset (Pass 1)
               ▼                             ▼
┌────────────────────────────┐   ┌────────────────────────────┐
│  Early Core (L4–L7)        │   │  Early Core (L4–L7, P1)    │
│  Loop Entry Spike (~272)   │   │  + Cross-Pass Depth-Attn   │
└──────────────┬─────────────┘   └──────────────┬─────────────┘
               ▼                                ▼
┌────────────────────────────┐   ┌────────────────────────────┐
│  Mid/Late Core (L8–L19)    │──▶│  Mid/Late Core (L8–L19)    │
│  Decaying Sensitivity      │   │  (prev_states bank read)   │
└────────────────────────────┘   └──────────────┬─────────────┘
                                                ▼
                                 ┌────────────────────────────┐
                                 │  CODA / READOUT (L20–L23)  │
                                 │  Least Sensitive (37–75)   │
                                 │  6.5×–9.6× Cheaper / Byte  │
                                 └────────────────────────────┘
```

### Measured Sensitivity Ranks (`Q6_K → IQ3_S`, `T=2` vs. Official `BF16`)

| Rank | Region | Tensor Group | Bytes Saved | `ΔWiki KLD` | `ΔCode KLD` | Combined `ΔKLD / MB` (`×10⁻⁶`) |
|---|---|---|---:|---:|---:|---:|
| **#1** | **Prelude Anchor** | **`L01_down`** | `39.3 MB` | **`+0.00839`** | **`+0.00556`** | **`354.7`** |
| **#2** | **Prelude Anchor** | **`L01_gu`** | `78.6 MB` | **`+0.01484`** | **`+0.00949`** | **`309.3`** |
| **#3** | **Loop Entry** | **`L04_down`** | `39.3 MB` | **`+0.00684`** | **`+0.00385`** | **`271.8`** |
| #4 | Prelude Anchor | `L02_gu` | `78.6 MB` | `+0.01353` | `+0.00764` | `269.2` |
| #5 | Prelude Anchor | `L02_down` | `39.3 MB` | `+0.00719` | `+0.00328` | `266.4` |
| #6 | Prelude Anchor (MLA) | `L03_down` | `39.3 MB` | `+0.00718` | `+0.00313` | `262.2` |
| #7 | Prelude Anchor (MLA) | `L03_gu` | `78.6 MB` | `+0.01334` | `+0.00613` | `247.6` |
| #8–12 | Early Core | `L04_gu`, `L05–L06` | `39.3–78.6 MB` | `+0.0041–0.0111` | `+0.0028–0.0068` | `159.6–232.5` |
| #34–42 | Late Core / Coda | `L14–L21` | `39.3–78.6 MB` | `+0.0015–0.0047` | `+0.0008–0.0025` | `58.3–83.7` |
| #43 | Readout (MLA) | `L23_down` | `39.3 MB` | `+0.00131` | `+0.00071` | `51.5` |
| #44 | Coda | `L22_gu` | `78.6 MB` | `+0.00178` | `+0.00149` | `41.6` |
| #45 | Readout (MLA) | `L23_gu` | `78.6 MB` | `+0.00208` | `+0.00119` | `41.5` |
| **#46** | **Coda** | **`L22_down`** | `39.3 MB` | **`+0.00085`** | **`+0.00060`** | **`36.9`** |

### Three Key Findings
1. **Prelude Anchor Dominates (~10× gradient):** Because every loop pass resets to `h_prelude`, quantization error in `L1–L3` corrupts the shared foundation fed into **both Pass 0 and Pass 1** and compounds across 36 downstream layer evaluations.
2. **Loop Entry Spikes, Then Sensitivity Decays Into the Tail:** `L04_down` (`loop.start = 4`) spikes to `#3` overall, after which sensitivity drops monotonically into late core and coda/readout — `L22_down` is **9.6× less sensitive per byte** than `L01_down`.
3. **`ffn_down_exps` > `gate/up`:** Across almost every layer, `down` carries `~1.2×–1.5×` higher `ΔKLD / MB` than `gate/up` and should stay one rung higher when stepping down.

---

## 3. Verified `LoopUD v2` Results

### 3.1 `WebBrain-LingLoop-8B-A1.3B` (`T=2`, RTX 4070 Ti SUPER, vs. Official `BF16`)

| Model | Size (GB) | vs. `Q6_K` | Wiki KLD | Wiki Top-1 | Code KLD | Code Top-1 | Tools KLD | Tools Top-1 | `tg128` tok/s | `pp512` tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `BF16` (official ref) | 15.85 | — | — | — | — | — | — | — | 117.7 | 3720 |
| `Q6_K` (official) | 7.32 | `0.0%` | `0.0204` | `93.8%` | `0.0112` | `97.0%` | `0.0344` | `95.6%` | 152.7 | 7777 |
| **`LoopUD-Q6_v2`** | **6.04** | **−17.5%** | **`0.0216`** | **`93.5%`** | **`0.0124`** | **`96.8%`** | **`0.0300`** | **`95.9%`** | **175.0** | **8291** |
| **`LoopUD-Q6_v2b`** | **5.79** | **−20.9%** | **`0.0336`** | **`92.3%`** | **`0.0184`** | **`96.2%`** | **`0.0382`** | **`95.6%`** | **177.0** | **8123** |
| `LoopUD-Q6_v1` *(heuristic)* | 5.81 | −20.6% | `0.0404` | `91.4%` | `0.0213` | `95.9%` | `0.0566` | `94.2%` | 174.5 | 8479 |
| `Q4_K_M` (official) | 5.62 | −23.2% | `0.1062` | `85.9%` | `0.0623` | `93.1%` | `0.1246` | `91.1%` | 166.3 | 7569 |
| `LoopUD-Q4_Match` | 4.64 | −36.6% | `0.1042` | `86.6%` | `0.0567` | `93.6%` | `0.1141` | `92.3%` | 181.9 | 6865 |

- **`v1 → v2` cuts KLD by −42% to −47%** across all three corpora, matching `Q6_K` on Wiki/Code and **beating `Q6_K` on Tools (`0.0300` vs. `0.0344`)** at **−17.5% size** and **+14.6% decode speed**.
- **At matched size (`5.79` vs. `5.81 GB`), `v2b` strictly beats `v1`** (`−17%` Wiki KLD, `−14%` Code KLD, `−32%` Tools KLD).

### 3.2 Zero-Shot Transfer to `MiniCPM5-15B-A2.5B` (`28L`, Pure GQA, 160 Experts)

Applying the exact same Anchor-First proportions **zero-shot** (no sweep) to `openbmb/MiniCPM5-15B-A2.5B` (`L1–L8` `Q6_K`, `L9–L15` `Q5_K`/`Q6_K`, `L16–L22` `Q5_K`, `L23–L27` `IQ4_XS`/`IQ4_NL`, `Q8_0` infrastructure) and scoring against `Q8_0` logits:

| Model | Size (GB) | Wiki32 KLD | Wiki32 Top-1 | Code32 KLD | Code32 Top-1 |
|---|---:|---:|---:|---:|---:|
| `MiniLoop-step0-Q6_K` (stock) | `12.50 GB` | `0.02132` | `93.14%` | `0.02980` | `95.31%` |
| **`MiniLoop-LoopUD-Q6_v2`** | **`11.28 GB` (−9.8%)** | **`0.01310` (−38.6%)** | **`94.49%` (+1.35 pts)** | **`0.01862` (−37.5%)** | **`96.19%` (+0.88 pts)** |

When hot-swapping our trained `T=2` `MiniLoop` adapter (`18.95M` FP32 params) into both `Q8_0` and `LoopUD-Q6_v2`, **`LoopUD-Q6_v2` (`11.28 GB`, 100% VRAM) runs 8× faster than partially offloaded `Q8_0`** while staying within `+0.006` Code PPL (`2.279` vs. `2.273`) and delivering a full **`+12.0 pts` IFBench prompt-strict (`44.0% → 56.0%`) / `+15.4 pts` instruction-strict (`42.3% → 57.7%`)** `T=2` lift.

---

## 4. The `LoopUD v2` Standard Recipe

For any `N`-layer MoE with loop core `[c_start, c_end)`:
1. **Pin infrastructure to `Q8_0`, control/routing to `F32`:** Never leave `output.weight` in `F32` while crushing attention/SSM/shared experts.
2. **Protect Prelude + Early Core (`L1 .. c_start + 3`)** at the top rung (`Q6_K` / `IQ4_XS`).
3. **Hold `ffn_down_exps` one rung above `gate/up`** through the mid-core step-down.
4. **Compress the Coda/Readout tail (`c_end .. N−1`)** most aggressively (`IQ4_XS`/`IQ4_NL` or `IQ3_S`).

### Exact `LoopUD-Q6_v2` Rules (`WebBrain-LingLoop-8B-A1.3B`, `6.04 GB`)
```text
^token_embd\.weight$=q8_0
^output\.weight$=q8_0
^blk\.0\.ffn_(gate|up|down)\.weight$=q8_0
^blk\.[0-9]+\.attn_.*=q8_0
^blk\.[0-9]+\.ssm_.*=q8_0
^blk\.[0-9]+\.ffn_.*_shexp\.weight$=q8_0
^blk\.[0-9]+\.loop_.*=f32
^blk\.[0-9]+\.ffn_gate_inp\.weight$=f32
^blk\.[1-7]\.ffn_(gate|up|down)_exps\.weight$=q6_k
^blk\.([89]|1[0-3])\.ffn_down_exps\.weight$=q6_k
^blk\.([89]|1[0-3])\.ffn_(gate|up)_exps\.weight$=q5_k
^blk\.1[4-9]\.ffn_(gate|up|down)_exps\.weight$=q5_k
^blk\.2[0-3]\.ffn_down_exps\.weight$=iq4_nl
^blk\.2[0-3]\.ffn_(gate|up)_exps\.weight$=iq4_xs
```

---

## 5. Credits & Open-Source License

- **Base & Looped Models:** `webbrain-one/WebBrain-LingLoop-8B-A1.3B` (`esokullu` / WebBrain), `inclusionAI/Ling-3.0-tiny` (MIT), `openbmb/MiniCPM5-15B-A2.5B` (Apache-2.0), `GrootTeam/Groot-65B-A6B-261023`, and `alesha-pro/Looped-Qwen3.8-Flash-Next`.
- **License:** This paper is released under **CC BY 4.0**; all recipes, scripts, and `llama.cpp` patches are released under **MIT / Apache-2.0**.
