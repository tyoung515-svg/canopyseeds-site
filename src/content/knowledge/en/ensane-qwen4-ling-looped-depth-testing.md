---
title: "Looped-Depth & Mixed-Precision Quantization: En-Sane Qwen4-35B-A3B and Ling-3.0-tiny Testing Notes"
description: "Measured results from retrofitting looped-depth adapters onto frozen Qwen4-35B-A3B and Ling-3.0-tiny: 8–17% quantization repair on lower Qwen4 tiers, 8×15 local tool tasks, Unsloth UD allocation comparison, and a matched 1-pass control that ties the 2-pass loop on full-precision Ling-3.0-tiny."
category: "Papers"
format: "Write-up"
date: 2026-12-06
order: 0
---

- **En-Sane-Qwen4-35B-A3B (experimental looped-depth GGUFs, patch, recipes & tools):** [thestashthai/En-Sane-Qwen4-35B-A3B-GGUF](https://huggingface.co/thestashthai/En-Sane-Qwen4-35B-A3B-GGUF)
- **Ling-3.0-tiny UDx-Q6 (mixed-precision GGUF, imatrix & rules):** [thestashthai/Ling-3.0-tiny-UDx-GGUF](https://huggingface.co/thestashthai/Ling-3.0-tiny-UDx-GGUF)

This note documents our experiments on retrofitting looped-depth adapters onto frozen hybrid MoE models (`Qwen4-35B-A3B` and `Ling-3.0-tiny`) and comparing quantization strategies. Every claim below is limited to what was directly measured.

**Headline takeaway:** On our measurements so far, looped-depth adapters trained on a frozen base model deliver **quantization repair** on heavily quantized tiers (8%–17% KLD reduction on Qwen4 XXS–Small) and **adapter capacity**, **not** demonstrated general capability gains over a matched 1-pass adapter. On `Ling-3.0-tiny` with a stronger teacher (`Ling-3.0-flash`), a matched 1-pass adapter with the same gate form and parameter count ties the 2-pass loop at ~1.66x lower compute.

---

## 1. Quantization Repair on Qwen4-35B-A3B (2026-12-04)

We trained a 16.84M-parameter loop adapter (rank-64 zero-initialized gates at both sub-layer inputs of core layers 12–27, running those 16 layers twice) on frozen `Qwen/Qwen4-35B-A3B` using 56,902 rows (22.06M labelled tokens) of the base model's own code-verified traces on a single H200 GPU (~7.85 hours total).

### Stage 1 (Full Precision)
- Base `T=1` validation loss: `0.32107`
- Stage 1 `T=2` validation loss: best `0.31896` (step 100), rose to `0.33092` (step 750), ended at `0.32246` (step 2,676).
- **Result:** Level with the base model. Because the training targets were the base model's own traces, the optimal loop at full precision is the identity.

### Tier Healing (Adapter Trained Against Quantized Weights)
We loaded each tier's dequantized GGUF weights bit-for-bit into PyTorch (`tools/gguf_weights.py`, verified across all 36.03B values against BF16) and trained the loop adapter starting from Stage 1 final. All KLD and top-1 numbers below were measured against BF16 logits with `llama-perplexity` (`-c 512`, 64 chunks; noise floor ~0.017). At `LLAMA_LOOP_COUNT=1`, every loop file matches the stock quantized file to six decimal places.

| Tier | Size (GiB) | Heal Steps | Val Loss (T=1 → T=2) | Wiki KLD (1 pass → loop) | Code KLD (1 pass → loop) | Top-1 % (wiki / code) |
|---|---:|---:|---|---|---|---|
| **XXS** | 21.2 | 200 | 0.8050 → 0.6469 | 0.7934 → 0.6611 (−17%) | 0.7808 → 0.6656 (−15%) | 66.3 → 69.1 / 76.0 → 78.4 |
| **XS** | 22.2 | 200 | 0.6740 → 0.5645 | 0.5427 → 0.4668 (−14%) | 0.5572 → 0.4932 (−11%) | 72.1 → 74.1 / 80.0 → 81.4 |
| **XS-Exp** | 23.9 | 200 | 0.5582 → 0.4899 | 0.3864 → 0.3450 (−11%) | 0.4479 → 0.4008 (−11%) | 76.2 → 77.6 / 82.7 → 83.7 |
| **Small** | 24.8 | 900 | 0.4939 → 0.4371 | 0.3168 → 0.2845 (−10%) | 0.3690 → 0.3397 (−8%) | 78.6 → 79.5 / 84.2 → 85.1 |
| **Medium** | 27.6 | 200 | 0.4190 → 0.3962 | 0.1936 → 0.1893 *(noise)* | 0.2346 → 0.2306 *(noise)* | 83.3 → 83.2 / 88.2 → 88.1 |
| **Large** | 33.2 | Stage 1* | 0.3519 → 0.3473 | 0.0866 → 0.0936 (+8%) | 0.1054 → 0.1140 (+8%) | 88.5 → 87.3 / 92.0 → 91.6 |
| **Q8_0** | 55.4 | Stage 1 | – | 0.0239 → 0.0476 | 0.0190 → 0.0450 | 94.0 → 91.1 / 96.5 → 94.7 |

*\*Large's 200-step heal never beat the Stage 1 adapter (`0.0946 / 0.1151` at step 200), so Large ships the Stage 1 adapter. Any gains from the loop on upper tiers are not reflected in these benchmarks.*

- **Gain tracks quantization damage:** KLD reduction scales monotonically with how damaged the tier is.
- **Third pass adds nothing:** Running healed Small at 3 passes without retraining was stable and flat (`0.2837` wiki / `0.3419` code vs `0.2845 / 0.3397` at 2 passes).

### Comparison with Unsloth Dynamic (UD) Quants
Measured on the same KLD harness against [unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF):

| Quant | Total Size | Wiki KLD | Code KLD | Wiki Top-1 | Code Top-1 |
|---|---:|---:|---:|---:|---:|
| Unsloth `UD-IQ2_M` | 26.6 GB | **0.1378** | **0.1671** | 84.8% | 89.5% |
| A/B: Unsloth `IQ2_M` map + stock `llama-quantize` (our imatrix) | ~26.1 GB | 0.1976 | 0.2283 | 83.1% | 88.2% |
| A/B: Unsloth `IQ2_M` map + stock `llama-quantize` (their imatrix) | ~26.1 GB | 0.1898 | 0.2281 | 83.1% | 88.3% |
| Our `Small` (1 pass) | 26.6 GB | 0.3168 | 0.3690 | 78.6% | 84.2% |
| Our `Small` (healed, 2 passes) | 26.6 GB | 0.2845 | 0.3397 | 79.5% | 85.1% |

- At equal size, Unsloth's UD quants have **less than half our KLD** (~2/3 of the gap is per-tensor bit allocation, not the imatrix; the rest is their quantization method).
- Our loop healed for 200 steps on top of `UD-IQ2_M` was **neutral** (`0.1380 / 0.1685` vs `0.1378 / 0.1671`; unhealed Stage 1 was 6% worse at `0.1467 / 0.1762`).

---

## 2. Local Tool-Task Evaluation on Qwen4-35B-A3B (2026-12-05)

We ran 8 multi-step file-manipulation and arithmetic tasks × 15 seeds (120 runs per arm) using `tools/agent_tasks.py` (`llama-server -c 16384 -np 1 --jinja`, temperature 0.6, top-p 0.95, up to 24 turns) on a 16 GB consumer GPU.

| Arm | File | Passed | Tokens / Task | Seconds / Task | Tokens / Sec |
|---|---|---|---:|---:|---:|
| Small, loop off | `En-Sane-heal-Small.gguf` (26.6 GB, `LLAMA_LOOP_COUNT=1`) | **97/120 (81%)** | 2,664 | 22.7 | 117 |
| Small, loop on | same file (`LLAMA_LOOP_COUNT=2`) | **97/120 (81%)** | **2,189 (−18%)** | 26.9 (+18%) | 81 |
| Unsloth `UD-IQ4_NL` | 33.1 GB, stock model (`-ngl 29`, partial offload) | **109/120 (91%)** | 1,707 | 55.7 | 31 |

### Per-Task Breakdown (Passes / 15, Mean Tokens)

| Task | Small, loop off | Small, loop on | Unsloth `UD-IQ4_NL` |
|---|---|---|---|
| `ledger` | 11 (4,651) | 14 (4,128) | 14 (2,390) |
| `refactor` | 15 (1,103) | 15 (1,153) | 15 (1,185) |
| `dedupe` | 9 (2,964) | 7 (2,746) | 10 (2,158) |
| `deps` | 15 (1,321) | 15 (916) | 15 (595) |
| `diffcfg` | 12 (1,110) | 13 (864) | 15 (704) |
| `timesheet` | 7 (4,562) | 4 (3,460) | 11 (2,422) |
| `invoice` | 15 (4,699) | 14 (3,653) | 15 (3,640) |
| `critpath` | 13 (901) | 15 (585) | 14 (557) |

**Reading & caveats:**
- Loop on vs loop off had the **exact same pass rate** (97/120 each; per-seed difference `0.0 ± 0.4` tasks).
- Loop on used **18% fewer tokens per task** (and fewer turns: 4.9 vs 5.6), but because decode is ~1.4x slower per token, wall-clock time per task was **18% longer**.
- **Important caveat:** Token count tracks closeness to full precision (`UD-IQ4_NL` < Small loop on < Small loop off). Shorter reasoning here is consistent with partial quantization repair rather than a loop-specific capability gain.
- Eight short file/arithmetic tasks are not a general benchmark and have limited statistical power for small pass-rate differences.

---

## 3. Ling-3.0-tiny Experiments (2026-12-06)

To test whether a **stronger teacher** unlocks genuine looped-depth capability gains on a frozen base model, we moved to `inclusionAI/Ling-3.0-tiny` (8B total, ~1.3B active, hybrid MLA / KDA MoE, `bailingmoe3`), using `inclusionAI/Ling-3.0-flash` (same tokenizer) as the teacher with top-20 logprob knowledge distillation (KD).

### Teacher Gap & `LingLoop` Baseline (600 Held-Out Chat Items)
On 600 held-out chat responses from `Ling-3.0-flash` (100 per domain × thinking mode across code, math, prose; 192k scored tokens):

| Model / Adapter | Mean NLL (nats/token) | Top-1 | KL to Teacher |
|---|---:|---:|---:|
| `Ling-3.0-flash` (teacher self-NLL) | 0.149 | – | – |
| Stock `Ling-3.0-tiny` (T=1, Q8_0) | **0.405** | 87.2% | 0.291 |
| `LingLoop` (WebBrain adapter, T=2) | 0.433 (+0.028 worse) | 86.0% | 0.319 |
| `LingLoop` with cross-pass message zeroed | 0.402 | – | – |

- **Real learnable gap:** ~0.26 nats/token between `Ling-3.0-flash` and `Ling-3.0-tiny`.
- **Why `LingLoop` hurts on chat and drops wiki PPL:** `LingLoop`'s degradation on chat answers comes entirely through its cross-pass message (zeroing the message brings it from `0.433` back to `0.402`). Meanwhile, on plain text (2048-token windows, PyTorch BF16 with int8 experts):

| Model | Wiki PPL | Code PPL |
|---|---:|---:|
| `Ling-3.0-tiny` (chat, T=1) | 14.28 | 3.52 |
| + `LingLoop` adapter (T=2) | 11.93 (−16.4%) | 3.23 (−8.2%) |
| + Our chat/KD-trained loop adapter (T=2, 2M tok) | **11.85 (−17.0%)** | 3.28 (−6.7%) |
| `Ling-3.0-tiny-base` (pretrained base, T=1) | **6.81 (−52%)** | **2.37 (−33%)** |

The chat model pays a ~2x raw-text perplexity tax relative to its pretrained base. Our chat-only adapter (which never trained on raw wiki text) gets the same −17% wiki PPL drop as `LingLoop` while improving chat NLL. Thus **wiki PPL measures recovery of the chat model's raw-text tax, not general capability**.

### Matched-Control Result (Key Finding)
We compared a 2-pass **loop adapter** (12.63M params: rank-64 gates + depth readers) against a **matched 1-pass control** (12.58M params: the exact same gate form at the same core input sites, reading the site's own input instead of pass 1's states), trained on the exact same `Ling-3.0-flash` data, token order, top-20 KD loss, and LR schedule (2M labelled tokens).

| Arm | Seed | 250k | 500k | 1M | 1.5M | 2M |
|---|---:|---:|---:|---:|---:|---:|
| Stock `Ling-3.0-tiny` (T=1) | – | 0.4047 | – | – | – | – |
| Loop T=2 (12.63M) | 1 | 0.3897 | 0.3890 | 0.3858 | 0.3819 | **0.3805** |
| 1-pass matched gate (12.58M) | 1 | 0.3879 | 0.3858 | 0.3859 | *(interrupted at 1.28M)* | – |
| Loop T=2 (12.63M) | 2 | 0.3896 | 0.3895 | 0.3861 | 0.3834 | **0.3811** |
| 1-pass matched gate (12.58M) | 2 | 0.3876 | 0.3866 | 0.3849 | 0.3826 | **0.3809** |
| *Retired:* 1-pass plain low-rank residual | 1 | 0.4027 | 0.4052 | 0.4046 | 0.3969 | 0.3942 |

- **Verdict:** With the gate form matched, **the 2-pass loop ties the 1-pass adapter** (`0.3811` vs `0.3809` on seed 2; ahead or level at every checkpoint on both seeds) while costing **~1.66x compute per token**.
- **Methodological lesson:** An earlier apparent 0.014-nat "loop win" came entirely from comparing against a poorly-behaved plain low-rank residual (`0.3942`), which added an unscaled delta instead of matching the gate parameterization. Zeroing the loop's cross-pass message at inference costs ~0.011 nats, showing the loop *uses* pass 1's states — yet a 1-pass gate of the same size reaches the same loss without a second pass. At this budget, the entire −0.024 nat gain over stock is **adapter capacity at the core input sites, not looping**.

### Trainer Verification & Observations on the HF Modeling File
Our standalone PyTorch Ling trainer matches the `llama.cpp` loop runtime closely (`T=1`: `0.4048` vs `0.4045`; `T=2` with `LingLoop` adapter: `0.4281` vs `0.4283` on 40 items). During bring-up and code review, we observed two issues in the upstream Hugging Face `modeling_bailing_moe_v3.py` implementation that would silently affect fine-tuning/looping if used unmodified:
1. **Unmasked MLA in unpadded batches:** When no padding mask is supplied (`attention_mask=None`), eager MLA attention skipped causal masking, allowing tokens to attend to future tokens.
2. **No-grad routed experts in eval mode:** `moe_infer` is decorated with `@torch.no_grad()`, blocking gradients through routed experts when running in eval mode.

Both were fixed in our standalone trainer and verified with strict prefix-causality and packed-segment isolation tests (bit-exact at `T=1` and `T=2` with non-zero random gates).

### UDx Mixed-Precision Quants of `Ling-3.0-tiny`
Applying Unsloth-style per-tensor placement (routers `F32`, all non-expert tensors + routed expert `down` projections `Q8_0`, routed expert `gate/up` at target precision) with a mixed-domain imatrix (`calib_mix`):
- **UDx-Q6 (7.29 GB):** Wiki KLD `0.0157` / Code KLD `0.0086` (`94.3% / 97.6%` top-1) vs stock `Q6_K` reference `0.0204 / 0.0112` (~23% lower KLD at equal size), and lossless on the 600-item chat NLL (`0.4050` vs BF16 `0.4045`). Published at [thestashthai/Ling-3.0-tiny-UDx-GGUF](https://huggingface.co/thestashthai/Ling-3.0-tiny-UDx-GGUF).
- **UDx-Q3 (3.80 GB):** Wiki KLD `0.2798` / Code KLD `0.1511`, chat NLL `0.4317` (+0.027 vs BF16). Did not beat stock `Q4_K_M` (`0.1062` wiki KLD); held back as a stress-test target for quant-healing experiments.

---

## 4. Independent Reviews & Methodological Fixes

Before running the Ling-3.0-tiny experiments, we solicited independent model reviews of our plan, code, and prior data. Key issues surfaced and addressed:

1. **MLA causality leak & `no_grad` experts:** Both flagged independently, confirmed in code, and fixed in our standalone PyTorch trainer with automated causality/isolation checks.
2. **Matched 1-pass control:** Both emphasized that toggling a loop adapter to `T=1` is not a control; a 1-pass adapter with matched parameter count, gate form, token budget, and schedule must be trained. Running that control reversed our preliminary reading and decided the main result.
3. **Trainer hygiene:** Moved to fixed labelled-token LR schedules, separate init/data seeds, and full-state resumable checkpoints.
4. **Statistical power:** Small task suites (such as 8 × 15 tool tasks) can only resolve large (~10–15 pt) effects; we now rank training arms on held-out NLL (600 items, 192k tokens) and reserve larger fresh task suites for finalists.

---

## 5. Open Questions (In Progress, Not Included Above)

Follow-up runs currently in progress will test:
- **Q3 quant healing (loop vs matched 1-pass gate on `UDx-Q3`'s 3-bit experts):** Whether the loop's quantization-repair gain survives a matched 1-pass control.
- **Sharper depth-reader learning rate (`--q-lr-mult 25`)**, **KD-off ablation**, and **longer token budgets (8M tokens)**.

These will be added in a follow-up update once completed.
