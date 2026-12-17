// Copy for the Models and Tools pages. Figures come from the Hugging Face model cards
// (huggingface.co/thestashthai) and the Curve Bench and Napkincraft READMEs; keep them in step with those.

export const HF_PROFILE = 'https://huggingface.co/thestashthai';
export const HF_BROOT_COLLECTION =
  'https://huggingface.co/collections/thestashthai/the-broot-looped-moe-family-6b103189e5212571902dbb5b';
export const HF_LOOPUD_COLLECTION =
  'https://huggingface.co/collections/thestashthai/loopud-quants-6b11d391d005d2bf961e91c7';

export const NAPKINCRAFT = 'https://github.com/tyoung515-svg/napkincraft';
export const CURVE_BENCH = 'https://github.com/tyoung515-svg/curve-bench';

export type Status = 'released' | 'preview' | 'wip' | 'experiment' | 'unreleased';

/** `path` is an on-site path (localised at render time); `href` is an external URL. */
export interface ProjectLink {
  label: string;
  href?: string;
  path?: string;
}
export interface Stat {
  n: string;
  l: string;
}
export interface Shot {
  src: string;
  alt: string;
  caption: string;
}
export interface Project {
  id: string;
  name: string;
  status: Status;
  statusLabel: string;
  kicker: string;
  summary: string;
  stats?: Stat[];
  bullets?: string[];
  shots?: Shot[];
  note?: string;
  links: ProjectLink[];
}

const HF = 'https://huggingface.co/thestashthai/';
const BROOT_PAPER = '/knowledge/broot-65b-looped-quant/';
const REAP_PAPER = '/knowledge/loopreap-looped-moe-pruning/';

