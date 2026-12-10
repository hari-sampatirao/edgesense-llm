"""Paper figures from the raw recordings and frozen result files (run from the EdgeSense-LLM folder):
    .venv-claude\\Scripts\\python.exe paper\\figures\\make_figures.py
Writes PDF (for LaTeX) and PNG (for previews) next to this script.
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ego_eval  # noqa: E402

OUT = os.path.dirname(os.path.abspath(__file__))
SESS = os.path.join(ROOT, "data", "sessions")
# Validated categorical palette (fixed order), text inks, white surface.
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "text.color": INK, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.axisbelow": True, "legend.frameon": False, "figure.dpi": 200, "savefig.bbox": "tight",
})


COL = "--col" in sys.argv   # IEEE single-column versions (3.5 in wide), written as <name>_col.png/pdf
if COL:
    plt.rcParams.update({"font.size": 7, "legend.fontsize": 6.5, "axes.titlesize": 7.5, "axes.labelsize": 7,
                         "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "figure.dpi": 300})


class A:  # window settings, same as the frozen evaluation
    win, step, guard = 1.0, 0.5, 2.0


def save(fig, name):
    name = name + ("_col" if COL else "")
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{name}.{ext}"))
    plt.close(fig)
    print("wrote", name)


def fig_geometry():
    """Ratio to 'standing still' for walking near the parked car, per board placement."""
    setups = [("R floor\nT 2.5 ft", "20261127_173427_geom_floor"),
              ("R 2 ft\nT 2.5 ft", "20261127_173848_geom_raised"),
              ("R floor\nT floor", "20261127_174327_geom_bothfloor")]
    vals = {f: {"cross_stop": [], "walk_stop": []} for f in ("amp", "rssi")}
    for _, sid in setups:
        _, ws, _ = ego_eval.session_windows(os.path.join(SESS, sid), A)
        idle = {f: np.median([w[f] for w in ws if w["label"] == "idle_stop" and not w.get("cal")]) for f in ("amp", "rssi")}
        for f in ("amp", "rssi"):
            for lab in ("cross_stop", "walk_stop"):
                vals[f][lab].append(np.median([w[f] for w in ws if w["label"] == lab]) / idle[f])
    fig, axes = plt.subplots(1, 2, figsize=(3.5, 2.3) if COL else (6.6, 2.7), sharey=True)
    x = np.arange(len(setups))
    for ax, f, title in zip(axes, ("amp", "rssi"), ("CSI amplitude motion score", "RSSI variation")):
        ax.bar(x - 0.19, vals[f]["cross_stop"], 0.36, color=BLUE, label="crossing between car and board T")
        ax.bar(x + 0.19, vals[f]["walk_stop"], 0.36, color=ORANGE, label="walking around the car (~3 ft)")
        ax.axhline(1.0, color=INK2, lw=0.8, ls="--")
        ax.set_xticks(x, [s for s, _ in setups])
        ax.set_title(title.replace("CSI amplitude motion score", "CSI amplitude") if COL else title,
                     fontsize=7.5 if COL else 9, loc="left")
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("ratio to standing still" if COL else "ratio to standing still (dashed = 1)")
    h, l = axes[0].get_legend_handles_labels()
    if COL:
        l = ["crossing between car and board T", "walking around the car (~3 ft)"]
        fig.legend(h, l, loc="lower center", ncol=1, fontsize=6.5, bbox_to_anchor=(0.5, -0.02))
        fig.subplots_adjust(bottom=0.33)
    else:
        fig.legend(h, l, loc="lower center", ncol=2, fontsize=7.5, bbox_to_anchor=(0.5, -0.06))
        fig.subplots_adjust(bottom=0.27)
    save(fig, "fig_geometry")
    return vals


def fig_timeline():
    """One recording (F2): RSSI variation over time, with the person and car states."""
    sid = "20261127_175435_ego_f2"
    s = ego_eval.load(os.path.join(SESS, sid))
    ws = ego_eval.windows(s, A.win, A.step, 0.0)
    t0 = s["phases"][0][0]
    fig, (ax, tr) = plt.subplots(2, 1, figsize=(3.5, 2.2) if COL else (6.6, 2.7), sharex=True, gridspec_kw={"height_ratios": [4, 1]})
    t = np.array([w["t"] - t0 for w in ws])
    y = np.array([w["rssi"] for w in ws])
    gap = np.flatnonzero(np.diff(t) > 1.0) + 1      # unscored transitions: break the line, don't bridge them
    t, y = np.insert(t, gap, np.nan), np.insert(y, gap, np.nan)
    ax.plot(t, y, color=BLUE, lw=1.1)
    ax.set_ylabel("RSSI std (dB), 1 s")
    for ps, pe, lab in s["phases"]:
        if lab.startswith("walk"):
            ax.axvspan(ps - t0, pe - t0, color=ORANGE, alpha=0.13, lw=0)
    # tracks: person walking (orange) and car driving (aqua)
    rt = np.array([r[0] - t0 for r in s["ranges"]])
    rd = np.array([r[2] > 0 for r in s["ranges"]])
    for ps, pe, lab in s["phases"]:
        if lab.startswith("walk"):
            tr.broken_barh([(ps - t0, pe - ps)], (1.1, 0.8), color=ORANGE)
    edges = np.flatnonzero(np.diff(np.r_[0, rd.astype(int), 0]))
    for a, b in zip(edges[::2], edges[1::2]):
        tr.broken_barh([(rt[a], rt[min(b, len(rt) - 1)] - rt[a])], (0.1, 0.8), color=AQUA)
    tr.set_yticks([0.5, 1.5], ["car driving", "person near"])
    tr.set_ylim(0, 2)
    tr.grid(False)
    tr.set_xlabel("time in recording (s)")
    if not COL:  # in the IEEE version the caption carries this
        ax.set_title("Recording F2: the car's own motion raises RSSI variation more than a person does",
                     fontsize=9, loc="left")
    save(fig, "fig_timeline_f2")


def fig_ego_results():
    """Held-out balanced accuracy, car stopped vs car moving, per policy."""
    res = os.path.join(ROOT, "results")
    r = dict(json.load(open(os.path.join(res, "ego_test_results_2026-11-27.json")))["policies"])
    # cloud baseline (Gemini 3.5 Flash-Lite): plain prompt and drive-state prompt were separate runs (daily quota)
    r["gem"] = json.load(open(os.path.join(res, "ego_test_results_gemini_plain_2026-11-27.json")))["policies"]["llm"]
    r["gem_ego"] = json.load(open(os.path.join(res, "ego_test_results_gemini_ego_2026-11-28.json")))["policies"]["llm_ego"]
    rows = [("thr_single", "Amplitude, one idle level (current)"), ("thr_ego", "Amplitude, per drive state"),
            ("rssi_single", "RSSI std, one idle level"), ("rssi_ego", "RSSI std, per drive state"),
            ("logreg", "Logistic regression"), ("llm", "LLM 7B"), ("llm_ego", "LLM 7B + drive state"),
            ("gem", "Cloud LLM (Gemini)"), ("gem_ego", "Cloud LLM + drive state")]
    if COL:
        rows = [(k, n.replace("Amplitude", "Ampl.").replace(", one idle level (current)", ", one idle")
                 .replace(", one idle level", ", one idle").replace("per drive state", "per state")
                 .replace("Logistic regression", "Logistic regr.").replace("Cloud LLM (Gemini)", "Gemini (cloud)")
                 .replace("Cloud LLM", "Gemini")
                 .replace(" + drive state", " + state")) for k, n in rows]
    fig, ax = plt.subplots(figsize=(3.5, 3.0) if COL else (6.6, 3.3))
    y = np.arange(len(rows))[::-1]
    stop = [r[k]["test"]["bal_stop"] for k, _ in rows]
    move = [r[k]["test"]["bal_move"] for k, _ in rows]
    ax.barh(y + 0.19, stop, 0.36, color=BLUE, label="car stopped")
    ax.barh(y - 0.19, move, 0.36, color=ORANGE, label="car moving")
    for yy, v in zip(y, stop):
        ax.text(v + 0.8, yy + 0.19, f"{v:.0f}", va="center", fontsize=6 if COL else 7.5, color=INK)
    ax.axvline(50, color=INK2, lw=0.8, ls="--")
    ax.text(50.5, -0.75, "chance", color=INK2, fontsize=7.5)
    ax.set_ylim(-1.0, len(rows) - 0.4)
    ax.set_yticks(y, [n for _, n in rows])
    ax.set_xlim(40, 85)
    ax.set_xlabel("balanced accuracy, held-out F3+F4 (%)" if COL else "balanced accuracy on held-out recordings F3+F4 (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", fontsize=6.5 if COL else 7.5)
    save(fig, "fig_ego_results")


if __name__ == "__main__":
    v = fig_geometry()
    print({f: {k: [round(x, 2) for x in vv] for k, vv in d.items()} for f, d in v.items()})
    fig_timeline()
    fig_ego_results()
