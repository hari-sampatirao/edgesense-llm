"""Edge GPU power while idle vs while the LLM policy makes live-rate decisions (run on the edge server).

    python3 edge_power.py --idle 120 --load 180 --out power.json

Reads GPU power from nvidia-smi every 0.5 s (driver-reported GPU power, not wall power) and the vLLM server's
request counters from /metrics (read-only). Load phase: one decision per second with the live 7B prompt, as in
the trials. Samples are dropped when another client is using the shared vLLM server (idle phase: any request
running or waiting; load phase: more than our one).
"""
import argparse
import json
import random
import statistics
import subprocess
import threading
import time
import urllib.request

from llm_policy import LLM_SYSTEM, ask_llm, describe


def vllm_busy(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            text = r.read().decode("utf-8", "ignore")
    except Exception:
        return None
    busy = 0.0
    for line in text.splitlines():
        if line.startswith(("vllm:num_requests_running{", "vllm:num_requests_waiting{")):
            busy += float(line.rsplit(" ", 1)[-1])
    return busy


def fake_features():
    """A realistic motion summary (same fields and length as the live prompt)."""
    hist = [round(random.uniform(0.8, 4.0), 1) for _ in range(10)]
    return {"ratio_hist": hist, "ratio": hist[-1], "peak_10s": max(hist),
            "since_calm": random.randint(0, 12), "fps": random.randint(85, 100)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idle", type=float, default=120)
    ap.add_argument("--load", type=float, default=180)
    ap.add_argument("--url", default="http://127.0.0.1:8100/v1/chat/completions")
    ap.add_argument("--metrics", default="http://127.0.0.1:8100/metrics")
    ap.add_argument("--model", default="Qwen/Qwen2.5-7B-Instruct")
    ap.add_argument("--out", default="power.json")
    args = ap.parse_args()

    samples = []  # (t, watts, phase, vllm_busy)
    phase = ["idle"]
    stop = threading.Event()
    smi = subprocess.Popen(["nvidia-smi", "--query-gpu=power.draw", "--format=csv,noheader,nounits", "-lms", "500"],
                           stdout=subprocess.PIPE, text=True)

    def reader():
        for line in smi.stdout:
            if stop.is_set():
                break
            try:
                w = float(line.strip())
            except ValueError:
                continue
            samples.append((time.time(), w, phase[0], vllm_busy(args.metrics)))
    threading.Thread(target=reader, daemon=True).start()

    print(f"idle {args.idle:.0f} s ...", flush=True)
    time.sleep(args.idle)
    phase[0] = "load"
    print(f"load {args.load:.0f} s (1 decision/s) ...", flush=True)
    lat, errors, end = [], 0, time.time() + args.load
    while time.time() < end:
        t0 = time.time()
        try:
            _, _, ms = ask_llm(args.url, args.model, describe(fake_features(), None), timeout=5.0)
            lat.append(ms)
        except Exception:
            errors += 1
        time.sleep(max(0.0, 1.0 - (time.time() - t0)))
    stop.set()
    smi.terminate()

    def clean(ph):
        lim = 0 if ph == "idle" else 1
        return [w for _, w, p, b in samples if p == ph and b is not None and b <= lim]
    idle, load = clean("idle"), clean("load")
    res = {
        "idle_w_mean": statistics.mean(idle), "idle_w_median": statistics.median(idle), "idle_n": len(idle),
        "load_w_mean": statistics.mean(load), "load_w_median": statistics.median(load), "load_n": len(load),
        "dropped": len(samples) - len(idle) - len(load),
        "decisions": len(lat), "errors": errors,
        "latency_ms_p50": statistics.median(lat) if lat else None,
        "decisions_per_s": len(lat) / args.load,
    }
    res["extra_w"] = res["load_w_mean"] - res["idle_w_mean"]
    res["extra_j_per_decision"] = res["extra_w"] / res["decisions_per_s"] if lat else None
    res["samples"] = samples
    json.dump(res, open(args.out, "w"), indent=1)
    print({k: (round(v, 2) if isinstance(v, float) else v) for k, v in res.items() if k != "samples"})


if __name__ == "__main__":
    main()