export const models: Project[] = [
  {
    id: 'broot-65b',
    name: 'Broot-65B-A6B',
    status: 'released',
    statusLabel: 'Released',
    kicker: 'GGUF · 65B MoE · loop-aware quants',
    summary:
      'Loop-aware dynamic quants of Groot-65B-A6B with a zero-shot T=2 recurrent-depth loop adapter, built to run on a single 16 GB GPU with 64 GB of RAM. Three tiers: Fast (54.9 GiB), Mid (56.8 GiB) and Flagship (62.0 GiB).',
    stats: [
      { n: '25 / 26', l: 'Flagship score at T=2 on our 26-task suite' },
      { n: '8 / 8', l: 'Unit-tested Python tasks (pass@1)' },
      { n: '58 tok/s', l: 'Decode at T=2 on one RTX 4070 Ti SUPER 16 GB' },
    ],
    links: [
      { label: 'Model card on Hugging Face', href: HF + 'Broot-65B-A6B-GGUF' },
      { label: 'Technical write-up', path: BROOT_PAPER },
    ],
  },
  {
    id: 'beqwause',
    name: 'BeQwause_no_qwen4',
    status: 'released',
    statusLabel: 'Released',
    kicker: 'GGUF · 125B MoE · fits 64 GB RAM',
    summary:
      'A LoopUD-IQ2_XL quant of the 512-expert Qwen3.8-Flash-Next (125B-A6B), sized at 70.7 GiB so it stays safe on a 64 GB machine. Named in loving impatience while waiting for Qwen 4.',
    stats: [
      { n: '24 / 26', l: 'Score at T=2 on our 26-task suite' },
      { n: '8 / 8', l: 'Unit-tested Python tasks (pass@1)' },
      { n: '70.9 tok/s', l: 'Decode at T=2, with 74.8% MTP acceptance' },
    ],
    note: 'The trade-off, stated on the card: perplexity is higher than Unsloth’s UD-IQ2_XS reference, and the card explains why and what the next recipe changes.',
    links: [
      { label: 'Model card on Hugging Face', href: HF + 'BeQwause_no_qwen4-GGUF' },
      { label: 'Technical write-up', path: BROOT_PAPER },
    ],
  },
  {
    id: 'broot-previews',
    name: 'Broot Open Previews (35B / 20B / 12B)',
    status: 'preview',
    statusLabel: 'Open preview',
    kicker: 'Pruned cuts · adapters · scripts',
    summary:
      'Zero-shot structural previews of the 128-, 64- and 32-expert cuts, released in the open so the scaling and healing experiments can be followed. The repo carries the loop adapters, expert profiles and scripts to rebuild any tier from the 65B in about 80 seconds.',
    note: 'Unhealed: past a 50% expert cut there is a sharp reasoning and coding cliff. Router healing is the next stage.',
    links: [
      { label: 'Model card on Hugging Face', href: HF + 'Broot-Family-Open-Previews' },
      { label: 'LoopREAP paper', path: REAP_PAPER },
    ],
  },
  {
    id: 'broot-basalt',
    name: 'Broot-Basalt',
    status: 'wip',
    statusLabel: 'Work in progress',
    kicker: 'Basalt-format packs',
    summary:
      'The Broot family as Basalt packs: the 65B, the 128-, 64- and 32-expert cuts, and a router-healed 32-expert cut, converted with Adamant.',
    links: [{ label: 'Model card on Hugging Face', href: HF + 'Broot-Basalt' }],
  },
  {
    id: 'webbrain-loopud',
    name: 'WebBrain-LingLoop-8B-A1.3B · LoopUD',
    status: 'experiment',
    statusLabel: 'Open experiment',
    kicker: 'GGUF · 8B MoE · LoopUD v2',
    summary:
      'Sensitivity-guided LoopUD v2 quants of WebBrain-LingLoop-8B-A1.3B, from a 46-probe per-layer sweep. A Q6 that is 17.5% smaller than stock Q6_K, and a 4-bit tier that is 17.4% smaller than Q4_K_M.',
    stats: [
      { n: '6.04 GB', l: 'LoopUD-Q6_v2, against 7.32 GB for stock Q6_K' },
      { n: '175 tok/s', l: 'Decode on Q6_v2, 14.6% faster than Q6_K' },
      { n: '4.64 GB', l: 'LoopUD-Q4_Match, against 5.62 GB for Q4_K_M' },
    ],
    note: 'Logit-level measurements only (KL divergence and top-1 agreement against BF16). Downstream task benchmarks have not been run yet.',
    links: [
      { label: 'Model card on Hugging Face', href: HF + 'WebBrain-LingLoop-8B-A1.3B-LoopUD-GGUF' },
      { label: 'LoopUD method', path: BROOT_PAPER },
    ],
  },
];

/** Who the models and engine are built on. Mirrors the credits on the model cards. */
export const credits: { what: string; who: string; href: string }[] = [
  {
    what: 'Base model (Broot)',
    who: 'Groot-65B-A6B by GrootTeam, pruned from Qwen3.8-Flash-Next by Qwen',
    href: 'https://huggingface.co/GrootTeam/Groot-65B-A6B-261023',
  },
  {
    what: 'Recurrent-depth loop adapter',
    who: 'Looped-Qwen3.8-Flash-Next by alesha-pro',
    href: 'https://huggingface.co/alesha-pro/Looped-Qwen3.8-Flash-Next',
  },
  {
    what: 'Importance matrix (Broot)',
    who: 'IsValorum’s 1.25M-token Groot imatrix',
    href: 'https://huggingface.co/IsValorum/Groot-65B-A6B-261023-VAL-1.25M-I-Matrix-GGUF',
  },
  {
    what: 'Base model (WebBrain)',
    who: 'WebBrain-LingLoop-8B-A1.3B by the WebBrain team, on Ling-3.0-tiny by inclusionAI',
    href: 'https://huggingface.co/webbrain-one/WebBrain-LingLoop-8B-A1.3B',
  },
  {
    what: 'Inference engine',
    who: 'Adamant by nixcat-dev, an Ada Lovelace / Ampere fork of Basalt by Jesús Gulfo, itself a fork of Strata by Niko1221 (all MIT). Our T=2 loop-adapter support is a separate patch set on top of Adamant.',
    href: 'https://github.com/nixcat-dev/adamant',
  },
];

