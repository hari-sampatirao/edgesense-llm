"""Ego-motion study: detecting a person walking near the robot when the CSI receiver itself is moving.

Sessions come from `record_session.py --protocol ego_motion`: phases are labelled '<person>_<car>' with person in
{idle, walk} and car in {stop, move}; the car's real motor state comes from its RANGE reports (drive 0 stop,
1 slow, 2 go, 3 back). Windows of `--win` seconds, every `--step` seconds, are labelled from the phase they lie in
(the first `--guard` seconds of each phase are skipped) and described by:
  amp   - motion score: mean per-subcarrier std of frame-normalised amplitude (as the live edge server)
  rssi  - std of RSSI over the window
Calibration (not scored): each session's FIRST idle_stop and FIRST idle_move phase give a 'stopped' and a 'moving'
idle level per feature; the live system can learn these at start-up (still, then a short calibration shuttle).

Policies (output PAUSE = "person walking near the robot"):
  thr_single   amp / stopped idle level > k            (what the live edge server does today)
  thr_ego      amp / idle level of the CURRENT drive state > k_stop or k_move
  rssi_single  rssi / stopped idle level > k
  rssi_ego     rssi / idle level of the current drive state > k_stop or k_move
  logreg       logistic regression on both ratios + drive state (trained on the --train sessions)
  llm / llm_ego (optional, --llm): Qwen on the edge with a 5 s history, without / with the drive state

Usage (on the edge server, from ~/edgesense):
    python3 ego_eval.py features sessions/<id> [...]
    python3 ego_eval.py eval --train sessions/<dev> [sessions/<train>] --test sessions/<t1> sessions/<t2> [--llm]
"""
import argparse
import json
import math
import os
import time
from collections import Counter

import numpy as np

TX_MAC = "EC:94:CB:44:77:18"   # board T
SCORED = ("idle_stop", "idle_move", "walk_stop", "walk_move")
EXTRA = ("cross_stop",)   # geometry check only


def csi_amps(line):
    raw = line[line.index("[") + 1: line.rindex("]")].split()
    vals = [int(v) for v in raw]
    amps = [math.hypot(vals[i], vals[i + 1]) for i in range(4, len(vals) - 1, 2) if vals[i] or vals[i + 1]]
    m = sum(amps) / len(amps) if amps else 0
    return [a / m for a in amps] if m else []


def load(path):
    """Returns dict with csi [(t, siglen, rssi, amps)], ranges [(t, cm, drive)], phases [(start, end, label)]."""
    csi, ranges, marks = [], [], {}
    with open(os.path.join(path, "csi.csv")) as f:
        for line in f:
            p = line.rstrip("\n").split(",", 3)
            if len(p) < 3:
                continue
            t = float(p[0])
            if p[1] == "MARK":
                marks.setdefault(int(p[2]), (t, p[3]))
            elif p[1] == "RANGE":
                cm, drive = p[3].split(",")[:2]
                ranges.append((t, float(cm), int(drive)))
            elif p[1] == "FORCE" or len(p) < 4:
                continue
            else:
                body = p[3]
                if not body.startswith("CSI_DATA") or not body.endswith("]"):
                    continue
                fl = body.split(",", 21)
                if fl[2] != TX_MAC:
                    continue
                try:
                    amps = csi_amps(body)
                except ValueError:
                    continue
                if amps:
                    csi.append((t, fl[20], int(fl[3]), amps))
    ordered = [marks[i] for i in sorted(marks)]
    phases = []
    for (s, label), nxt in zip(ordered, ordered[1:] + [None]):
        if label == "end":
            break
        phases.append((s, nxt[0] if nxt else csi[-1][0], label))
    return {"name": os.path.basename(os.path.normpath(path)), "csi": csi, "ranges": ranges, "phases": phases}


