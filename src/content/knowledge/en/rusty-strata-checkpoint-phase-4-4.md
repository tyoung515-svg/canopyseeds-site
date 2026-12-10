---
title: "Rusty Strata Engine Checkpoint: Phase 4.4 Test Results on a 16 GB Windows GPU"
description: "Where the Rusty Strata inference engine stands after Phase 4.4: two sanitizer-found bugs fixed bit-exact, a doorbell, sparse-attention and fused-MoE path on by default (+7.6% to +16.4% decode vs the previous head, 5 interleaved reps), Rust and C++ hosts within about 1% of each other, an open live-parity failure, and a real agent-app run."
category: "Papers"
format: "Write-up"
date: 2026-12-10
order: 0
edition: "Engine checkpoint"
status: "Checkpoint · not peer reviewed"
---

> **Engine checkpoint, not peer reviewed.** By Travis Young. This is a status report on one machine and one model. Every number below comes from a run file. Sample sizes are labelled on each result. "Non-overlapping" means the min–max ranges of the two arms do not touch; anything else is reported as overlapping, whatever its median says.

## 1. Summary

Rusty Strata is a Rust host for a set of hand-tuned CUDA kernels. It runs a 35B-parameter mixture-of-experts model on a single 16 GB consumer GPU under Windows. Phase 4.4 ends with a GPU doorbell, a sparse-attention prompt kernel and a fused expert kernel on by default. Measured against the previous head with those features off, decode is **+7.6% to +16.4% faster in all six test cells** (5 interleaved reps per cell, all six ranges non-overlapping). Prompt reading is **+4.7% to +13.5% faster at 4k and 16k** and flat at 1k. The Rust host and the reference C++ host run within **−0.77% to +1.01%** of each other on decode. Two real memory bugs found by CUDA sanitizers were fixed without changing a single output token.

There are three caveats. First, two of the new defaults change numerics (class E2), so outputs are no longer bit-identical to the old path. Measured one toggle at a time against the old path, their mean KLD per cell was at most 0.0101 (BELL) and 0.0087 (QSA_V3). Second, the live parity gate between the Rust and C++ hosts passes only **4 of 6 cells** at the close-out head, and the cause is still being diagnosed. Phase 4.4 is not merged until it is. Third, the real-use agent test is a single run per engine.

Against upstream PolyStrata, a matched re-run on close-out day (3 interleaved reps) has both our hosts decoding **6.5–11.3% faster in all four cells tested**. Upstream still reads prompts faster: 1.8–5.6% at 4k, about 13% at 16k, and about 40% on the small chunks an agent adds each step (single run).

## 2. What Rusty Strata is

Rusty Strata runs **Qwen4-35B-A3B** (Qwen team) from **Unsloth's UD-IQ4_NL GGUF** (33.1 GB, with an embedded multi-token-prediction head) with a **q8_0 KV cache**. The model is about twice the size of the card's memory. So the engine keeps a cache of the most-used experts in VRAM, computes misses on the CPU, and swaps experts in and out as routing changes.

The engine has two host implementations over one set of kernels:

- **The C++ host** is the engine inherited from upstream. It stays in the tree as the **reference oracle**: every Rust change is checked against it.
- **The Rust host** is a 10-crate workspace. It owns the server, tokenizer, CUDA graphs, VRAM expert cache and swap scheduler, model loader and the per-architecture code. It calls the CUDA kernels through a thin C ABI. Both hosts run the same kernels, so a speed or output difference between them is a host difference.

