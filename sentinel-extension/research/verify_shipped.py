"""
research/verify_shipped.py

Re-measures the SHIPPED configuration (model/model.json + classifier.js, exactly
as the extension runs them) on the held-out test data, so the reported numbers
come from the real decision code and not from a simulation of it.

Usage: python3 research/verify_shipped.py --csv path/to/Suicide_Detection.csv
"""
import argparse, json, os, sys
import numpy as np
from sklearn.model_selection import train_test_split

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_evaluation as v1, web_text   # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--csv", required=True); ap.add_argument("--seed", type=int, default=42)
a = ap.parse_args()
MODEL = os.path.join(ROOT, "model", "model.json")
m = json.load(open(MODEL))

df = v1.load(a.csv, 0, a.seed)
tr, test = train_test_split(df, test_size=0.2, stratify=df.y, random_state=a.seed)
docs = web_text.load_web_documents(a.seed)
_, _, w_te = web_text.split_docs(docs, a.seed)
real = json.load(open(os.path.join(HERE, "data", "real_false_positives.json")))
stand = json.load(open(os.path.join(HERE, "data", "stand_in_pages.json")))

def hybrid(texts):
    return np.array(v1.run_js(list(texts), MODEL)["hybrid"], dtype=bool)

yt = test.y.values
fk = hybrid(test.text)
mt = v1.metrics(yt, fk.astype(int))
fw = hybrid([d["text"] for d in w_te])
fr = hybrid([d["text"] for d in real])
fs = hybrid([d["text"] for d in stand])
print(f"shipped model: cutoff {m['threshold']:.2f}, page rule '{m['page_rule']}'")
print(f"Reddit test ({len(test)} posts): precision {mt['precision']:.3f}  recall {mt['recall']:.3f}  F1 {mt['f1']:.3f}  | normal posts flagged {fk[yt==0].mean()*100:.1f}%")
print(f"ordinary web test documents ({len(w_te)}): flagged {fw.mean()*100:.2f}%")
print(f"the {len(real)} real false alarms still flagged: {int(fr.sum())}  | stand-in pages flagged: {int(fs.sum())} of {len(stand)}")
json.dump({"cutoff": m["threshold"], "rule": m["page_rule"], **mt, "reddit_normal_fpr": float(fk[yt==0].mean()),
           "web_fpr": float(fw.mean()), "real_flagged": int(fr.sum()), "stand_flagged": int(fs.sum())},
          open(os.path.join(HERE, "results", "shipped_verification.json"), "w"), indent=2)
