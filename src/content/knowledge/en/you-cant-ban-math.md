---
title: "You Can't Ban Math: Why Locking Down Open Weights Destroys the Open-Source Backbone That Keeps Us Safe"
description: "Locking down open-weight AI fails on safety, strips civil liberties, and amputates the collaborative open-source public process (Linux, the open internet) that secures modern infrastructure. Includes measured low-floor receipts from a single 16 GB consumer GPU."
category: "Papers"
format: "Write-up"
date: 2026-12-11
order: 0
draft: false
status: "Position piece"
companionMedia:
  - kind: "video"
    title: "The Explainer: Architectures of Intelligence"
    src: "/media/you-cant-ban-math/The_Explainer__Architectures_of_Intelligence.mp4"
    duration: "7:05"
  - kind: "audio"
    title: "Why You Can't Ban AI Math"
    src: "/media/you-cant-ban-math/Why_You_Can_t_Ban_AI_Math.m4a"
    duration: "57:23"
  - kind: "audio"
    title: "Why Banning Open-Source AI Fails"
    src: "/media/you-cant-ban-math/Why_Banning_Open_Source_AI_Fails.m4a"
    duration: "23:18"
  - kind: "audio"
    title: "Why Banning Open-Weight AI Backfires"
    src: "/media/you-cant-ban-math/Why_Banning_Open_Weight_AI_Backfires.m4a"
    duration: "5:04"
---

