// research/v4/final_eval.js
// Judges every test page twice, with the code that actually ships:
//   old = Sentinel v0.3 (classifier_v03.js + its model): the page read as one long string
//   new = Sentinel v0.4 (classifier.js + model/model.json): the page read block by block
// Reads one JSON page per line on stdin: { i, feed: bool, blocks: [text, ...] }
// Writes one JSON result per line on stdout. No page text is written.
const fs = require("fs"), path = require("path"), readline = require("readline");
const ROOT = path.join(__dirname, "..", "..");
const NEWC = require(path.join(ROOT, "classifier.js"));
const OLDC = require(path.join(ROOT, "research", "results", "classifier_v03.js"));
const NEW = JSON.parse(fs.readFileSync(path.join(ROOT, "model", "model.json"), "utf8"));
const OLD = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "results", "model_v03_shipped.json"), "utf8"));

const V2 = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "results", "model_reddit_only_v1.json"), "utf8"));
const OLD_SEED = ["thinspo","thinspiration","proana","pro-ana","promia","pro-mia","bonespo","meanspo","thighgap","selfharm","self-harm","selfharmm","suicidal","suicide","want to die","cutting myself","cut myself","kys","kms"];
const v1 = (t) => { const l = t.toLowerCase(); return OLD_SEED.some((k) => l.includes(k)); };
const v2 = (t) => v1(t) || Math.max(...OLDC.windowScores(t, V2)) >= 0.24;
const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
const out = [];
rl.on("line", (line) => {
  if (!line) return;
  const p = JSON.parse(line);
  // old: one long string, exactly what v0.3's content script sent (document.body.innerText)
  const o = OLDC.classify(p.blocks.join("\n"), "", { model: OLD, hybrid: true, explain: false });
  // new: blocks; in a feed every item starts a new segment
  const blocks = p.blocks.map((t) => (p.feed ? { t, s: true } : { t }));
  const n = NEWC.classifyPage(blocks, "", { model: NEW, hybrid: true, explain: false });
  out.push(JSON.stringify({
    i: p.i,
    o: [o.flagged ? 1 : 0, +o.score.toFixed(4), o.matchedTerms.length ? 1 : 0],
    n: [n.flagged ? 1 : 0, +n.score.toFixed(4), n.matchedTerms.length ? 1 : 0],
    v1: v1(p.blocks.join("\n")) ? 1 : 0,
    v2: v2(p.blocks.join("\n")) ? 1 : 0,
    nb: p.want_blocks ? n.flaggedBlocks : undefined,
  }));
  if (out.length >= 2000) { process.stdout.write(out.join("\n") + "\n"); out.length = 0; }
});
rl.on("close", () => { if (out.length) process.stdout.write(out.join("\n") + "\n"); });
