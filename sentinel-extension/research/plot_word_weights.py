"""
research/plot_word_weights.py

Shows how the model's view of individual words changed between the
Reddit-only model (v1) and the shipped model (v2). Needs no data files.

What it shows (and why the title is what it is): words like "job" did NOT
become less suspicious. The gain came from the model learning that a lot of
everyday vocabulary (news, business, film words) is normal, so pages made of
ordinary words dilute the few suspicious ones.
"""
import json, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
A = json.load(open(os.path.join(HERE, "results", "model_reddit_only_v1.json")))
B = json.load(open(os.path.join(ROOT, "model", "model.json")))
w = lambda m, t: m["coef"][m["vocab"][t]]

still_suspicious = ["job", "work", "planning", "help", "support"]
now_normal = ["film", "company", "market", "bank", "said", "the"]

import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.6), sharex=True)
for ax, words, title in [(axes[0], still_suspicious, "Still lean toward 'distress'\n(why a short job-style page can still be flagged)"),
                         (axes[1], now_normal, "Moved toward 'normal'\n(ordinary vocabulary that dilutes a page)")]:
    y = np.arange(len(words)); h = 0.38
    ax.barh(y - h / 2, [w(A, t) for t in words], h, color="#C0392B", label="Before (Reddit only)")
    ax.barh(y + h / 2, [w(B, t) for t in words], h, color="#2A7F6F", label="After (+ everyday text)")
    ax.axvline(0, color="#444", linewidth=0.8)
    ax.set_yticks(y); ax.set_yticklabels(words); ax.invert_yaxis()
    ax.set_title(title, fontsize=10.5); ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlabel("Pushes toward 'distress' (right) or 'normal' (left)", fontsize=9)
axes[1].legend(fontsize=8.5, frameon=False, loc="upper right")
fig.suptitle("The fix did not retrain single words like 'job'. It taught the model what ordinary text looks like.", fontsize=11.5)
fig.tight_layout(); fig.savefig(os.path.join(HERE, "results", "word_weights_before_after.png"), dpi=200)
print("saved")
