"""Replay recorded CSI sessions through the decision policies and score them against the labels.

A session directory (from tools/record_session.py) holds csi.csv with rows
    <recv_time>,<seq>,<esp_us>,CSI_DATA,...     CSI frames, time = edge server clock
    <recv_time>,MARK,<idx>,<label>              start of labelled phase <idx> ('end' closes the session)

The replay feeds frames into the same MotionScorer/FeatureTracker as the live edge server and makes a
decision every 0.1 s of recorded time. The threshold baseline always runs; with --llm the LLM is called
for real every --llm-interval seconds and each answer only takes effect after its measured latency,
as it would on the robot.

Ground truth: 'idle' -> GO expected; 'cross' / 'near' -> an alert (SLOW or PAUSE) expected;
'still_person' is reported separately (CSI mostly sees motion, not presence).
'settle' / 'return' phases (the person walking to/from their spot) are not scored, and ticks in the
first --guard seconds of each phase are excluded from the per-phase rates (not from detection delays).

Usage (on the edge server, where the LLM runs):
    python3 replay_eval.py sessions/<id> [sessions/<id2> ...]
    python3 replay_eval.py sessions/<id> --llm --no-prev-action --out ticks.csv
"""
import argparse
import collections
import csv
import os

from csi_common import FeatureTracker, MotionScorer, ThresholdPolicy
from llm_policy import PROMPTS, ask_llm, describe, wait_until_idle

MOTION_LABELS = ("cross", "near")
TRANSITION_LABELS = ("settle", "return")  # person moving between spots: not scored


def load_session(path):
    frames, marks = [], {}
    with open(os.path.join(path, "csi.csv")) as f:
        for line in f:
            parts = line.rstrip("\n").split(",", 3)
            if len(parts) < 4:
                continue
            if parts[1] == "MARK":
                idx = int(parts[2])
                marks.setdefault(idx, (float(parts[0]), parts[3]))  # keep the first copy of each mark
            else:
                frames.append((float(parts[0]), parts[3]))
    # A MARK can be lost on Wi-Fi (all its UDP copies dropped). Rebuild it from the protocol log in meta.json:
    # each phase lasts its planned seconds plus ~0.5 s of beep/marking overhead before the next mark.
    meta_path = os.path.join(path, "meta.json")
    if marks and os.path.exists(meta_path):
        import json
        with open(meta_path, encoding="utf-8-sig") as mf:
            logged = {p["idx"]: p for p in json.load(mf).get("phases", [])}
        for idx in range(min(marks), max(marks)):
            if idx not in marks and idx - 1 in marks and idx - 1 in logged and idx in logged:
                marks[idx] = (marks[idx - 1][0] + logged[idx - 1]["seconds"] + 0.5, logged[idx]["label"])
                print(f"  note: {os.path.basename(os.path.normpath(path))} mark {idx} ({marks[idx][1]}) was lost; "
                      f"rebuilt from the protocol timing")
    phases = []
    ordered = [marks[i] for i in sorted(marks)]
    for (start, label), nxt in zip(ordered, ordered[1:] + [None]):
        if label == "end":
            break
        end = nxt[0] if nxt else (frames[-1][0] if frames else start)
        phases.append((start, end, label))
    # Start the replay 1 s before the first scored phase, so the idle level is learned from a real idle
    # phase rather than from the person walking to their spot during 'settle'.
    first = next((p for p in phases if p[2] not in TRANSITION_LABELS), None)
    if first:
        frames = [fr for fr in frames if fr[0] >= first[0] - 1.0]
    return frames, phases


