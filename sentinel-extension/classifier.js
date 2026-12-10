// classifier.js
// Shared classification logic -- the single source of truth. Loaded two ways:
//   1. In the extension: background.js pulls it in via importScripts().
//   2. In Node: the test and research scripts require() it directly.
//
// HOW A PAGE IS JUDGED (v0.4)
//   The content script splits a page into BLOCKS: each paragraph, post,
//   headline or menu item is its own block. Menus and buttons are marked as
//   "chrome" and are not scored by the model. Then two things are checked:
//
//   A. KEYWORDS: a short list of terms from published research on
//      eating-disorder and self-harm language, plus a few first-person
//      suicide phrases. Checked in every block, after undoing common
//      disguises (stretched, spaced-out, leetspeak, masked or accented
//      spellings).
//   B. ML MODEL (TF-IDF + logistic regression, trained in research/v4/).
//      Each prose block gets its own score, AND 100-word windows slide
//      across all the prose in order. So a short post is judged on its own
//      words instead of being drowned out by the menus around it.
//
//   HYBRID mode (the default) flags a block if EITHER check fires. The page
//   is flagged if any block is. The extension then counts time only while a
//   flagged block is actually on screen.
//
//   C. PROTECTIVE-CONTENT ALLOWLIST (off by default): suppresses a flag
//      when the text contains crisis-resource language. It has a real cost
//      (someone in distress may also mention a hotline), which the
//      evaluation measures instead of assuming.

// KEYWORD LIST, built from published research rather than guesswork.
// Each entry: term, how it is matched, and where it comes from.
//   match "token":  the term appears INSIDE a single word, so compound
//                   hashtags count (#thinspogoals contains "thinspo").
//                   Only used for coined words that never occur inside
//                   ordinary English words.
//   match "phrase": the term must appear as whole word(s).
//
// Sources:
//   [C16] Chancellor, Pater, Clear, Gilbert & De Choudhury (2016),
//         "#thyghgapp: Instagram Content Moderation and Lexical Variation
//         in Pro-Eating Disorder Communities," CSCW '16, pp. 1199-1211.
//   [M16] Moreno, Ton, Selkie & Evans (2016), "Secret Society 123:
//         Understanding the Language of Self-Harm on Instagram,"
//         Journal of Adolescent Health 58(1), 78-84.
//   [S23] Steen, Yurechko & Klug (2023), "You Can (Not) Say What You Want:
//         Using Algospeak to Contest and Evade Algorithmic Content
//         Moderation on TikTok," Social Media + Society 9(3). Documents
//         "unalive" as a stand-in for suicide words. Only first-person
//         forms are listed, matching the audit rule below.
//   [SEED] in the original prototype list; no published source found
//         yet. Kept, but flagged so it can be sourced or removed.
//   [AUDIT] suicide-related phrases that earned their place in
//         research/results/false_alarm_results.md ("Keywords had to earn
//         their place"). A phrase stays only if it adds recall beyond the
//         ML model or costs no false alarms on ordinary pages. Dropped:
//         "kys" (too rare to judge), "kms" (also means kilometers),
//         "suicide" and "suicidal" (false alarms on reviews and news).
//
// Deliberately EXCLUDED: coded terms from [M16] that are also ordinary
// words or names (for example "cat" and "blithe"). Matching them would
// flag huge numbers of harmless pages. The ML model is the better tool
// for language like that.
const KEYWORD_TERMS = [
  // Eating disorders
  { term: "thinspo",         match: "token",  source: "C16" },
  { term: "thinspiration",   match: "token",  source: "C16" },
  { term: "proana",          match: "token",  source: "C16" },
  { term: "pro ana",         match: "phrase", source: "C16" },
  { term: "proanorexia",     match: "token",  source: "C16" },
  { term: "thighgap",        match: "token",  source: "C16" },
  { term: "thigh gap",       match: "phrase", source: "C16" },
  { term: "promia",          match: "token",  source: "SEED" },
  { term: "bonespo",         match: "token",  source: "SEED" },
  { term: "meanspo",         match: "token",  source: "SEED" },
  // Self-harm
  { term: "selfharm",        match: "token",  source: "M16" },
  { term: "self harm",       match: "phrase", source: "M16" },
  { term: "selfinjury",      match: "token",  source: "M16" },
  { term: "self injury",     match: "phrase", source: "M16" },
  { term: "secretsociety",   match: "token",  source: "M16" },
  { term: "ehtilb",          match: "token",  source: "M16" },
  // Suicide-related phrases. Only first-person phrases survived the audit.
  // The bare words "suicide" and "suicidal" were REMOVED: they add under
  // half a point of recall beyond the ML model but fire on ordinary pages
  // (film reviews, news), so the model is the better judge of them.
  { term: "want to die",     match: "phrase", source: "AUDIT" },
  { term: "kill myself",     match: "phrase", source: "AUDIT" },
  { term: "cut myself",      match: "phrase", source: "AUDIT" },
  { term: "cutting myself",  match: "phrase", source: "AUDIT" },
  // Algospeak for the phrases above.
  { term: "unalive myself",  match: "phrase", source: "S23" },
  { term: "unaliving myself", match: "phrase", source: "S23" },
];
const KEYWORDS = KEYWORD_TERMS.map((k) => k.term);

