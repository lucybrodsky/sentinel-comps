"""
research/v4/final_eval.py

THE FINAL TEST. Run once, after every choice (model variant, cutoff, minimum
length) was fixed on validation data. Compares, on held-out TEST data only:

    old = Sentinel v0.3 as shipped (page read as one long string)
    new = Sentinel v0.4 (page read block by block; new model)

Both are run through their real JavaScript (research/v4/final_eval.js), in
hybrid mode (keywords OR model), so the numbers describe the extension
itself rather than a Python copy of it.

Test sets
  reddit      46,415 held-out posts (distress / ordinary teen posts)
  legacy      the same 702 everyday documents v0.3 was tested on
  new sources books, news, speeches, product reviews, tweets, chat, review
              snippets, real job postings, counsellor answers (test split)
  questions   people describing a personal problem to a counsellor (a hard,
              in-between case; reported separately, not counted as "ordinary")
  feeds       1,500 pages of 8 ordinary Reddit posts, and 1,500 pages with
              one distress post placed among 8 ordinary ones

Usage: python3 research/v4/final_eval.py --csv Suicide_Detection.csv
Nothing here prints or saves the text of any post.
"""
import argparse
import json
import math
import os
import random
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import corpora                 # noqa: E402
import run_evaluation as v1    # noqa: E402

FEED_SOURCES = ("tweets", "chat", "review_sentences")
BUCKETS = [("under 30 words", 0, 30), ("30 to 59", 30, 60), ("60 to 119", 60, 120), ("120 or more", 120, 10 ** 9)]


def wilson(k, n, z=1.96):
    if n == 0:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 4), round(c + h, 4)]


