"""CSI phase features (after "Beyond Amplitude", arXiv 2603.09047), compared with amplitude and RSSI features.

Per CSI frame (ESP32 LLTF, 20 MHz): the 64 (imag, real) pairs map to subcarriers 0..31, -32..-1; the 52 data
subcarriers -26..-1, 1..26 are kept in frequency order. Phase sanitisation per frame: unwrap across subcarriers,
then remove the least-squares line over the subcarrier index (removes timing/frequency-offset slopes and the common
offset). Over 1 s windows the per-subcarrier temporal variation of the sanitised phase is summarised.

Window AUCs (0.5 = no separation, 1.0 = perfect) are reported for idle vs cross, idle vs near and near vs cross.

Usage (on the edge server, from ~/edgesense):
    python3 phase_features.py sessions/<id> [...]
"""
import argparse
import collections
import os

import numpy as np

from replay_eval import load_session

TX_MAC = "EC:94:CB:44:77:18"
SKIP = 3.0  # seconds after each phase start
LABELS = ("idle", "cross", "near")

# buffer index k (0..63) -> subcarrier k (k < 32) or k - 64; keep -26..-1, 1..26 in frequency order
_SC = np.array([k if k < 32 else k - 64 for k in range(64)])
_KEEP = np.array([k for k in np.argsort(_SC) if 1 <= abs(_SC[k]) <= 26])
_X = _SC[_KEEP].astype(float)


def parse_frame(line):
    """(rssi, complex[52]) from a CSI_DATA line, or None."""
    f = line.split(",", 4)
    if f[2] != TX_MAC:
        return None
    vals = np.array(line[line.index("[") + 1: line.rindex("]")].split(), dtype=float)
    if len(vals) < 128:
        return None
    c = vals[1:128:2] + 1j * vals[0:128:2]  # (imag, real) pairs
    return int(f[3]), c[_KEEP]


def sanitize(phases):
    """Unwrap across subcarriers and remove the per-frame linear trend (rows = frames)."""
    p = np.unwrap(phases, axis=1)
    A = np.vstack([_X, np.ones_like(_X)]).T
    coef, *_ = np.linalg.lstsq(A, p.T, rcond=None)
    return p - (A @ coef).T


def window_features(rssi, csi):
    """Features for one window (arrays over frames)."""
    amp = np.abs(csi)
    amp_n = amp / np.maximum(amp.mean(axis=1, keepdims=True), 1e-9)       # AGC-normalised, as MotionScorer
    ph = sanitize(np.angle(csi))
    ph_t = np.unwrap(ph, axis=0)                                           # temporal unwrap per subcarrier
    dph = np.abs(np.diff(ph_t, axis=0))
    return {
        "amp_std": float(np.mean(np.std(amp_n, axis=0))),
        "rssi_std": float(np.std(rssi)),
        "phase_std": float(np.mean(np.std(ph_t, axis=0))),
        "phase_diff": float(np.mean(dph)),
        "phase_diff_p90": float(np.percentile(dph.mean(axis=1), 90)),
    }


FEATURES = ("amp_std", "rssi_std", "phase_std", "phase_diff", "phase_diff_p90")


def auc(pos, neg):
    pos, neg = np.asarray(pos), np.asarray(neg)
    if not len(pos) or not len(neg):
        return float("nan")
    allv = np.concatenate([pos, neg])
    ranks = np.argsort(np.argsort(allv, kind="mergesort"), kind="mergesort") + 1.0
    # average ranks for ties
    for v in np.unique(allv):
        idx = allv == v
        ranks[idx] = ranks[idx].mean()
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def session_windows(path):
    frames, phases = load_session(path)
    by_win = collections.defaultdict(lambda: ([], [], None))
    for t, line in frames:
        ph = next((p for p in phases if p[0] + SKIP <= t < p[1]), None)
        if not ph or ph[2] not in LABELS:
            continue
        parsed = parse_frame(line)
        if parsed is None:
            continue
        key = (ph[0], int(t - ph[0] - SKIP))  # 1 s windows inside each phase
        r, c, _ = by_win[key]
        r.append(parsed[0])
        c.append(parsed[1])
        by_win[key] = (r, c, ph[2])
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    for r, c, label in by_win.values():
        if len(r) >= 30:
            feats = window_features(np.array(r, float), np.array(c))
            for k, v in feats.items():
                out[label][k].append(v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sessions", nargs="+")
    args = ap.parse_args()
    pooled = collections.defaultdict(lambda: collections.defaultdict(list))
    for path in args.sessions:
        name = os.path.basename(os.path.normpath(path))
        w = session_windows(path)
        print(f"{name}: windows idle {len(w['idle']['amp_std'])}, cross {len(w['cross']['amp_std'])}, "
              f"near {len(w['near']['amp_std'])}")
        for f in FEATURES:
            print(f"   {f:15s} AUC idle-cross {auc(w['cross'][f], w['idle'][f]):.2f}   "
                  f"idle-near {auc(w['near'][f], w['idle'][f]):.2f}   near-cross {auc(w['cross'][f], w['near'][f]):.2f}")
        for lab in LABELS:
            for f in FEATURES:
                pooled[lab][f] += w[lab][f]
    if len(args.sessions) > 1:
        print("POOLED (all listed sessions):")
        for f in FEATURES:
            print(f"   {f:15s} AUC idle-cross {auc(pooled['cross'][f], pooled['idle'][f]):.2f}   "
                  f"idle-near {auc(pooled['near'][f], pooled['idle'][f]):.2f}   "
                  f"near-cross {auc(pooled['cross'][f], pooled['near'][f]):.2f}")


if __name__ == "__main__":
    main()
