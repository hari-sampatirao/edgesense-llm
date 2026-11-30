"""Sweep the threshold baseline's settings on recorded sessions (no LLM) and print the trade-off.

For each (pause ratio, clear hold) setting: idle false-alarm %, motion detection %, and detection delay,
using the same replay and metrics as tools/replay_eval.py. Use dev sessions only for choosing settings.

Usage:
    python3 threshold_sweep.py sessions/<dev_id> [--ratios 1.3 1.5 2.0] [--holds 1 2 3]
"""
import argparse
import os

from replay_eval import compute_metrics, load_session, replay


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--ratios", type=float, nargs="+", default=[1.3, 1.4, 1.5, 1.7, 2.0, 2.5, 3.0])
    ap.add_argument("--holds", type=float, nargs="+", default=[1.0, 2.0, 3.0])
    ap.add_argument("--clear-ratio", type=float, default=1.3)
    ap.add_argument("--guard", type=float, default=3.0)
    args = ap.parse_args()

    loaded = [(os.path.basename(os.path.normpath(p)), *load_session(p)) for p in args.sessions]
    print(f"{'pause_ratio':>11s} {'clear_hold':>10s} | {'idle FA %':>9s} {'motion %':>8s} | "
          f"{'delay med':>9s} {'missed':>6s} {'already':>7s}")
    for ratio in args.ratios:
        for hold in args.holds:
            cfg = argparse.Namespace(pause_ratio=ratio, clear_ratio=min(args.clear_ratio, ratio), clear_hold=hold,
                                     guard=args.guard, llm=False)
            ticks = []
            for name, frames, phases in loaded:
                ticks += replay(frames, phases, cfg, name)[0]
            m = compute_metrics(ticks, "threshold")
            med = f"{m['delay_median']:.1f} s" if m["delays"] else "n/a"
            print(f"{ratio:11.2f} {hold:10.1f} | {m['false_alarm']:9.1f} {m['detect']:8.1f} | "
                  f"{med:>9s} {m['missed']:6d} {m['already_alerting']:7d}")


if __name__ == "__main__":
    main()
