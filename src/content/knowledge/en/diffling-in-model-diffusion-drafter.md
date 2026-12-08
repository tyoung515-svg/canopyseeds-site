---
title: "Loops Tie, Drafters Win: Matched-Control Lessons from Ling-3.0-tiny (DiffLing)"
description: "A block-diffusion drafter that lives inside the MoE it drafts for. On Ling-3.0-tiny, a separate draft adapter makes drafting free for the AR path, and draft-only copies of the shared expert raise mean accepted tokens from 2.44 to 2.85 per 8-slot block, beating a LoRA with the same added parameters (2.62). We also close the causal-looping line: across matched controls, a second pass equals adapter capacity."
category: "Papers"
format: "Write-up"
date: 2026-12-08
order: 0
draft: false
status: "Preliminary: single seed for the headline arms"
audioSrc: "/media/diffling-drafters-podcast.m4a"
---

- **Adapters, logs, code and data recipe:** [thestashthai/DiffLing-Ling-3.0-tiny](https://huggingface.co/thestashthai/DiffLing-Ling-3.0-tiny)
- **Earlier note this builds on:** [Looped-Depth & Mixed-Precision Quantization: En-Sane Qwen4-35B-A3B and Ling-3.0-tiny Testing Notes](/knowledge/ensane-qwen4-ling-looped-depth-testing/)

> **TL;DR**
> - We taught Ling-3.0-tiny to guess its own next 8 tokens in one extra pass, using its own weights, and then check those guesses the normal way. No second draft model is needed.
> - The best version gives the drafter its own copy of the shared expert. On average, the first **2.85** of every 8 guesses are accepted, up from **2.44**. The model's normal output quality is unchanged.
> - Spending the same extra parameters on a bigger LoRA only reaches **2.62**. *Where* you add draft capacity matters more than how much.
> - Running the middle layers twice ("looping") never beat a plain adapter of the same size, so we have closed that line.
> - These results are early: one seed per headline run, and acceptance rates only. There is no measured speedup yet.

Every number below was measured on held-out data with the code in the release, unless it is labelled otherwise. The headline arms are **single runs (seed 1)**; where a second seed exists we give it. We do **not** report wall-clock speedups: our decode loop has no KV cache yet, so all decode numbers are acceptance statistics.

**Headline takeaways**

1. **Looping is adapter capacity.** We ran a second pass over the core layers of a frozen `Ling-3.0-tiny` (`T=2`). Across eight matched loop-vs-1-pass comparisons, the loop never beat a 1-pass adapter of the same size and form by more than 0.0016 nats/token. A more expressive loop (V3) lost or tied. The line is closed.
2. **A drafter can live inside the model it drafts for.** *DiffLing* adds a block-diffusion pass (8 `[MASK]` slots) that runs on the same MoE weights as the AR model. With its own draft adapter, the AR path pays nothing measurable: NLL `+0.0005` vs a matched control.
3. **Draft capacity matters, and its shape matters more.** Giving each layer a draft-only copy of the shared expert (+47.2M params, used only on draft slots) raises mean accepted tokens per 8-slot block from **2.44 to 2.85**. Spending the same +47.2M on a bigger draft LoRA reaches **2.62**. The AR NLL is unchanged in both.
4. **Some popular knobs did little here.** These were: training the draft to match the AR distribution (KL), donor n-gram hints, a corrector that edits AR mistakes, lenient acceptance rules, and reusing the rejected draft tail. Each one helped by less than our bar or cost more than it gave.

---

## 1. Setup

### Model and hardware
- **Base:** [`inclusionAI/Ling-3.0-tiny`](https://huggingface.co/inclusionAI/Ling-3.0-tiny) (MIT), `bailingmoe3`, 7.9B total / 1.3B active.
  - 24 layers, hidden 1536, vocab 157,184.
  - 3:1 KDA (linear attention) : MLA layers.
  - 128 routed experts top-8, plus one always-on shared expert per MoE layer (expert dims 1536→512→1536).
- **Layer split:** prelude `L0–3`, core `L4–19`, coda `L20–23`.
- **Frozen base:** every base weight stays frozen except the items each arm lists.
- **Trainer:** our own pure-PyTorch Ling implementation.
  - Routed experts held as int8 per-row.
  - KDA from [flash-linear-attention](https://github.com/fla-org/flash-linear-attention).
  - Fused MoE and loss kernels from the [InsanelyBiased-Strata-Trainer](https://github.com/tyoung515-svg/InsanelyBiased-Strata-Trainer).
- **Upstream fixes:** two issues in the upstream HF modeling file are fixed (see the earlier note): eager MLA without a causal mask, and `no_grad` routed experts.
- **Hardware:** a single RTX 4070 Ti SUPER (16 GB), booted into Linux (CachyOS) for the DiffLing Micro runs and Windows 11 for the rest.
  - A 2M-token DiffLing run takes **44–50 minutes** (~1,000 labelled tok/s).
  - A 1-pass control takes ~12 minutes (~3,000 tok/s).

### Data
- **Teacher:** `inclusionAI/Ling-3.0-flash`, which uses the same tokenizer.
  - Sampled at temperature 1.0 and top-p 0.95, with thinking on/off split by prompt id.
  - Top-20 logprobs on answer tokens.
- **Prompts:** 19,242, drawn from:
  - GSM8K train (3,908) and MATH (3,431);
  - MBPP (774) and Magicoder-OSS-Instruct-75K (4,000);
  - Dolly-15k prompts (7,129).
  - The MBPP prompts include 300 from its *test* split, so these adapters should not be used to report MBPP results.
- **Training set:** 15,143 examples, 8.33M labelled tokens (reasoning + answer), 1.9M distillation (KD) positions.
  - Every run below uses **2M labelled tokens (< 0.25 epoch)**.
- **What we release:** the generator and builder, and the exact 600 eval items. We do not release the training traces (see §10).

### Evaluation
- **Held-out set:** 600 items, 100 per domain × thinking mode (code / math / prose × on / off).
  - The items are prompt ids ≡ 7 mod 10, disjoint from training but from the same pool.
  - 192,395 scored answer tokens.
- **Caveat:** this is in-distribution, teacher-sampled text, not human text.
- **Metrics:**
  - **AR NLL:** teacher-forced NLL of the answer tokens, in nats/token. Stock `Ling-3.0-tiny` scores 0.4047, the teacher 0.149.
  - **Mean accepted:** expected number of leading draft slots, out of 8, whose argmax equals the AR model's argmax at the same position, averaged over 24,191 blocks. It is greedy prefix matching, teacher-forced on the held-out text, and it excludes the bonus token. τ in the DFlash convention = mean accepted + 1.
  - **Drift:** mean KL to the stock model on held-out wiki, code and tool-call text. It is only comparable within one OS (§8).
- **Decision rules, fixed before the runs:**
  - *Tie:* within 0.003 NLL of a matched control.
  - *Better drafter:* at least +0.1 mean accepted at matched AR NLL.

### Training recipe (all arms)
- **Optimizer:** AdamW (0.9, 0.95), lr 2e-4, 5% warmup then cosine to 10% of peak; schedule driven by labelled tokens.
- **Batch:** pack 4096 × accumulation 2, 360 optimizer steps.
- **AR loss:** CE + top-20 KD (weight 1).
- **Anchor:** every second step, a KL-to-stock anchor pack on neutral text (weight 1).
- **Evals:** at 0 / 250k / 1M / 2M tokens on 240 items, and on all 600 at the end.

---

## 2. Closing the looping line

The earlier note found that a `T=2` loop adapter ties a matched 1-pass gate adapter at 2M tokens. We then tried four more settings with the same matched control:
- quant healing on 3-bit experts;
- a sharper depth reader;
- core LoRA;
- a more expressive loop (V3).

The first three are seed 1 only. For V3, the LoRA pair has a second seed and the frozen pair is seed 1.

| Pair (2M tokens unless noted) | Loop | Matched 1-pass | Loop − control |
|---|---:|---:|---:|
| Frozen gates, seed 1 / seed 2 | 0.3805 / 0.3811 | 0.3811 / 0.3809 | −0.0006 / +0.0002 |
| Quant heal on UDx-Q3 experts (start 0.4320) | 0.3999 | 0.4007 | −0.0008 |
| Depth-reader lr × 25 | 0.3795 | 0.3811 | −0.0016 |
| Core LoRA r64 + routers (42.5M) | 0.3795 | 0.3788 | +0.0007 |
| V3 mixers + core LoRA, 1M, seed 1 / seed 2 | 0.3806 / 0.3803 | 0.3798 / 0.3798 | +0.0008 / +0.0005 |
| V3 mixers frozen, 1M, best LR each (240 items) | 0.3972 | 0.3863 | +0.0109 |

- **The loop does use its second pass.** Zeroing its cross-pass message at inference costs ~0.011 nats. But a 1-pass adapter of the same size gets the same loss without the second pass, at about 1.66× less compute per token.
- **With LoRA, V3's mixers stop mattering.** Zeroing them, or running `T=1` or `T=3`, gives the same NLL as the full model (0.3806–0.3807). The LoRA does all the work.
- **Frozen V3 we could not tune to parity.** Its loss was still falling at the highest LR we tried (1.6e-3: +0.0040 behind the control).
- **Conclusion:** on this model, data and budget, the whole gain over stock (−0.024 nats) is **adapter capacity at the core input sites**, not looping. We stopped the line by the rule we wrote before running V3.
- **Lesson:** an earlier apparent 0.014-nat "loop win" came from a poorly parameterized control. Match the control's *form*, not just its parameter count.

---

## 3. DiffLing: a block-diffusion drafter inside the MoE

The DiffLing training forward has two passes:

- **Pass 0 (draft).** For every block boundary `t_b`, append 8 `[MASK]` slots that predict tokens `t_b+1 … t_b+8`. They run through `L4–23` on the same MoE weights as the AR model.
  - Each slot sees only committed tokens `≤ t_b` of its own segment, plus the other slots of its block. The mask vector is learned, initialized to the mean prelude output.
  - MLA uses a staircase mask over `[clean keys ++ slot keys]`.
  - KDA slots start from the recurrent state at `t_b`. Its gradient is detached; this is an approximation, which we document.
  - The short convolution sees the 3 real tokens before the block.
  - **The draft depends only on the committed prefix, never on sampled draft tokens**, so one causal AR pass verifies it exactly.
- **Pass 1 (AR).** The normal causal model. It can read pass-0 latents through zero-gated mixers.
  - We measured that channel as worth ~0 (§4): a pass-0 slot sees no more than pass 1 already sees.

**Routing for slots.** In `block_coherent` mode, all 8 slots of a block reuse the boundary token's 8 routed experts. This keeps verify-side expert traffic down. In `shared_only` mode, slots use the shared expert alone. `block_coherent` drafts better (+0.14 accepted) at +0.001 NLL.

**Lookup hints.** A cheap prompt-lookup draft (longest suffix n-gram ≤ 4 in the same segment) is fed into the slot inputs through a zero-gated mixer.

### Leak-freedom is tested, not assumed
No training job starts unless its gate log says `ALL PASS`, and no gate was loosened to get there. 17 gates run on the real model, including:
- **Identity:** at init, two-pass equals one-pass bit-exactly.
- **Future leak:** changing tokens after `t_b` leaves every earlier draft bit-identical (200 slots), and does change later ones.
- **Pass-1 causality and packing isolation.**
- **Branch parity:** masked-vs-sequential parity for the conv and KDA branches.
- **Routing-mode references.**
- **Gradient flow:** the draft-only loss gives exactly zero gradient to AR-only weights.

Each gate has a deliberately broken variant that it must catch.

---

## 4. DiffLing Micro results (Linux, 2M tokens)

| Arm | AR NLL | vs control | Mean accepted | Drift |
|---|---:|---:|---:|---:|
| Matched 1-pass control (same LoRA + gate sites), seed 1 / 2 | 0.3780 / 0.3781 | – | – | 0.026 / 0.027 |
| Shared adapter, `block_coherent`, seed 1 / 2 | 0.3841 / 0.3837 | +0.0061 / +0.0056 | 2.344 / 2.338 | 0.039 / 0.038 |
| Shared adapter, `shared_only` | 0.3830 | +0.0050 | 2.197 | 0.034 |
| **Separate draft adapter** | **0.3784** | **+0.0004** | 2.311 | 0.023 |
| **Separate + lookup hints** (run 2143, the reference for §5) | **0.3785** | **+0.0005** | **2.440** | 0.024 |

- **Sharing one adapter between draft and AR costs ~0.006 nats** on both seeds. That fails our tie bar.
- **A separate rank-64 draft adapter, active only on draft slots, makes drafting free.** The AR path stays within the 0.003 tie bar of the control.
- **Message gap is ≤ 0.0007 in every arm** (0.0000 for 2143). Pass 1 gains nothing from reading the draft's latents, as the information argument predicts.
- **Acceptance was still rising at 2M tokens:** 1.32 → 2.22 → 2.44 at 250k / 1M / 2M.

### Where good drafts come from
On the same 24,191 blocks, scored against AR greedy:

| Drafter | Mean accepted / 8 | P(≥1) | P(≥4) |
|---|---:|---:|---:|
| Pass 0 (shared adapter) | 2.347 | 0.955 | 0.194 |
| Prompt lookup | 1.167 | 0.364 | 0.121 |
| Corpus 3-gram table | 0.575 | 0.326 | 0.026 |
| Oracle best of pass 0 / lookup | 2.724 | 0.959 | 0.255 |
| Oracle best of all three | 2.814 | 0.965 | 0.271 |

- **Lookup beats pass 0 on 12% of blocks**, mostly in code with thinking on.
- **Feeding lookup in as a hint captured about a third of the oracle's +0.38.** On the shared adapter the gain was +0.12. On the separate adapter it was +0.13 (2.311 → 2.440).

---

## 5. Draft capacity: draft-only experts vs a bigger LoRA

All arms start from run 2143 (separate adapter + hints) and change one thing. Single seed, 2M tokens. The decision bar is +0.1 mean accepted at matched NLL. Every AR NLL landed within 0.0002 of 2143. These runs were on Windows, while 2143 was on Linux.

| Run | Change | Mean accepted | vs 2143 | Passes bar? |
|---|---|---:|---:|:---:|
| 2143 | reference (CE draft loss) | 2.440 | – | – |
| 2211 | draft trained by KL to the AR distribution, uniform positions | 2.445 | +0.2% | no |
| 2212 | donor hints (cross-fitted teacher n-gram table) | 2.457 | +0.7% | no |
| 2210 | KL + position weights `w_j = exp(−j/4)` | 2.504 | +2.6% | no |
| 2213 | KL + γ 4 + partial-mask training, 1 step / **2 steps** | 2.486 / **2.599** | +1.9% / +6.5% | no / yes |
| 2232 | **control:** separate draft LoRA rank 64 → 177 (+47.2M, L4–19) | 2.622 | +7.5% | yes |
| **2231** | **draft-only shared expert copy per layer (+47.2M, L4–23)** | **2.851** | **+16.8%** | **yes** |

**The draft expert.**
- Each layer `L4–23` gets a trainable full-rank copy of its shared expert (gate / up / down), initialized as an exact copy.
- On draft slots only, it replaces the shared expert; the separate draft LoRA still applies on top. Clean tokens and every AR token use the frozen original.
- It adds 20 × 3 × 512 × 1536 = 47,185,920 parameters.
- At init the model is bit-identical to 2143. Perturbing every draft-expert tensor leaves pass-1 hidden states bit-identical, and an AR-only loss gives all 60 tensors exactly zero gradient (both with the message channel zeroed).

**Results.**
- **The expert leads the same-size LoRA at every checkpoint:** 1.83 vs 1.65 at 250k, 2.63 vs 2.43 at 1M, 2.86 vs 2.63 at 2M (240-item evals).
- **The draft gets more accurate:** final draft top-1 goes 0.400 (2143) → 0.421 (control) → **0.445** (expert).
- **AR NLL doesn't move:** 0.3784 / 0.3785 / 0.3785.

**Inference cost.** The copy *replaces* the shared expert on draft slots, so draft compute is unchanged and verification is untouched. The cost is 47M extra weights (~94 MB in bf16). A bigger draft LoRA adds the same weights, plus a little compute.

**What the smaller arms say.**
- **KL vs CE:** KL alone (2211) lands on 2143. The small 2210 gain comes from down-weighting later positions.
- **Second draft step:** re-drafting with the first draft's confident tokens revealed (2213) is the only other arm over the bar. It costs a second draft forward.
- **Donor hints:** a teacher n-gram table did not add to prompt lookup.

**Caveats.**
- These are single runs.
- The expert also covers `L20–23`, which the control's LoRA does not.
- The expert and the control differ in form (full-rank copy vs low-rank delta) as well as placement.
- The expert used the full lr (2e-4).
- Run 2231 hit an out-of-memory error at step ~289 and was resumed exactly from its step-250 checkpoint.

---

## 6. Correcting AR errors: detection works, editing does not

We trained a corrector on free-running 8-token rollouts to re-predict each next token. It then edits the AR output when it disagrees by a margin.

- **The pre-set bar:** fixes must exceed 3× the breaks, with a positive net.
- **It fails at every margin.** The best ratio was 1.35× (margin 0.2: 0.54% fixed vs 0.40% broken), still net negative.
- **Detection is real:**
  - The corrector's disagreement flags the AR model's first errors with **AUROC 0.867**.
  - At a 1% flag rate, 40.5% of flags are true errors, 5× the base rate.
  - For flagged first errors, the right token is in AR's top-4 **84.5%** of the time.
- **No simple edit rule turns this into net fixes.** We tried AR's second choice, the corrector × AR product, and the corrector's pick restricted to AR's top-4. All were net negative.

We read this as *"a model can tell where it is unsure, but not what it should have said instead"*, at this scale and without training the edit step.

---

## 7. Speculative decode loop (acceptance only, no KV cache)

We drove the 2143 adapter through a real draft → verify loop: 24 held-out prompts, 128 new tokens, block 8, pass 1 verifying with zero messages.

| Acceptance rule | Tokens / verify | Accepted / block | vs same-run exact | Prompts whose output differs from exact |
|---|---:|---:|---:|---:|
| Exact (greedy prefix match) | 3.23 | 2.24 | – | – |
| Draft token has AR prob ≥ 0.3 | 3.27 | 2.29 | +2.6% | 20 / 24 |
| AR prob ≥ 0.1 | 3.45 | 2.46 | +8.4% | 22 / 24 |
| Draft token in AR top-2 | 3.60 | 2.61 | +12.2% | 23 / 24 |
| Draft token in AR top-4 | 3.92 | 2.93 | +23.4% | 23 / 24 |

- **On its own greedy text the draft accepts 2.24**, a little below the 2.44 measured teacher-forced on reference text.
- **Exact mode reproduces plain AR greedy except for bf16 ties.** 9 of 24 prompts diverged from step-by-step AR greedy (median at token 42).
  - We re-ran the 9. At each of the 5 that diverged again, AR's top-2 logits were 0.0–0.125 apart: one bf16 step, or an exact tie.
  - The other 4 did not diverge on the re-run; the kernels are not bit-repeatable.
  - Exact reruns of the same prompts varied between 3.17 and 3.23 tokens/verify.
  - Computing the LM head in fp32 should close this. We have not tested that yet.
- **Lenient acceptance buys little.** For a "rough thinking, exact answer" mode, the most lenient rule tried (top-4) gives +23% tokens/verify, but the output stops matching the exact output almost at once. We did not measure whether the lenient output is *worse*, only that it is different.
  - The binding constraint is drafter accuracy, which is what §5 improves.
- **Tail reuse is a net loss as built.** Keeping the rejected draft tail for the next cycle costs an extra verify forward per cycle, which roughly halves tokens per verify. It only makes sense inside a merged draft + verify forward, which we have not built.

---

## 8. Method notes

- **Match the control's form.** Every negative result in §2 depended on a control with the same gate form, the same sites and the same parameter count. Our one apparent loop "win" came from a mis-specified control.
- **Pre-register the bar.** Tie = 0.003 nats; a better drafter needs +0.1 accepted at matched NLL. A second seed is required when a gap is under the tie bar.
- **Gate before training, and never loosen a gate.** Twice a gate failed for a reason in the *test*:
  - On Linux, a reference subtracted the wrong shared expert.
  - On Windows, a test variable was shadowed.
  - We fixed the test and said so.
  - Memory-only changes (emptying the CUDA cache, smaller eval chunks) were made to fit a 16 GB card.
- **One comparison, one OS.** Our drift metric starts at 0.0100 on Linux and 0.0000 on Windows for the same stock model, so drift is only compared within an OS. AR NLL and acceptance reproduced across OSes: run 2211 on Windows scored 2.445 / 0.3786 vs 2143's 2.440 / 0.3785 on Linux. 2211 used the KL draft loss rather than 2143's CE, so this is a near-replica, not an exact one.
- **Deterministic kernels for drift.** The fused MoE path flips routing on borderline tokens, so drift is scored with deterministic kernels; stock-vs-stock reads 0.
- **Resume exactness.** Resuming matched an uninterrupted run to the same 0.0013 that two uninterrupted runs differ by.

---

## 9. Where this applies, and what is missing

**Where it applies.** Any MoE with an always-on shared expert can carry its own drafter:
- one extra draft adapter;
- one draft copy of the shared expert per layer;
- a learned `[MASK]` vector.

There is no second model to ship, align or serve. The draft runs on weights that are already resident, and verification is an ordinary causal forward. Families with a shared expert include Ling / BailingMoE, DeepSeek-style MoEs and Qwen-MoE variants. The idea should transfer, but we have only tested `Ling-3.0-tiny`.

**What an engine needs:**
- a `[MASK]`-slot forward with the staircase attention mask;
- KDA/SSM state copied at the block boundary;
- slot routing that reuses the boundary token's experts;
- the draft-expert swap on slot positions.

For comparison, DFlash ([Chen, Liang & Liu, 2026](https://arxiv.org/abs/2602.06036)) uses a separate small block-diffusion drafter conditioned on the target's hidden states, and reports over 6× lossless acceleration. That is a different design point: a separate model trained on far more data. We have not run a like-for-like comparison.

**What is missing before anyone should rely on these numbers:**
1. **Seeds.** The §5 headline arms are single runs.
2. **Location-matched control.** A LoRA over `L4–23` at matched parameters, plus the draft expert at a lower learning rate.
3. **Wall-clock speed.** It needs a KV-cached loop. Verification of 9 tokens touches more experts than 1, so the real speedup depends on whether verify is compute-bound or bandwidth-bound on a given machine.
4. **Downstream quality.** Task benchmarks, and a quality check of lenient decoding.
5. **Next arms:**
   - stacking the draft expert with γ position weights and the 2-step draft;
   - a *routable pool* of draft experts per layer, to test whether specialization adds to capacity.

---

## 10. Reproduce

The HF repo contains:
- **Adapters:** 2143, 2210, 2231 (draft expert) and 2232 (rank-177 control). Each has its full training log (JSONL, including all evals) and the exact command.
- **Code:**
  - the trainer and gates (`tests/check_diffloop.py`, 17 gates);
  - the decode loop and bench;
  - the divergence diagnostic.
- **Data recipe:** the teacher-generation script, the alignment step and the cache builder, plus the prompt ids for the train / held-out split. Regenerating the teacher data cost under $1 at the time of writing. We do not redistribute the training traces.
- **Eval items:** the exact 600 held-out items (prompts, teacher answers and top-20 logprobs) that every number in this write-up was scored on. Adapters you retrain on regenerated data can be scored on the same items.

Compiled training kernels come from the public [InsanelyBiased-Strata-Trainer](https://github.com/tyoung515-svg/InsanelyBiased-Strata-Trainer), whose credit chain runs through Strata and ggml.

## Credits

- **Base model and teacher:** inclusionAI (Ling-3.0-tiny and Ling-3.0-flash).
- **Libraries:** flash-linear-attention, PyTorch.
- **Prompt sources:** GSM8K (MIT), MATH (MIT), MBPP, Magicoder-OSS-Instruct (MIT), Dolly-15k (CC BY-SA 3.0).
- **Related work:** DFlash (Chen, Liang & Liu, 2026) for the block-diffusion drafting design we compare against.
- **Reviews:** independent model reviews of our plans and code caught several of the issues described here before any run.

Published by Canopy Seed.