def windows(sess, win=1.0, step=0.5, guard=2.0):
    """Per-window features and labels. Each window: dict(t, label, phase_no, moving, amp, rssi)."""
    csi = sess["csi"]
    times = np.array([c[0] for c in csi])
    rt = np.array([r[0] for r in sess["ranges"]]) if sess["ranges"] else np.array([])
    rd = np.array([r[2] for r in sess["ranges"]]) if sess["ranges"] else np.array([])
    out = []
    for pno, (ps, pe, label) in enumerate(sess["phases"]):
        if label not in SCORED + EXTRA:
            continue
        t = ps + guard + win
        while t <= pe:
            i0, i1 = np.searchsorted(times, t - win), np.searchsorted(times, t)
            frames = csi[i0:i1]
            if len(frames) >= 8:
                common = Counter(c[1] for c in frames).most_common(1)[0][0]  # one frame type, like the live scorer
                amps = [c[3] for c in frames if c[1] == common]
                width = min(len(a) for a in amps)
                arr = np.array([a[:width] for a in amps])
                amp = 100 * float(np.mean(arr.std(axis=0)))
                rssi = float(np.std([c[2] for c in frames]))
                j0, j1 = np.searchsorted(rt, t - win), np.searchsorted(rt, t)
                drives = rd[j0:j1]
                moving = bool(len(drives) and np.mean(drives > 0) >= 0.5)
                out.append({"t": t, "label": label, "phase_no": pno, "moving": moving, "amp": amp,
                            "rssi": max(rssi, 0.1), "walk": label.startswith("walk")})
            t += step
    return out


def calibrate(ws):
    """Idle levels from the first idle_stop and first idle_move phase; those windows are marked calibration."""
    first = {}
    for w in ws:
        first.setdefault(w["label"], w["phase_no"])
    cal = {}
    for state, label in (("stop", "idle_stop"), ("move", "idle_move")):
        sel = [w for w in ws if w["phase_no"] == first.get(label)]
        cal[state] = {f: float(np.median([w[f] for w in sel])) for f in ("amp", "rssi")} if sel else None
        for w in sel:
            w["cal"] = True
    for w in ws:
        st = "move" if w["moving"] else "stop"
        ref = cal[st] or cal["stop"]
        for f in ("amp", "rssi"):
            w[f + "_single"] = w[f] / cal["stop"][f]
            w[f + "_ego"] = w[f] / ref[f]
    return cal


def session_windows(path, args):
    s = load(path)
    ws = windows(s, args.win, args.step, args.guard)
    cal = calibrate(ws)
    for w in ws:
        w["session"] = s["name"]
    return s, ws, cal


def metrics(ws, preds):
    """PAUSE rate per condition, plus balanced accuracy (walk vs idle, averaged over stop/move)."""
    res = {}
    for c in SCORED:
        idx = [i for i, w in enumerate(ws) if w["label"] == c]
        res[c] = (100 * np.mean([preds[i] for i in idx]), len(idx)) if idx else (float("nan"), 0)
    bal = []
    for car in ("stop", "move"):
        tpr = res[f"walk_{car}"][0] / 100
        tnr = 1 - res[f"idle_{car}"][0] / 100
        bal.append((tpr + tnr) / 2)
    res["balanced"] = 100 * float(np.mean(bal))
    res["bal_stop"] = 100 * bal[0]   # stop-and-sense: only decisions made while the car is stopped count
    res["bal_move"] = 100 * bal[1]
    return res


def fmt(name, r):
    return (f"{name:12s} " + " ".join(f"{r[c][0]:6.1f}" for c in SCORED) + f"   {r['balanced']:6.1f}  {r['bal_stop']:6.1f}  {r['bal_move']:6.1f}")


HEADER = f"{'policy':12s} {'idle_s':>6s} {'idle_m':>6s} {'walk_s':>6s} {'walk_m':>6s}   {'bal.acc':>6s}  {'stop':>6s}  {'move':>6s}   (% PAUSE; balanced acc. all/stopped/moving)"


def thr_preds(ws, feat, k_stop, k_move):
    return [w[feat] > (k_move if w["moving"] else k_stop) for w in ws]


def tune(ws, feat, ego):
    """Grid-search the threshold(s) maximising balanced accuracy on the training windows."""
    grid = np.round(np.exp(np.linspace(math.log(1.05), math.log(6.0), 60)), 3)
    best = (-1, None)
    for ks in grid:
        for km in (grid if ego else [ks]):
            b = metrics(ws, thr_preds(ws, feat, ks, km))["balanced"]
            if b > best[0]:
                best = (b, (float(ks), float(km)))
    return best[1]


