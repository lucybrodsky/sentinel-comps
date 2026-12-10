"""Runs the challenge set through the shipped and earlier versions; reports per-category correctness with 95% Wilson intervals."""
import json, math, os, random, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
data = json.load(open(os.path.join(HERE, "challenge_set.json"))); items = list(data["items"])
MENU = ("Home Popular All Explore Sign in Log in Get app Create post Share Save Hide Report Reply Award More replies Sort by Best Top New "
        "Controversial Old Community info Members Online Rules Moderators About Privacy Policy User Agreement Terms Cookie settings Advertise "
        "Help Blog Careers Press Search Notifications Settings Trending today Recommended for you upvote downvote comments Join Following").split()
rng = random.Random(7); src = {x["id"]: x["text"] for x in items}
for pid in data["clutter_sources"]:
    for lvl in data["clutter_levels"]:
        t = src[pid] if lvl == 0 else " ".join(rng.choices(MENU, k=lvl // 2)) + " " + src[pid] + " " + " ".join(rng.choices(MENU, k=lvl - lvl // 2))
        items.append({"id": f"K-{pid.split('-')[1]}-{lvl}w", "category": f"K_clutter_{lvl:04d}w", "expect": "flag", "text": t, "note": f"distress post inside {lvl} words of menus"})
with tempfile.TemporaryDirectory() as d:
    a, b = os.path.join(d, "i.json"), os.path.join(d, "o.json"); json.dump(items, open(a, "w"))
    subprocess.run(["node", os.path.join(HERE, "challenge_eval.js"), a, b], check=True); res = {r["id"]: r for r in json.load(open(b))}
def wilson(k, n, z=1.96):
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0, c - h), min(1, c + h)
ok = lambda it, w: res[it["id"]][w]["flagged"] == (it["expect"] == "flag")
cats = {}
for it in items: cats.setdefault(it["category"], []).append(it)
print(f"{'category':<26}{'n':>3}{'should':>8}{'shipped':>9}{'95% CI':>12}{'earlier':>9}")
rows = {}
for c, its in sorted(cats.items()):
    kn, ko = sum(ok(i, "new") for i in its), sum(ok(i, "old") for i in its); lo, hi = wilson(kn, len(its)); rows[c] = (kn, ko, len(its))
    print(f"{c:<26}{len(its):>3}{its[0]['expect']:>8}{kn:>6}/{len(its):<3}{lo*100:>5.0f}-{hi*100:<4.0f}%{ko:>6}/{len(its)}")
ordc = ["D_ordinary_pages", "E_job_email_app_text", "F_protective_hotline", "G_news_and_information", "H_media_reviews", "I_recovery_posts"]
n = sum(rows[c][2] for c in ordc); kn = sum(rows[c][0] for c in ordc); ko = sum(rows[c][1] for c in ordc)
print(f"\nORDINARY-TYPE PAGES (D to I, all should be left alone): shipped {kn}/{n} = {kn/n:.0%}  |  earlier version {ko}/{n} = {ko/n:.0%}")
json.dump({"rows": {c: {"shipped": v[0], "earlier": v[1], "n": v[2]} for c, v in rows.items()}, "ordinary_shipped": kn, "ordinary_earlier": ko, "ordinary_n": n},
          open(os.path.join(HERE, "challenge_results.json"), "w"), indent=1)