**Lineage and credits.** Built on [InsanelyBiasedStrata](https://github.com/tyoung515-svg/InsanelyBiasedStrata) → [UnbiasedStrata](https://github.com/robertkarl/UnbiasedStrata) → [PolyStrata](https://github.com/VecSzn/PolyStrata) → [Strata](https://github.com/Niko1221/Strata), with Ada/Windows optimization ideas also credited to [Basalt](https://github.com/jesdga95/basalt) and [Adamant](https://github.com/nixcat-dev/adamant). UnbiasedStrata is by robertkarl, PolyStrata by VecSzn and contributors, and Strata by Niko1221. [llama.cpp / ggml](https://github.com/ggml-org/llama.cpp) is a dependency. Every feature this phase turned on by default is a port of upstream PolyStrata work (Section 4.2).

**Test machine.** AMD Ryzen 9 9950X (16 cores, 2 CCDs), 64 GB RAM, NVIDIA RTX 4070 Ti SUPER 16 GB (66 SMs), Windows 11 (WDDM driver model).

## 3. How we test

### Exactness classes

Every change gets a class before it is measured:

- **E0, bit-exact.** Scheduling, synchronization, ownership types, measurement. Output tokens and logits must not change.
- **E1, expert placement.** Passes frozen parity, but changes which device computes an expert in a live run (prefetch, cache sizing, eviction). The frozen-parity gate cannot see these changes.
- **E2, numerics change.** Summation order, quantization, skipping or deferring work. E2 changes ship as toggles and must pass a quality check against the toggle-off path: greedy match, teacher-forced top-1 agreement and KLD over 256 tokens.

### The five gates

| Gate | What it checks |
|---|---|
| 1 | Both binaries build and identify themselves. |
| 2 | **Frozen parity.** With expert placement frozen, Rust and C++ must produce the same greedy tokens: 9 cases × 128 tokens, bit-exact (CPU short prompt, GPU 1k and 4k; no draft, MTP, and MTP with an 8-token window). |
| 3 | Startup memory parity: same number of cached experts and the same free VRAM (tolerance 64 MiB). |
| 4 | **Live speed.** Rust vs C++, 1 warm-up + 5 interleaved reps per cell, 256 tokens, both following the same token trace so they decode identical text. |
| 5 | **Live greedy match.** Each engine generates 256 tokens 5 times, with no frozen placement and no forced trace. |

**Why Gate 5 exists.** Freezing the expert cache makes Gate 2 deterministic, but it also turns off exactly the machinery that E1 changes touch, such as swaps, cache hits and CPU fallbacks. Gate 5 runs live. Live runs are not perfectly repeatable even against themselves, so Gate 5 compares against each engine's own noise. It counts the common prefix of every pair of runs: 10 within-C++ pairs, 10 within-Rust pairs and 25 cross pairs. A cell passes when:

- the cross median and the within-Rust median are at least 0.9 × the within-C++ median;
- in MTP cells, Rust's draft acceptance falls inside C++'s range or within 2 points of its median.

At close-out we added two calibrations. A failing prefix counts as a near-tie pass if the reference engine's top-1 vs top-2 log-probability gap at the divergence step is below 0.05 nat. And the VRAM cap is pinned at 15,360 MiB, so both engines start with the same cached expert count (identical across 3 test startups each).

**Speed claims.** Per-feature A/Bs use 1 warm-up + 5 interleaved reps in six cells: 1k / 4k / 16k-token prompts × no draft / MTP, 256 new tokens. A change is a win only when the min–max ranges do not overlap.

## 4. Phase 4.4 results

### 4.1 Correctness: two real bugs, fixed bit-exact

A sweep with all four `compute-sanitizer` tools found two genuine uninitialized-memory reads:

1. **Multi-row step.** In a step over two or more sequences, a row-shift helper moved the hidden-state and gate buffers but not the shared-expert gate buffer. The fused combine kernel then read uninitialized values: `initcheck` reported **896 errors** on a graph-mode test. The fix is one line in each host, plus a regression test that a multi-row step matches independent single-sequence evaluation. Result: **896 → 0 errors**.
2. **Quantization scratch tail.** The quantized-activation scratch used by the Q4_K matrix kernel had unzeroed tail padding during 512-token prompt chunks. `initcheck` hit its print limit of 100 reports on a live 4k MTP run. The scratch is now zeroed on allocation and on prompt-buffer remap, in both hosts, with no kernel edits. Result: **0 errors**.

Both fixes are E0. After each one, Gate 2 stayed 9/9 bit-exact, both Rust vs C++ and against the pre-sprint binary, so no output token changed.

### 4.2 What is on by default now

Five upstream PolyStrata features were ported into both hosts. All started default-off, passed C++ == Rust parity with the toggle on (4/4 cases, 128/128 tokens), and were A/B'd one at a time on the Rust host. The four kept are below; GR_FUSED is in 4.3. Upstream credits and license notices were carried with each port; the QSA_V3 and GDN_PROMPT ports also carry Apache-2.0 notices from Basalt and Infernix (NInfer).

![Per-feature A/B: decode and prefill change per cell, and mean KLD vs the toggle-off path](/research/rusty-strata-checkpoint/fig2-feature-ab.svg)

| Feature | Class | Gain vs OFF (median, 5 reps) | Quality vs OFF (one 256-token run per cell) | Decision |
|---|---|---|---|---|
| **BELL + BELL_MULTI** (GPU doorbell for CPU experts) | E2 | Decode **+3.85% to +18.12%**, all 6 cells non-overlapping; prefill flat | Top-1 95.3–99.6%, mean KLD 0.0040–0.0101 | **On** |
| **QSA_V3** (Tensor Core sparse attention, prompt) | E2 | Prefill **+4.96% / +5.51%** at 4k, **+13.43% / +13.88%** at 16k, non-overlapping; decode overlapping | 1k bit-identical; 4k/16k top-1 95.7–99.2%, mean KLD 0.0035–0.0087 | **On** |
| **MOE_FUSED** (fused grouped expert kernel), on top of BELL | E0 | Decode **+1.09% to +4.17%**, all 6 cells non-overlapping | 256/256 tokens, KLD 0 (measured standalone) | **On** |
| GDN_PROMPT (fused DeltaNet prompt kernel) | E2 | Prefill +1.63% to +2.55% at 4k/16k, non-overlapping | Top-1 95.3–99.2%, mean KLD 0.0060–0.0106 | Opt-in |

**The doorbell** is the largest single lever. Some experts are missing from the cache at each layer. The GPU writes a flag into mapped host memory, and CPU workers spinning on it start computing those experts while the GPU runs the cached ones. A microbenchmark explains why this path works on WDDM. A 48-layer round of mapped-flag handshakes took **180.5 µs**, against 628.7 µs for host callbacks inside a CUDA graph and 2,730.8 µs for stream write/wait-value. With the doorbell on, the loaded, idle server used **0.016 s of CPU in 60 s**, the same as with it off (one 60 s run per arm). It does not spin while idle.

**MOE_FUSED is a case where context decides.** Alone, it was flat to slightly negative (−3.76% to +0.09%; one non-overlapping loss, −1.37% at 16k MTP). On top of the doorbell, every partial layer goes through the grouped kernel, and it won in all 6 cells. It is E0, so it costs nothing in quality. One small cost showed up in the run data: 1k prefill was 0.79–1.01% slower with ranges that do not overlap. The decision rule only looked at decode.

**What the two E2 defaults cost.** Greedy match against the toggle-off path is low after the first few tokens. With BELL on, it was 10–41 of 256 tokens. That is expected for any numerics change on a long greedy run: one near-tie flips and the texts diverge. The teacher-forced top-1 agreement and KLD columns are the meaningful ones. Each toggle's quality was measured alone. **The combined default stack has not been measured against the old path.**

### 4.3 Tried and dropped

| Toggle | Class | Result (5 interleaved reps) | Why dropped |
|---|---|---|---|
| GR_FUSED (fused hyper-connection mix) | E2 | Decode −1.29% to −9.35% in all 6 cells (ranges overlap) | Upstream tuned it on a 114-SM card. On this 66-SM card the unfused path is faster, and upstream's own build sped up 16k decode by 2.0% (non-overlapping, 3 reps) with it off. |
| MOE_FUSED alone | E0 | −3.76% to +0.09% | No gain without the doorbell; kept only in the combination above. |
| CPU FUSED_TILES (2 barriers per layer, spin + yield) | E0 | 1k no-draft −2.18% to −5.89% | The yield fell into scheduler traps on Windows. |
| CPU TICKETS (atomic task tickets) | E0 | All 16 cells overlapping (−10.37% to +4.44%) | Work was already pulled dynamically; smaller tiles doubled atomic traffic. |

One CPU experiment stayed as an opt-in: **CCD_LOCAL**, which keeps all expert workers on one CCD's L3 and the main and driver threads on the other. With VRAM capped at 6 or 8 GB, where many experts run on the CPU, it was faster in all 8 cells (+2.40% to +12.36%, 4 non-overlapping). With 16 GB, three of four cells were slower (−6.76% to −8.53%, ranges overlapping). It stays off by default. All three CPU items are E0 and passed Gate 2 9/9 against the pre-sprint binary.

### 4.4 Net speed of the close-out defaults

![Decode tok/s before and after the close-out defaults, Rust engine](/research/rusty-strata-checkpoint/fig1-closeout-decode.svg)

Rust engine, close-out head with defaults on vs the previous head with every toggle off. 1 warm-up + 5 interleaved reps, 256 tokens, same token trace, no VRAM cap.

| Cell | Before: decode, median [min–max] | After: decode, median [min–max] | Decode Δ | Prefill before → after (tok/s) | Prefill Δ |
|---|---|---|---:|---|---:|
| 1k no draft | 104.48 [96.24–114.16] | **121.63** [119.82–122.33] | **+16.41%** | 1175.6 → 1166.8 | −0.75% (overlap) |
| 1k MTP | 159.11 [154.45–160.04] | **177.39** [175.36–180.00] | **+11.49%** | 1110.4 → 1107.3 | −0.28% (overlap) |
| 4k no draft | 111.61 [108.52–111.81] | **120.05** [119.58–120.77] | **+7.56%** | 2874.6 → 3017.4 | **+4.97%** |
| 4k MTP | 152.80 [149.87–153.39] | **172.46** [169.80–178.69] | **+12.87%** | 2734.9 → 2862.1 | **+4.65%** |
| 16k no draft | 109.87 [108.27–110.80] | **118.31** [117.76–119.32] | **+7.68%** | 3658.1 → 4152.5 | **+13.52%** |
| 16k MTP | 145.10 [140.54–147.02] | **168.67** [163.37–171.18] | **+16.24%** | 3552.0 → 4032.8 | **+13.54%** |

All six decode cells and all four 4k/16k prefill cells are non-overlapping. Decode variance also tightened: the before arm spans 18 tok/s at 1k no draft, and the after arm spans 2.5. In the MTP cells, median draft acceptance on the shared trace was a little lower after the change (82.94 / 80.57 / 76.34% vs 85.80 / 85.19 / 78.77%). The speed gain is per-step cost, not more accepted tokens.

### 4.5 Rust vs C++

![Gate 4: Rust vs C++ decode by cell at the close-out head](/research/rusty-strata-checkpoint/fig3-gate4-rust-vs-cpp.svg)

At the close-out head (VRAM pinned at 15,360 MiB, 5 interleaved reps), Rust decode was **−0.77% to +1.01%** of C++, and every cell's ranges overlap. On prompt reading, Rust was faster at 1k (+2.09% no draft, +3.00% MTP, both non-overlapping), overlapping at 4k and at 16k no draft, and 0.30% slower at 16k MTP with ranges that do not overlap. Gates 1–3 passed with the new defaults on: frozen parity 9/9 at 128/128 tokens, and startup memory equal at 6,468 cached experts and 509 MiB free. With every toggle forced off, the close-out Rust binary still matched the pre-sprint binary 9/9 bit-exact. The old path is unchanged.

### 4.6 Measurements that steer the next phase

- **Step budget (nsys).** A 4k no-draft step is 8.98 ms (~111 tok/s) across 1,056 kernels, with 3.80 ms of that in inter-kernel gaps. The profile's own estimates: removing host syncs would allow ~200 tok/s, and the memory/compute floor is ~310–355 tok/s. These are ceilings, not results.
- **Expert-cache replay.** On a recorded 4k routing trace, the live cache hit 91.71% of decode expert uses, and an offline optimal (Belady) policy would hit 99.82%. Next-layer router prediction recalled only 52.8–55.4% of the experts actually picked. Using the MTP draft's hidden state to predict routing was a negative result (11.5–11.7% recall).
- **Rust safety pass (E0).** Undocumented `unsafe` blocks dropped from 912 to 773 unique sites (clippy), and multi-operation `unsafe` blocks from 127 to 115. A lint ratchet now denies new ones in the CUDA, graph, slot and VMM modules. New tests include compile-fail tests for the ownership rules and a randomized state-machine test over a fake CUDA backend with fault injection. Both are built in-tree, because the usual crates were not available offline.

## 5. Versus upstream PolyStrata

### 5.1 Before Phase 4.4 (2026-12-09)

![2026-12-09 decode: upstream PolyStrata vs our C++ and Rust](/research/rusty-strata-checkpoint/fig6-upstream-1209.svg)

The day before close-out, we ran a separate bench. It used its own harness, with one shared token trace and 1 warm-up + 5 interleaved reps. It compared upstream PolyStrata at `3649b66`, our C++ engine at the Phase 4.1.1 build and our Rust engine at the Phase 4.3 build, all before any Phase 4.4 work. Our Rust engine vs upstream:

| Cell | Rust vs upstream | Ranges |
|---|---|---|
| 1k no draft | +3.0% | non-overlapping |
| 1k MTP | −1.8% | overlap |
| 4k no draft | +0.4% | overlap |
| 4k MTP | −4.7% | non-overlapping |
| 16k no draft | −2.3% | non-overlapping, barely |
| 16k MTP | −8.1% | non-overlapping |

Upstream also read 16k prompts 31% faster (4,788 vs 3,664 tok/s, medians). We led at 1k (1,208 vs 1,043). Our engine loaded about 0.9 s faster and swapped 17–25% fewer experts per request. Upstream's own ablation (3 interleaved reps on its stock build) points at where its lead came from. The doorbell ranked #1 for decode: turning it off cost 9.2–15.3% on MTP. MOE_FUSED was #2. For prompt reading, QSA_V3 ranked #1 (turning it off cost about 11% at 16k) and GDN_PROMPT #2 (about 5%). Those are the features Phase 4.4 ported. For context, stock llama.cpp in the same bench ran 73–81 tok/s decode. It went through its own server with no shared trace, so it is not a matched comparison.

The close-out numbers in Section 4 come from a different day and harness, so they should not be subtracted from this table. The matched re-run follows.

### 5.2 After Phase 4.4 (2026-12-10)

![2026-12-10 decode: upstream PolyStrata vs our close-out C++ and Rust](/research/rusty-strata-checkpoint/fig7-upstream-1210.svg)

On close-out day we re-ran the same harness: upstream PolyStrata `3649b66` against our Phase 4.4 close-out C++ and Rust builds, each at its own defaults, with no VRAM cap. It covered 4k and 16k, 1 warm-up + **3 interleaved reps**. That is fewer reps than our 5-rep rule, so treat it as a check, not a final ranking.

| Cell | Upstream decode | Our C++ decode | Our Rust decode | Rust vs upstream: decode / prefill |
|---|---|---|---|---|
| 4k no draft | 110.67 [110.18–111.16] | 120.49 [120.45–120.82] | 120.21 [120.14–120.90] | **+8.62%** / −1.81% |
| 4k MTP | 150.83 [145.23–157.65] | 167.92 [167.25–168.24] | 167.02 [166.77–167.84] | **+10.73%** / −2.71% |
| 16k no draft | 112.08 [112.07–112.28] | 120.13 [119.92–120.17] | 119.40 [119.15–119.75] | **+6.53%** / −12.94% |
| 16k MTP | 161.19 [158.06–161.42] | 176.79 [176.24–176.91] | 176.31 [172.55–177.33] | **+9.38%** / −13.06% |

Every decode and prefill difference in this table is non-overlapping. Both our hosts now decode faster than upstream in all four cells: +6.5% to +11.3%, where the day before our Rust build trailed by 4.7–8.1% on 4k and 16k MTP. The lead does not come from accepting more drafts, because upstream's median acceptance on the shared trace was higher (82.5% and 82.7%, vs 79.2–80.7% for ours). Upstream still reads prompts faster: by 1.8–5.6% at 4k and about 13% at 16k (4,796 vs 4,176 tok/s with no draft). That remaining gap is not yet attributed. Upstream used 24–134 MiB less peak VRAM and swapped more experts per request (2,084–2,366 vs 1,599–1,933, medians).

**Agent cell.** All three engines ran behind the same server front end, one run each. The test reads a cold 25,533-token prompt, then five steps that each add 1,876–3,065 tokens on top of the cached prefix. Every step reused the cache.

![Agent cell: prompt reading speed on the new chunk after a cached prefix](/research/rusty-strata-checkpoint/fig8-agent-cell.svg)

| Engine | Cold read (tok/s) | New-chunk read, median [min–max] over 5 steps |
|---|---:|---|
| Upstream PolyStrata | 4,937 | 2,323 [1,721–2,383] |
| Our C++ | 3,862 | 1,637 [1,346–1,884] |
| Our Rust | 3,882 | 1,646 [1,336–1,963] |

In this single run, upstream read the new chunks about 40% faster than either of our hosts, and every engine's median chunk speed was less than half its cold speed. These speeds are higher than the ~1,000 tok/s computed from the Studio log in Section 6. The two tests differ in client, request shape and chunk sizes, and the gap between them is not explained yet.

## 6. A real-use test in an agent app

![Unsloth Studio agent run: engine busy time split into prefill and decode, and decode tok/s](/research/rusty-strata-checkpoint/fig5-studio-agent-run.svg)

To see the engine under a real client, we gave the same research-agent prompt to **Unsloth Studio's agent mode**. Each engine got a fresh conversation, with Studio's tools enabled; the agent searched and fetched web pages. Both our engines ran the close-out build at 64k context with q8_0 KV. **Single run each.** Live web results differ per run, and wall time includes web search and page fetches. The engine-side numbers come from the server log.

| Run | Finished | Tool calls | Engine busy (s) | Prefill / decode (s) | Decode tok/s | Draft accept |
|---|---|---|---:|---|---:|---:|
| Rusty Strata, Rust | yes (`stop`) | 52 | 143.2 | 61.7 / 81.4 | 150.2 | 66.8% |
| Rusty Strata, C++ | yes (`stop`) | 52 | 136.6 | 56.5 / 80.0 | 163.1 | 70.3% |
| Stock llama.cpp b13099, Studio defaults | no (`length`) | 14 | 115.0 | 10.3 / 104.7 | 82.7 | 59.1% |

- **Rust vs C++.** C++ decoded 163 tok/s and Rust 150. The two engines wrote different text, and decode speed tracks draft acceptance (70.3% vs 66.8%). This gap is within what one run can show, and the matched Gate 4 bench has them within about 1%.
- **The stock run is a configuration outcome, not an engine verdict.** Studio's auto-fit started llama-server against the model's native 1M-token context. To fit, it cut the context to **8,192 tokens** (split over 4 slots) and moved much of the expert weight to system RAM. This agent prompt grows to roughly 23–34k tokens, so it could not fit. The run ended at the length limit after 14 tool calls, with a 142-character answer. Its 82.7 tok/s decode was measured with experts in system RAM. A fair stock comparison needs a 64k context and q8_0 KV, which would push even more experts off the GPU. In the 12-09 bench at 20k context, llama.cpp ran 73–81 tok/s.

The run surfaced two leads for our engines:

1. **Small-chunk prompt reading is slow.** Each agent step adds 1–3k tokens of tool results on top of a cached prefix. Both engines read those chunks at only about **1,000 tok/s**: 998 (C++) and 942 (Rust), computed as new tokens over prompt time for the 11 requests that were not full re-reads. On 16k fixed prompts the same engines read about 4,000 tok/s.
2. **Client-side trimming forces full re-reads.** Studio trims the conversation, so the cached prefix no longer matches. Each engine re-read about 20–24k tokens from scratch three times: 30.5 s of C++'s 136.6 s busy time and 33.2 s of Rust's 143.2 s.

## 7. Open issues

- **Gate 5 is 4/6 at the close-out head.**
  - **4k no draft:** each engine matches itself on all 10 pairs at 256 tokens, but all 25 C++ vs Rust pairs diverge at exactly step 50. The top-1/top-2 gap there is 0.0895 nat, which is not a near-tie. A divergence this deterministic is what Gate 5 exists to catch, and frozen Gate 2 cannot see it.
  - **Pre-sprint build:** under the same pinned VRAM cap, it shows the same pattern at step 117, which passed only as a 0.0144-nat near-tie. So the difference predates this phase, and the new defaults make it appear sooner.
  - **4k MTP:** each engine has two stable modes, and cross pairs land at 121–157. All three MTP cells pass the acceptance rule.
  - A diagnosis is pending: a per-step logits hash and an expert-cache event trace in both hosts, to find the first differing event, repeated with the doorbell off. **Phase 4.4 will not merge until it is explained or fixed.**
- **The 1k Gate 5 cells give no signal.** At 1k, most reps diverge from their own engine at token 2 (within-engine median prefix 2), so the cross check cannot fail there. The cause is not yet known.
- **Sanitizer coverage gap.** The doorbell's spin-wait on mapped memory stalls under `compute-sanitizer`. All memcheck and initcheck runs therefore use the doorbell-off path. The default path is not sanitizer-covered.
- **Small-chunk prompt reading.** About 1,000 tok/s in the Studio run and about 1,640 tok/s in the agent cell, against 2,323 for upstream (Sections 5.2 and 6).
- **Full re-reads after client trimming** (Section 6). This is a client behaviour, but the engine pays for it.

![Gate 5 live greedy-match prefixes per cell at the close-out head](/research/rusty-strata-checkpoint/fig4-gate5-prefix.svg)

## 8. Proposed plan

1. **Finish the Gate 5 diagnosis, then merge 4.4.** If the cause is a Rust port mismatch, Rust is fixed to match C++. The fix must keep Gate 2 at 9/9, both with defaults on and with all toggles off. If the difference is inherent, it is documented, and any rule change is a separate, explicit decision.
2. **Phase 4.5: an E0-only sprint.** Every item must be bit-exact by construction. It has four lanes: **H** (host and startup: faster expert-cache upload at load, graphed verify tail, greedy argmax on the GPU for server requests), **K** (kernels and L2 cache residency), **Z** (Zen 5 / DDR5: CPU build profiles, large pages, CCD placement) and **L** (exact `lm_head` pruning with a Cauchy–Schwarz bound). A preliminary review changed the plan:
   - **Lane Z overlaps the 4.4 CPU work.** CCD placement, barrier fusion and tickets were just measured, and two were dropped. Z must be rebuilt on those numbers. Its Zen 5 compiler defines may change float accumulation order, so it stays E0-unproven until the bit-exact check passes.
   - **K1 is mostly moot.** Batching partial-layer GPU expert launches only matters on the doorbell-off path, and the doorbell is now on by default.
   - **Lane L cannot prune the MTP draft head exactly.** The draft's softmax probability decides draft length, and that needs the full-vocabulary normalizer. Pruning would keep the token right but change the probability. Main-head greedy argmax is still a candidate.
   - **Run L's survivor test first.** A rank-32 bound may leave nearly every row as a survivor, and then there is nothing to prune. That test is the go/no-go, before any engine work.
   - The review's expectation for Qwen4 is modest: mostly per-step overhead trims and faster startup.
3. **Add a prompt-path lane to Phase 4.5: find and port upstream's prompt-reading improvements.** Upstream now reads 16k prompts about 13% faster and agent-step chunks about 40% faster (Section 5.2). Our ablation of upstream's toggles accounts for only part of that gap: QSA_V3 is already ported and on by default, and GDN_PROMPT, which upstream ships on, is still opt-in for us. The lane starts with a per-stage profile of both engines on the agent cell and the 16k cell. That profile should show where upstream's prompt path differs from ours before anything is ported. Unlike the four E0 lanes, this lane will include numerics-changing (E2) ports, GDN_PROMPT among them. Those ship as toggles, pass the E2 quality check against the toggle-off path, and are reported separately from the bit-exact work. Each port keeps upstream's credits and notices.
4. **Make agent-step prompt reading a measured target.** The agent cell (Section 5.2) turns the Studio finding into a repeatable number: read speed for a 2–3k-token chunk after a cached 25k prefix. Upstream's 2,323 tok/s shows the headroom. The cell needs reps before it can back a claim. It joins the standard cells in every A/B from now on, along with 16k prompt reading, where upstream still leads by about 13%.

## 9. Credits and license

Rusty Strata is built on [InsanelyBiasedStrata](https://github.com/tyoung515-svg/InsanelyBiasedStrata) → [UnbiasedStrata](https://github.com/robertkarl/UnbiasedStrata) (robertkarl) → [PolyStrata](https://github.com/VecSzn/PolyStrata) (VecSzn and contributors) → [Strata](https://github.com/Niko1221/Strata) (Niko1221), with Ada/Windows optimization ideas also credited to [Basalt](https://github.com/jesdga95/basalt) (jesdga95) and [Adamant](https://github.com/nixcat-dev/adamant) (nixcat-dev). The doorbell, QSA_V3, GDN_PROMPT, MOE_FUSED and GR_FUSED kernels are ports of upstream PolyStrata work and keep their original notices, including the Apache-2.0 notices from Basalt and Infernix (NInfer) where upstream carried them. [llama.cpp / ggml](https://github.com/ggml-org/llama.cpp) is a dependency. Qwen4-35B-A3B is by the Qwen team; the UD-IQ4_NL GGUF is [Unsloth](https://huggingface.co/unsloth)'s. Unsloth Studio is Unsloth's application.

The project is MIT licensed. Some parts, and every model, have their own licenses.

*Data: every number in this checkpoint is mapped to its source run file and field in the accompanying SOURCES list. The charts are rebuilt from those files by a single script.*