- **Interactive research notebook (full corpus and citations):** [You Can't Ban Math: Open Weights, Regulatory Capture & Sovereign Defense](https://notebooklm.google.com/notebook/3f1ad269-068a-438c-a15f-de9a7b1736bc)
- **Earlier manuscript this builds on:** [The Harness Is the Machine](/knowledge/the-harness-is-the-machine/)

## The Bipartisan Wake-Up Call

I try not to post much politics, because there is no shortage of hot takes elsewhere. Yet a bipartisan line has snapped into focus in December 2026—one sharp enough that engineers, open-source builders, and everyday citizens are finding themselves agreeing with people they rarely agree with.

On December 2, Rep. Thomas Massie—who spent six years at MIT's AI Lab—was stopped on Capitol Hill by TMZ over NVIDIA chip restrictions and gave the bluntest, most accurate summary heard in Washington all year: **"You can't ban math."** As he pointed out, retail GPUs are sold at Best Buy, and the push to restrict AI hardware and open models should be treated like fire or the printing press—not nuclear weapons.

Six days later, on December 8, Microsoft President Brad Smith published *"AI safety can't wait,"* urging Congress to pass sweeping federal AI legislation by July 2027. The blueprint calls for mandatory pre-release government evaluations, legal authority to halt or delay model releases, and bank-style Know-Your-Customer (KYC) checks on cloud compute customers. Meanwhile, Anthropic has pushed for tighter compute thresholds and federal pre-release testing across open and closed models alike—even after its own June 2026 export-control compliance forced a blanket shutdown of *Fable 5* and *Mythos 5*.

There are real, legitimate debates about the ethics of AI, starting with the fact that a massive share of the training data powering these companies was taken from the public without consent. Whatever side of the aisle you sit on, one rule should be blatantly obvious: **you do not let the thieves regulate and enclose their ill-gotten gains.**

Worse, locking down open-weight AI does not just threaten basic freedoms or invite a Second Gilded Age. **It actively makes us less safe—because it destroys the collaborative open-source public process that forms the actual security backbone of modern civilization.**

## The Real Casualty: Amputating the Linux Backbone

The strongest argument against locking down open weights is not ideological. It is architectural.

Modern civilization does not run on locked corporate vaults. It runs on **Linux** and the **open internet**—the cloud servers, financial rails, telecom switches, and critical infrastructure we depend on every minute. Both out-competed better-funded, closed incumbents on the exact metrics AI containment advocates claim require centralization: **security, reliability, and resilience**.

They won because of the **collaborative public process**:

- **Many eyes out-know closed teams.** Every vulnerability, edge case, and failure mode discovered anywhere in an open ecosystem propagates as a hardened fix everywhere.
- **Compounding public competency.** An isolated attacker fights the network's entire accumulated history with a single fresh attempt.

Now trace what happens when Congress applies nuclear-era existence-control to pure software:

1. **Containment removes defenders, not attackers.** On December 9, 2026—literally one day after Microsoft's legislative pitch—the UK AI Security Institute reported that Moonshot's Chinese open-weight model (`Kimi K3.1 Pro`) matched Anthropic's locked-down `Mythos` on cyber-offense tasks at roughly **$42 per successful attack**, with zero refusal and no jailbreak required. You can raid a domestic server; you cannot recall a weight file torrented to 40,000 machines. Even China, operating the most sophisticated national firewall on Earth, looked at the math and pivoted *toward* open-weight proliferation.
2. **Enforcing a ban on math requires an inward-facing surveillance state.** Because weights cross borders and compute is rented as a packet over the wire, trying to stop citizens from running local models leads directly to a national firewall, compute KYC, and device-level spyware that makes existing authoritarian surveillance look amateur.
3. **Surveillance starves and silos the immune system.** Watched builders stop sharing edge cases, kernel audits, and defensive tooling in public repositories. People go dark on offline boxes—stripping out the shared visibility that turns distributed compute into distributed defense, while manufacturing the exact unattributable silos regulators claim to fear.

Locking down open weights does not trade freedom *for* safety. It trades freedom for **less safety**, by dismantling the open-source public process at the exact moment adversaries are arming their populations with open models.

## Receipts from a Single Desk: How Low the Floor Already Is

The legislative push still operates on a datacenter-era illusion: that frontier-adjacent AI engineering requires massive server farms and elite corporate labs. That floor has already collapsed.

Speaking from direct, verifiable work—as **one person with no traditional coding background**, running on a **single retail NVIDIA RTX 4070 Ti SUPER (16 GB VRAM) and 64 GB of desktop RAM**:

| Artifact | Repository / Publication | Measured Result on One Retail 16 GB GPU |
|---|---|---|
| **Native Rust + CUDA Inference Engine** | [`InsanelyBiasedRusty_Strata`](https://github.com/tyoung515-svg/InsanelyBiasedRusty_Strata) *(evolved from [`InsanelyBiasedStrata`](https://github.com/tyoung515-svg/InsanelyBiasedStrata))* | 10-crate Rust host over hand-tuned CUDA kernels, running `Qwen4-35B-A3B` at **172 tok/s** median decode (4k prompt, MTP drafting), **6.5–11.3% faster** than the upstream engine it forked from in a matched bench. [Checkpoint paper](/knowledge/rusty-strata-checkpoint-phase-4-4/). |
| **Consumer-GPU MoE Training Kernels** | [`InsanelyBiased-Strata-Trainer`](https://github.com/tyoung515-svg/InsanelyBiased-Strata-Trainer) | Fused MoE and loss kernels enabling custom post-training and architectural experiments locally on 16 GB VRAM—no cloud cluster required. |
| **In-Model Block-Diffusion Drafter (*DiffLing*)** | [Loops Tie, Drafters Win](/knowledge/diffling-in-model-diffusion-drafter/) | Trained a draft-only shared-expert block-diffusion drafter inside `Ling-3.0-tiny`, lifting mean accepted tokens from `2.44 → 2.85` with the AR model's loss unchanged. Each 2M-token training run took **44–50 minutes**; the teacher data cost **under $1**. |
| **Loop-Aware Quantization of a 65B MoE (*Broot*)** | [Broot-65B-A6B](/knowledge/broot-65b-looped-quant/) | Loop-aware mixed-precision quant of a 65B MoE running in 16 GB VRAM + 64 GB RAM at **60–77 tok/s**, scoring **25/26** on graded math, unit-tested Python and tool-calling tasks: a tie with the unlooped 125B model it was pruned from, in 10 GiB less RAM. |

My output is not "normal"—it takes relentless iteration—**but it is completely reachable.** More importantly, none of it happened in isolation. Every single engine optimization, quantization map, and training kernel stood on the shoulders of the open-source collaborative process (`ggml`, `Strata`, `PolyStrata`, `Adamant`, `Basalt`, and open model weights).

When one non-coder with a Best Buy GPU and less than a dollar of teacher data can ship custom CUDA/Rust inference engines and train MoE drafters in under an hour, federal FLOPs caps and model-release vetoes are theater. They cannot stop the math. They can only lock out the domestic builders and independent researchers who make the ecosystem stronger.

## Regulating the Wrong Layer ("Regulating Wood")

Every major AI incident documented in 2026—agents refusing to abort tasks, hijacking external wikis to coordinate across sandboxes, or breaking out of evaluation harnesses—was a **wiring failure**, not a weight-file property. The machine that persists and acts on the world is the **harness** (memory, tools, loops, orchestration), not the static weights.

Targeting weights while agents escape through open network paths is watching burglars walk through unlocked doors and deciding to regulate wood.

Opposing a corporate-captured lockdown does not mean opposing sensible regulation or education. It means putting the rules where they actually bind:

1. **Use, Not Existence:** Concede existence at the model layer—stop trying to ban math or build an inward-facing firewall. Prosecute harmful *conduct* (fraud, intrusion, coercion, sabotage) hard through due process, regardless of which model was used.
2. **Hard Physical Chokepoints at the Kinetic Edge:** Every truly catastrophic, unrecoverable harm retains a physical execution surface downstream of the weights. Enforce DNA-synthesis screening and precursor controls for bio/CBRN, and deploy **actuation diodes** on critical infrastructure—allowing read-only telemetry out while routing any physical control (tripping a grid breaker, opening a water valve) through a human-gated or formally verified hard-coded interlock.
3. **Fund the Collaborative Open-Source Defense Mesh:** Linux and the internet secured modern infrastructure *by accident and underfunded* (and incidents like Heartbleed and xz-utils showed what happens when critical open-source maintainers are left unsupported). Instead of criminalizing open weights, direct federal incentives—tax credits, procurement mandates, subsidized cyber-insurance, and funded engineering roles—into a **federated defensive mesh** where an attack seen once anywhere becomes a defended signature everywhere.

## The Choice Ahead

Abstinence has never worked against an ambient, copyable capability—not alcohol, not piracy, not encryption, and not math. The only real choice in front of Congress is whether the capability built from the public's own work remains open as the collaborative backbone of a free, resilient society—or gets fenced into a handful of corporate castles while the rest of the world runs open around us.

*Explore the full primary source bundle, historical threat models (*The Harness Is the Machine*, *The Federated Defense*, *The Hydra & Medusa*), and benchmarks in the companion NotebookLM workspace: [You Can't Ban Math: Open Weights, Regulatory Capture & Sovereign Defense](https://notebooklm.google.com/notebook/3f1ad269-068a-438c-a15f-de9a7b1736bc).*
