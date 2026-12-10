"""
research/v4/tune.py

Trains the candidate models and, for each one, chooses its cutoff and
settings ON VALIDATION DATA under the rules in select_config.py.
Saves the models to <cache>/models.pkl and the table to <cache>/tuning.json.

Usage: python3 research/v4/tune.py --cache /path/to/cache --variants B,B40,...
"""
import argparse
import json
import os
import pickle
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lab            # noqa: E402
import select_config as sel  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))

# Counselling questions on these topics are everyday personal problems, not
# self-harm / suicide / eating / mood content, so they may be used as "ordinary" examples.
SAFE_TOPICS = {"relationships", "intimacy", "parenting", "family-conflict", "marriage", "workplace-relationships",
               "professional-ethics", "legal-regulatory", "spirituality", "lgbtq", "relationship-dissolution",
               "social-relationships", "anger-management", "behavioral-change", "counseling-fundamentals",
               "sleep-improvement", "human-sexuality", "military-issues", "children-adolescents", "diagnosis"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--variants", required=True)
    a = ap.parse_args()
    t0 = time.time()
    c = lab.Cache(a.cache)
    T = c.T
    kind = T.kind.values
    base = np.isin(kind, ["post", "legacy_window"])
    negs = np.isin(kind, ["neg_window", "neg_block"])
    safe_q = (kind == "neg_question") & T.src.str.split(":").str[-1].isin(SAFE_TOPICS).values
    print(f"rows: posts+legacy {base.sum()} | new everyday {negs.sum()} | safe-topic questions {safe_q.sum()}", flush=True)
    B = np.where(base | negs)[0]
    E = np.where(base | negs | safe_q)[0]
    w5 = np.ones(len(T)); w5[safe_q] = 5.0
    w2 = np.ones(len(T)); w2[negs] = 2.0
    specs = {
        "shipped": lambda: lab.shipped_model(c, os.path.join(ROOT, "research", "results", "model_v03_shipped.json")),
        "B": lambda: lab.train(c, B),
        "B40": lambda: lab.train(c, B, K=40000),
        "B60": lambda: lab.train(c, B, K=60000),
        "Bsub": lambda: lab.train(c, B, sublinear=True),
        "B40sub": lambda: lab.train(c, B, K=40000, sublinear=True),
        "BC3": lambda: lab.train(c, B, C=3.0),
        "BC03": lambda: lab.train(c, B, C=0.3),
        "B40C3": lambda: lab.train(c, B, K=40000, C=3.0),
        "Bw2": lambda: lab.train(c, B, weights=w2),
        "E": lambda: lab.train(c, E, weights=w5),
        "E40": lambda: lab.train(c, E, K=40000, weights=w5),
        "E40sub": lambda: lab.train(c, E, K=40000, sublinear=True, weights=w5),
        "E40C3": lambda: lab.train(c, E, K=40000, C=3.0, weights=w5),
    }
    mpath = os.path.join(a.cache, "models.pkl")
    models = pickle.load(open(mpath, "rb")) if os.path.exists(mpath) else {}
    tpath = os.path.join(a.cache, "tuning.json")
    tuning = json.load(open(tpath)) if os.path.exists(tpath) else {}
    m = sel.masks(c, "val")
    for name in a.variants.split(","):
        model = specs[name]()
        models[name] = model
        G = lab.group_scores(c.U, lab.score(model, c.XU))
        rows = []
        for rule in ("second", "max"):
            _, table = sel.choose(c, G, m, rule=rule)
            rows += table
        sel.show(name, rows)
        b = max(rows, key=lambda r: r["bucket_avg_recall"])
        print("   best: rule %s, min %d, cutoff %.2f | by source: %s   [%.0fs]" % (
            b["rule"], b["min_tok"], b["cutoff"], "  ".join(f"{s} {v*100:.1f}" for s, v in b["by_source"].items()), time.time() - t0), flush=True)
        tuning[name] = {"best": b, "table": rows}
        pickle.dump(models, open(mpath, "wb"))
        json.dump(tuning, open(tpath, "w"), indent=1)


if __name__ == "__main__":
    main()
