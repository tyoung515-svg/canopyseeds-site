"""Measure Qwen3.5-9B KV sensitivity with the patched llama-perplexity runner."""

import argparse
import csv
import json
import os
import re
import subprocess
from pathlib import Path


LAYERS = tuple(range(3, 32, 4))
FORMATS = {"f16": 64, "q8_0": 34, "q4_0": 18}  # bytes per 32 elements
TARGETS = [(layer, side) for layer in LAYERS for side in range(2)]
BASELINE = ("f16",) * len(TARGETS)
GATES = {
    "mean_kld_max": 0.01,
    "p99_kld_max": 0.15,
    "delta_nll_max": 0.01,
    "top1_pct_min": 95.0,
}
PATTERNS = {
    "mean_kld": r"Mean\s+KLD:\s+([-\d.]+)",
    "p99_kld": r"99\.0%\s+KLD:\s+([-\d.]+)",
    "delta_nll": r"Mean ln\(PPL\(Q\)/PPL\(base\)\)\s+:\s+([-\d.]+)",
    "top1_pct": r"Same top p:\s+([\d.]+)",
}


def recipe_arg(formats):
    return ",".join(
        f"{layer}:{key}:{value}"
        for layer, key, value in zip(LAYERS, formats[::2], formats[1::2])
        if (key, value) != ("f16", "f16")
    )


def footprint(formats):
    block_bytes = {**FORMATS, "iq4_nl": 18, "q6_K": 210 / 8, "q2_K": 84 / 8}
    return sum(block_bytes[fmt] for fmt in formats) / (64 * len(TARGETS))


def passes(result):
    return (
        result["mean_kld"] <= GATES["mean_kld_max"]
        and result["p99_kld"] <= GATES["p99_kld_max"]
        and result["delta_nll"] <= GATES["delta_nll_max"]
        and result["top1_pct"] >= GATES["top1_pct_min"]
    )


def run(args, corpus, label, context, chunks, case, formats=None, *, reference=None, native=False):
    if reference is None:
        reference = args.out / f"{label}-f16.kld"
    log = args.out / f"{label}-{case}.log"
    key, value = "f16", "f16"
    if native:
        if formats is None or len(formats) != len(TARGETS) or len(set(zip(formats[::2], formats[1::2]))) != 1:
            raise ValueError("Native cache flags require one consistent pair of formats")
        key, value = formats[:2]
    command = [
        str(args.exe), "-m", str(args.model), "-f", str(corpus),
        "-c", str(context), "--chunks", str(chunks), "-b", "512", "-ub", "512",
        "-ngl", "99", "-fa", "on", "-fit", "off", "-ctk", key, "-ctv", value,
        "--verbosity", "4", "--kl-divergence-base", str(reference),
    ]
    env = os.environ.copy()
    env.pop("LLAMA_ATTN_ROT_DISABLE", None)
    env.pop("LLAMA_KV_LAYER_TYPES", None)
    if formats is not None:
        command.append("--kl-divergence")
        override = recipe_arg(formats)
        if override and not native:
            env["LLAMA_KV_LAYER_TYPES"] = override
    with log.open("wb") as stream:
        subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=300)
    output = log.read_text(encoding="utf-8", errors="replace")
    if "CUDA0" not in output or "Flash Attention was auto, set to disabled" in output:
        raise RuntimeError(f"CUDA with Flash Attention was not confirmed in {log}")
    if formats is None:
        if not reference.exists() or reference.stat().st_size < 10_000_000 or "Final estimate" not in output:
            raise RuntimeError(f"Incomplete reference in {log}")
        return None

    actual = re.findall(r"layer (\d+) KV override: (\w+)/(\w+)", output)
    expected = [] if native else [tuple(entry.split(":")) for entry in recipe_arg(formats).split(",") if entry]
    if actual != expected:
        raise RuntimeError(f"Cache overrides differ in {log}. Expected {expected}, saw {actual}")
    if native and (f"K ({key}):" not in output or f"V ({value}):" not in output):
        raise RuntimeError(f"Native cache formats were not confirmed in {log}")
    measurements = {}
    for metric, pattern in PATTERNS.items():
        match = re.search(pattern, output)
        if match is None:
            raise RuntimeError(f"Missing {metric} in {log}")
        measurements[metric] = float(match[1])
    return {
        "recipe": recipe_arg(formats),
        "kv_payload_fraction": footprint(formats),
        **measurements,
        "passes_pilot_gates": passes(measurements),
    }


