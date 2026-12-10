"""
research/v4/select_config.py

Chooses the model variant, the cutoff, and the minimum segment length, using
VALIDATION data only, under the "segment" design:

    A SEGMENT is a stretch of writing with no menu/button between its
    paragraphs. An article is one segment; each post in a feed is its own
    segment. Each segment is scored separately (100-word windows inside it;
    a segment with 3+ windows needs two windows over the cutoff).

In the cached data:
    article-like pages and single Reddit posts  -> one segment (flow view)
    feed-like pages (tweets, chat, review snippets, Reddit feeds) -> one
    segment per item (block view)

RULES FIXED IN ADVANCE (constraints on false alarms; then maximise recall):
    1. at most 1% of the legacy ordinary pages flagged      (same budget as v0.3)
    2. at most 2% flagged, averaged over all ordinary sources
    3. at most 5% of ordinary Reddit posts flagged          (no worse than v0.3)
Among configurations that satisfy all three, pick the highest recall on
distress posts (averaged over the four length buckets, so short posts count
as much as long ones).
"""
import argparse
import json
import os
import pickle
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lab  # noqa: E402

FEED_SOURCES = ("tweets", "chat", "review_sentences")
BUCKETS = [("lt30", 0, 30), ("30_59", 30, 60), ("60_119", 60, 120), ("120plus", 120, 10 ** 9)]


def segment_page_scores(c, G, min_tok, rule="second"):
    """Page score under the segment design (see module docstring)."""
    P = c.P
    n = len(P)
    feedlike = (P.source.isin(FEED_SOURCES) | P.set.isin(["feed_pos", "feed_neg"])).values
    g = G[G.ntok >= min_tok]
    use_block = feedlike[g.page.values]
    # single-block pages only have a flow view; it is the same thing as their one block
    single = ~np.isin(g.page.values, G.page.values[G.view.values == 1])
    keep = np.where(use_block & ~single, g.view.values == 1, g.view.values == 0)
    g = g[keep]
    val = np.where((g.nwin.values >= 3) & (rule == "second"), g.second.values, g.top.values)
    ps = np.full(n, -1.0)
    np.maximum.at(ps, g.page.values, val)
    return ps, g.assign(val=val)


def masks(c, split):
    P = c.P
    sp_ = (P.split == split).values
    red = sp_ & (P.set == "reddit").values
    m = {"pos": red & (P.y == 1).values, "neg": red & (P.y == 0).values,
         "ord": sp_ & (P.set == "ordinary").values & ~P.source.str.startswith("help_questions").values,
         "gray": sp_ & P.source.str.startswith("help_questions").values,
         "feed_pos": sp_ & (P.set == "feed_pos").values, "feed_neg": sp_ & (P.set == "feed_neg").values}
    m["legacy"] = m["ord"] & P.legacy.values
    m["sources"] = sorted(set(P.source[m["ord"]]))
    return m


def measure(c, ps, t, m):
    P = c.P
    f = ps >= t
    ntok = P.ntok.values
    by = {s: float(f[m["ord"] & (P.source == s).values].mean()) for s in m["sources"]}
    r = {"cutoff": float(t), "recall": float(f[m["pos"]].mean()), "normal_reddit_fa": float(f[m["neg"]].mean()),
         "legacy_fa": float(f[m["legacy"]].mean()), "macro_fa": float(np.mean(list(by.values()))), "by_source": by,
         "gray_questions": float(f[m["gray"]].mean())}
    for name, lo, hi in BUCKETS:
        r["recall_" + name] = float(f[m["pos"] & (ntok >= lo) & (ntok < hi)].mean())
    r["bucket_avg_recall"] = float(np.mean([r["recall_" + b[0]] for b in BUCKETS]))
    return r


def choose(c, G, m, mins=(5, 8, 12, 15, 20), rule="second"):
    best = None
    table = []
    for mt in mins:
        ps, _ = segment_page_scores(c, G, mt, rule)
        chosen = None
        for t in lab.GRID:
            r = measure(c, ps, t, m)
            if r["legacy_fa"] <= 0.01 and r["macro_fa"] <= 0.02 and r["normal_reddit_fa"] <= 0.05:
                chosen = r; break
        if chosen is None:
            continue
        chosen["min_tok"] = mt; chosen["rule"] = rule
        table.append(chosen)
        if best is None or chosen["bucket_avg_recall"] > best["bucket_avg_recall"] + 1e-9:
            best = chosen
    return best, table


def show(label, rows):
    print(f"\n== {label}")
    print(f"{'rule':<7}{'min':>4}{'cut':>6}{'recall':>8}{'bktAvg':>8}{'<30':>6}{'30-59':>7}{'60-119':>7}{'120+':>6}{'redFA':>7}{'legFA':>7}{'macFA':>7}{'gray':>6}")
    for r in rows:
        print(f"{r['rule']:<7}{r['min_tok']:>4}{r['cutoff']:>6.2f}{r['recall']*100:>7.1f}%{r['bucket_avg_recall']*100:>7.1f}%{r['recall_lt30']*100:>5.0f}%"
              f"{r['recall_30_59']*100:>6.0f}%{r['recall_60_119']*100:>6.0f}%{r['recall_120plus']*100:>5.0f}%{r['normal_reddit_fa']*100:>6.1f}%"
              f"{r['legacy_fa']*100:>6.1f}%{r['macro_fa']*100:>6.1f}%{r['gray_questions']*100:>5.0f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", required=True)
    a = ap.parse_args()
    c = lab.Cache(a.cache)
    models = pickle.load(open(os.path.join(a.cache, "models.pkl"), "rb"))
    m = masks(c, "val")
    out = {}
    for name, model in models.items():
        G = lab.group_scores(c.U, lab.score(model, c.XU))
        rows = []
        for rule in ("second", "max"):
            best, table = choose(c, G, m, rule=rule)
            rows += table
        show(name, rows)
        if rows:
            b = max(rows, key=lambda r: r["bucket_avg_recall"])
            print("   best: rule %s, min %d, cutoff %.2f | by source: %s" % (
                b["rule"], b["min_tok"], b["cutoff"], "  ".join(f"{s} {v*100:.1f}" for s, v in b["by_source"].items())))
            out[name] = {"best": b, "table": rows}
    json.dump(out, open(os.path.join(a.cache, "selection.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
