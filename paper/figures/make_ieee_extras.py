"""Extra figures for the IEEE Sensors Journal version (run from the EdgeSense-LLM folder):
    .venv-claude\\Scripts\\python.exe paper\\figures\\make_ieee_extras.py
Writes fig_setup_col.png/pdf (robot photo + test-geometry sketch) and graphical_abstract.png/pdf.
The robot photo is read from the media folder (EDGESENSE_MEDIA, default ~/Desktop/Hari_AIML_expt/EdgeSense-LLM/media).
Every number shown comes from results/ (ego_test_results_*.json, live trial event files).
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Rectangle

OUT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(OUT))
RES = os.path.join(ROOT, "results")
MEDIA = os.environ.get("EDGESENSE_MEDIA", os.path.expanduser(os.path.join("~", "Desktop", "Hari_AIML_expt",
                                                                           "EdgeSense-LLM", "media")))
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7, "text.color": INK, "figure.dpi": 300,
                     "savefig.bbox": "tight", "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2})


def save(fig, name, dpi=300):
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{name}.{ext}"), dpi=dpi)
    plt.close(fig)
    print("wrote", name)


def arrow(ax, a, b, color=INK2, lw=1.0, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=7, color=color, lw=lw, linestyle=ls))


def fig_setup():
    """(a) robot photo, (b) top-view sketch of the moving-receiver recordings and live trials (not to scale)."""
    fig, (ph, sk) = plt.subplots(1, 2, figsize=(3.5, 1.9), gridspec_kw={"width_ratios": [1, 1.15]})
    img = plt.imread(os.path.join(MEDIA, "car_floor.jpg"))
    h, w = img.shape[:2]
    ph.imshow(img[int(0.15 * h):int(0.80 * h), int(0.17 * w):int(0.83 * w)])
    ph.set_axis_off()
    ph.set_title("(a)", fontsize=7, loc="left")
    kw = dict(fontsize=5.6, color=INK)
    sk.set_xlim(0, 10)
    sk.set_ylim(-1.7, 10.6)
    sk.set_aspect("equal")
    sk.set_axis_off()
    sk.set_title("(b)", fontsize=7, loc="left")
    sk.plot([0.3, 9.7], [10.1, 10.1], color=INK, lw=2)                       # wall
    sk.text(5, 10.35, "wall", ha="center", **kw)
    sk.add_patch(Rectangle((5.6, 1.3), 1.0, 1.3, fc=BLUE, ec="none"))         # robot
    sk.text(6.1, -0.8, "robot with board R (~4 in / 10 cm high)", ha="center", va="top", **kw)
    arrow(sk, (6.1, 2.8), (6.1, 8.9), color=BLUE, lw=1.1)
    sk.text(6.35, 6.2, "drives toward wall\nstart ~10 ft (3.0 m)", ha="left", va="center", **kw)
    sk.add_patch(Circle((6.1, 1.95), 2.6, fc="none", ec=ORANGE, lw=1.0, ls=(0, (3, 2))))
    sk.text(3.4, 4.25, "person walks\nwithin ~3 ft\n(0.9 m)", ha="right", va="bottom", color=ORANGE, fontsize=5.6)
    sk.add_patch(Rectangle((0.6, 1.5), 0.55, 0.9, fc=INK, ec="none"))        # board T
    sk.text(0.88, 1.25, "board T\n(floor)", ha="center", va="top", **kw)
    arrow(sk, (1.3, 1.95), (5.45, 1.95), color=INK2, lw=0.8, style="<|-|>", ls=(0, (2, 1.5)))
    sk.text(1.3, 2.15, "5–8 ft\n(1.5–2.4 m)", ha="left", va="bottom", fontsize=5.2, color=INK2)
    sk.text(9.7, 9.3, "not to scale", ha="right", va="top", fontsize=5, color=INK2, style="italic")
    fig.subplots_adjust(wspace=0.05)
    save(fig, "fig_setup_col")


def graphical_abstract():
    """One-image summary: the loop, the ego-motion result, the live stop-and-sense result."""
    ego = dict(json.load(open(os.path.join(RES, "ego_test_results_2026-11-27.json")))["policies"])
    gem = json.load(open(os.path.join(RES, "ego_test_results_gemini_ego_2026-11-28.json")))["policies"]["llm_ego"]
    rows = [("RSSI rule", ego["rssi_ego"]["test"]), ("Edge LLM 7B", ego["llm_ego"]["test"]),
            ("Cloud LLM", gem["test"])]
    fig = plt.figure(figsize=(6.6, 2.95))
    fig.text(0.5, 0.96, "Wi-Fi CSI sensing on a moving robot, with an edge LLM in the safety loop",
             ha="center", va="top", fontsize=10, weight="bold")

    # --- left: the loop
    ax = fig.add_axes([0.01, 0.04, 0.36, 0.80])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 8)
    ax.set_axis_off()

    def box(x, y, w, h, text, fc):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.25", fc=fc, ec="none"))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=7, color="white", weight="bold")

    box(0.2, 5.0, 2.6, 1.6, "ESP32\nboard T", INK2)
    box(0.2, 1.2, 2.6, 2.2, "Robot +\nboard R\n(CSI, RSSI)", BLUE)
    box(5.6, 1.2, 4.2, 5.4, "Edge server\n\nthreshold rule\nor LLM", INK)
    arrow(ax, (1.5, 4.95), (1.5, 3.5), color=INK2, lw=1.2)
    ax.text(1.7, 4.2, "Wi-Fi\n~100 pkt/s", fontsize=6, va="center", color=INK2)
    arrow(ax, (2.9, 2.75), (5.5, 2.75), color=BLUE, lw=1.2)
    ax.text(4.2, 3.0, "CSI over UDP", fontsize=6, ha="center", color=INK2)
    arrow(ax, (5.5, 1.7), (2.9, 1.7), color=ORANGE, lw=1.2)
    ax.text(4.2, 0.35, "GO / SLOW / PAUSE\n~10 per s, 40–55 ms", fontsize=6, ha="center", va="center",
            color=INK2)

    # --- middle: ego-motion result
    bx = fig.add_axes([0.47, 0.17, 0.25, 0.62])
    y = list(range(len(rows)))[::-1]
    stop = [r["bal_stop"] for _, r in rows]
    move = [r["bal_move"] for _, r in rows]
    bx.barh([v + 0.19 for v in y], stop, 0.36, color=BLUE, label="robot stopped")
    bx.barh([v - 0.19 for v in y], move, 0.36, color=ORANGE, label="robot moving")
    for yy, s, m in zip(y, stop, move):
        bx.text(s + 0.8, yy + 0.19, f"{s:.0f}", va="center", fontsize=6)
        bx.text(m + 0.8, yy - 0.19, f"{m:.0f}", va="center", fontsize=6)
    bx.axvline(50, color=INK2, lw=0.8, ls="--")
    bx.set_xlim(40, 85)
    bx.set_yticks(y, [n for n, _ in rows], fontsize=6.5)
    bx.tick_params(axis="x", labelsize=6)
    bx.set_xlabel("balanced accuracy, held-out (%)\n(dashed = chance)", fontsize=6.5)
    for s in ("top", "right"):
        bx.spines[s].set_visible(False)
    bx.legend(loc="upper center", bbox_to_anchor=(0.45, 1.13), ncol=2, fontsize=6, frameon=False,
              handlelength=1.0, columnspacing=0.8)
    fig.text(0.595, 0.875, "Own motion hides the person", ha="center", fontsize=7.5, weight="bold")

    # --- right: live result
    fig.text(0.865, 0.79, "Stop-and-sense, live", ha="center", fontsize=7.5, weight="bold")
    fig.text(0.865, 0.55, "9 / 10", ha="center", va="center", fontsize=26, weight="bold", color=BLUE)
    fig.text(0.865, 0.40, "approaching people detected\n3–5 s after arrival", ha="center", va="center", fontsize=7)
    fig.text(0.865, 0.20, "0 false stops in 46 undisturbed\nchecks; a simple rule matched\nor beat the LLMs",
             ha="center", va="center", fontsize=6.5, color=INK2)
    save(fig, "graphical_abstract", dpi=200)


if __name__ == "__main__":
    fig_setup()
    graphical_abstract()
