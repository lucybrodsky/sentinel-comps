"""
research/v4/busy_pages.py

Drives busy_pages.js: real held-out Reddit posts, each placed on a generated
web page with 300 words of menus, sidebars and buttons, opened in a real
browser. Reports how often the post is still caught, by post length, for
v0.3 (whole page as one string) and v0.4 (page split into blocks).

Usage: python3 research/v4/busy_pages.py --csv Suicide_Detection.csv [--per-bucket 500]
Nothing here prints or saves the text of any post.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import corpora                 # noqa: E402
from final_eval import rate    # noqa: E402

BUCKETS = [("under 30 words", 0, 30), ("30 to 59", 30, 60), ("60 to 119", 60, 120), ("120 or more", 120, 10 ** 9)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--per-bucket", type=int, default=500)
    ap.add_argument("--ordinary", type=int, default=1000)
    a = ap.parse_args()
    _, _, test = corpora.load_reddit(a.csv, 42)
    pos = test[test.y == 1].copy()
    pos["words"] = pos.text.str.split().str.len()
    meta, lines = [], []

    def add(text, group):
        meta.append(group)
        lines.append(json.dumps({"i": len(meta) - 1, "paras": corpora.post_blocks(text)}))
    for name, lo, hi in BUCKETS:
        sub = pos[(pos.words >= lo) & (pos.words < hi)]
        for t in sub.sample(min(a.per_bucket, len(sub)), random_state=1).text:
            add(t, name)
    for t in test[test.y == 0].sample(a.ordinary, random_state=1).text:
        add(t, "ordinary")

    p = subprocess.run(["node", os.path.join(HERE, "busy_pages4.js")], input="\n".join(lines) + "\n",
                       capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stderr[-2000:]); sys.exit(1)
    res = {}
    for line in p.stdout.splitlines():
        d = json.loads(line); res[d["i"]] = d
    assert len(res) == len(meta)

    V = {"v0.1": 3, "v0.2": 4, "v0.3": 0, "v0.4": 1}
    out = {"clutter_words": 300, "versions": {"v0.1": "original keyword list only", "v0.2": "first Reddit-only model, cutoff 0.24, whole page",
                                              "v0.3": "everyday text added, cutoff 0.50, whole page", "v0.4": "page read piece by piece"}, "groups": {}}
    for g in [b[0] for b in BUCKETS] + ["ordinary"]:
        idx = [i for i, m in enumerate(meta) if m == g]
        out["groups"][g] = {v: {"alone": rate([res[i]["alone"][c] for i in idx]),
                                "busy": rate([res[i][k][c] for i in idx for k in "ABC"])} for v, c in V.items()}
        print(f"{g:<16}" + "  ".join(f"{v} {out['groups'][g][v]['alone']['rate']*100:5.1f}/{out['groups'][g][v]['busy']['rate']*100:5.1f}" for v in V))
    path = os.path.join(ROOT, "research", "results", "four_versions_busy_pages.json")
    json.dump(out, open(path, "w"), indent=1)
    print("saved", path)


if __name__ == "__main__":
    main()
