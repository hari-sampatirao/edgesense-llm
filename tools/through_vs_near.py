"""'Walking through the line' vs 'walking near it': block features, a simple baseline, and LLM variants.

Each 'cross' / 'near' phase of a through_vs_near session is one block; its middle part
(start + --skip .. end - --tail) is summarised. RSSI levels are relative to the same session's idle
median (the live system can learn that level the same way).

Usage (on the edge server, from ~/edgesense):
    python3 through_vs_near.py features sessions/<id> [...]                    # per-block feature table
    python3 through_vs_near.py baseline --train sessions/<dev> --eval sessions/<test1> sessions/<test2>
    python3 through_vs_near.py llm --variant plain|physics|fewshot [--examples sessions/<dev>] --eval ...
"""
import argparse
import argparse as _argparse
import json
import os
import time
import urllib.error

import numpy as np

from llm_policy import ask_claude, ask_gemini, ask_llm, env_key, wait_until_idle
from replay_eval import load_session, replay

TX_MAC = "EC:94:CB:44:77:18"
TASK_LABELS = ("cross", "near")


def session_blocks(path, skip=3.0, tail=1.0):
    """Returns (session name, list of block dicts) with per-second series and summary features."""
    frames, phases = load_session(path)
    name = os.path.basename(os.path.normpath(path))
    cfg = _argparse.Namespace(pause_ratio=1.5, clear_ratio=1.3, clear_hold=1.0, guard=skip, llm=False)
    ticks, _ = replay(frames, phases, cfg, name)
    tick_t = np.array([tk["t"] for tk in ticks])
    tick_ratio = np.array([tk["ratio"] for tk in ticks])

    rssi_t, rssi_v = [], []
    for t, line in frames:
        f = line.split(",", 4)
        if f[2] == TX_MAC:
            rssi_t.append(t)
            rssi_v.append(int(f[3]))
    rssi_t, rssi_v = np.array(rssi_t), np.array(rssi_v, dtype=float)
    idle_mask = np.zeros(len(rssi_t), bool)
    for start, end, label in phases:
        if label == "idle":
            idle_mask |= (rssi_t >= start + skip) & (rssi_t < end)
    idle_med = float(np.median(rssi_v[idle_mask]))

    blocks = []
    for start, end, label in phases:
        if label not in TASK_LABELS:
            continue
        a, b = start + skip, end - tail
        r = rssi_v[(rssi_t >= a) & (rssi_t < b)] - idle_med  # dB relative to idle
        q = tick_ratio[(tick_t >= a) & (tick_t < b)]
        seconds = np.arange(a, b, 1.0)
        rssi_min_per_s = [float(np.min(rssi_v[(rssi_t >= s) & (rssi_t < s + 1)] - idle_med))
                          if np.any((rssi_t >= s) & (rssi_t < s + 1)) else 0.0 for s in seconds]
        ratio_max_per_s = [float(np.max(tick_ratio[(tick_t >= s) & (tick_t < s + 1)]))
                           if np.any((tick_t >= s) & (tick_t < s + 1)) else 1.0 for s in seconds]
        # dip events: excursions below -4 dB that recover above -2 dB (hysteresis)
        events, inside = 0, False
        for x in r:
            if not inside and x <= -4:
                events, inside = events + 1, True
            elif inside and x > -2:
                inside = False
        blocks.append({
            "session": name, "label": label, "start": start,
            "ratio_mean": float(np.mean(q)) if len(q) else 1.0,
            "ratio_max": float(np.max(q)) if len(q) else 1.0,
            "rssi_std": float(np.std(r)) if len(r) else 0.0,
            "rssi_dip": float(-np.min(r)) if len(r) else 0.0,
            "dip_events": events,
            "below3_frac": float(np.mean(r <= -3)) if len(r) else 0.0,
            "ratio_max_per_s": ratio_max_per_s,
            "rssi_min_per_s": rssi_min_per_s,
        })
    return name, blocks


FEATURES = ("ratio_mean", "ratio_max", "rssi_std", "rssi_dip", "dip_events", "below3_frac")


