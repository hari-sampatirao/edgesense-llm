"""Summarise live trials recorded by live_trial.py (run on the edge server: python3 trial_eval.py trials/).

Per trial, from the MARK rows in csi.csv and the per-reading range.csv (edge policy state + motor state):
  go_clear   share of time the policy said GO while no person was near (higher = more progress)
  go_person  share of time the policy said GO while the person was near, from 1 s after their beep until the
             low beep (lower = safer)
  react_s    seconds from the person beep until the policy first stopped the car (PAUSE/STOP)
The first `--skip` seconds (start-up / stop-and-sense calibration) are excluded for every policy.
"""
import argparse
import csv
import json
import os
from collections import defaultdict

import numpy as np


def trial(path, skip):
    marks = {}
    with open(os.path.join(path, "csi.csv")) as f:
        for line in f:
            p = line.split(",", 3)
            if len(p) == 4 and p[1] == "MARK":
                marks.setdefault(p[3].strip(), float(p[0]))
    rows = list(csv.DictReader(open(os.path.join(path, "range.csv"))))
    t = np.array([float(r["time"]) for r in rows])
    go = np.array([r["edge_state"] == "GO" for r in rows])
    cm = np.array([float(r["cm"]) for r in rows])
    t0, t_end = marks.get("start", t[0]), marks.get("end", t[-1])
    valid = (t >= t0 + skip) & (t <= t_end)
    res = {"trial": os.path.basename(path), "min_cm": float(cm[(cm > 0) & valid].min()) if ((cm > 0) & valid).any() else None}
    if "person" in marks:
        tp, tc = marks["person"], marks.get("clear", marks["person"] + 8)
        near = (t >= tp + 1.0) & (t <= tc)
        clear = valid & ~((t >= tp) & (t <= tc + 2.0))
        res["go_person"] = float(go[near].mean()) if near.any() else None
        after = (t >= tp) & ~go
        res["react_s"] = float(t[after][0] - tp) if after.any() else None
    else:
        clear = valid
    res["go_clear"] = float(go[clear].mean()) if clear.any() else None
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--skip", type=float, default=9.0)
    ap.add_argument("--out")
    args = ap.parse_args()
    groups = defaultdict(list)
    for d in sorted(os.listdir(args.root)):
        path = os.path.join(args.root, d)
        if not os.path.exists(os.path.join(path, "range.csv")):
            continue
        parts = d.split("_")          # <date>_<time>_<policy>_<condition>_<run>
        policy, cond = parts[2], parts[3]
        r = trial(path, args.skip)
        groups[(policy, cond)].append(r)
        print(f"{d:45s} go_clear {r['go_clear'] if r['go_clear'] is None else round(r['go_clear'], 2)}  "
              f"go_person {r.get('go_person', '-') if r.get('go_person') is None else round(r['go_person'], 2)}  "
              f"react {r.get('react_s', '-') if r.get('react_s') is None else round(r['react_s'], 1)} s  "
              f"min {r['min_cm']} cm")
    print("\npolicy     condition  n   GO when clear   GO while person near   reaction (median s)")
    summary = {}
    for (policy, cond), rs in sorted(groups.items()):
        gc = [r["go_clear"] for r in rs if r["go_clear"] is not None]
        gp = [r["go_person"] for r in rs if r.get("go_person") is not None]
        rt = [r["react_s"] for r in rs if r.get("react_s") is not None]
        summary[f"{policy}/{cond}"] = {"n": len(rs), "go_clear_mean": float(np.mean(gc)) if gc else None,
                                       "go_person_mean": float(np.mean(gp)) if gp else None,
                                       "react_median_s": float(np.median(rt)) if rt else None, "trials": rs}
        print(f"{policy:10s} {cond:9s} {len(rs):2d}   {np.mean(gc) * 100 if gc else float('nan'):6.1f} %      "
              f"{np.mean(gp) * 100 if gp else float('nan'):6.1f} %              "
              f"{np.median(rt) if rt else float('nan'):5.1f}")
    if args.out:
        json.dump(summary, open(args.out, "w"), indent=2)


if __name__ == "__main__":
    main()
