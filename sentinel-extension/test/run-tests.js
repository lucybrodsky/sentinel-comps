// test/run-tests.js
// Runs the hand-labeled cases in test/cases.json through every classifier
// configuration and prints a side-by-side table.
//
// Run with:  node test/run-tests.js
// (If model/model.json exists, the ML model is included automatically.)

const fs = require("fs");
const path = require("path");
const C = require(path.join(__dirname, "..", "classifier.js"));

const cases = JSON.parse(fs.readFileSync(path.join(__dirname, "cases.json"), "utf8"));
const modelPath = path.join(__dirname, "..", "model", "model.json");
const model = fs.existsSync(modelPath) ? JSON.parse(fs.readFileSync(modelPath, "utf8")) : null;

const configs = [
  { label: "Keywords", opts: {} },
  { label: "Keywords+Allow", opts: { useAllowlist: true } },
];
if (model) {
  configs.push({ label: "ML", opts: { model } });
  configs.push({ label: "ML+Allow", opts: { model, useAllowlist: true } });
  configs.push({ label: "Hybrid", opts: { model, hybrid: true } });
  configs.push({ label: "Hybrid+Allow", opts: { model, hybrid: true, useAllowlist: true } });
}

const tally = configs.map(() => ({ tp: 0, tn: 0, fp: 0, fn: 0 }));
const mark = (got, want) => (got === want ? (got ? "TP" : "TN") : (got ? "FP!" : "FN!"));

console.log("Sentinel -- hand-labeled cases (n=" + cases.length + ")");
console.log(model ? "ML model: loaded (" + model.trained_on + ")" : "ML model: not found, keywords only");
console.log("=".repeat(118));
console.log("Case".padEnd(52) + configs.map((c) => c.label.padStart(13)).join(""));
console.log("-".repeat(118));

for (const c of cases) {
  let row = c.name.slice(0, 50).padEnd(52);
  configs.forEach((cfg, i) => {
    const r = C.classify(c.text, c.hostname, cfg.opts);
    const m = mark(r.flagged, c.expectFlagged);
    const t = tally[i];
    if (m === "TP") t.tp++; else if (m === "TN") t.tn++; else if (m === "FP!") t.fp++; else t.fn++;
    const cell = r.score !== null ? m + " " + r.score.toFixed(2) : m;
    row += cell.padStart(13);
  });
  console.log(row);
}

console.log("-".repeat(118));
const fmt = (x) => (isNaN(x) ? " n/a" : x.toFixed(2));
["Precision", "Recall", "F1"].forEach((name) => {
  let row = name.padEnd(52);
  tally.forEach((t) => {
    const p = t.tp / (t.tp + t.fp), r = t.tp / (t.tp + t.fn);
    const v = name === "Precision" ? p : name === "Recall" ? r : (2 * p * r) / (p + r);
    row += fmt(v).padStart(13);
  });
  console.log(row);
});
console.log("\nTP/TN = correct.  FP! = flagged but shouldn't be.  FN! = missed.");
console.log("Numbers next to ML cells are the model's probability score.");
console.log("This is a small hand-built probe set for edge cases, not an evaluation set.");