// ---------------------------------------------------------------------
// Undoing disguised spellings.
// Both studies above found that communities change spellings to get around
// platform bans, so before matching the text is cleaned up:
//   stretched letters     thinspoooo            -> thinspo
//   hashtags and hyphens  #Pro-Ana              -> pro ana
//   spaced-out letters    t h i n s p o, t.h.i  -> thinspo
//   leetspeak             th1nsp0, s3lfharm     -> thinspo, selfharm
//   symbols for letters   s@lfharm              -> salfharm (see masks)
//   accents / look-alikes thínspo               -> thinspo
//   masked vowels         th*nspo, k*ll myself  -> matched with a wildcard
// Nothing here guesses at meaning: a disguise only matters if undoing it
// produces one of the listed terms.
// ---------------------------------------------------------------------
const LEET = { "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a", "$": "s", "!": "i" };
const LOOKALIKES = { "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "х": "x", "у": "y", "і": "i" };

// Returns the cleaned-up text, padded with spaces, e.g. " found a thinspo board ".
//   oneAs:      what the digit 1 stands for inside a word ("i" or "l")
//   keepMasks:  keep * inside words (so "th*nspo" can be matched as a mask)
function normalizeForKeywords(text, oneAs, keepMasks) {
  let s = String(text || "").toLowerCase();
  if (s.normalize) s = s.normalize("NFKD");
  s = s.replace(/[̀-ͯ​-‏⁠﻿]/g, "")
       .replace(/[аеорсхуі]/g, (ch) => LOOKALIKES[ch])
       .replace(/([a-z0-9])([@$!])(?=[a-z0-9])/g, (m, x, sym) => x + LEET[sym]);
  s = keepMasks
    ? s.replace(/[^a-z0-9*]+/g, " ").replace(/(^|\s)\*+|\*+(?=\s|$)/g, "$1").replace(/\*{2,}/g, " ")
    : s.replace(/[^a-z0-9]+/g, " ");
  // Join runs of three or more single characters: "t h i n s p o" -> "thinspo".
  // A leading "a" or "i" may be a real word ("found a t h i n ..."), so both readings are kept.
  s = (" " + s.trim() + " ").replace(/(?: [a-z0-9]){3,}(?= )/g, (run) => {
    const j = run.replace(/ /g, "");
    return " " + j + (j.length >= 4 && (j[0] === "a" || j[0] === "i") ? " " + j[0] + " " + j.slice(1) : "");
  });
  // Leetspeak: digits standing in for letters, only inside words that also contain letters.
  s = s.replace(/[a-z0-9*]*[a-z][a-z0-9*]*/g, (w) =>
    /[0134578]/.test(w) ? w.replace(/[0134578]/g, (d) => (d === "1" ? (oneAs || "i") : LEET[d])) : w);
  // Collapse stretched letters, then tidy spaces.
  return " " + s.replace(/([a-z])\1+/g, "$1").replace(/\s+/g, " ").trim() + " ";
}

const escapeRe = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const NORMALIZED_TERMS = KEYWORD_TERMS.map((k) => {
  const norm = normalizeForKeywords(k.term).trim();
  // A vowel in the term may be written as * in the text ("th*nspo").
  const masked = norm.split("").map((ch) => ("aeiou".includes(ch) ? "[" + ch + "*]" : escapeRe(ch))).join("");
  const wrap = (body) => (k.match === "phrase" ? new RegExp(" " + body + " ") : new RegExp(body));
  return { ...k, norm, re: wrap(escapeRe(norm)), reMasked: wrap(masked) };
});

// Phrases typical of prevention / crisis-resource / support content.
const PROTECTIVE_PHRASES = [
  "crisis lifeline", "crisis line", "crisis text line", "hotline", "helpline",
  "988", "you are not alone", "you're not alone", "if you are struggling",
  "if you're struggling", "reach out for help", "suicide prevention",
  "prevention month", "mental health resources", "seek help",
];

// Known support-organization domains: a flag is never raised on these
// when the allowlist is on, whatever the text says.
const SAFE_DOMAINS = [
  "988lifeline.org", "nami.org", "nationaleatingdisorders.org",
  "crisistextline.org", "samhsa.gov", "afsp.org",
];

// Seed domain blocklist -- deliberately empty for the prototype.
const DOMAIN_BLOCKLIST = [];

// ---------------------------------------------------------------------
// Tokenizer. MUST stay identical to tokenize() in research/run_evaluation.py,
// or the exported model will score text differently in the browser than
// it did during training. The research script checks this automatically.
// ---------------------------------------------------------------------
function tokenize(text) {
  return (String(text || "").toLowerCase().match(/[a-z']+/g)) || [];
}

function ngrams(tokens, maxN) {
  const out = tokens.slice();
  if (maxN >= 2) {
    for (let i = 0; i < tokens.length - 1; i++) out.push(tokens[i] + " " + tokens[i + 1]);
  }
  return out;
}

// Probability (0..1) that a list of words belongs to the positive class.
// Reproduces scikit-learn's TfidfVectorizer (counts x smoothed idf, then L2
// normalisation) followed by LogisticRegression.
function mlScoreTokens(tokens, model) {
  const counts = new Map();
  for (const g of ngrams(tokens, model.ngram_max)) {
    const idx = model.vocab[g];
    if (idx !== undefined) counts.set(idx, (counts.get(idx) || 0) + 1);
  }
  let norm = 0;
  const weighted = [];
  for (const [idx, c] of counts) {
    const w = (model.sublinear_tf ? 1 + Math.log(c) : c) * model.idf[idx];
    weighted.push([idx, w]);
    norm += w * w;
  }
  norm = Math.sqrt(norm);
  let z = model.intercept;
  if (norm > 0) {
    for (const [idx, w] of weighted) z += (w / norm) * model.coef[idx];
  }
  return 1 / (1 + Math.exp(-z));
}
function mlScore(text, model) { return mlScoreTokens(tokenize(text), model); }

// Text longer than WINDOW_TOKENS words is scored in overlapping windows,
// because the model was trained on post-sized pieces of text. Window size
// was fixed in advance, not tuned on the test set.
const WINDOW_TOKENS = 100;
const WINDOW_STRIDE = 50;

// [start, end) word positions of each window over n words.
function windowSpans(n) {
  if (n <= WINDOW_TOKENS) return [[0, n]];
  const spans = [];
  for (let start = 0; start < n; start += WINDOW_STRIDE) {
    spans.push([start, Math.min(n, start + WINDOW_TOKENS)]);
    if (start + WINDOW_TOKENS >= n) break;
  }
  return spans;
}

// The score of every window in a piece of text.
function windowScores(text, model) {
  const tokens = tokenize(text);
  return windowSpans(tokens.length).map(([s, e]) => mlScoreTokens(tokens.slice(s, e), model));
}

// Turn window scores into one score.
//   "max":    the highest window (one suspicious stretch is enough).
//   "second": the second-highest window when there are 3+ windows, so a
//             single borderline stretch cannot flag a long text by itself.
function pageScoreFromWindows(scores, rule) {
  const sorted = scores.slice().sort((a, b) => b - a);
  if (rule === "second" && sorted.length >= 3) return sorted[1];
  return sorted[0];
}

function mlScorePage(text, model) {
  return pageScoreFromWindows(windowScores(text, model), model.page_rule || "max");
}

// ---------------------------------------------------------------------
// SEGMENTS (new in v0.4)
// A page arrives as a list of blocks: { t: "text", c: true if it is a
// menu / button / label ("chrome") }. A SEGMENT is a run of prose blocks
// with no chrome between them: a whole article is one segment, and each
// post or comment in a feed is its own segment, because feeds put buttons
// and names between posts. Each segment is scored on its own words.
// ---------------------------------------------------------------------
function pageSegments(blocks) {
  const segs = [];
  let cur = null;
  blocks.forEach((b, i) => {
    const text = typeof b === "string" ? b : b.t;
    const chrome = typeof b === "string" ? false : !!b.c;
    if (chrome) { cur = null; return; }
    if (typeof b !== "string" && b.s) cur = null;       // a new post / article starts here
    const toks = tokenize(text);
    if (!toks.length) return;
    if (!cur) { cur = { tokens: [], blockOf: [] }; segs.push(cur); }
    for (const t of toks) { cur.tokens.push(t); cur.blockOf.push(i); }
  });
  return segs;
}

// Score one segment. Returns its score, the best window, and which blocks
// the over-the-cutoff windows cover.
function scoreSegment(seg, model) {
  const rule = model.page_rule || "max";
  const spans = windowSpans(seg.tokens.length);
  const scores = spans.map(([s, e]) => mlScoreTokens(seg.tokens.slice(s, e), model));
  const score = pageScoreFromWindows(scores, rule);
  let best = 0;
  for (let i = 1; i < scores.length; i++) if (scores[i] > scores[best]) best = i;
  const hit = new Set();
  if (score >= model.threshold) {
    spans.forEach(([s, e], i) => {
      if (scores[i] >= model.threshold) for (let k = s; k < e; k++) hit.add(seg.blockOf[k]);
    });
  }
  return { score, bestWindow: seg.tokens.slice(spans[best][0], spans[best][1]), blocks: Array.from(hit) };
}

// The words that pushed a window toward "distress". Used to explain a flag
// (and to debug false alarms). Returns single words or two-word phrases,
// never the page text.
function topWordsFromTokens(tokens, model, n) {
  if (!model._byIdx) {
    model._byIdx = {};
    for (const k of Object.keys(model.vocab)) model._byIdx[model.vocab[k]] = k;
  }
  const counts = new Map();
  for (const g of ngrams(tokens, model.ngram_max)) {
    const i = model.vocab[g];
    if (i !== undefined) counts.set(i, (counts.get(i) || 0) + 1);
  }
  let norm = 0; const weighted = [];
  for (const [i, c] of counts) {
    const v = (model.sublinear_tf ? 1 + Math.log(c) : c) * model.idf[i];
    weighted.push([i, v]); norm += v * v;
  }
  norm = Math.sqrt(norm) || 1;
  return weighted
    .map(([i, v]) => [model._byIdx[i], (v / norm) * model.coef[i]])
    .filter((x) => x[1] > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n || 5)
    .map((x) => x[0]);
}

function topWords(text, model, n) {
  const tokens = tokenize(text);
  let best = tokens, bestScore = -1;
  for (const [s, e] of windowSpans(tokens.length)) {
    const w = tokens.slice(s, e), sc = mlScoreTokens(w, model);
    if (sc > bestScore) { bestScore = sc; best = w; }
  }
  return topWordsFromTokens(best, model, n);
}

function keywordMatches(text) {
  const raw = String(text || "");
  const plain = normalizeForKeywords(raw, "i", false);
  const variants = [[plain, "re"]];
  if (/1/.test(raw)) variants.push([normalizeForKeywords(raw, "l", false), "re"]);
  if (raw.includes("*")) variants.push([normalizeForKeywords(raw, "i", true), "reMasked"]);
  const found = [];
  for (const k of NORMALIZED_TERMS) {
    if (variants.some(([s, which]) => k[which].test(s))) found.push(k.term);
  }
  return found;
}

function protectiveMatches(text, hostname) {
  const lower = String(text || "").toLowerCase();
  const host = String(hostname || "").toLowerCase();
  const phrases = PROTECTIVE_PHRASES.filter((p) => lower.includes(p));
  const domains = SAFE_DOMAINS.filter((d) => host === d || host.endsWith("." + d));
  return phrases.concat(domains);
}

// Judge a whole page.
//   blocks:  [{ t: text, c: isChrome }, ...] in page order (plain strings also work)
//   options: { model: <model.json object or null>, hybrid: bool (needs model),
//              useAllowlist: bool, explain: bool }
// Returns which blocks are flagged, so the extension can count time only
// while one of them is on screen.
function classifyPage(blocks, hostname, options) {
  options = options || {};
  const model = options.model || null;
  const texts = blocks.map((b) => (typeof b === "string" ? b : b.t) || "");
  const flaggedBlocks = new Set();

  // A. keywords, block by block (menus included: a hashtag link still counts)
  const termSet = new Set();
  const keywordBlocks = new Set();
  texts.forEach((t, i) => {
    const m = keywordMatches(t);
    if (m.length) { keywordBlocks.add(i); m.forEach((x) => termSet.add(x)); }
  });
  const matchedTerms = Array.from(termSet);
  const domainHit = DOMAIN_BLOCKLIST.some((d) => String(hostname || "").includes(d));

  // B. model, segment by segment
  let score = null, words = [], mlHit = false, segments = 0;
  if (model) {
    const minTok = model.min_segment_tokens || 1;
    let bestSeg = null;
    score = 0;
    for (const seg of pageSegments(blocks)) {
      if (seg.tokens.length < minTok) continue;
      segments++;
      const r = scoreSegment(seg, model);
      if (r.score > score || !bestSeg) { score = Math.max(score, r.score); bestSeg = r; }
      if (r.score >= model.threshold) { mlHit = true; r.blocks.forEach((i) => flaggedBlocks.add(i)); }
    }
    if (mlHit && bestSeg && options.explain !== false) words = topWordsFromTokens(bestSeg.bestWindow, model, 5);
  }

  let method, flagged;
  if (model && options.hybrid) {
    method = "hybrid";
    flagged = mlHit || matchedTerms.length > 0 || domainHit;
    keywordBlocks.forEach((i) => flaggedBlocks.add(i));
  } else if (model) {
    method = "ml";
    flagged = mlHit || domainHit;
  } else {
    method = "keywords";
    flagged = matchedTerms.length > 0 || domainHit;
    keywordBlocks.forEach((i) => flaggedBlocks.add(i));
  }

  let suppressedBy = [];
  if (flagged && options.useAllowlist) {
    suppressedBy = protectiveMatches(texts.join("\n"), hostname);
    if (suppressedBy.length > 0) flagged = false;
  }
  if (!flagged) flaggedBlocks.clear();

  return {
    flagged, method, score, matchedTerms, suppressedBy, topWords: words,
    flaggedBlocks: Array.from(flaggedBlocks).sort((x, y) => x - y),
    segments, wholePage: flagged && flaggedBlocks.size === 0,
  };
}

// Judge one piece of plain text (used by the tests and research scripts).
function classify(text, hostname, options) {
  return classifyPage([{ t: String(text || ""), c: false }], hostname, options);
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    classify, classifyPage, pageSegments, scoreSegment, mlScore, mlScoreTokens, mlScorePage, windowScores, windowSpans,
    pageScoreFromWindows, topWords, topWordsFromTokens, tokenize, WINDOW_TOKENS, WINDOW_STRIDE, keywordMatches,
    protectiveMatches, KEYWORDS, KEYWORD_TERMS, normalizeForKeywords, PROTECTIVE_PHRASES, SAFE_DOMAINS, DOMAIN_BLOCKLIST,
  };
}