def replay(frames, phases, args, session):
    """Returns (ticks, llm_calls). Each tick: dict(t, label, phase_start, guard, ratio, threshold, llm)."""
    scorer = MotionScorer()
    tracker = FeatureTracker(clear_ratio=args.clear_ratio)
    threshold = ThresholdPolicy(args.pause_ratio, args.clear_ratio, args.clear_hold)
    llm_action, pending, next_llm_t, llm_calls = "GO", [], None, []
    ticks, i = [], 0
    t, end_t = frames[0][0], phases[-1][1]
    while t <= end_t:
        while i < len(frames) and frames[i][0] <= t:
            scorer.add(frames[i][0], frames[i][1])
            i += 1
        s = scorer.score(t)
        features = tracker.update(t, s)
        phase = next(((a, b, lab) for a, b, lab in phases if a <= t < b), None)
        if features:
            threshold.update(t, features["ratio"])
            if args.llm:
                while pending and pending[0][0] <= t:  # answers take effect after their latency
                    llm_action = pending.pop(0)[1]
                if next_llm_t is None or t >= next_llm_t:
                    variant = PROMPTS[args.prompt]
                    prompt = describe(features, None if args.no_prev_action else llm_action, variant["history"])
                    # Shared server: wait while its other users have requests in flight (also keeps the
                    # measured latency free of their load). Replay time is simulated, so waiting is harmless.
                    waited = 0.0 if args.no_yield else wait_until_idle(args.metrics_url)
                    try:
                        action, reason, ms = ask_llm(args.llm_url, args.llm_model, prompt, args.llm_reason,
                                                     args.llm_timeout, variant["system"], variant["actions"])
                    except Exception as e:
                        action, reason, ms = "PAUSE", f"LLM error: {e}", args.llm_timeout * 1000
                    pending.append((t + ms / 1000, action))
                    next_llm_t = t + max(args.llm_interval, ms / 1000)
                    llm_calls.append({"session": session, "t": t, "label": phase[2] if phase else "",
                                      "action": action, "ms": ms, "waited_s": waited, "reason": reason,
                                      "prompt": prompt})
            if phase:
                ticks.append({"session": session, "t": t, "label": phase[2], "phase_start": phase[0],
                              "guard": t - phase[0] < args.guard, "ratio": features["ratio"],
                              "threshold": threshold.state, "llm": llm_action if args.llm else ""})
        t += 0.1
    return ticks, llm_calls


def summarize(ticks, policies):
    labels = sorted({tk["label"] for tk in ticks} - set(TRANSITION_LABELS), key=lambda x: (x != "idle", x))
    print("\nPer-phase decisions (excluding guard ticks):")
    header = f"  {'label':13s} {'ticks':>6s}"
    for p in policies:
        header += f" | {p + ' GO/SLOW/PAUSE %':>26s}"
    print(header)
    for label in labels:
        rows = [tk for tk in ticks if tk["label"] == label and not tk["guard"]]
        line = f"  {label:13s} {len(rows):6d}"
        for p in policies:
            c = collections.Counter(tk[p] for tk in rows)
            n = max(1, len(rows))
            line += f" | {100 * c['GO'] / n:8.1f} {100 * c['SLOW'] / n:8.1f} {100 * c['PAUSE'] / n:8.1f}"
        print(line)

    print("\nHeadline metrics:")
    for p in policies:
        m = compute_metrics(ticks, p)
        med = f"{m['delay_median']:.1f} s" if m["delays"] else "n/a"
        print(f"  {p:9s}  idle false-alarm {m['false_alarm']:5.1f}%   motion detected {m['detect']:5.1f}% of ticks"
              f" (PAUSE {m['pause_detect']:5.1f}%)   detection delay median {med} ({len(m['delays'])} phases, "
              f"{m['missed']} missed, {m['already_alerting']} already alerting at start)")


