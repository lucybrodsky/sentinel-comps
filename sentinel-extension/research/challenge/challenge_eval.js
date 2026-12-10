// Scores challenge items with the extension's own classifier.js.
//   new = shipped configuration;  old = earlier version (Reddit-only model, cutoff 0.24, highest chunk wins, original keyword list)
const fs = require("fs"), path = require("path"), ROOT = path.join(__dirname, "..", "..");
const C = require(path.join(ROOT, "classifier.js"));
const NEW = JSON.parse(fs.readFileSync(path.join(ROOT, "model", "model.json"), "utf8"));
const OLD = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "results", "model_reddit_only_v1.json"), "utf8"));
const OLD_SEED = ["thinspo","thinspiration","proana","pro-ana","promia","pro-mia","bonespo","meanspo","thighgap","selfharm","self-harm","selfharmm","suicidal","suicide","want to die","cutting myself","cut myself","kys","kms"];
const items = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
fs.writeFileSync(process.argv[3], JSON.stringify(items.map((it) => {
  const n = C.classify(it.text, "", { model: NEW, hybrid: true }), s = Math.max(...C.windowScores(it.text, OLD)), l = it.text.toLowerCase();
  return { id: it.id, new: { flagged: n.flagged, score: n.score, terms: n.matchedTerms }, old: { flagged: s >= 0.24 || OLD_SEED.some((k) => l.includes(k)), score: s } };
})));
