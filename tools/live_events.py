"""Event-level metrics for live trials (tools/live_trial.py), as used for the paper's Section 5.5.

    python3 live_events.py <trials_dir> [--out events.json]

Per trial (times relative to the 'start' MARK):
  t_wall          first ultrasonic reading below 50 cm (car reached the wall)
  stopsense:
    empty         false_alarms / checks: sensing stops that said 'person' / all sensing stops
    person        detected: a 'person' check from 0.5 s after the high beep to 1 s after the low beep;
                  false_outside / checks_outside: 'person' checks before the high beep or > 6 s after the low beep
  threshold:
    person        detected (PAUSE between the beeps), reaction (s from high beep to first PAUSE),
                  paused_before (a PAUSE after the 9 s start-up and before the high beep)
    empty         false_pauses: transitions into PAUSE after the 9 s start-up
"""
import argparse
import csv
import json
import os


def trial_events(p, name):
    _, _, pol, cond, _run = name.split("_")
    marks = {}
    for line in open(os.path.join(p, "csi.csv")):
        q = line.split(",", 3)
        if len(q) == 4 and q[1] == "MARK":
            marks.setdefault(q[3].strip(), float(q[0]))
    t0 = marks["start"]
    rng = list(csv.DictReader(open(os.path.join(p, "range.csv"))))
    wall = next((float(r["time"]) - t0 for r in rng if 0 <= float(r["cm"]) < 50 and float(r["time"]) > t0), None)
    st = [(float(r["time"]) - t0, r["edge_state"]) for r in rng]
    res = {"trial": name, "policy": pol, "cond": cond, "t_wall": wall}
    if pol == "stopsense":
        ev = [(float(r["time"]) - t0, r["row"]) for r in csv.DictReader(open(os.path.join(p, "dec.csv")))
              if r["row"] in ("person", "clear")]
        if cond == "person":
            tp, tc = marks["person"] - t0, marks["clear"] - t0
            during = [k for t, k in ev if tp + 0.5 <= t <= tc + 1.0]
            outside = [k for t, k in ev if t < tp or t > tc + 6.0]
            res.update(detected=("person" in during), checks_near=len(during),
                       false_outside=sum(k == "person" for k in outside), checks_outside=len(outside))
        else:
            res.update(false_alarms=sum(k == "person" for _, k in ev), checks=len(ev))
    else:
        if cond == "person":
            tp, tc = marks["person"] - t0, marks["clear"] - t0
            paused_before = any(s == "PAUSE" for t, s in st if 9 <= t < tp)
            first = next((t - tp for t, s in st if t >= tp and s == "PAUSE"), None)
            res.update(detected=any(s == "PAUSE" for t, s in st if tp <= t <= tc + 1), reaction=first,
                       paused_before=paused_before)
        else:
            res.update(false_pauses=sum(1 for (a, s1), (b, s2) in zip(st, st[1:])
                                        if s1 != "PAUSE" and s2 == "PAUSE" and b >= 9))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out")
    args = ap.parse_args()
    rows = []
    for d in sorted(os.listdir(args.root)):
        p = os.path.join(args.root, d)
        if os.path.exists(os.path.join(p, "range.csv")):
            rows.append(trial_events(p, d))
    for r in rows:
        print(r)
    if args.out:
        json.dump(rows, open(args.out, "w"), indent=1)


if __name__ == "__main__":
    main()