def compute_metrics(ticks, p):
    """Headline metrics for policy column `p`.

    Detection delay counts only motion phases the policy entered in GO: a policy that is already alerting
    when the motion starts (e.g. a false alarm left over from idle) would otherwise get a 0 s 'delay'.
    """
    idle = [tk for tk in ticks if tk["label"] == "idle" and not tk["guard"]]
    motion = [tk for tk in ticks if tk["label"] in MOTION_LABELS and not tk["guard"]]
    by_phase = collections.defaultdict(list)
    for tk in ticks:
        if tk["label"] in MOTION_LABELS:
            by_phase[(tk["session"], tk["phase_start"])].append(tk)
    delays, missed, already = [], 0, 0
    for (session, start), rows in by_phase.items():
        before = [tk for tk in ticks if tk["session"] == session and tk["t"] < start]
        if before and before[-1][p] != "GO":
            already += 1
            continue
        hit = next((tk["t"] - start for tk in rows if tk[p] != "GO"), None)
        if hit is None:
            missed += 1
        else:
            delays.append(hit)
    delays.sort()
    return {
        "false_alarm": 100 * sum(tk[p] != "GO" for tk in idle) / max(1, len(idle)),
        "detect": 100 * sum(tk[p] != "GO" for tk in motion) / max(1, len(motion)),
        "pause_detect": 100 * sum(tk[p] == "PAUSE" for tk in motion) / max(1, len(motion)),
        "delays": delays,
        "delay_median": delays[len(delays) // 2] if delays else None,
        "missed": missed,
        "already_alerting": already,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions", nargs="+", help="session directories")
    ap.add_argument("--guard", type=float, default=3.0, help="seconds after each phase start excluded from rates")
    ap.add_argument("--pause-ratio", type=float, default=2.0)
    ap.add_argument("--clear-ratio", type=float, default=1.3)
    ap.add_argument("--clear-hold", type=float, default=2.0)
    ap.add_argument("--llm", action="store_true", help="also replay through the LLM policy")
    ap.add_argument("--llm-url", default="http://127.0.0.1:8100/v1/chat/completions")
    ap.add_argument("--llm-model", default="Qwen/Qwen2.5-7B-Instruct")
    ap.add_argument("--llm-interval", type=float, default=1.0)
    ap.add_argument("--llm-timeout", type=float, default=5.0)
    ap.add_argument("--llm-reason", action="store_true")
    ap.add_argument("--no-prev-action", action="store_true")
    ap.add_argument("--prompt", choices=sorted(PROMPTS), default="v1", help="LLM prompt variant")
    ap.add_argument("--metrics-url", default="http://127.0.0.1:8100/metrics",
                    help="vLLM metrics, used to wait while other users of the server are busy")
    ap.add_argument("--no-yield", action="store_true", help="don't wait for the shared LLM server to be idle")
    ap.add_argument("--out", help="write per-tick CSV here")
    ap.add_argument("--llm-out", help="write per-LLM-call CSV (prompt, action, latency) here")
    args = ap.parse_args()

    all_ticks, all_calls = [], []
    for path in args.sessions:
        frames, phases = load_session(path)
        if not frames or not phases:
            print(f"{path}: no frames or no phase marks - skipped")
            continue
        name = os.path.basename(os.path.normpath(path))
        dur = phases[-1][1] - phases[0][0]
        print(f"{name}: {len(frames)} frames, {len(phases)} phases, {dur:.0f} s"
              + (" - replaying through the LLM (real calls, takes a while) ..." if args.llm else ""))
        ticks, calls = replay(frames, phases, args, name)
        all_ticks += ticks
        all_calls += calls

    policies = ["threshold"] + (["llm"] if args.llm else [])
    summarize(all_ticks, policies)
    if all_calls:
        ms = sorted(c["ms"] for c in all_calls)
        print(f"\nLLM: {len(ms)} calls, latency p50 {ms[len(ms) // 2]:.0f} ms, "
              f"p95 {ms[int(0.95 * (len(ms) - 1))]:.0f} ms, errors {sum(c['reason'].startswith('LLM error') for c in all_calls)}, "
              f"waited for the shared server {sum(c['waited_s'] for c in all_calls):.1f} s in total")
    if args.out:
        with open(args.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(all_ticks[0].keys()))
            w.writeheader()
            w.writerows(all_ticks)
    if args.llm_out and all_calls:
        with open(args.llm_out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(all_calls[0].keys()))
            w.writeheader()
            w.writerows(all_calls)


if __name__ == "__main__":
    main()
