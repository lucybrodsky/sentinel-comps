"""
research/train_with_web_text.py

Fixes the false-alarm problem found in daily use (email, calculators, job
listings, Google pages flagged as harmful) and measures whether the fix works.

THE PROBLEM
  The v1 model learned from Reddit only. Its "normal" examples were one teen
  subreddit, so everyday adult text (jobs, money, work, planning) looked
  suspicious to it.

THE FIX (tested here, not assumed)
  1. Add real everyday text (news, reviews, forums, general prose) as extra
     "normal" training examples, cut into the same 100-word windows the
     extension scores.
  2. Choose the cutoff from a FALSE-ALARM BUDGET on ordinary pages (default:
     1%, applied to the MODEL's own flags, measured on validation documents),
     instead of the old rule that only looked at Reddit posts.
  3. Optionally require two high-scoring windows on long pages.
  4. Keywords must EARN THEIR PLACE. A keyword from the published research on
     eating-disorder / self-harm language stays (the model has no training
     data for that language). An everyday suicide phrase stays only if it
     catches distress the model misses, or costs no false alarms on ordinary
     pages. Terms with an everyday meaning ("kms" = kilometers) go.

WHAT IS COMPARED (same splits, same held-out data for every row)
  v1        Kaggle-only model, old F2 cutoff              (what shipped before)
  ablation  Kaggle-only model, cutoff raised to the budget (isolates the effect
            of just changing the cutoff)
  v2        Kaggle + web text, cutoff from the budget      (the fix)
  v2-2win   v2 plus the two-window rule

HELD OUT, NEVER TRAINED ON: Kaggle test posts, web-text test documents, the
pages that were falsely flagged in real use, and some stand-in pages.

Nothing here prints or saves the text of any post.

Usage:
    python3 research/train_with_web_text.py --csv path/to/Suicide_Detection.csv
"""
import argparse
import json
import os
import sys
import subprocess
import tempfile
from datetime import date

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_evaluation as v1   # noqa: E402  (reuses its loader, metrics, and JS bridge)
import web_text               # noqa: E402

RESULTS = v1.RESULTS
FINAL_MODEL = os.path.join(ROOT, "model", "model.json")
GRID = np.round(np.arange(0.05, 0.99, 0.01), 2)


# ----------------------------------------------------------------------
# model training / export
# ----------------------------------------------------------------------
def train(texts, y):
    vec = TfidfVectorizer(tokenizer=v1.tokenize, lowercase=False, token_pattern=None,
                          ngram_range=(1, 2), min_df=3, max_features=20000)
    X = vec.fit_transform(texts)
    clf = LogisticRegression(max_iter=2000, C=1.0)
    clf.fit(X, y)
    return vec, clf


def export(vec, clf, path, trained_on, threshold=0.5, rule="max"):
    model = {
        "format": "sentinel-tfidf-logreg-v1",
        "trained_on": trained_on,
        "ngram_max": 2,
        "threshold": float(threshold),
        "page_rule": rule,
        "intercept": float(clf.intercept_[0]),
        "vocab": {t: int(i) for t, i in vec.vocabulary_.items()},
        "idf": [round(float(v), 6) for v in vec.idf_],
        "coef": [round(float(v), 6) for v in clf.coef_[0]],
    }
    with open(path, "w") as f:
        json.dump(model, f, separators=(",", ":"))
    return model


def score_pages(texts, model_path):
    """Score pages with the extension's real JavaScript (fast path).
    Returns max-window score, second-highest-window score, and the list of
    keyword terms found on each page."""
    with tempfile.TemporaryDirectory() as d:
        inp, out = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(inp, "w") as f:
            json.dump({"texts": list(texts), "model_path": model_path, "fast": True}, f)
        subprocess.run(["node", v1.JS_BATCH, inp, out], check=True)
        r = json.load(open(out))
    return {"max": np.array(r["ml_page_max"]), "second": np.array(r["ml_page_second"]),
            "terms": r["terms"], "old_kw": np.array(r["keywords_old"], dtype=bool)}


# ----------------------------------------------------------------------
# decisions
# ----------------------------------------------------------------------
def kwmask(terms, keep=None):
    """True where a page matches any (kept) keyword term."""
    if keep is None:
        return np.array([len(h) > 0 for h in terms])
    ks = set(keep)
    return np.array([any(t in ks for t in h) for h in terms])


