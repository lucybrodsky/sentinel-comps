"""
research/v4/export_model.py

Writes the chosen model variant to model/model.json (the file the extension
loads), then checks that the extension's JavaScript gives the same scores
as Python on sample texts.

Usage: python3 research/v4/export_model.py --cache /path/to/cache --variant E40sub
"""
import argparse
import datetime
import json
import os
import pickle
import subprocess
import sys
import tempfile

import numpy as np
from sklearn.feature_extraction.text import CountVectorizer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import lab                     # noqa: E402
import corpora                 # noqa: E402
import run_evaluation as v1    # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--variant", required=True)
    a = ap.parse_args()

    meta = pickle.load(open(os.path.join(a.cache, "meta.pkl"), "rb"))
    names = meta["names"]
    kinds = [t["kind"] for t in meta["Tm"]]
    model = pickle.load(open(os.path.join(a.cache, "models.pkl"), "rb"))[a.variant]
    best = json.load(open(os.path.join(a.cache, "tuning.json")))[a.variant]["best"]

    terms = [str(names[i]) for i in model["feats"]]
    n_posts = kinds.count("post")
    n_legacy = kinds.count("legacy_window")
    n_new = kinds.count("neg_window") + kinds.count("neg_block")
    out = {
        "format": "sentinel-tfidf-logreg-v1",
        "version": "0.4",
        "variant": a.variant,
        "trained_on": (f"Suicide_Detection.csv ({n_posts} Reddit posts) + {n_legacy + n_new} pieces of everyday text "
                       f"(news, books, speeches, reviews, tweets, chat, job postings, counsellor answers), "
                       f"{datetime.date.today().isoformat()}"),
        "ngram_max": 2,
        "sublinear_tf": bool(model["sublinear"]),
        "threshold": best["cutoff"],
        "page_rule": best["rule"],
        "min_segment_tokens": int(best["min_tok"]),
        "intercept": round(model["intercept"], 6),
        "vocab": {t: i for i, t in enumerate(terms)},
        "idf": [round(float(x), 6) for x in model["idf"]],
        "coef": [round(float(x), 6) for x in model["coef"]],
    }
    path = os.path.join(ROOT, "model", "model.json")
    json.dump(out, open(path, "w"), separators=(",", ":"))
    print(f"wrote {path}: {len(terms)} features, cutoff {out['threshold']}, rule {out['page_rule']}, "
          f"min segment {out['min_segment_tokens']} words, {os.path.getsize(path)/1e6:.1f} MB")

    # ---- parity: Python vs the extension's JavaScript, on everyday texts (max 100 words each)
    pages = [p for p in corpora.load_new() if p["split"] == "val"][:400]
    texts = [" ".join(v1.tokenize(" ".join(p["blocks"]))[:100]) for p in pages]
    cv = CountVectorizer(tokenizer=v1.tokenize, lowercase=False, token_pattern=None, ngram_range=(1, 2),
                         vocabulary=out["vocab"], dtype=np.int32)
    X = cv.transform(texts).tocsr()
    m2 = {"feats": np.arange(len(terms)), "idf": np.array(out["idf"]), "coef": np.array(out["coef"]),
          "intercept": out["intercept"], "sublinear": out["sublinear_tf"]}
    py = lab.score(m2, X)
    with tempfile.TemporaryDirectory() as td:
        fin, fout = os.path.join(td, "in.json"), os.path.join(td, "out.json")
        json.dump({"texts": texts}, open(fin, "w"))
        js = ("const C=require(process.argv[1]);const fs=require('fs');"
              "const m=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));"
              "const t=JSON.parse(fs.readFileSync(process.argv[3],'utf8')).texts;"
              "fs.writeFileSync(process.argv[4],JSON.stringify(t.map(x=>C.mlScore(x,m))));")
        subprocess.run(["node", "-e", js, os.path.join(ROOT, "classifier.js"), path, fin, fout], check=True)
        jsv = np.array(json.load(open(fout)))
    diff = float(np.max(np.abs(py - jsv)))
    print(f"parity on {len(texts)} texts: largest Python-vs-JavaScript difference = {diff:.2e}")
    assert diff < 1e-4, "JavaScript and Python disagree"
    json.dump({"variant": a.variant, "validation_choice": best, "parity_max_abs_diff": diff, "features": len(terms)},
              open(os.path.join(ROOT, "research", "results", "v04_model_choice.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