def lr_features(ws):
    return np.array([[math.log(w["amp_ego"]), math.log(w["rssi_ego"]), math.log(w["amp_single"]),
                      math.log(w["rssi_single"]), float(w["moving"])] for w in ws])


def lr_fit(X, y, iters=3000, lr=0.1, l2=1e-3):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = np.c_[(X - mu) / sd, np.ones(len(X))]
    wgt = np.where(y == 1, 0.5 / max(y.mean(), 1e-9), 0.5 / max(1 - y.mean(), 1e-9))  # class balance
    beta = np.zeros(Z.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ beta))
        beta -= lr * (Z.T @ (wgt * (p - y)) / len(y) + l2 * beta)
    return mu, sd, beta


def lr_predict(model, X):
    mu, sd, beta = model
    Z = np.c_[(X - mu) / sd, np.ones(len(X))]
    return list((1 / (1 + np.exp(-Z @ beta))) > 0.5)


# ---------- LLM ----------
LLM_SYSTEM = ("You control a small robot car that carries a Wi-Fi sensing receiver. Decide whether a person is "
              "walking near the robot (answer PAUSE) or not (answer GO). You get one line per second with the motion "
              "level of the Wi-Fi signal and the RSSI variation, each as a multiple of the calm level "
              "(1.0 = calm).")
LLM_EGO_HINT = (" Each line also says whether the robot's own motors were driving. The robot's own motion also "
                "disturbs the signal, so the levels are measured against the calm level for that driving state "
                "(stopped or driving).")


def llm_prompt(hist, ego):
    lines = []
    for i, w in enumerate(hist):
        a, r = (w["amp_ego"], w["rssi_ego"]) if ego else (w["amp_single"], w["rssi_single"])
        drv = f", robot {'driving' if w['moving'] else 'stopped'}" if ego else ""
        lines.append(f"t-{len(hist) - 1 - i}s: motion x{a:.1f}, RSSI variation x{r:.1f}{drv}")
    return "Last seconds, oldest first:\n" + "\n".join(lines) + "\nIs a person walking near the robot now?"


def llm_preds(ws, ego, args):
    from llm_policy import ask_gemini, ask_llm, env_key, wait_until_idle
    hosted = args.provider == "gemini"
    key = env_key("GEMINI_API_KEY") if hosted else None
    if hosted and not key:
        raise SystemExit("GEMINI_API_KEY is not set")
    url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions" if hosted else args.llm_url
    by_sess = {}
    for i, w in enumerate(ws):
        by_sess.setdefault(w["session"], []).append(i)
    preds, lat, errors = [None] * len(ws), [], 0
    for idxs in by_sess.values():
        for n, i in enumerate(idxs):
            if n % args.llm_every:           # ask once per second; carry the answer forward in between
                preds[i] = preds[idxs[n - 1]]
                continue
            hist = [ws[j] for j in idxs[max(0, n - 2 * 4):n + 1:2]]  # ~5 s at 1 Hz (step 0.5 s)
            try:
                if hosted:
                    time.sleep(args.min_gap)   # stay inside the free tier's requests-per-minute limit
                else:
                    wait_until_idle(args.metrics_url)
                system = LLM_SYSTEM + (LLM_EGO_HINT if ego else "")
                if hosted:
                    act, ms = ask_gemini(args.llm_model, llm_prompt(hist, ego), system, ("GO", "PAUSE"), key)
                else:
                    act, _, ms = ask_llm(url, args.llm_model, llm_prompt(hist, ego), timeout=20, system=system,
                                         actions=("GO", "PAUSE"))
                lat.append(ms)
            except Exception as e:
                act, errors = "GO", errors + 1
                print(f"  LLM error ({type(e).__name__}): {str(e)[:120]}", flush=True)
            preds[i] = act == "PAUSE"
    return preds, lat, errors


