"""
research/keyword_audit.py

Checks each keyword against the TRAINING portion of the dataset (the same
80% split run_evaluation.py trains on; the test 20% is never touched), and
applies a rule fixed in advance:

  - Terms tagged AUDIT (everyday suicide-related words/phrases) are kept
    only if at least 30 training posts contain them AND at least 80% of
    those posts are distress-labeled.
  - Terms from published research (C16, M16) or the seed list (SEED) are
    kept regardless, because this dataset contains no eating-disorder or
    self-harm community content to judge them on. Their counts are still
    reported.

Writes research/results/keyword_audit.md. Prints no post text.
Usage: python3 research/keyword_audit.py --csv path/to/Suicide_Detection.csv
"""
import argparse, json, os, subprocess, tempfile
import pandas as pd
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MIN_POSTS, MIN_SHARE = 30, 0.80


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    df = pd.read_csv(a.csv)[["text", "class"]].dropna()
    df["y"] = (df["class"].str.strip().str.lower() == "suicide").astype(int)
    train, _ = train_test_split(df, test_size=0.2, stratify=df.y, random_state=a.seed)

    terms = json.loads(subprocess.run(
        ["node", "-e", "console.log(JSON.stringify(require('./classifier.js').KEYWORD_TERMS))"],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    with tempfile.TemporaryDirectory() as d:
        i, o = os.path.join(d, "i.json"), os.path.join(d, "o.json")
        json.dump({"texts": train.text.tolist(), "model_path": None, "keyword_terms": True}, open(i, "w"))
        subprocess.run(["node", os.path.join(HERE, "js_batch.js"), i, o], check=True)
        hits = json.load(open(o))["keyword_terms"]

    y = train.y.values
    n_distress = int(y.sum())
    rows = []
    for t in terms:
        idx = [j for j, h in enumerate(hits) if t["term"] in h]
        n = len(idx)
        share = float(y[idx].mean()) if n else float("nan")
        cover = float(y[idx].sum()) / n_distress if n else 0.0
        if t["source"] == "AUDIT":
            keep = n >= MIN_POSTS and share >= MIN_SHARE
            why = "kept" if keep else (f"dropped: only {n} posts" if n < MIN_POSTS
                                       else f"dropped: only {share:.0%} distress")
        else:
            keep, why = True, "kept (research/seed term; dataset can't judge it)"
        rows.append({"term": t["term"], "source": t["source"], "posts": n,
                     "share_distress": share, "covers_distress": cover, "decision": why})
    out = pd.DataFrame(rows)
    lines = ["# Keyword audit (training split only)", "",
             f"Rule (fixed in advance): AUDIT terms need >= {MIN_POSTS} posts and >= {MIN_SHARE:.0%} "
             "distress-labeled. Research/seed terms are kept regardless.", "",
             "| Term | Source | Training posts containing it | % distress | % of all distress posts it catches | Decision |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        sh = "-" if r["posts"] == 0 else f"{r['share_distress']:.0%}"
        lines.append(f"| {r['term']} | {r['source']} | {r['posts']} | {sh} | {r['covers_distress']:.1%} | {r['decision']} |")
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    open(os.path.join(HERE, "results", "keyword_audit.md"), "w").write("\n".join(lines) + "\n")
    print(out.to_string(index=False, formatters={"share_distress": lambda v: "-" if v != v else f"{v:.0%}",
                                                 "covers_distress": lambda v: f"{v:.1%}"}))


if __name__ == "__main__":
    main()