export const tools: Project[] = [
  {
    id: 'napkincraft',
    name: 'Napkincraft',
    status: 'preview',
    statusLabel: 'Android and desktop preview · v0.1.9',
    kicker: 'Android · Windows · macOS · Linux · MIT',
    summary:
      'Sketch a part or mark up a photo, describe what needs to fit and measure the result in 3D. Try another version without losing the first. On Android you can do it all at the bench, without a PC.',
    shots: [
      {
        src: '/tools/napkincraft/jig-tablet.webp',
        alt: 'Napkincraft on an Android tablet with the two edges of a glue-up square selected and the chat beside it',
        caption: 'Ask for wider rails, then check the 18 mm gap between the edges on the revised model.',
      },
      {
        src: '/tools/napkincraft/04-revision.png',
        alt: 'A teal 3D tray with two round cups in the large compartment and two smaller sections on the right',
        caption: 'Circle two spots on the desktop model and ask for cups to keep tiny screws together.',
      },
    ],
    note: 'Try the examples offline without an account, connect your own AI or use an external agent through desktop MCP. Check fit, materials and loads before you build.',
    links: [
      { label: 'Try the Android walkthrough', path: '/knowledge/napkincraft-mobile/' },
      { label: 'Watch the 54-second demo', path: '/knowledge/napkincraft/' },
      { label: 'Download v0.1.9', href: NAPKINCRAFT + '/releases/tag/v0.1.9' },
      { label: 'Source and docs', href: NAPKINCRAFT },
    ],
  },
  {
    id: 'curve-bench',
    name: 'Curve Bench',
    status: 'preview',
    statusLabel: 'Pre-release · v0.2.0',
    kicker: 'Windows · AMD Ryzen Zen 4 / Zen 5 · GPL-3.0',
    summary:
      'An open monitor and bench tool for tuning a Ryzen. It reads what your BIOS has saved next to what the CPU is running, points at the next core to test, and ties every machine-check error to the core, the test and the tuning profile it happened on.',
    bullets: [
      'BIOS readout beside live values: per-core Curve Optimizer, Curve Shaper and PBO limits, with every difference flagged.',
      'Core probe: runs each core alone and shows how far its voltage sits above the weakest core of its CCD, with a suggested next step per core.',
      'Error watch: decodes WHEA machine-check errors to a core and cache, and logs them against the tuning profile in a local ledger.',
      'Freeze forensics: soaks write each step to disk before they run it, so after a hard reboot it can say which core, cycle and step was running.',
    ],
    shots: [
      {
        src: '/tools/curve-bench/core-headroom.png',
        alt: 'Curve Bench core headroom tile: VID margin above each CCD floor with a suggested step for each of 16 cores',
        caption: 'Core headroom: VID margin above each CCD’s floor and a suggested next step per core. Real data from a Ryzen 9 9950X.',
      },
      {
        src: '/tools/curve-bench/tune.png',
        alt: 'Curve Bench Tune page: per-core Curve Optimizer, Curve Shaper and PBO limits read from the BIOS',
        caption: 'Tune: Curve Optimizer, Curve Shaper and PBO limits read from the BIOS, next to the live values.',
      },
    ],
    note: 'A read-only preview: it never writes to the SMU, the BIOS or a fan header. Only the ASUS ROG STRIX X870-F (BIOS 1804 and 2604) has a verified BIOS layout so far; the repo has a guide for adapting another board.',
    links: [
      { label: 'Download on GitHub', href: CURVE_BENCH + '/releases' },
      { label: 'Source and docs', href: CURVE_BENCH },
    ],
  },
];