def cmd_features(args):
    for p in args.sessions:
        s, ws, cal = session_windows(p, args)
        print(f"\n{s['name']}: {len(s['csi'])} CSI frames, {len(s['ranges'])} RANGE, {len(s['phases'])} phases")
        mv = f"moving amp {cal['move']['amp']:.2f} rssi {cal['move']['rssi']:.2f}" if cal["move"] else "no moving phase"
        print(f"  idle levels  stopped amp {cal['stop']['amp']:.2f} rssi {cal['stop']['rssi']:.2f} | {mv}")
        for c in SCORED + EXTRA:
            sel = [w for w in ws if w["label"] == c and not w.get("cal")]
            if sel:
                mv = 100 * np.mean([w["moving"] for w in sel])
                print(f"  {c:10s} n={len(sel):4d} moving {mv:5.1f}%  amp x{np.median([w['amp_single'] for w in sel]):4.2f} "
                      f"(ego x{np.median([w['amp_ego'] for w in sel]):4.2f})  rssi x{np.median([w['rssi_single'] for w in sel]):4.2f} "
                      f"(ego x{np.median([w['rssi_ego'] for w in sel]):4.2f})")


def cmd_eval(args):
    train = [w for p in args.train for w in session_windows(p, args)[1] if not w.get("cal")]
    test = [w for p in args.test for w in session_windows(p, args)[1] if not w.get("cal")]
    print(f"train windows {len(train)}, test windows {len(test)}")
    out = {"train": args.train, "test": args.test, "win": args.win, "step": args.step, "guard": args.guard,
           "policies": {}}
    print(HEADER)
    for name, feat, ego in (("thr_single", "amp_single", False), ("thr_ego", "amp_ego", True),
                            ("rssi_single", "rssi_single", False), ("rssi_ego", "rssi_ego", True)):
        ks, km = tune(train, feat, ego)
        r = metrics(test, thr_preds(test, feat, ks, km))
        print(fmt(name, r) + f"   k_stop {ks:.2f} k_move {km:.2f}")
        out["policies"][name] = {"k_stop": ks, "k_move": km, "test": r}
    model = lr_fit(lr_features(train), np.array([w["walk"] for w in train], dtype=float))
    r = metrics(test, lr_predict(model, lr_features(test)))
    print(fmt("logreg", r))
    out["policies"]["logreg"] = {"test": r}
    if args.llm:
        for name, ego in (("llm", False), ("llm_ego", True)):
            if name not in args.llm_variants:
                continue
            preds, lat, errors = llm_preds(test, ego, args)
            r = metrics(test, preds)
            lat = sorted(lat)
            print(fmt(name, r) + (f"   p50 {lat[len(lat) // 2]:.0f} ms, errors {errors}" if lat else ""))
            out["policies"][name] = {"test": r, "latency_p50_ms": lat[len(lat) // 2] if lat else None,
                                     "errors": errors}
    if args.out:
        with open(args.out, "w") as f:
            json.dump(out, f, indent=2)
        print(f"saved {args.out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--win", type=float, default=1.0)
    ap.add_argument("--step", type=float, default=0.5)
    ap.add_argument("--guard", type=float, default=2.0)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("features")
    f.add_argument("sessions", nargs="+")
    e = sub.add_parser("eval")
    e.add_argument("--train", nargs="+", required=True)
    e.add_argument("--test", nargs="+", required=True)
    e.add_argument("--llm", action="store_true")
    e.add_argument("--llm-url", default="http://127.0.0.1:8100/v1/chat/completions")
    e.add_argument("--metrics-url", default="http://127.0.0.1:8100/metrics")
    e.add_argument("--llm-model", default="Qwen/Qwen2.5-7B-Instruct")
    e.add_argument("--provider", choices=("local", "gemini"), default="local")
    e.add_argument("--min-gap", type=float, default=4.5, help="seconds between hosted API calls (rate limit)")
    e.add_argument("--llm-variants", nargs="+", default=["llm", "llm_ego"], choices=["llm", "llm_ego"])
    e.add_argument("--llm-every", type=int, default=2, help="ask the LLM every N windows (2 = 1 Hz at step 0.5)")
    e.add_argument("--out")
    args = ap.parse_args()
    cmd_features(args) if args.cmd == "features" else cmd_eval(args)


if __name__ == "__main__":
    main()
