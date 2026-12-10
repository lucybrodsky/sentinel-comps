// research/js_batch.js
// Runs the extension's real classifier.js over many texts at once, so the
// evaluation measures the exact code that ships in the extension.
//
// Usage: node js_batch.js <input.json> <output.json>
//   input:  { "texts": [...], "model_path": "path/to/model.json" | null }
//   output: { "keywords": [bool], "keywords_allowlist": [bool],
//             "ml_score": [float] | null, "ml_allowlist": [bool] | null,
//             "hybrid": [bool] | null, "hybrid_allowlist": [bool] | null }

const fs = require("fs");
const path = require("path");
const C = require(path.join(__dirname, "..", "classifier.js"));

const [inPath, outPath] = process.argv.slice(2);
const input = JSON.parse(fs.readFileSync(inPath, "utf8"));
const model = input.model_path ? JSON.parse(fs.readFileSync(input.model_path, "utf8")) : null;

// The ORIGINAL guessed seed list and substring matching, kept here only so
// the evaluation can compare old vs. new. The extension never uses it.
const OLD_SEED = ["thinspo", "thinspiration", "proana", "pro-ana", "promia", "pro-mia",
  "bonespo", "meanspo", "thighgap", "selfharm", "self-harm", "selfharmm",
  "suicidal", "suicide", "want to die", "cutting myself", "cut myself", "kys", "kms"];
const oldSeedHit = (t) => { const l = String(t).toLowerCase(); return OLD_SEED.some((k) => l.includes(k)); };

// FAST PATH: just window scores and keyword matches (used by the training run).
if (input.fast) {
  const res = { terms: [], keywords_old: [], ml_page_max: [], ml_page_second: [] };
  for (const t of input.texts) {
    res.terms.push(C.keywordMatches(t));
    res.keywords_old.push(oldSeedHit(t));
    if (model) {
      const w = C.windowScores(t, model);
      res.ml_page_max.push(C.pageScoreFromWindows(w, "max"));
      res.ml_page_second.push(C.pageScoreFromWindows(w, "second"));
    }
  }
  fs.writeFileSync(outPath, JSON.stringify(res));
  process.exit(0);
}

const out = { keywords_old: [], ml_page_score: null, keywords: [], keywords_allowlist: [], ml_score: null, ml_flag: null, ml_allowlist: null,
              hybrid: null, hybrid_allowlist: null,
              ml_page_max: null, ml_page_second: null };
if (model) { out.ml_page_max = []; out.ml_page_second = []; out.ml_page_score = []; out.ml_score = []; out.ml_flag = []; out.ml_allowlist = []; out.hybrid = []; out.hybrid_allowlist = []; }

if (input.keyword_terms) out.keyword_terms = input.texts.map((t) => C.keywordMatches(t));

for (const t of input.texts) {
  out.keywords_old.push(oldSeedHit(t));
  out.keywords.push(C.classify(t, "", {}).flagged);
  out.keywords_allowlist.push(C.classify(t, "", { useAllowlist: true }).flagged);
  if (model) {
    const wins = C.windowScores(t, model);
    out.ml_page_max.push(C.pageScoreFromWindows(wins, "max"));
    out.ml_page_second.push(C.pageScoreFromWindows(wins, "second"));
    out.ml_score.push(C.mlScore(t, model));            // raw, for Python parity check
    out.ml_page_score.push(C.mlScorePage(t, model));   // windowed, what the extension scores
    out.ml_flag.push(C.classify(t, "", { model, explain: false }).flagged); // what the extension does
    out.ml_allowlist.push(C.classify(t, "", { model, useAllowlist: true, explain: false }).flagged);
    out.hybrid.push(C.classify(t, "", { model, hybrid: true, explain: false }).flagged);
    out.hybrid_allowlist.push(C.classify(t, "", { model, hybrid: true, useAllowlist: true, explain: false }).flagged);
  }
}
fs.writeFileSync(outPath, JSON.stringify(out));