def cmd_features(args):
    for path in args.sessions:
        name, blocks = session_blocks(path, args.skip, args.tail)
        print(f"{name}:")
        print("   label  " + "  ".join(f"{f:>11s}" for f in FEATURES))
        for blk in sorted(blocks, key=lambda b: (b["label"], b["start"])):
            print(f"   {blk['label']:5s}  " + "  ".join(f"{blk[f]:11.2f}" for f in FEATURES))
        for label in TASK_LABELS:
            sel = [b for b in blocks if b["label"] == label]
            print(f"   {label:5s} mean " + "  ".join(f"{np.mean([b[f] for b in sel]):11.2f}" for f in FEATURES))


def report(name, blocks, preds):
    """Print accuracy and per-class recall for predictions ('cross'/'near') aligned with blocks."""
    correct = sum(p == b["label"] for b, p in zip(blocks, preds))
    rec = {lab: (sum(p == lab for b, p in zip(blocks, preds) if b["label"] == lab),
                 sum(b["label"] == lab for b in blocks)) for lab in TASK_LABELS}
    print(f"  {name:28s} accuracy {correct}/{len(blocks)} = {100 * correct / max(1, len(blocks)):5.1f}%   "
          f"through recall {rec['cross'][0]}/{rec['cross'][1]}   nearby recall {rec['near'][0]}/{rec['near'][1]}")
    return correct


def load_blocks(paths, args):
    out = []
    for path in paths:
        out += session_blocks(path, args.skip, args.tail)[1]
    return out


def cmd_baseline(args):
    """Single-feature rule 'through if feature >= cut-off', feature and cut-off chosen on --train only."""
    train, test = load_blocks(args.train, args), load_blocks(args.eval, args)
    best = None
    for feat in FEATURES:
        values = sorted({b[feat] for b in train})
        cuts = [(lo + hi) / 2 for lo, hi in zip(values, values[1:])] or values
        for cut in cuts:
            acc = sum((b[feat] >= cut) == (b["label"] == "cross") for b in train)
            # tie-break: prefer the cut-off farthest from the nearest training value (larger margin)
            margin = min(abs(b[feat] - cut) for b in train)
            if best is None or (acc, margin) > (best[0], best[1]):
                best = (acc, margin, feat, cut)
    acc, _, feat, cut = best
    print(f"Rule chosen on train: 'through' if {feat} >= {cut:.2f}  (train accuracy {acc}/{len(train)})")
    report(f"rule {feat}>={cut:.2f}", test, ["cross" if b[feat] >= cut else "near" for b in test])


SYSTEM_PLAIN = (
    "You analyse Wi-Fi sensing data from two fixed antennas, a transmitter and a receiver about 6 ft apart "
    "and 2 ft above the floor. For a few seconds a person was walking close to them. Decide whether the "
    "person walked THROUGH the straight line between the two antennas (crossing it, possibly several times) "
    "or only walked NEARBY without ever crossing it. Reply only with the JSON object."
)
PHYSICS_HINT = (
    " Physics: when a body crosses the direct line between transmitter and receiver it blocks the "
    "line-of-sight path, which causes short, deep drops in received signal strength (several dB, often 6 dB "
    "or more) each time the line is crossed. Walking nearby only changes reflections, which causes smaller "
    "fluctuations without deep drops."
)


def describe_block(b):
    rssi = ", ".join(f"{v:+.0f}" for v in b["rssi_min_per_s"])
    ratio = ", ".join(f"{v:.1f}" for v in b["ratio_max_per_s"])
    return (f"Observation of {len(b['rssi_min_per_s'])} seconds. Received signal strength relative to the "
            f"empty room, lowest value in each second (dB): {rssi}. CSI motion level relative to the empty "
            f"room, highest value in each second (1.0 = no motion): {ratio}. Summary: deepest drop "
            f"{-b['rssi_dip']:+.0f} dB; separate drops below -4 dB: {b['dip_events']}; share of time below "
            f"-3 dB: {100 * b['below3_frac']:.0f}%.")


ANSWER = {"cross": "THROUGH", "near": "NEARBY"}


