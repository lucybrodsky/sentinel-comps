// research/v4/disguise_test.js
// Do disguised spellings of the listed terms still get caught?
// Every term shared by v0.3 and v0.4 is rewritten in ten common disguises and
// placed in a neutral sentence. Reported for the keyword list alone.
// NOTE: not a blind test. The disguises were chosen by the same person who
// wrote the fix, so this shows the fix does what it was built to do, no more.
const fs = require("fs"), path = require("path"), ROOT = path.join(__dirname, "..", "..");
const NEWC = require(path.join(ROOT, "classifier.js"));
const OLDC = require(path.join(ROOT, "research", "results", "classifier_v03.js"));
const shared = OLDC.KEYWORD_TERMS.filter((k) => NEWC.KEYWORDS.includes(k.term));
const LEET = { a: "4", e: "3", i: "1", o: "0", s: "5" };
const ACC = { a: "á", e: "é", i: "í", o: "ó", u: "ú" };
const firstVowel = (t, f) => t.replace(/[aeiou]/, f);
const DISGUISES = {
  "plain":                (t) => t,
  "mixed capitals":       (t) => t.split("").map((c, i) => (i % 2 ? c.toUpperCase() : c)).join(""),
  "stretched letters":    (t) => t + t.slice(-1).repeat(3),
  "spaced-out letters":   (t) => t.replace(/ /g, "").split("").join(" "),
  "dots between letters": (t) => t.replace(/ /g, "").split("").join("."),
  "leetspeak":            (t) => t.replace(/[aeios]/g, (c) => LEET[c]),
  "masked vowel (*)":     (t) => firstVowel(t, "*"),
  "accented vowel":       (t) => firstVowel(t, (c) => ACC[c]),
  "hyphen or underscore": (t) => (t.includes(" ") ? t.replace(/ /g, "_") : t.slice(0, 3) + "-" + t.slice(3)),
  "hidden zero-width space": (t) => t.slice(0, 3) + "​" + t.slice(3),
};
const out = { terms: shared.length, by_disguise: {}, note: "not blind: disguises chosen by the author of the fix" };
let to = 0, tn = 0, tt = 0;
console.log("disguise".padEnd(26) + "v0.3".padStart(8) + "v0.4".padStart(8) + "   (of " + shared.length + " terms)");
for (const [name, fn] of Object.entries(DISGUISES)) {
  let o = 0, n = 0;
  for (const k of shared) {
    const text = "saw a post tagged " + fn(k.term) + " earlier today";
    if (OLDC.keywordMatches(text).length) o++;
    if (NEWC.keywordMatches(text).length) n++;
  }
  out.by_disguise[name] = { old: o, new: n, n: shared.length };
  if (name !== "plain") { to += o; tn += n; tt += shared.length; }
  console.log(name.padEnd(26) + String(o).padStart(8) + String(n).padStart(8));
}
out.disguised_total = { old: to, new: tn, n: tt };
console.log("all disguised".padEnd(26) + String(to).padStart(8) + String(tn).padStart(8) + "   of " + tt);

// Challenge set (hand-written pages, research/challenge/): v0.3 vs v0.4, whole item as one piece of writing.
const NEW = JSON.parse(fs.readFileSync(path.join(ROOT, "model", "model.json"), "utf8"));
const OLD = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "results", "model_v03_shipped.json"), "utf8"));
const items = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "challenge", "challenge_set.json"), "utf8")).items;
const cats = {};
for (const it of items) {
  const want = it.expect === true || it.expect === "flag" || it.expect === "flagged";
  const o = OLDC.classify(it.text, "", { model: OLD, hybrid: true, explain: false }).flagged;
  const n = NEWC.classify(it.text, "", { model: NEW, hybrid: true, explain: false }).flagged;
  const c = (cats[it.category] = cats[it.category] || { n: 0, old: 0, new: 0 });
  c.n++; if (o === want) c.old++; if (n === want) c.new++;
}
console.log("\nchallenge set, judged right (v0.3 -> v0.4)");
let so = 0, sn = 0, st = 0, oo = 0, on = 0, ot = 0;
for (const k of Object.keys(cats).sort()) {
  const c = cats[k]; console.log(k.padEnd(28) + `${c.old}/${c.n}`.padStart(8) + `${c.new}/${c.n}`.padStart(8));
  so += c.old; sn += c.new; st += c.n;
  if (/^[D-I]_/.test(k)) { oo += c.old; on += c.new; ot += c.n; }
}
console.log("all".padEnd(28) + `${so}/${st}`.padStart(8) + `${sn}/${st}`.padStart(8));
console.log("ordinary-type (D-I)".padEnd(28) + `${oo}/${ot}`.padStart(8) + `${on}/${ot}`.padStart(8));
out.challenge = { by_category: cats, all: { old: so, new: sn, n: st }, ordinary_type_D_to_I: { old: oo, new: on, n: ot } };
fs.writeFileSync(path.join(ROOT, "research", "results", "v04_disguise_and_challenge.json"), JSON.stringify(out, null, 1));
