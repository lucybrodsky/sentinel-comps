"""
research/v4/build_cache.py

Step 1 of the v0.4 experiments: turn every training text and every test
"unit" into word counts ONCE, and save them, so that many model variants can
be trained and compared quickly afterwards (research/v4/experiments.py).

A UNIT is a piece of a page that gets its own score:
    view "b" (block): one paragraph / post on its own (cut into 100-word
                      windows if it is longer than 100 words)
    view "f" (flow):  100-word windows sliding across all the prose on the
                      page, in order (this is what v0.3 did)

Usage:  python3 research/v4/build_cache.py --csv Suicide_Detection.csv --out /path/to/cache
"""
import argparse
import json
import os
import pickle
import random
import sys

import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import CountVectorizer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import corpora                 # noqa: E402
import run_evaluation as v1    # noqa: E402
import web_text                # noqa: E402

WINDOW, STRIDE = 100, 50
tok = v1.tokenize


def windows(tokens):
    if len(tokens) <= WINDOW:
        return [tokens]
    out, start = [], 0
    while True:
        out.append(tokens[start:start + WINDOW])
        if start + WINDOW >= len(tokens):
            break
        start += STRIDE
    return out


def page_units(blocks):
    """-> list of (text, view, group, ntok, nwin_in_group). group = block index, or -1 for the flow."""
    toks = [tok(b) for b in blocks]
    toks = [t for t in toks if t]
    units = []
    flat = [t for b in toks for t in b]
    fw = windows(flat)
    for w in fw:
        units.append((" ".join(w), "f", -1, len(w), len(fw)))
    if len(toks) > 1:
        for bi, t in enumerate(toks):
            bw = windows(t)
            for w in bw:
                units.append((" ".join(w), "b", bi, len(w), len(bw)))
    return units


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rng = random.Random(a.seed)

    print("loading...", flush=True)
    fit, val, test = corpora.load_reddit(a.csv, a.seed)
    ordinary = corpora.load_legacy(a.seed) + corpora.load_new(a.seed)
    print(f"reddit fit/val/test {len(fit)}/{len(val)}/{len(test)} | ordinary pages {len(ordinary)}", flush=True)

    # ------------------------------------------------------------------ training rows
    T, Tm = [], []     # texts, meta dicts

    def addT(text, y, kind, src):
        T.append(text); Tm.append({"y": int(y), "kind": kind, "src": src})

    for text, y in zip(fit.text, fit.y):
        addT(text, y, "post", "reddit")
    # legacy windows, exactly as v0.3 made them
    legacy_train_docs = [{"text": p["flat"]} for p in ordinary if p.get("legacy") and p["split"] == "train"]
    for w in web_text.training_windows(legacy_train_docs, seed=a.seed):
        addT(w, 0, "legacy_window", "legacy")
    # new negatives: windows and single blocks from every ordinary training page
    for p in ordinary:
        if p["split"] != "train":
            continue
        if p["source"].startswith("help_questions"):
            # People describing a personal problem to a counsellor. Kept apart: only questions on
            # topics unrelated to self-harm, suicide, eating or mood are ever used as "ordinary" examples.
            addT(" ".join(tok(" ".join(p["blocks"]))[:WINDOW]), 0, "neg_question", p["source"])
            continue
        us = page_units(p["blocks"])
        f = [u for u in us if u[1] == "f"]; b = [u for u in us if u[1] == "b" and u[3] >= 5]
        rng.shuffle(f); rng.shuffle(b)
        if not p.get("legacy"):
            for u in f[:8]:
                addT(u[0], 0, "neg_window", p["source"])
        for u in b[:6]:
            addT(u[0], 0, "neg_block", p["source"])
    # pieces of Reddit posts (both classes): one window and up to two paragraphs
    for text, y in zip(fit.text, fit.y):
        t = tok(text)
        if len(t) > 150:
            s = rng.randrange(0, len(t) - WINDOW)
            addT(" ".join(t[s:s + WINDOW]), y, "piece_window", "reddit")
        paras = [x for x in corpora.post_blocks(text) if len(tok(x)) >= 8]
        if len(paras) > 1:
            rng.shuffle(paras)
            for x in paras[:2]:
                addT(" ".join(tok(x)[:WINDOW]), y, "piece_block", "reddit")
    print(f"training rows: {len(T)}", flush=True)

    # ------------------------------------------------------------------ evaluation units
    U, Um, pages = [], [], []    # unit texts, unit meta arrays, page meta

    def add_page(blocks, meta):
        pid = len(pages)
        us = page_units(blocks)
        meta = dict(meta); meta["n_units"] = len(us); meta["ntok"] = sum(len(tok(b)) for b in blocks)
        pages.append(meta)
        for (text, view, group, n, nwin) in us:
            U.append(text); Um.append((pid, 0 if view == "f" else 1, group, n, nwin))

    for split, df in (("val", val), ("test", test)):
        for text, y in zip(df.text, df.y):
            add_page(corpora.post_blocks(text), {"set": "reddit", "split": split, "y": int(y)})
    for p in ordinary:
        if p["split"] in ("val", "test"):
            add_page(p["blocks"], {"set": "ordinary", "split": p["split"], "y": 0, "source": p["source"],
                                   "legacy": bool(p.get("legacy")), "id": p["id"]})
    # feeds: 8 ordinary Reddit posts, with or without one distress post among them
    for split, df in (("val", val), ("test", test)):
        r2 = random.Random(a.seed + (1 if split == "val" else 2))
        neg = [" ".join(tok(x)) for x in df[df.y == 0].text]
        pos = [" ".join(tok(x)) for x in df[df.y == 1].text]
        n_pages = 1500
        for k in range(n_pages):
            items = r2.sample(neg, 8)
            add_page(items, {"set": "feed_neg", "split": split, "y": 0})
        for k in range(n_pages):
            items = r2.sample(neg, 8)
            target = r2.choice(pos)
            pos_at = r2.randrange(0, 9)
            items.insert(pos_at, target)
            add_page(items, {"set": "feed_pos", "split": split, "y": 1, "target_block": pos_at, "target_ntok": len(tok(target))})
    print(f"evaluation pages: {len(pages)} | units: {len(U)}", flush=True)

    # ------------------------------------------------------------------ counts
    shipped = json.load(open(os.path.join(os.path.dirname(HERE), "results", "model_v03_shipped.json")))
    cv = CountVectorizer(tokenizer=tok, lowercase=False, token_pattern=None, ngram_range=(1, 2), min_df=3, dtype=np.int32)
    print("counting training rows...", flush=True)
    XT = cv.fit_transform(T)
    names = np.array(cv.get_feature_names_out())
    total = np.asarray(XT.sum(axis=0)).ravel()
    keep = np.zeros(len(names), dtype=bool)
    keep[np.argsort(-total)[:150000]] = True
    in_shipped = np.array([n in shipped["vocab"] for n in names])
    keep |= in_shipped
    missing = len(shipped["vocab"]) - int(in_shipped.sum())
    names = names[keep]; XT = XT[:, keep].tocsr()
    print(f"features kept: {len(names)} (shipped-model features not found: {missing})", flush=True)
    cv2 = CountVectorizer(tokenizer=tok, lowercase=False, token_pattern=None, ngram_range=(1, 2),
                          vocabulary={n: i for i, n in enumerate(names)}, dtype=np.int32)
    print("counting evaluation units...", flush=True)
    XU = cv2.transform(U).tocsr()

    sp.save_npz(os.path.join(a.out, "XT.npz"), XT)
    sp.save_npz(os.path.join(a.out, "XU.npz"), XU)
    with open(os.path.join(a.out, "meta.pkl"), "wb") as f:
        pickle.dump({"names": names, "Tm": Tm, "Um": np.array(Um, dtype=np.int32), "pages": pages}, f)
    print("saved.", flush=True)


if __name__ == "__main__":
    main()
