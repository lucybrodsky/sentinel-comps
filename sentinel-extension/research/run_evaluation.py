"""
research/run_evaluation.py

Evaluates Sentinel's classifiers on a labeled dataset and exports an ML
model the browser extension can run.

What it does, in order:
  1. Loads a CSV with a `text` column and a `class` column
     ("suicide" / "non-suicide"), e.g. Kaggle's Suicide_Detection.csv or
     the smaller sample made with tools/make-sample.html.
  2. Splits it 80% train / 20% test (stratified, fixed seed -> reproducible).
  3. Scores the extension's REAL keyword classifier (classifier.js, run via
     Node) on the test set, with and without the protective allowlist.
  4. Trains a TF-IDF + logistic regression model on the training set and
     scores it on the same test set.
  5. Exports the model to ../model/model.json and checks that the browser
     (JavaScript) version produces the same scores as Python.
  6. Writes results/results.md, results/metrics.json and charts.

Privacy: nothing here prints or saves the text of any post. Results are
aggregate numbers and single-word model features only.

Usage (from the sentinel-extension folder):
    python3 research/run_evaluation.py --csv path/to/file.csv
Options:
    --max-rows N     randomly use at most N rows (balanced), for speed
    --seed S         random seed (default 42)
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RESULTS = os.path.join(HERE, "results")
MODEL_PATH = os.path.join(RESULTS, "model_kaggle_only.json")   # v1 baseline; the shipped model is made by train_with_web_text.py
JS_BATCH = os.path.join(HERE, "js_batch.js")

TOKEN_RE = re.compile(r"[a-z']+")


def tokenize(text):
    """MUST match tokenize() in classifier.js."""
    return TOKEN_RE.findall(str(text).lower())


def metrics(y_true, y_pred):
    p, r, f, _ = precision_recall_fscore_support(
        y_true, y_pred, average="binary", zero_division=0)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {"precision": round(float(p), 4), "recall": round(float(r), 4),
            "f1": round(float(f), 4), "tp": int(tp), "fp": int(fp),
            "fn": int(fn), "tn": int(tn)}


def run_js(texts, model_path=None):
    with tempfile.TemporaryDirectory() as d:
        inp, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(inp, "w") as f:
            json.dump({"texts": list(texts), "model_path": model_path}, f)
        subprocess.run(["node", JS_BATCH, inp, out], check=True)
        with open(out) as f:
            return json.load(f)


def load(csv_path, max_rows, seed):
    df = pd.read_csv(csv_path)
    cols = {c.lower(): c for c in df.columns}
    if "text" not in cols or "class" not in cols:
        sys.exit(f"Expected columns 'text' and 'class', found: {list(df.columns)}")
    df = df[[cols["text"], cols["class"]]].rename(
        columns={cols["text"]: "text", cols["class"]: "class"})
    df = df.dropna()
    df["class"] = df["class"].astype(str).str.strip().str.lower()
    df = df[df["class"].isin(["suicide", "non-suicide"])]
    df["y"] = (df["class"] == "suicide").astype(int)
    if max_rows and len(df) > max_rows:
        per = max_rows // 2
        df = (df.groupby("y", group_keys=False)
                .apply(lambda g: g.sample(min(per, len(g)), random_state=seed)))
    return df.reset_index(drop=True)


def make_charts(results, top_pos, top_neg):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = [n for n in results if "allowlist" not in n]
    fig, ax = plt.subplots(figsize=(10, 4.4))
    x = np.arange(len(names))
    w = 0.26
    for i, (k, color) in enumerate([("precision", "#1B2A4A"),
                                    ("recall", "#2A7F6F"),
                                    ("f1", "#E8734A")]):
        vals = [results[n][k] for n in names]
        bars = ax.bar(x + (i - 1) * w, vals, w, label=k.capitalize(), color=color)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.2f}",
                    ha="center", va="bottom", fontsize=8)
    ax.axhline(0.80, color="#999999", linestyle="--", linewidth=1,
               label="Proposal's F1 target (0.80)")
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.set_ylim(0, 1.08)
    ax.set_title("Sentinel classifiers on held-out test set")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4,
              fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "classifier_comparison.png"), dpi=200)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(9, 4.5))
    for ax, (title, feats, color) in zip(
            axes, [("Pushes toward 'suicide' label", top_pos, "#C0392B"),
                   ("Pushes toward 'non-suicide' label", top_neg, "#2A7F6F")]):
        words = [w for w, _ in feats][::-1]
        vals = [abs(v) for _, v in feats][::-1]
        ax.barh(words, vals, color=color)
        ax.set_title(title, fontsize=10)
        ax.tick_params(axis="y", labelsize=8)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("What the ML model learned (top 15 features each way)")
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "model_features.png"), dpi=200)
    plt.close(fig)


def threshold_chart(curve, chosen):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = [c[0] for c in curve]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.plot(t, [c[1] for c in curve], color="#1B2A4A", label="Precision (flags that are correct)")
    ax.plot(t, [c[2] for c in curve], color="#2A7F6F", label="Recall (distress posts caught)")
    ax.plot(t, [c[4] for c in curve], color="#E8734A", linestyle="--", label="F2 (recall counts double)")
    ax.axvline(0.5, color="#999999", linestyle=":", linewidth=1)
    ax.text(0.505, 0.62, "default\n0.50", fontsize=8, color="#777777")
    ax.axvline(chosen, color="#C0392B", linewidth=1.2)
    ax.text(chosen + 0.005, 0.70, f"chosen\n{chosen:.2f}", fontsize=8, color="#C0392B")
    ax.set_xlabel("Cutoff: flag the page if the model's score is at least this")
    ax.set_ylim(0.6, 1.01)
    ax.set_title("Choosing the cutoff on validation data (not the test set)")
    ax.legend(fontsize=8, loc="lower left", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "threshold_tradeoff.png"), dpi=200)
    plt.close(fig)


CHROME_WORDS = ("Home Popular All Explore Sign in Log in Get app Create post Share Save Hide "
    "Report Reply Award More replies Sort by Best Top New Controversial Old Community info "
    "Members Online Rules Moderators About Privacy Policy User Agreement Terms Cookie "
    "settings Advertise Help Blog Careers Press Search Notifications Settings Trending today "
    "Recommended for you upvote downvote comments Join Following").split()


def clutter_test(test, seed, threshold):
    """Real pages wrap posts in menus/buttons. Surround test posts with N
    words of website clutter and measure detection, comparing scoring the
    whole page at once vs. the extension's windowed scoring."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rng = np.random.default_rng(seed)
    n = min(3000, int(test.y.sum()), int((1 - test.y).sum()))
    pos = test[test.y == 1].text.sample(n, random_state=seed).tolist()
    neg = test[test.y == 0].text.sample(n, random_state=seed).tolist()

    def pad(t, k):
        a = " ".join(rng.choice(CHROME_WORDS, k // 2))
        b = " ".join(rng.choice(CHROME_WORDS, k - k // 2))
        return f"{a} {t} {b}"

    rows = []
    for k in [0, 100, 300, 1000]:
        r = run_js([pad(t, k) if k else t for t in pos + neg], MODEL_PATH)
        whole = np.array(r["ml_score"]) >= threshold
        win, hyb = np.array(r["ml_flag"]), np.array(r["hybrid"])
        rows.append({"extra words": k,
                     "whole-page ML recall": whole[:n].mean(),
                     "windowed ML recall": win[:n].mean(),
                     "windowed hybrid recall": hyb[:n].mean(),
                     "whole-page FP": whole[n:].mean(),
                     "windowed ML FP": win[n:].mean(),
                     "windowed hybrid FP": hyb[n:].mean()})
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(RESULTS, "page_clutter_test.csv"), index=False)

    fig, ax = plt.subplots(figsize=(8, 4.2))
    xs = out["extra words"].astype(str)
    ax.plot(xs, out["whole-page ML recall"], "o-", color="#C0392B", label="Score whole page at once (before)")
    ax.plot(xs, out["windowed ML recall"], "o-", color="#2A7F6F", label="Score 100-word windows (after)")
    ax.plot(xs, out["windowed hybrid recall"], "o--", color="#1B2A4A", label="Windows + keywords (hybrid)")
    for x, v in zip(xs, out["whole-page ML recall"]):
        ax.annotate(f"{v:.0%}", (x, v), textcoords="offset points", xytext=(0, 8),
                    ha="center", fontsize=8, color="#C0392B")
    for i, (x, v) in enumerate(zip(xs, out["windowed ML recall"])):
        if i:
            ax.annotate(f"{v:.0%}", (x, v), textcoords="offset points", xytext=(0, -15),
                        ha="center", fontsize=8, color="#2A7F6F")
    ax.set_ylim(-0.03, 1.08)
    ax.set_ylabel("Share of distress posts caught (recall)")
    ax.set_xlabel("Words of website clutter (menus, buttons) around the post")
    ax.set_title("Real pages are noisy: scoring in windows keeps detection working")
    ax.legend(fontsize=8, loc="lower left", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "page_clutter_test.png"), dpi=200)
    plt.close(fig)
    return out, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--max-rows", type=int, default=0)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)

    print("Loading data...")
    df = load(args.csv, args.max_rows, args.seed)
    print(f"  {len(df)} posts ({int(df.y.sum())} suicide / {int((1 - df.y).sum())} non-suicide)")

    train, test = train_test_split(df, test_size=0.2, stratify=df.y,
                                   random_state=args.seed)
    # Hold out 10% of TRAINING data as a validation set for choosing the
    # cutoff. The test set is never used to make any decision.
    fit, val = train_test_split(train, test_size=0.1, stratify=train.y,
                                random_state=args.seed)
    print(f"  train={len(fit)}  validation={len(val)}  test={len(test)}")

    print("Training TF-IDF + logistic regression...")
    vec = TfidfVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None,
                          ngram_range=(1, 2), min_df=3, max_features=20000)
    Xtr = vec.fit_transform(fit.text)
    clf = LogisticRegression(max_iter=2000, C=1.0)
    clf.fit(Xtr, fit.y)
    py_scores = clf.predict_proba(vec.transform(test.text))[:, 1]

    vocab = {term: int(i) for term, i in vec.vocabulary_.items()}
    model = {
        "format": "sentinel-tfidf-logreg-v1",
        "trained_on": f"{os.path.basename(args.csv)} ({len(fit)} training posts, {date.today().isoformat()})",
        "ngram_max": 2,
        "threshold": 0.5,
        "intercept": float(clf.intercept_[0]),
        "vocab": vocab,
        "idf": [round(float(v), 6) for v in vec.idf_],
        "coef": [round(float(v), 6) for v in clf.coef_[0]],
    }
    with open(MODEL_PATH, "w") as f:
        json.dump(model, f, separators=(",", ":"))

    print("Choosing the cutoff on the validation set (maximize F2)...")
    vjs = run_js(val.text.tolist(), MODEL_PATH)
    vscore, vy = np.array(vjs["ml_page_score"]), val.y.values
    grid = np.round(np.arange(0.05, 0.951, 0.01), 2)
    curve = []
    for t in grid:
        m = metrics(vy, (vscore >= t).astype(int))
        p_, r_ = m["precision"], m["recall"]
        f2 = 5 * p_ * r_ / (4 * p_ + r_) if (p_ + r_) else 0.0
        curve.append((t, p_, r_, m["f1"], f2))
    best = max(curve, key=lambda c: c[4])
    threshold = float(best[0])
    model["threshold"] = threshold
    with open(MODEL_PATH, "w") as f:
        json.dump(model, f, separators=(",", ":"))
    print(f"  chosen cutoff {threshold:.2f} (validation precision {best[1]:.2f}, "
          f"recall {best[2]:.2f}, F2 {best[4]:.3f})")
    print(f"  exported {len(vocab)} features -> model/model.json "
          f"({os.path.getsize(MODEL_PATH) / 1024:.0f} KB)")
    threshold_chart(curve, threshold)

    print("Scoring the extension's JavaScript classifier on the test set...")
    js = run_js(test.text.tolist(), MODEL_PATH)
    js_scores = np.array(js["ml_score"])
    max_diff = float(np.max(np.abs(js_scores - py_scores)))
    parity_ok = max_diff < 1e-3
    print(f"  JS vs Python max score difference: {max_diff:.2e} "
          f"({'OK' if parity_ok else 'MISMATCH'})")

    y = test.y.values
    results = {
        "Old keyword\nlist": metrics(y, np.array(js["keywords_old"]).astype(int)),
        "New keyword\nlist": metrics(y, np.array(js["keywords"]).astype(int)),
        "New keywords\n+allowlist": metrics(y, np.array(js["keywords_allowlist"]).astype(int)),
        "ML model\n(cutoff 0.50)": metrics(y, (np.array(js["ml_page_score"]) >= 0.5).astype(int)),
        f"ML model\n(cutoff {threshold:.2f})": metrics(y, np.array(js["ml_flag"]).astype(int)),
        f"ML (cutoff {threshold:.2f})\n+allowlist": metrics(y, np.array(js["ml_allowlist"]).astype(int)),
        f"Hybrid\n(cutoff {threshold:.2f})": metrics(y, np.array(js["hybrid"]).astype(int)),
        f"Hybrid (cutoff {threshold:.2f})\n+allowlist": metrics(y, np.array(js["hybrid_allowlist"]).astype(int)),
    }
    kw_flags_pos = np.array(js["keywords"])[test.y.values == 1]
    no_kw_share = float(1 - kw_flags_pos.mean()) if len(kw_flags_pos) else float("nan")

    names = vec.get_feature_names_out()
    order = np.argsort(clf.coef_[0])
    top_pos = [(names[i], float(clf.coef_[0][i])) for i in order[::-1][:15]]
    top_neg = [(names[i], float(clf.coef_[0][i])) for i in order[:15]]

    make_charts(results, top_pos, top_neg)
    print("Running page-clutter experiment...")
    clutter, n_clutter = clutter_test(test, args.seed, threshold)

    flat = {k.replace("\n", " "): v for k, v in results.items()}
    summary = {
        "dataset": os.path.basename(args.csv), "n_total": len(df),
        "n_train": len(fit), "n_validation": len(val), "n_test": len(test), "seed": args.seed,
        "threshold": threshold, "threshold_rule": "max F2 on validation",
        "results": flat, "js_python_parity_max_diff": max_diff,
        "share_of_suicide_posts_with_no_keyword": round(no_kw_share, 4),
        "top_positive_features": top_pos, "top_negative_features": top_neg,
    }
    with open(os.path.join(RESULTS, "metrics.json"), "w") as f:
        json.dump(summary, f, indent=2)

    lines = [
        "# Sentinel classifier evaluation", "",
        f"- Dataset: `{os.path.basename(args.csv)}` - {len(df)} posts, "
        f"{len(fit)} train / {len(val)} validation / {len(test)} test (stratified, seed {args.seed})",
        f"- Run date: {date.today().isoformat()}",
        f"- Model cutoff: {threshold:.2f}, chosen on a separate validation set ({len(val)} posts held "
        "out of training) by maximizing F2, which counts recall twice as much as precision, "
        "per the proposal's priority on catching distress. The test set was not used for this.",
        f"- Browser/Python model parity: max score difference {max_diff:.1e} "
        f"({'matches' if parity_ok else 'MISMATCH - investigate'})", "",
        "| Classifier | Precision | Recall | F1 | False positives | Missed (false negatives) |",
        "|---|---|---|---|---|---|",
    ]
    for k, v in flat.items():
        lines.append(f"| {k} | {v['precision']:.2f} | {v['recall']:.2f} | "
                     f"{v['f1']:.2f} | {v['fp']} | {v['fn']} |")
    lines += [
        "", f"Share of 'suicide'-labeled test posts containing none of the keywords: "
        f"{no_kw_share:.0%}", "",
        "## What these labels mean (read before presenting)",
        "The 'suicide' label means a post came from r/SuicideWatch (or r/depression, "
        "depending on the dataset version); 'non-suicide' means it came from "
        "r/teenagers. That measures whether text is *about personal suicidal distress*, "
        "not whether content *promotes harm*, and it covers suicide only, not eating "
        "disorders. Subreddit is also a noisy stand-in for a true label. A high score "
        "here shows the topic-detection half of Sentinel's two-signal design works; it "
        "does not show harm-direction detection works.", "",
        "## Page-clutter experiment",
        f"{n_clutter} distress and {n_clutter} non-distress test posts, surrounded by N "
        "random words of website clutter (menus, buttons, links), the way a real page "
        "wraps a post. 'Whole page' = score all text at once; 'windowed' = the "
        "extension's method (100-word windows, highest window wins).", "",
        "| Clutter words | Whole-page ML recall | Windowed ML recall | Windowed hybrid recall | Windowed ML false-positive rate |",
        "|---|---|---|---|---|",
    ] + [f"| {int(r['extra words'])} | {r['whole-page ML recall']:.0%} | {r['windowed ML recall']:.0%} | "
         f"{r['windowed hybrid recall']:.0%} | {r['windowed ML FP']:.1%} |" for _, r in clutter.iterrows()] + [
        "", "Clutter here is a single synthetic vocabulary, so this is a stress test, "
        "not a measurement of performance on real websites.", "",
        "## Top model features",
        "Toward 'suicide': " + ", ".join(w for w, _ in top_pos),
        "",
        "Toward 'non-suicide': " + ", ".join(w for w, _ in top_neg),
    ]
    with open(os.path.join(RESULTS, "results.md"), "w") as f:
        f.write("\n".join(lines) + "\n")

    print("\nRESULTS (test set)")
    print(f"{'Classifier':<22}{'Precision':>10}{'Recall':>8}{'F1':>7}{'FP':>8}{'FN':>8}")
    for k, v in flat.items():
        print(f"{k:<22}{v['precision']:>10.2f}{v['recall']:>8.2f}{v['f1']:>7.2f}"
              f"{v['fp']:>8}{v['fn']:>8}")
    print(f"\nWrote research/results/ and model/model.json")
    if not parity_ok:
        sys.exit("JS/Python mismatch - do not ship this model.")


if __name__ == "__main__":
    main()
