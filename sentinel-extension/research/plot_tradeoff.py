"""
research/plot_tradeoff.py

Draws the main slide chart: how many distress posts each model catches
(vertical) against how many ordinary web pages it falsely flags (horizontal),
on TEST data, for the Reddit-only model (v1) and the shipped model (v2).

Usage: python3 research/plot_tradeoff.py --csv path/to/Suicide_Detection.csv
"""
import argparse, json, os, sys
import numpy as np
from sklearn.model_selection import train_test_split
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_evaluation as v1, web_text, train_with_web_text as tw   # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--csv", required=True); ap.add_argument("--seed", type=int, default=42)
a = ap.parse_args()
A = os.path.join(HERE, "results", "model_reddit_only_v1.json"); B = os.path.join(ROOT, "model", "model.json")
mb = json.load(open(B))

df = v1.load(a.csv, 0, a.seed)
_, test = train_test_split(df, test_size=0.2, stratify=df.y, random_state=a.seed)
docs = web_text.load_web_documents(a.seed)
_, _, w_te = web_text.split_docs(docs, a.seed)
texts = list(test.text) + [d["text"] for d in w_te]
n = len(test); yt = test.y.values

def split(sc): return ({"max": sc["max"][:n], "second": sc["second"][:n]}, {"max": sc["max"][n:], "second": sc["second"][n:]})
(kA, wA), (kB, wB) = split(tw.score_pages(texts, A)), split(tw.score_pages(texts, B))

def curve(k, w, rule):
    xs = [100 * tw.ml_hit(w, t, rule).mean() for t in tw.GRID]
    ys = [tw.ml_hit(k, t, rule)[yt == 1].mean() for t in tw.GRID]
    return xs, ys

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(8.4, 4.8))
for (k, w, rule, color, label) in [(kA, wA, "max", "#C0392B", "Reddit-only model (v1)"),
                                   (kB, wB, "max", "#2A7F6F", "+ everyday web text"),
                                   (kB, wB, "second", "#1B2A4A", "+ web text + two-window rule (shipped)")]:
    xs, ys = curve(k, w, rule); ax.plot(xs, ys, color=color, linewidth=2.2, label=label)

p1 = (100 * tw.ml_hit(wA, 0.24, "max").mean(), tw.ml_hit(kA, 0.24, "max")[yt == 1].mean())
p2 = (100 * tw.ml_hit(wB, mb["threshold"], mb["page_rule"]).mean(), tw.ml_hit(kB, mb["threshold"], mb["page_rule"])[yt == 1].mean())
ax.scatter(*p1, color="#C0392B", s=70, zorder=5); ax.scatter(*p2, color="#1B2A4A", s=70, zorder=5)
box = dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.9)
ax.annotate(f"v1 as it was:\n{p1[0]:.0f}% of ordinary pages flagged,\n{p1[1]*100:.0f}% of distress caught", p1, xytext=(-135, -175),
            textcoords="offset points", fontsize=9, color="#C0392B", bbox=box, arrowprops=dict(arrowstyle="-", color="#C0392B"))
ax.annotate(f"v2 shipped:\n{p2[0]:.1f}% of ordinary pages flagged,\n{p2[1]*100:.0f}% of distress caught", p2, xytext=(30, 40),
            textcoords="offset points", fontsize=9, color="#1B2A4A", bbox=box, arrowprops=dict(arrowstyle="-", color="#1B2A4A"))
ax.set_xscale("symlog", linthresh=1.0)
ax.set_xlim(0, 60); ax.set_ylim(0.5, 1.09); ax.set_yticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
ax.set_xticks([0, 0.5, 1, 2, 5, 10, 20, 40]); ax.set_xticklabels(["0", "0.5", "1", "2", "5", "10", "20", "40"])
ax.set_xlabel("Ordinary web pages falsely flagged (%)   \u2190 better   (scale stretches the small values)")
ax.set_ylabel("Distress posts caught   better \u2192")
ax.set_title("Adding everyday text to training: same detection, far fewer false alarms")
ax.legend(fontsize=8.8, loc="lower right", frameon=False); ax.grid(alpha=0.25)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(os.path.join(HERE, "results", "false_alarm_tradeoff.png"), dpi=200)
print("v1 point:", [round(x, 3) for x in p1], "| v2 point:", [round(x, 3) for x in p2])