def candidates(single):
    # Minimize summed isolated KL at each exact byte cost. Measure assembled mixes afterward.
    frontier = {0: (0.0, ())}
    for target_index, _ in enumerate(TARGETS):
        next_frontier = {}
        for used_bytes, (score, formats) in frontier.items():
            for fmt, size in FORMATS.items():
                proposal_cost = used_bytes + size
                proposal_score = score + max(0.0, single.get((target_index, fmt), 0.0))
                if proposal_cost not in next_frontier or proposal_score < next_frontier[proposal_cost][0]:
                    next_frontier[proposal_cost] = (proposal_score, (*formats, fmt))
        frontier = next_frontier

    for budget in (0.67, 0.60, 0.53125, 0.48, 0.42, 0.36):
        limit = 64 * len(TARGETS) * budget
        _, formats = min(entry for cost, entry in frontier.items() if cost <= limit)
        yield f"mixed-{int(budget * 1000):03d}", formats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("exe", "model", "calibration", "holdout", "out"):
        parser.add_argument(f"--{name}", type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    results = {}
    all_formats = {}
    single = {}
    if not (args.out / "calibration-f16.kld").exists():
        run(args, args.calibration, "calibration", 2048, 2, "reference")

    def measure(case, formats, *, heldout=False):
        label, corpus, context = (
            ("holdout", args.holdout, 8192) if heldout else ("calibration", args.calibration, 2048)
        )
        print(f"{label} {case}", flush=True)
        result = run(args, corpus, label, context, 2, case, formats)
        results[f"{label}/{case}"] = result
        (args.out / "measurements.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        return result

    for name, k, v in [
        ("fp16-repeat", "f16", "f16"), ("uniform-8-8", "q8_0", "q8_0"),
        ("uniform-4-4", "q4_0", "q4_0"), ("uniform-8-4", "q8_0", "q4_0"),
        ("uniform-4-8", "q4_0", "q8_0"),
    ]:
        all_formats[name] = (k, v) * len(LAYERS)
        measure(name, all_formats[name])

    map_rows = []
    for index, (layer, side) in enumerate(TARGETS):
        tensor = "KV"[side]
        for fmt in ("q8_0", "q4_0"):
            formats = list(BASELINE)
            formats[index] = fmt
            result = measure(f"layer-{layer:02d}-{tensor.lower()}-{fmt}", formats)
            single[index, fmt] = result["mean_kld"]
            map_rows.append({"layer": layer, "tensor": tensor, "format": fmt, **result})
    with (args.out / "sensitivity.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=map_rows[0])
        writer.writeheader()
        writer.writerows(map_rows)

    mixed = dict(candidates(single))
    for name, formats in mixed.items():
        measure(name, formats)
    all_formats.update(mixed)
    selected = min(
        (name for name in mixed if results[f"calibration/{name}"]["passes_pilot_gates"]),
        key=lambda name: footprint(mixed[name]),
        default=min(mixed, key=lambda name: results[f"calibration/{name}"]["mean_kld"]),
    )
    (args.out / "selection.json").write_text(
        json.dumps({"selected_on_calibration": selected, "pilot_gates": GATES}, indent=2) + "\n", encoding="utf-8"
    )
    run(args, args.holdout, "holdout", 8192, 2, "reference")
    for name in ("fp16-repeat", "uniform-8-8", "uniform-8-4", "uniform-4-8", "uniform-4-4", selected):
        measure(name, all_formats[name], heldout=True)
    print(f"Completed. Selected mix: {selected}", flush=True)


if __name__ == "__main__":
    main()