def cmd_llm(args):
    test = load_blocks(args.eval, args)
    system = SYSTEM_PLAIN + (PHYSICS_HINT if args.variant == "physics" else "")
    if args.variant == "fewshot":
        examples = load_blocks(args.examples, args)
        system += " Here are labelled examples from the same setup:\n" + "\n".join(
            f"- {describe_block(b)} Answer: {ANSWER[b['label']]}" for b in examples)
    preds, latencies, waited = [], [], 0.0
    tokens = {"input": 0, "output": 0}
    errors = 0
    if args.limit:
        test = test[:args.limit]
    log = open(args.log, "w") if args.log else None
    key = env_key("GEMINI_API_KEY") if args.provider == "gemini" else None
    for b in test:
        try:
            if args.provider == "gemini":
                for attempt in range(6):  # free tier: back off on 429 (rate limit) or 503 (overloaded), then retry
                    try:
                        answer, ms = ask_gemini(args.llm_model, describe_block(b), system, ("THROUGH", "NEARBY"), key)
                        break
                    except urllib.error.HTTPError as e:
                        if e.code not in (429, 503) or attempt == 5:
                            raise
                        time.sleep(15 * (attempt + 1))
                reason = ""
                time.sleep(args.pace)
            elif args.provider == "anthropic":
                answer, reason, ms, usage = ask_claude(args.llm_model, describe_block(b), system,
                                                       ("THROUGH", "NEARBY"), with_reason=True, effort=args.effort)
                tokens["input"] += usage.input_tokens
                tokens["output"] += usage.output_tokens
            else:
                waited += wait_until_idle(args.metrics_url)
                answer, reason, ms = ask_llm(args.llm_url, args.llm_model, describe_block(b), with_reason=True,
                                             timeout=args.llm_timeout, system=system, actions=("THROUGH", "NEARBY"))
            latencies.append(ms)
        except Exception as e:
            answer, reason = "NEARBY", f"LLM error: {e}"
            errors += 1
        pred = "cross" if answer == "THROUGH" else "near"
        preds.append(pred)
        if log:
            log.write(json.dumps({"session": b["session"], "start": b["start"], "label": b["label"],
                                  "pred": pred, "reason": reason, "prompt": describe_block(b)}) + "\n")
    if log:
        log.close()
    report(f"LLM {args.variant}", test, preds)
    if latencies:
        lat = sorted(latencies)
        print(f"  LLM latency p50 {lat[len(lat) // 2]:.0f} ms, max {lat[-1]:.0f} ms; "
              f"waited for the shared server {waited:.1f} s in total")
    print(f"  errors/refusals: {errors}")
    if args.provider == "anthropic":
        print(f"  tokens: input {tokens['input']}, output {tokens['output']} (output includes thinking)")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_feat = sub.add_parser("features")
    p_feat.add_argument("sessions", nargs="+")
    p_base = sub.add_parser("baseline")
    p_base.add_argument("--train", nargs="+", required=True)
    p_base.add_argument("--eval", nargs="+", required=True)
    p_llm = sub.add_parser("llm")
    p_llm.add_argument("--variant", choices=("plain", "physics", "fewshot"), required=True)
    p_llm.add_argument("--examples", nargs="+", default=[], help="labelled sessions for the fewshot variant")
    p_llm.add_argument("--eval", nargs="+", required=True)
    p_llm.add_argument("--llm-url", default="http://127.0.0.1:8100/v1/chat/completions")
    p_llm.add_argument("--llm-model", default="Qwen/Qwen2.5-7B-Instruct")
    p_llm.add_argument("--llm-timeout", type=float, default=20.0)
    p_llm.add_argument("--metrics-url", default="http://127.0.0.1:8100/metrics")
    p_llm.add_argument("--log", help="write one JSON line per block (prediction, reason, prompt)")
    p_llm.add_argument("--provider", choices=("vllm", "anthropic", "gemini"), default="vllm",
                       help="vllm: OpenAI-compatible --llm-url; anthropic: Claude Messages API (key from ANTHROPIC_API_KEY); "
                            "gemini: Gemini native API (key from GEMINI_API_KEY)")
    p_llm.add_argument("--effort", choices=("low", "medium", "high", "xhigh", "max"), default="medium",
                       help="Claude effort level (anthropic provider only; thinking is adaptive)")
    p_llm.add_argument("--pace", type=float, default=4.0, help="seconds between hosted requests (gemini only)")
    p_llm.add_argument("--limit", type=int, default=0, help="only the first N evaluation blocks (smoke test)")
    for sp in (p_feat, p_base, p_llm):
        sp.add_argument("--skip", type=float, default=3.0)
        sp.add_argument("--tail", type=float, default=1.0)
    args = ap.parse_args()
    if args.cmd == "llm" and args.variant == "fewshot" and not args.examples:
        ap.error("--variant fewshot needs --examples")
    {"features": cmd_features, "baseline": cmd_baseline, "llm": cmd_llm}[args.cmd](args)


if __name__ == "__main__":
    main()