def rate(flags):
    flags = np.asarray(flags, bool)
    k, n = int(flags.sum()), int(len(flags))
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": wilson(k, n)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    _, _, test = corpora.load_reddit(a.csv, a.seed)
    ordinary = [p for p in corpora.load_legacy(a.seed) + corpora.load_new(a.seed) if p["split"] == "test"]

    pages = []   # meta only; text goes straight to the JavaScript process

    def lines():
        def emit(blocks, meta, feed=False, want_blocks=False):
            meta = dict(meta); meta["i"] = len(pages); pages.append(meta)
            return json.dumps({"i": meta["i"], "feed": feed, "blocks": blocks, "want_blocks": want_blocks}) + "\n"
        for text, y in zip(test.text, test.y):
            yield emit(corpora.post_blocks(text), {"set": "reddit", "y": int(y), "ntok": len(v1.tokenize(text))})
        for p in ordinary:
            src = p["source"]
            kind = "questions" if src.startswith("help_questions") else ("legacy" if p.get("legacy") else "new")
            yield emit(p["blocks"], {"set": kind, "y": 0, "source": src.split(":")[0]}, feed=src in FEED_SOURCES)
        r = random.Random(a.seed + 2)
        neg = [str(x) for x in test[test.y == 0].text]
        pos = [str(x) for x in test[test.y == 1].text]
        for _ in range(1500):
            yield emit([" ".join(x.split()) for x in r.sample(neg, 8)], {"set": "feed_neg", "y": 0}, feed=True)
        for _ in range(1500):
            items = [" ".join(x.split()) for x in r.sample(neg, 8)]
            target = r.choice(pos)
            at = r.randrange(0, 9)
            items.insert(at, " ".join(target.split()))
            yield emit(items, {"set": "feed_pos", "y": 1, "target": at, "ntok": len(v1.tokenize(target))},
                       feed=True, want_blocks=True)

    proc = subprocess.Popen(["node", "--max-old-space-size=4096", os.path.join(HERE, "final_eval4.js")],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    import threading
    res = {}

    def reader():
        for line in proc.stdout:
            d = json.loads(line)
            res[d["i"]] = d
    t = threading.Thread(target=reader); t.start()
    for line in lines():
        proc.stdin.write(line)
    proc.stdin.close(); t.join(); proc.wait()
    assert len(res) == len(pages), (len(res), len(pages))
    print(f"pages judged: {len(pages)}", flush=True)

    P = pages
    OLD_CUT = 0.5
    new_cut = json.load(open(os.path.join(ROOT, "model", "model.json")))["threshold"]
    cols = {
        "v0.1": np.array([res[i]["v1"] for i in range(len(P))], bool),
        "v0.2": np.array([res[i]["v2"] for i in range(len(P))], bool),
        "old": np.array([res[i]["o"][0] for i in range(len(P))], bool),
        "new": np.array([res[i]["n"][0] for i in range(len(P))], bool),
        "old_model_only": np.array([res[i]["o"][1] >= OLD_CUT for i in range(len(P))], bool),
        "new_model_only": np.array([res[i]["n"][1] >= new_cut for i in range(len(P))], bool),
        "old_keywords_only": np.array([res[i]["o"][2] for i in range(len(P))], bool),
        "new_keywords_only": np.array([res[i]["n"][2] for i in range(len(P))], bool),
    }
    sets = np.array([p["set"] for p in P]); y = np.array([p["y"] for p in P])
    ntok = np.array([p.get("ntok", 0) for p in P]); src = np.array([p.get("source", "") for p in P])
    out = {"old_version": "0.3 (cutoff 0.50, page as one string)", "new_version": f"0.4 (cutoff {new_cut}, block by block)", "systems": {}}

    for name, f in cols.items():
        r = {}
        pos = (sets == "reddit") & (y == 1); neg = (sets == "reddit") & (y == 0)
        r["distress_caught"] = rate(f[pos]); r["normal_reddit_flagged"] = rate(f[neg])
        tp, fp = f[pos].sum(), f[neg].sum()
        r["precision"] = round(float(tp / max(1, tp + fp)), 4)
        r["f1"] = round(float(2 * tp / max(1, 2 * tp + fp + (~f[pos]).sum())), 4)
        r["distress_caught_by_length"] = {b: rate(f[pos & (ntok >= lo) & (ntok < hi)]) for b, lo, hi in BUCKETS}
        r["legacy_ordinary_flagged"] = rate(f[sets == "legacy"])
        r["legacy_by_source"] = {s: rate(f[(sets == "legacy") & (src == s)]) for s in sorted(set(src[sets == "legacy"]))}
        r["new_ordinary_by_source"] = {s: rate(f[(sets == "new") & (src == s)]) for s in sorted(set(src[sets == "new"]))}
        allsrc = {**r["legacy_by_source"], **r["new_ordinary_by_source"]}
        r["ordinary_average_over_sources"] = round(float(np.mean([v["rate"] for v in allsrc.values()])), 4)
        r["all_ordinary_pages_flagged"] = rate(f[(sets == "legacy") | (sets == "new")])
        r["counselling_questions_flagged"] = rate(f[sets == "questions"])
        fp_ = sets == "feed_pos"
        r["feed_with_one_distress_post_flagged"] = rate(f[fp_])
        r["feed_with_one_distress_post_by_length"] = {b: rate(f[fp_ & (ntok >= lo) & (ntok < hi)]) for b, lo, hi in BUCKETS}
        r["feed_of_ordinary_posts_flagged"] = rate(f[sets == "feed_neg"])
        out["systems"][name] = r

    # new only: was the distress post ITSELF among the flagged blocks (this is what the timer follows)?
    hit = [P[i]["target"] in (res[i].get("nb") or []) for i in range(len(P)) if P[i]["set"] == "feed_pos"]
    fl = [res[i]["n"][0] for i in range(len(P)) if P[i]["set"] == "feed_pos"]
    out["new_feed_target_post_flagged"] = rate(hit)
    out["new_feed_flagged_pages_where_target_was_the_flagged_post"] = rate([h for h, f_ in zip(hit, fl) if f_])

    path = os.path.join(ROOT, "research", "results", "four_versions_final_eval.json")
    json.dump(out, open(path, "w"), indent=1)

    def pc(r):
        return f"{r['rate']*100:5.1f}% ({r['k']}/{r['n']})"
    o, n = out["systems"]["old"], out["systems"]["new"]
    print(f"\n{'':<44}{'v0.3':>22}{'v0.4':>22}")
    for label, key in (("Distress posts caught", "distress_caught"), ("Ordinary Reddit posts flagged", "normal_reddit_flagged"),
                       ("Legacy everyday pages flagged (702)", "legacy_ordinary_flagged"),
                       ("All everyday pages flagged", "all_ordinary_pages_flagged"),
                       ("Counselling questions flagged", "counselling_questions_flagged"),
                       ("Feed with 1 distress post flagged", "feed_with_one_distress_post_flagged"),
                       ("Feed of 8 ordinary posts flagged", "feed_of_ordinary_posts_flagged")):
        print(f"{label:<44}{pc(o[key]):>22}{pc(n[key]):>22}")
    print(f"{'Precision / F1':<44}{o['precision']:>12.3f} /{o['f1']:>6.3f}{n['precision']:>13.3f} /{n['f1']:>6.3f}")
    print(f"{'Everyday pages, average over sources':<44}{o['ordinary_average_over_sources']*100:>21.1f}%{n['ordinary_average_over_sources']*100:>21.1f}%")
    for b, _, _ in BUCKETS:
        print(f"{'  caught, post ' + b:<44}{pc(o['distress_caught_by_length'][b]):>22}{pc(n['distress_caught_by_length'][b]):>22}")
    for b, _, _ in BUCKETS:
        print(f"{'  in a feed, post ' + b:<44}{pc(o['feed_with_one_distress_post_by_length'][b]):>22}{pc(n['feed_with_one_distress_post_by_length'][b]):>22}")
    for s in n["new_ordinary_by_source"]:
        print(f"{'  ' + s:<44}{pc(o['new_ordinary_by_source'][s]):>22}{pc(n['new_ordinary_by_source'][s]):>22}")
    for s in n["legacy_by_source"]:
        print(f"{'  legacy ' + s:<44}{pc(o['legacy_by_source'][s]):>22}{pc(n['legacy_by_source'][s]):>22}")
    for k in ("old_model_only", "new_model_only", "old_keywords_only", "new_keywords_only"):
        r = out["systems"][k]
        print(f"{k:<20} caught {pc(r['distress_caught'])} | reddit normal {pc(r['normal_reddit_flagged'])} | everyday {pc(r['all_ordinary_pages_flagged'])}")
    print("new: distress post itself flagged in feed:", pc(out["new_feed_target_post_flagged"]))
    print("saved", path)


if __name__ == "__main__":
    main()
