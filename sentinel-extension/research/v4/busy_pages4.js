// research/v4/busy_pages.js
// "Does a post still get caught when it sits on a busy web page?"
// Builds a real HTML page around each post (menus, sidebars, buttons,
// footer: 300 words of page furniture), opens it in a real browser
// (headless Chromium), and judges it twice:
//   old = v0.3: document.body.innerText as one string -> classifier_v03.js
//   new = v0.4: blocks.js splits the page -> classifier.js judges each piece
// Three page styles, from easiest to hardest for the block splitter:
//   A "semantic":  <nav>, <aside>, <article>, <button>, links
//   B "links":     only <div>s, but menus are links
//   C "plain":     only <div>s and <span>s, no links or buttons at all
// Reads one JSON post per line on stdin: { i, paras: [..] }. Writes one JSON
// result per line. No post text is written.
const fs = require("fs"), path = require("path"), readline = require("readline");
const { chromium } = require("playwright");
const ROOT = path.join(__dirname, "..", "..");
const NEWC = require(path.join(ROOT, "classifier.js"));
const OLDC = require(path.join(ROOT, "research", "results", "classifier_v03.js"));
const NEW = JSON.parse(fs.readFileSync(path.join(ROOT, "model", "model.json"), "utf8"));
const OLD = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "results", "model_v03_shipped.json"), "utf8"));
// v0.1 and v0.2, as they shipped: the original guessed keyword list matched as substrings (v0.1),
// plus the first Reddit-only model, cutoff 0.24, highest 100-word chunk wins (v0.2).
const V2 = JSON.parse(fs.readFileSync(path.join(ROOT, "research", "results", "model_reddit_only_v1.json"), "utf8"));
const OLD_SEED = ["thinspo","thinspiration","proana","pro-ana","promia","pro-mia","bonespo","meanspo","thighgap","selfharm","self-harm","selfharmm","suicidal","suicide","want to die","cutting myself","cut myself","kys","kms"];
const v1 = (t) => { const l = t.toLowerCase(); return OLD_SEED.some((k) => l.includes(k)); };
const v2 = (t) => v1(t) || Math.max(...OLDC.windowScores(t, V2)) >= 0.24;
const BLOCKS_SRC = fs.readFileSync(path.join(ROOT, "blocks.js"), "utf8");

// Same menu vocabulary as the earlier clutter test (research/challenge/clutter_by_length.py).
const MENU = ("Home Popular All Explore Sign in Log in Get app Create post Share Save Hide Report Reply Award More replies Sort by Best Top New Controversial Old " +
  "Community info Members Online Rules Moderators About Privacy Policy User Agreement Terms Cookie settings Advertise Help Blog Careers Press Search " +
  "Notifications Settings Trending today Recommended for you upvote downvote comments Join Following").split(" ");

let seed = 12345;
const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed / 0x7fffffff; };
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
// k menu words, grouped into labels of 1-2 words
function labels(k) {
  const out = [];
  while (k > 0) {
    const n = Math.min(k, rnd() < 0.6 ? 1 : 2);
    const w = []; for (let i = 0; i < n; i++) w.push(MENU[Math.floor(rnd() * MENU.length)]);
    out.push(w.join(" ")); k -= n;
  }
  return out;
}
const HEAD = `<!doctype html><html><head><meta charset="utf-8"><script>${BLOCKS_SRC}</script></head><body>`;
const TAIL = "</body></html>";

function layout(kind, paras) {
  const P = paras.map((p) => `<p>${esc(p)}</p>`).join("");
  if (kind === "alone") return HEAD + P + TAIL;
  if (kind === "A") {
    const li = (k) => labels(k).map((l) => `<li><a href="#">${l}</a></li>`).join("");
    return HEAD + `<header><nav><ul>${li(40)}</ul></nav></header><aside><h3>Community info</h3><ul>${li(108)}</ul></aside>` +
      `<main><article><div><a href="#">someuser</a> · <time>3 hours ago</time></div>${P}` +
      `<div><button>Reply</button><button>Share</button><button>Save</button><button>Report</button></div></article></main>` +
      `<aside><ul>${li(100)}</ul></aside><footer>${labels(40).map((l) => `<a href="#">${l}</a>`).join(" ")}</footer>` + TAIL;
  }
  if (kind === "B") {
    const a = (k) => labels(k).map((l) => `<a href="#">${l}</a>`).join(" ");
    const rows = (k) => labels(k).map((l) => `<div><a href="#">${l}</a></div>`).join("");
    return HEAD + `<div class="top">${a(40)}</div><div class="side"><div>Community info</div>${rows(108)}</div>` +
      `<div class="feed"><div class="post"><div class="by"><a href="#">someuser</a> 3 hours ago</div>${paras.map((p) => `<div class="para">${esc(p)}</div>`).join("")}` +
      `<div class="act"><a href="#">Reply</a> <a href="#">Share</a> <a href="#">Save</a> <a href="#">Report</a></div></div></div>` +
      `<div class="side2">${rows(100)}</div><div class="foot">${a(40)}</div>` + TAIL;
  }
  // C: no links, no buttons, no semantic tags
  const sp = (k) => labels(k).map((l) => `<span>${l}</span>`).join(" ");
  const rows = (k) => labels(k).map((l) => `<div>${l}</div>`).join("");
  return HEAD + `<div class="top">${sp(40)}</div><div class="side"><div>Community info</div>${rows(54)}<div>${sp(54)}</div></div>` +
    `<div class="feed"><div class="post"><div class="by">someuser 3 hours ago</div>${paras.map((p) => `<div class="para">${esc(p)}</div>`).join("")}` +
    `<div class="act"><span>Reply</span> <span>Share</span> <span>Save</span> <span>Report</span></div></div></div>` +
    `<div class="side2">${rows(50)}<div>${sp(50)}</div></div><div class="foot">${sp(40)}</div>` + TAIL;
}

(async () => {
  const posts = [];
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) if (line) posts.push(JSON.parse(line));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1200, height: 800 } });
  const out = [];
  for (const p of posts) {
    const r = { i: p.i };
    for (const kind of ["alone", "A", "B", "C"]) {
      await page.setContent(layout(kind, p.paras), { waitUntil: "domcontentloaded" });
      const got = await page.evaluate(() => ({ b: sentinelExtractBlocks(document.body).blocks, t: document.body.innerText }));
      const n = NEWC.classifyPage(got.b, "", { model: NEW, hybrid: true, explain: false });
      const o = OLDC.classify(got.t.slice(0, 20000), "", { model: OLD, hybrid: true, explain: false });
      const txt = got.t.slice(0, 20000);
      r[kind] = [o.flagged ? 1 : 0, n.flagged ? 1 : 0, got.b.filter((x) => !x.c).length, v1(txt) ? 1 : 0, v2(txt) ? 1 : 0];
    }
    out.push(JSON.stringify(r));
  }
  await browser.close();
  process.stdout.write(out.join("\n") + "\n");
})();
