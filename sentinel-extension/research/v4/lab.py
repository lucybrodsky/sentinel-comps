"""
research/v4/lab.py

Shared tools for the v0.4 experiments: load the cached word counts, train a
model variant, score every unit, and turn unit scores into page decisions.

All CHOICES (which variant, which cutoff, which page rule) are made on
validation data only. Test data is touched once, in final_eval.py.
"""
import json
import os
import pickle

import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize

GRID = np.round(np.arange(0.05, 0.991, 0.01), 2)


class Cache:
    def __init__(self, path):
        self.XT = sp.load_npz(os.path.join(path, "XT.npz")).tocsr()
        self.XU = sp.load_npz(os.path.join(path, "XU.npz")).tocsr()
        m = pickle.load(open(os.path.join(path, "meta.pkl"), "rb"))
        self.names = m["names"]
        self.col = {n: i for i, n in enumerate(self.names)}
        self.T = pd.DataFrame(m["Tm"])
        um = m["Um"]
        self.U = pd.DataFrame({"page": um[:, 0], "view": um[:, 1], "group": um[:, 2], "ntok": um[:, 3], "nwin": um[:, 4]})
        self.P = pd.DataFrame(m["pages"])
        for c in ("source", "legacy", "target_block", "target_ntok", "id"):
            if c not in self.P:
                self.P[c] = np.nan
        self.P["source"] = self.P["source"].fillna("").astype(str)
        self.P["legacy"] = self.P["legacy"].fillna(False).astype(bool)


def _tfidf(X, feats, idf, sublinear):
    Xw = X[:, feats].astype(np.float32)
    if sublinear:
        Xw.data = 1.0 + np.log(Xw.data)
    Xw = Xw.multiply(idf.astype(np.float32)).tocsr()
    return normalize(Xw, norm="l2", copy=False)


def train(cache, rows, K=20000, sublinear=False, C=1.0, min_df=3, weights=None):
    """Train TF-IDF + logistic regression on the chosen training rows."""
    rows = np.asarray(rows)
    X = cache.XT[rows]
    y = cache.T.y.values[rows]
    df = np.asarray((X > 0).sum(axis=0)).ravel()
    cnt = np.asarray(X.sum(axis=0)).ravel().astype(float)
    cnt[df < min_df] = -1
    feats = np.sort(np.argsort(-cnt, kind="stable")[:K])
    feats = feats[cnt[feats] > 0]
    n = X.shape[0]
    idf = np.log((1 + n) / (1 + df[feats])) + 1.0
    Xw = _tfidf(X, feats, idf, sublinear)
    clf = LogisticRegression(max_iter=3000, C=C)
    clf.fit(Xw, y, sample_weight=None if weights is None else np.asarray(weights)[rows])
    return {"feats": feats, "idf": idf, "coef": clf.coef_[0].astype(float), "intercept": float(clf.intercept_[0]),
            "sublinear": bool(sublinear), "n_train": int(n), "pos_share": float(y.mean())}


def shipped_model(cache, path):
    m = json.load(open(path))
    order = sorted(m["vocab"].items(), key=lambda kv: kv[1])
    keep = [(cache.col[t], i) for t, i in order if t in cache.col]
    feats = np.array([k for k, _ in keep]); idx = np.array([i for _, i in keep])
    o = np.argsort(feats)
    return {"feats": feats[o], "idf": np.array(m["idf"])[idx][o], "coef": np.array(m["coef"])[idx][o],
            "intercept": float(m["intercept"]), "sublinear": bool(m.get("sublinear_tf", False)),
            "threshold": m["threshold"], "page_rule": m.get("page_rule", "max"),
            "missing": len(order) - len(keep)}


def score(model, X):
    Xw = _tfidf(X, model["feats"], model["idf"], model["sublinear"])
    z = Xw @ model["coef"] + model["intercept"]
    return 1.0 / (1.0 + np.exp(-z))


def group_scores(U, s):
    """One row per (page, view, group): highest and second-highest window score."""
    d = U.assign(s=s).sort_values(["page", "view", "group", "s"], ascending=[True, True, True, False])
    g = d.groupby(["page", "view", "group"], sort=False)
    out = g.agg(top=("s", "first"), ntok=("ntok", "max"), nwin=("nwin", "first")).reset_index()
    sec = d[g.cumcount() == 1][["page", "view", "group", "s"]].rename(columns={"s": "sec"})
    out = out.merge(sec, on=["page", "view", "group"], how="left")
    out["second"] = out["sec"].fillna(-1.0)
    return out.drop(columns=["sec"])


def page_scores(G, n_pages, rule="second", use_blocks=True, min_tok=8):
    """The page's score under a decision rule.
    rule 'second': a group with 3+ windows is judged by its second-highest window.
    min_tok:       a unit shorter than this is not scored by the model at all."""
    g = G[G.ntok >= min_tok]
    if not use_blocks:
        g = g[g.view == 0]
    val = np.where((g.nwin.values >= 3) & (rule == "second"), g.second.values, g.top.values)
    ps = np.full(n_pages, -1.0)
    np.maximum.at(ps, g.page.values, val)
    return ps


def cutoff_for_budget(ps_ordinary, budget):
    for t in GRID:
        if (ps_ordinary >= t).mean() <= budget:
            return float(t)
    return float(GRID[-1])
