"""
research/v4/experiments.py

Trains model variants and compares them ON VALIDATION DATA ONLY.
Prints one table per variant; saves everything to <cache>/experiments.json.

Usage: python3 research/v4/experiments.py --cache /path/to/cache [--variants a,b,c]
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
import lab  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))


def evaluate(c, G, label, split="val", configs=None, budget=0.01, verbose=True):
    P = c.P
    n = len(P)
    sp_ = (P.split == split).values
    red = sp_ & (P.set == "reddit").values
    pos, neg = red & (P.y == 1).values, red & (P.y == 0).values
    ordi = sp_ & (P.set == "ordinary").values & ~P.source.str.startswith("help_questions").values
    legacy = ordi & P.legacy.values
    fpos, fneg = sp_ & (P.set == "feed_pos").values, sp_ & (P.set == "feed_neg").values
    gray = sp_ & P.source.str.startswith("help_questions").values
    ntok = P.ntok.values
    sources = sorted(set(P.source[ordi]))
    out = []
    configs = configs or [("max", False, 1), ("second", False, 1), ("second", True, 1), ("second", True, 5), ("second", True, 8),
                          ("second", True, 12), ("second", True, 20), ("max", True, 8)]
    for rule, use_blocks, min_tok in configs:
        ps = lab.page_scores(G, n, rule, use_blocks, min_tok)
        # cutoff: at most `budget` of legacy ordinary pages AND at most 2x budget averaged over all ordinary sources
        t = None
        for tt in lab.GRID:
            f = ps >= tt
            macro = np.mean([f[ordi & (P.source == s).values].mean() for s in sources])
            if f[legacy].mean() <= budget and macro <= 2 * budget:
                t = float(tt); break
        if t is None:
            t = float(lab.GRID[-1])
        f = ps >= t
        r = {"rule": rule, "blocks": use_blocks, "min_tok": min_tok, "cutoff": t,
             "recall": float(f[pos].mean()), "normal_reddit_fa": float(f[neg].mean()),
             "recall_lt30": float(f[pos & (ntok < 30)].mean()), "recall_30_59": float(f[pos & (ntok >= 30) & (ntok < 60)].mean()),
             "recall_60_119": float(f[pos & (ntok >= 60) & (ntok < 120)].mean()), "recall_120": float(f[pos & (ntok >= 120)].mean()),
             "legacy_fa": float(f[legacy].mean()), "macro_fa": float(np.mean([f[ordi & (P.source == s).values].mean() for s in sources])),
             "by_source": {s: float(f[ordi & (P.source == s).values].mean()) for s in sources},
             "feed_recall": float(f[fpos].mean()), "feed_fa": float(f[fneg].mean()), "gray_questions": float(f[gray].mean())}
        out.append(r)
    if verbose:
        print(f"\n== {label} ({split})")
        print(f"{'rule':<7}{'blk':>4}{'min':>4}{'cut':>6}{'recall':>8}{'<30':>6}{'30-59':>7}{'60-119':>7}{'120+':>6}{'redFA':>7}{'legFA':>7}{'macFA':>7}{'feedR':>7}{'feedFA':>7}{'gray':>6}")
        for r in out:
            print(f"{r['rule']:<7}{str(r['blocks'])[0]:>4}{r['min_tok']:>4}{r['cutoff']:>6.2f}{r['recall']*100:>7.1f}%{r['recall_lt30']*100:>5.0f}%{r['recall_30_59']*100:>6.0f}%"
                  f"{r['recall_60_119']*100:>6.0f}%{r['recall_120']*100:>5.0f}%{r['normal_reddit_fa']*100:>6.1f}%{r['legacy_fa']*100:>6.1f}%{r['macro_fa']*100:>6.1f}%"
                  f"{r['feed_recall']*100:>6.0f}%{r['feed_fa']*100:>6.0f}%{r['gray_questions']*100:>5.0f}%")
        best = out[4]
        print("   by source @ (second, blocks, min 8): " + "  ".join(f"{s.split(':')[0]} {v*100:.1f}" for s, v in best["by_source"].items()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    ap.add_argument("--variants", default="shipped,a,b,c,d")
    a = ap.parse_args()
    t0 = time.time()
    c = lab.Cache(a.cache)
    print(f"cache loaded in {time.time()-t0:.0f}s: train rows {c.XT.shape}, units {c.XU.shape}", flush=True)
    T = c.T
    kind = T.kind.values
    base = np.isin(kind, ["post", "legacy_window"])
    negs = np.isin(kind, ["neg_window", "neg_block"])
    pieces = np.isin(kind, ["piece_window", "piece_block"])
    results, models = {}, {}
    want = a.variants.split(",")

    def run(name, model):
        s = lab.score(model, c.XU)
        G = lab.group_scores(c.U, s)
        results[name] = evaluate(c, G, name)
        models[name] = model
        pickle.dump(models, open(os.path.join(a.cache, "models.pkl"), "wb"))
        json.dump(results, open(os.path.join(a.cache, "experiments.json"), "w"), indent=1)
        print(f"   [{time.time()-t0:.0f}s]", flush=True)

    if "shipped" in want:
        run("shipped v0.3 model", lab.shipped_model(c, os.path.join(ROOT, "model", "model.json")))
    if "a" in want:
        run("A: retrain v0.3 recipe", lab.train(c, np.where(base)[0]))
    if "b" in want or "d" in want:
        mb = lab.train(c, np.where(base | negs)[0])
        run("B: + new everyday text (windows + single blocks)", mb)
    if "c" in want:
        run("C: B + pieces of Reddit posts", lab.train(c, np.where(base | negs | pieces)[0]))
    if "d" in want:
        sp_ = lab.score(mb, c.XT[np.where(pieces)[0]])
        keep = pieces.copy()
        idx = np.where(pieces)[0]
        y = T.y.values[idx]
        keep[idx[(y == 1) & (sp_ < 0.5)]] = False        # drop "distress" pieces that do not read as distress on their own
        print(f"   pieces: {len(idx)} | positive pieces dropped by the filter: {int(((y == 1) & (sp_ < 0.5)).sum())} of {int((y == 1).sum())}")
        run("D: B + pieces, unclear distress pieces dropped", lab.train(c, np.where(base | negs | keep)[0]))
    if "b40" in want:
        run("B40: B with 40k features", lab.train(c, np.where(base | negs)[0], K=40000))
    if "bsub" in want:
        run("Bsub: B with sublinear tf", lab.train(c, np.where(base | negs)[0], sublinear=True))
    if "d40sub" in want:
        mb2 = models.get("B: + new everyday text (windows + single blocks)") or lab.train(c, np.where(base | negs)[0])
        idx = np.where(pieces)[0]; sp_ = lab.score(mb2, c.XT[idx]); y = T.y.values[idx]
        keep = pieces.copy(); keep[idx[(y == 1) & (sp_ < 0.5)]] = False
        run("D40sub: D with 40k features + sublinear tf", lab.train(c, np.where(base | negs | keep)[0], K=40000, sublinear=True))


if __name__ == "__main__":
    main()
