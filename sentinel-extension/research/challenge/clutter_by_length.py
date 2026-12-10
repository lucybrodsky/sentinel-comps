"""How does post length affect detection when a post sits inside 300 words of page menus? Real held-out Reddit test posts, bucketed by length.
Usage: python3 research/challenge/clutter_by_length.py --csv Suicide_Detection.csv"""
import argparse, json, os, random, sys
import numpy as np
from sklearn.model_selection import train_test_split
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, ".."))
import run_evaluation as v1
ap = argparse.ArgumentParser(); ap.add_argument("--csv", required=True); a = ap.parse_args()
df = v1.load(a.csv, 0, 42); _, test = train_test_split(df, test_size=0.2, stratify=df.y, random_state=42)
pos = test[test.y == 1].copy(); pos["words"] = pos.text.str.split().str.len()
buckets = [("under 30 words", 0, 30), ("30 to 59", 30, 60), ("60 to 119", 60, 120), ("120 or more", 120, 10**9)]
MENU = ("Home Popular All Explore Sign in Log in Get app Create post Share Save Hide Report Reply Award More replies Sort by Best Top New Controversial Old "
        "Community info Members Online Rules Moderators About Privacy Policy User Agreement Terms Cookie settings Advertise Help Blog Careers Press Search "
        "Notifications Settings Trending today Recommended for you upvote downvote comments Join Following").split()
rng = random.Random(1); texts, tag = [], []
for name, lo, hi in buckets:
    sub = pos[(pos.words >= lo) & (pos.words < hi)]; sub = sub.sample(min(800, len(sub)), random_state=1)
    for t in sub.text:
        texts.append(t); tag.append((name, "alone"))
        texts.append(" ".join(rng.choices(MENU, k=150)) + " " + t + " " + " ".join(rng.choices(MENU, k=150))); tag.append((name, "clutter"))
flags = np.array(v1.run_js(texts, os.path.join(HERE, "..", "..", "model", "model.json"))["hybrid"], bool)
print(f"{'post length':<18}{'n':>5}{'caught alone':>15}{'caught in 300 words of menus':>32}")
for name, _, _ in buckets:
    ia = [i for i, t in enumerate(tag) if t == (name, "alone")]; ic = [i for i, t in enumerate(tag) if t == (name, "clutter")]
    print(f"{name:<18}{len(ia):>5}{flags[ia].mean()*100:>14.0f}%{flags[ic].mean()*100:>31.0f}%")