def ml_hit(sc, t, rule):
    return (sc["max"] if rule == "max" else sc["second"]) >= t


def cutoff_for_budget(sc_web_val, rule, budget):
    """Smallest cutoff at which the MODEL flags at most `budget` of ordinary
    validation documents."""
    for t in GRID:
        if ml_hit(sc_web_val, t, rule).mean() <= budget:
            return float(t)
    return float(GRID[-1])


def cutoff_f2(scores, y):
    """The v1 rule: maximize F2 (recall counts double) on Reddit validation posts."""
    best_t, best = 0.5, -1
    for t in GRID:
        m = v1.metrics(y, (scores >= t).astype(int))
        p, r = m["precision"], m["recall"]
        f2 = 5 * p * r / (4 * p + r) if (p + r) else 0
        if f2 > best:
            best, best_t = f2, float(t)
    return best_t


# ----------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--budget", type=float, default=0.01,
                    help="max false-alarm rate on ordinary web pages (default 1%%)")
    args = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(os.path.dirname(FINAL_MODEL), exist_ok=True)
    rng = np.random.default_rng(args.seed)

    # ---------- data ----------
    print("Loading Reddit data...")
    df = v1.load(args.csv, 0, args.seed)
    train_all, test = train_test_split(df, test_size=0.2, stratify=df.y, random_state=args.seed)
    fit, val = train_test_split(train_all, test_size=0.1, stratify=train_all.y, random_state=args.seed)
    print(f"  Reddit: fit={len(fit)} val={len(val)} test={len(test)}")

    print("Loading everyday web text (NLTK corpora)...")
    docs = web_text.load_web_documents(args.seed)
    w_tr, w_val, w_te = web_text.split_docs(docs, args.seed)
    windows = web_text.training_windows(w_tr, seed=args.seed)
    print(f"  web documents: train={len(w_tr)} val={len(w_val)} test={len(w_te)} | training windows: {len(windows)}")

    real = json.load(open(os.path.join(HERE, "data", "real_false_positives.json")))
    stand = json.load(open(os.path.join(HERE, "data", "stand_in_pages.json")))

    # clutter test sets: Reddit test posts wrapped in menus/buttons
    n_c = 3000
    cpos = test[test.y == 1].text.sample(n_c, random_state=args.seed).tolist()
    cneg = test[test.y == 0].text.sample(n_c, random_state=args.seed).tolist()

    def pad(t, k):
        a = " ".join(rng.choice(v1.CHROME_WORDS, k // 2))
        b = " ".join(rng.choice(v1.CHROME_WORDS, k - k // 2))
        return f"{a} {t} {b}"
    clutter_texts = [pad(t, 300) for t in cpos + cneg]

    # ---------- train two models ----------
    tmp = tempfile.mkdtemp()
    print("Training A: Reddit only (the previous version)...")
    vecA, clfA = train(fit.text, fit.y)
    pathA = os.path.join(tmp, "A.json")
    export(vecA, clfA, pathA, "reddit-only")

    print("Training B: Reddit + everyday web text...")
    textsB = list(fit.text) + windows
    yB = np.concatenate([fit.y.values, np.zeros(len(windows), dtype=int)])
    vecB, clfB = train(textsB, yB)
    pathB = os.path.join(tmp, "B.json")
    trained_on = (f"Suicide_Detection.csv ({len(fit)} posts) + {len(windows)} everyday web-text windows "
                  f"(Brown, Reuters, Movie Reviews, NLTK webtext), {date.today().isoformat()}")
    export(vecB, clfB, pathB, trained_on)

    # ---------- score everything with the extension's own code ----------
    groups = {
        "k_val": list(val.text), "k_test": list(test.text),
        "w_val": [d["text"] for d in w_val], "w_test": [d["text"] for d in w_te],
        "real": [d["text"] for d in real], "stand": [d["text"] for d in stand],
        "clutter": clutter_texts,
    }
    order = list(groups.keys())
    all_texts = [t for g in order for t in groups[g]]
    bounds, pos = {}, 0
    for g in order:
        bounds[g] = (pos, pos + len(groups[g])); pos += len(groups[g])

    scores = {}
    for name, path in (("A", pathA), ("B", pathB)):
        print(f"Scoring all pages with model {name} (extension JavaScript)...")
        r = score_pages(all_texts, path)
        scores[name] = {g: {"max": r["max"][a:b], "second": r["second"][a:b], "terms": r["terms"][a:b]}
                        for g, (a, b) in bounds.items()}
    terms = {g: scores["A"][g]["terms"] for g in order}      # keyword matches do not depend on the model

    # JS vs Python parity check on model B (full mode, raw whole-text score)
    idx = rng.choice(len(test), 2000, replace=False)
    raw = v1.run_js([test.text.iloc[i] for i in idx], pathB)["ml_score"]
    py = clfB.predict_proba(vecB.transform([test.text.iloc[i] for i in idx]))[:, 1]
    parity = float(np.max(np.abs(np.array(raw) - py)))
    print(f"  JS vs Python max score difference (model B): {parity:.1e} ({'OK' if parity < 1e-3 else 'MISMATCH'})")

    # ---------- choose operating point on VALIDATION data only ----------
    yv, yt = val.y.values, test.y.values
    tA_f2 = cutoff_f2(scores["A"]["k_val"]["max"], yv)
    tA_b = cutoff_for_budget(scores["A"]["w_val"], "max", args.budget)
    tB_max = cutoff_for_budget(scores["B"]["w_val"], "max", args.budget)
    tB_2 = cutoff_for_budget(scores["B"]["w_val"], "second", args.budget)
    rec_val = lambda M, t, rule: ml_hit(scores[M]["k_val"], t, rule)[yv == 1].mean()
    rule_B = "second" if rec_val("B", tB_2, "second") > rec_val("B", tB_max, "max") + 0.005 else "max"
    tB = tB_2 if rule_B == "second" else tB_max
    print(f"  cutoffs: v1 {tA_f2:.2f} | Reddit-only @budget {tA_b:.2f} | v2 {tB_max:.2f} | v2 two-window {tB_2:.2f} "
          f"-> ship rule '{rule_B}' at {tB:.2f}")

    # ---------- keywords must earn their place (validation data only) ----------
    terms_meta = json.loads(subprocess.run(
        ["node", "-e", "console.log(JSON.stringify(require('./classifier.js').KEYWORD_TERMS))"],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    AMBIGUOUS = {"kms"}                                       # everyday meaning: kilometers (judged in advance)
    ml_val = ml_hit(scores["B"]["k_val"], tB, rule_B)
    distress = yv == 1
    audit = []
    for tm in terms_meta:
        t = tm["term"]
        in_val = np.array([t in h for h in terms["k_val"]])
        added = float((in_val & distress & ~ml_val).sum() / distress.sum())
        covers = float((in_val & distress).sum() / distress.sum())
        web_fa = int(sum(t in h for h in terms["w_val"]))
        if tm["source"] != "AUDIT":
            keep, why = True, "kept: published-research or seed term; the model has no training data for this language"
        elif t in AMBIGUOUS:
            keep, why = False, "dropped: has an everyday meaning (kilometers)"
        elif added < 0.005 and web_fa >= 1:
            keep, why = False, (f"dropped: adds only {added * 100:.2f} points of recall beyond the model, "
                                f"but fires on {web_fa} ordinary validation page(s)")
        else:
            keep, why = True, (f"kept: adds {added * 100:.2f} points of recall beyond the model; "
                               f"{web_fa} false alarm(s) on ordinary validation pages")
        audit.append({"term": t, "source": tm["source"], "covers": covers, "added": added,
                      "web_fa": web_fa, "keep": keep, "why": why})
    keep_terms = [a["term"] for a in audit if a["keep"]]
    drop_terms = [a["term"] for a in audit if not a["keep"]]
    print(f"  keywords kept: {len(keep_terms)} | dropped: {drop_terms}")
    kw_all = {g: kwmask(terms[g]) for g in order}
    kw_keep = {g: kwmask(terms[g], keep_terms) for g in order}

    # ---------- evaluate on TEST data ----------
    setups = [
        ("v1: Reddit-only model, old cutoff, original keywords", "A", tA_f2, "max", kw_all),
        ("Reddit-only model, cutoff from false-alarm budget", "A", tA_b, "max", kw_keep),
        ("v2: + everyday web text", "B", tB_max, "max", kw_keep),
        ("v2 + two-window rule", "B", tB_2, "second", kw_keep),
    ]
    ship_idx = 3 if rule_B == "second" else 2
    src_test = np.array([d["source"].split(":")[0] for d in w_te])
    fl = lambda M, g, t, rule, kw: ml_hit(scores[M][g], t, rule) | kw[g]
    rows = []
    for label, M, t, rule, kw in setups:
        f_k = fl(M, "k_test", t, rule, kw)
        m = v1.metrics(yt, f_k.astype(int))
        f_w = fl(M, "w_test", t, rule, kw)
        f_real, f_stand, f_cl = fl(M, "real", t, rule, kw), fl(M, "stand", t, rule, kw), fl(M, "clutter", t, rule, kw)
        sc_real = scores[M]["real"]["max" if rule == "max" else "second"]
        rows.append({
            "setup": label, "model": M, "cutoff": t, "rule": rule,
            "reddit_precision": m["precision"], "reddit_recall": m["recall"], "reddit_f1": m["f1"],
            "reddit_normal_fpr": float(f_k[yt == 0].mean()),
            "web_page_fpr": float(f_w.mean()),
            "web_fpr_by_source": {x: float(f_w[src_test == x].mean()) for x in sorted(set(src_test))},
            "real_flagged": int(f_real.sum()), "real_total": len(f_real),
            "stand_flagged": int(f_stand.sum()), "stand_total": len(f_stand),
            "clutter_recall": float(f_cl[:n_c].mean()), "clutter_fpr": float(f_cl[n_c:].mean()),
            "real_scores": [float(x) for x in sc_real],
        })

    # ---------- let the user pick a different tradeoff ----------
    tradeoff = []
    for b in (0.005, 0.01, 0.02, 0.05):
        tb = cutoff_for_budget(scores["B"]["w_val"], rule_B, b)
        tradeoff.append({"budget": b, "cutoff": tb,
                         "web_fa": float(ml_hit(scores["B"]["w_test"], tb, rule_B).mean()),
                         "recall": float(ml_hit(scores["B"]["k_test"], tb, rule_B)[yt == 1].mean())})

    # ---------- how the model's view of everyday words changed ----------
    probe = ["job", "work", "financial", "planning", "decision", "support", "help", "to", "money", "school", "game", "minecraft"]
    wA = {w: float(clfA.coef_[0][vecA.vocabulary_[w]]) for w in probe if w in vecA.vocabulary_}
    wB = {w: float(clfB.coef_[0][vecB.vocabulary_[w]]) for w in probe if w in vecB.vocabulary_}

    # ---------- curves (model only): false alarms on web pages vs. Reddit recall, on TEST data ----------
    def curve(M, rule):
        xs, ys = [], []
        for t in GRID:
            xs.append(float(ml_hit(scores[M]["w_test"], t, rule).mean()))
            ys.append(float(ml_hit(scores[M]["k_test"], t, rule)[yt == 1].mean()))
        return xs, ys
    curves = {"Reddit-only model": curve("A", "max"), "+ everyday web text": curve("B", "max"),
              "+ web text + two-window rule": curve("B", "second")}

    # ---------- export the shipped model ----------
    final = export(vecB, clfB, FINAL_MODEL, trained_on, threshold=tB, rule=rule_B)
    print(f"Shipped model/model.json: {len(final['vocab'])} features, cutoff {tB:.2f}, rule '{rule_B}', "
          f"{os.path.getsize(FINAL_MODEL) / 1024:.0f} KB")
    with open(os.path.join(RESULTS, "keyword_decisions.json"), "w") as f:
        json.dump({"keep": keep_terms, "drop": drop_terms, "audit": audit}, f, indent=2)

    # ---------- charts ----------
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8.2, 4.6))
    colors = {"Reddit-only model": "#C0392B", "+ everyday web text": "#2A7F6F", "+ web text + two-window rule": "#1B2A4A"}
    for name, (xs, ys) in curves.items():
        ax.plot([x * 100 for x in xs], ys, color=colors[name], linewidth=2, label=name)
    r0, r2 = rows[0], rows[ship_idx]
    v1_fa = float(ml_hit(scores["A"]["w_test"], tA_f2, "max").mean())
    v1_rec = float(ml_hit(scores["A"]["k_test"], tA_f2, "max")[yt == 1].mean())
    v2_fa = float(ml_hit(scores["B"]["w_test"], tB, rule_B).mean())
    v2_rec = float(ml_hit(scores["B"]["k_test"], tB, rule_B)[yt == 1].mean())
    ax.scatter([v1_fa * 100], [v1_rec], color="#C0392B", zorder=5, s=55)
    ax.annotate("v1 (before)", (v1_fa * 100, v1_rec), xytext=(-70, -4), textcoords="offset points", fontsize=8.5, color="#C0392B")
    ax.scatter([v2_fa * 100], [v2_rec], color="#2A7F6F", zorder=5, s=55)
    ax.annotate("v2 (shipped)", (v2_fa * 100, v2_rec), xytext=(8, -14), textcoords="offset points", fontsize=8.5, color="#2A7F6F")
    ax.set_xlim(-0.5, 45); ax.set_ylim(0.4, 1.02)
    ax.set_xlabel("Ordinary web pages flagged (%)   lower is better")
    ax.set_ylabel("Distress posts caught (recall)   higher is better")
    ax.set_title("Same detection, far fewer false alarms")
    ax.legend(fontsize=8.5, loc="lower right", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "false_alarm_tradeoff.png"), dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.6, 4.4))
    words = [w for w in probe if w in wA and w in wB]
    y = np.arange(len(words)); h = 0.38
    ax.barh(y - h / 2, [wA[w] for w in words], h, color="#C0392B", label="Before (Reddit only)")
    ax.barh(y + h / 2, [wB[w] for w in words], h, color="#2A7F6F", label="After (+ everyday text)")
    ax.axvline(0, color="#444", linewidth=0.8)
    ax.set_yticks(y); ax.set_yticklabels(words); ax.invert_yaxis()
    ax.set_xlabel("Pushes toward 'distress' (right) or toward 'normal' (left)")
    ax.set_title("Single words barely changed; the gain came from elsewhere (see plot_word_weights.py)")
    ax.legend(fontsize=8.5, frameon=False, loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "word_weights_before_after.png"), dpi=200); plt.close(fig)

    # ---------- write results ----------
    def pct(x): return f"{x * 100:.1f}%"
    L = ["# False-alarm reduction: results", "",
         f"Run date {date.today().isoformat()}. Reddit test posts: {len(test)}. Ordinary web-text test documents: {len(w_te)} "
         f"(never used for training or for choosing anything). The cutoff for each model was chosen on separate validation "
         f"documents so that the model flags at most {pct(args.budget)} of ordinary pages.", "",
         f"Shipped setting: cutoff {tB:.2f}, page rule '{rule_B}'. JS/Python score parity (model B): max difference {parity:.1e}.", "",
         "## Comparison (hybrid decision: model score OR kept keywords)", "",
         "| Setup | Cutoff | Reddit recall | Reddit precision | Normal Reddit posts flagged | Ordinary web pages flagged | The 3 real false alarms still flagged | Recall inside page clutter |",
         "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows):
        L.append(f"| {r['setup']}{' **(ships)**' if i == ship_idx else ''} | {r['cutoff']:.2f} | {r['reddit_recall']:.2f} | "
                 f"{r['reddit_precision']:.2f} | {pct(r['reddit_normal_fpr'])} | {pct(r['web_page_fpr'])} | "
                 f"{r['real_flagged']} of {r['real_total']} | {pct(r['clutter_recall'])} |")
    L += ["", "The three 'real false alarms' are pages that were falsely flagged during real use (two Handshake job listings "
          "and a bank posting with a wellbeing paragraph). They were never used in training.", "",
          "## Ordinary web pages flagged, by kind of text (test documents)", "",
          "| Setup | " + " | ".join(sorted(set(src_test))) + " |", "|---|" + "---|" * len(set(src_test))]
    for r in rows:
        L.append(f"| {r['setup']} | " + " | ".join(pct(r['web_fpr_by_source'][x]) for x in sorted(set(src_test))) + " |")
    L += ["", "## Pick your own tradeoff (shipped model; model score only)", "",
          "| False-alarm budget on ordinary pages | Cutoff | Ordinary pages flagged (test) | Distress posts caught (test) |", "|---|---|---|---|"]
    for t in tradeoff:
        L.append(f"| {pct(t['budget'])} | {t['cutoff']:.2f} | {pct(t['web_fa'])} | {t['recall']:.2f} |")
    L += ["", "## The pages that were falsely flagged in real use (page score; flagged if at or above the cutoff)", "",
          "| Page | " + " | ".join(f"{r['setup']} (cutoff {r['cutoff']:.2f})" for r in rows) + " |", "|---|" + "---|" * len(rows)]
    for i, d in enumerate(real):
        L.append(f"| {d['name']} | " + " | ".join(
            f"{r['real_scores'][i]:.2f}" for r in rows) + " |")
    L += ["", "## Stand-in pages (my guesses at page text; illustrative only, not real captures)", "",
          "| Setup | Flagged (of " + str(len(stand)) + ") |", "|---|---|"]
    for r in rows:
        L.append(f"| {r['setup']} | {r['stand_flagged']} |")
    L += ["", "## Keywords had to earn their place (validation data only)", "",
          "| Term | Source | Share of all distress posts it appears in | Extra distress caught beyond the model | False alarms on ordinary validation pages | Decision |",
          "|---|---|---|---|---|---|"]
    for a in audit:
        L.append(f"| {a['term']} | {a['source']} | {pct(a['covers'])} | {a['added'] * 100:.2f} pts | {a['web_fa']} | {a['why']} |")
    L += ["", "## How the model's view of individual words changed", "",
          "Note: single words like 'job' and 'work' did NOT become less suspicious (their weights rose slightly). "
          "The improvement comes from the model learning that much ordinary vocabulary is normal, which dilutes "
          "pages made of everyday words. See research/plot_word_weights.py.", "",
          "| Word | Before | After |", "|---|---|---|"]
    for w in probe:
        if w in wA and w in wB:
            L.append(f"| {w} | {wA[w]:+.2f} | {wB[w]:+.2f} |")
    L += ["", "## What real use looks like (the base-rate problem)", "",
          "Harmful pages are rare in real browsing. If 1 in 1,000 pages visited were truly harmful, the share of flags that are real would be:", "",
          "| Setup | Ordinary pages flagged | Recall | Flags that are real if 1 in 1,000 pages is harmful | If 1 in 100 |", "|---|---|---|---|---|"]
    for r in rows:
        f, rec = r["web_page_fpr"], r["reddit_recall"]
        pr = lambda p: (rec * p) / (rec * p + f * (1 - p)) if (rec * p + f * (1 - p)) > 0 else float("nan")
        L.append(f"| {r['setup']} | {pct(f)} | {rec:.2f} | {pr(0.001) * 100:.1f}% | {pr(0.01) * 100:.1f}% |")
    L += ["", "(The 1-in-1,000 and 1-in-100 rates are assumptions for illustration, not measurements.)", "",
          "## Limits of this evaluation", "",
          "- 'Ordinary web pages' here are news, reviews, forum posts and general prose from standard text collections, not modern "
          "web pages with menus, ads and app interfaces. Real-page behavior is only partly measured.",
          "- Job-listing, email and calculator text is covered only by the few pages in the real/stand-in sets.",
          "- Everything is English, and the harmful class is suicide-related Reddit posts only.",
          "- The false-alarm budget is a policy choice. The tradeoff table shows the alternatives."]
    with open(os.path.join(RESULTS, "false_alarm_results.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(RESULTS, "false_alarm_metrics.json"), "w") as f:
        json.dump({"rows": rows, "tradeoff": tradeoff, "word_weights_before": wA, "word_weights_after": wB,
                   "shipped": {"cutoff": tB, "rule": rule_B, "ship_idx": ship_idx}, "parity": parity,
                   "keywords_kept": keep_terms, "keywords_dropped": drop_terms}, f, indent=2)

    print("\nRESULTS (test data)")
    print(f"{'setup':<54}{'cut':>5}{'recall':>8}{'prec':>6}{'RedditFA':>9}{'WebFA':>7}{'real':>6}{'clutter':>9}")
    for r in rows:
        print(f"{r['setup']:<54}{r['cutoff']:>5.2f}{r['reddit_recall']:>8.2f}{r['reddit_precision']:>6.2f}"
              f"{r['reddit_normal_fpr'] * 100:>8.1f}%{r['web_page_fpr'] * 100:>6.1f}%{r['real_flagged']:>4}/{r['real_total']}"
              f"{r['clutter_recall'] * 100:>8.0f}%")
    if parity >= 1e-3:
        sys.exit("JS/Python mismatch: do not ship this model.")


if __name__ == "__main__":
    main()
