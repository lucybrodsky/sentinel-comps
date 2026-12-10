"""
paper/figures/make_figures.py

Re-draws the paper's charts from the saved result files, so every number in a
figure comes straight from research/results/ (nothing typed in by hand).

Usage (from the repository root):
    python3 paper/figures/make_figures.py
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "..", "sentinel-extension", "research", "results")
VERS = ["v0.1", "v0.2", "v0.3", "v0.4"]
NAMES = {"v0.1": "v0.1 keywords only", "v0.2": "v0.2 first model", "v0.3": "v0.3 fewer false alarms", "v0.4": "v0.4 judges each post"}
COL = {"v0.1": "#C9CED6", "v0.2": "#939DAB", "v0.3": "#4E5D73", "v0.4": "#0E2841"}
FE_KEY = {"v0.1": "v0.1", "v0.2": "v0.2", "v0.3": "old", "v0.4": "new"}
GROUPS = ["under 30 words", "30 to 59", "60 to 119", "120 or more"]
plt.rcParams.update({"font.family": "serif", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})


def busy_page_chart():
    bp = json.load(open(os.path.join(RES, "four_versions_busy_pages.json")))["groups"]
    fig, ax = plt.subplots(figsize=(3.35, 2.3))
    w = 0.2
    for i, v in enumerate(VERS):
        vals = [bp[g][v]["busy"]["rate"] * 100 for g in GROUPS]
        xs = [k + (i - 1.5) * w for k in range(len(GROUPS))]
        bars = ax.bar(xs, vals, w * 0.95, color=COL[v], label=NAMES[v])
        for b, val in zip(bars, vals):
            label = f"{val:.1f}" if 99.5 <= val < 100 else f"{val:.0f}"   # never round 99.5 up to a perfect-looking 100
            ax.text(b.get_x() + b.get_width() / 2, val + 1.5, label, ha="center", va="bottom", fontsize=5.5)
    ax.set_xticks(range(len(GROUPS)))
    ax.set_xticklabels(["<30", "30-59", "60-119", "120+"])
    ax.set_xlabel("Words in the distress post")
    ax.set_ylabel("Caught on a busy page (%)")
    ax.set_ylim(0, 112)
    ax.legend(fontsize=6, frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(0, 1.22))
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "busy_page_by_version.pdf"), bbox_inches="tight")


def false_alarm_chart():
    fe = json.load(open(os.path.join(RES, "four_versions_final_eval.json")))["systems"]
    vals = [fe[FE_KEY[v]]["all_ordinary_pages_flagged"]["rate"] * 100 for v in VERS]
    lo = [fe[FE_KEY[v]]["all_ordinary_pages_flagged"]["ci95"][0] * 100 for v in VERS]
    hi = [fe[FE_KEY[v]]["all_ordinary_pages_flagged"]["ci95"][1] * 100 for v in VERS]
    fig, ax = plt.subplots(figsize=(3.35, 1.6))
    ys = list(range(len(VERS)))[::-1]
    ax.barh(ys, vals, color=[COL[v] for v in VERS], xerr=[[v - l for v, l in zip(vals, lo)], [h - v for v, h in zip(vals, hi)]],
            error_kw={"elinewidth": 0.7, "capsize": 2})
    for y, val, h in zip(ys, vals, hi):
        ax.text(h + 1, y, f"{val:.1f}%", va="center", fontsize=7)
    ax.set_yticks(ys)
    ax.set_yticklabels([NAMES[v] for v in VERS], fontsize=7)
    ax.set_xlabel("Everyday pages falsely flagged (%), 95% CI")
    ax.set_xlim(0, 70)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "false_alarms_by_version.pdf"), bbox_inches="tight")


if __name__ == "__main__":
    busy_page_chart()
    false_alarm_chart()
    print("figures written to", HERE)
