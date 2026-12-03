"""Compare greedy output and draft acceptance with a fixed main-model KV recipe."""

import argparse
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


def request(base, route, payload=None, timeout=120):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    with urllib.request.urlopen(urllib.request.Request(base + route, body, headers), timeout=timeout) as resp:
        return json.load(resp)


def run_case(args, label, recipe, speculation, prompts, *, main_cache=("f16", "f16")):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env.pop("LLAMA_ATTN_ROT_DISABLE", None)
    env.pop("LLAMA_KV_LAYER_TYPES", None)
    if recipe:
        env["LLAMA_KV_LAYER_TYPES"] = recipe

    log = args.out / f"mtp-{label}.log"
    command = [
        str(args.exe), "-m", str(args.model), "--host", "127.0.0.1", "--port", str(port),
        "-c", "8192", "-b", "512", "-ub", "512", "-ngl", "99", "-fa", "on", "-fit", "off",
        "--parallel", "1", "--no-ui", "--verbosity", "4", "-ctk", main_cache[0], "-ctv", main_cache[1],
        "--spec-type", speculation,
    ]
    if speculation == "draft-mtp":
        command += ["--spec-draft-n-max", "2", "-ctkd", "f16", "-ctvd", "f16"]
    results = {}
    with log.open("wb") as stream:
        proc = subprocess.Popen(command, env=env, stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 60
            while True:
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"Server failed to become ready. See {log}")
                try:
                    request(base, "/health", timeout=1)
                    break
                except OSError:
                    time.sleep(0.5)

            for name, prompt in prompts.items():
                input_ids = request(base, "/tokenize", {"content": prompt, "add_special": True})["tokens"]
                response = request(base, "/completion", {
                    "prompt": input_ids, "n_predict": 128, "temperature": 0, "seed": 42,
                    "cache_prompt": False, "return_tokens": True, "ignore_eos": True,
                })
                tokens = response["tokens"]
                timing = response["timings"]
                if len(tokens) != 128 or response.get("truncated"):
                    raise RuntimeError(f"Incomplete generation in {label}/{name}")
                if speculation == "draft-mtp" and not timing.get("draft_n", 0):
                    raise RuntimeError(f"No draft tokens in {label}/{name}")
                results[name] = {"input_tokens": len(input_ids), "tokens": tokens, "timing": timing}
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("exe", "model", "holdout", "out"):
        parser.add_argument(f"--{name}", type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    results_file = args.out / "measurements.json"
    measurements = json.loads(results_file.read_text(encoding="utf-8"))
    selection = json.loads((args.out / "selection.json").read_text(encoding="utf-8"))
    selected = selection["selected_on_calibration"]
    candidate = measurements[f"holdout/{selected}"]
    text = args.holdout.read_text(encoding="utf-8")
    prompts = {
        "python": "Continue the Python code without explanation.\n\ndef parse_record(row):\n",
        "prose": text[20_000:29_000],
        "long-prose": text[60_000:86_000],
    }
    output = {"candidate": selected, "recipe": candidate["recipe"], "runs": {}, "greedy_identity": {}}
    for label, recipe in (("fp16", ""), (selected, candidate["recipe"])):
        for spec in ("none", "draft-mtp"):
            case = f"{label}-{spec}"
            print(case, flush=True)
            output["runs"][case] = run_case(args, case, recipe, spec, prompts)
        without = output["runs"][f"{label}-none"]
        with_mtp = output["runs"][f"{label}-draft-mtp"]
        output["greedy_identity"][label] = {
            name: without[name]["tokens"] == with_mtp[name]["tokens"] for name in prompts
        }
    (args.out / "mtp-check.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
