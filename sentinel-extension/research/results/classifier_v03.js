// classifier.js
// Shared classification logic -- the single source of truth. Loaded two ways:
//   1. In the extension: background.js pulls it in via importScripts().
//   2. In Node: the test and research scripts require() it directly.
//
// Three pieces, any combination of which can be switched on:
//   A. KEYWORD baseline (Step 1 of the proposal's Methods section).
//   B. ML model (TF-IDF + logistic regression), trained in
//      research/run_evaluation.py and exported to model/model.json.
//      If no model is loaded, classification falls back to keywords.
//      HYBRID mode flags if EITHER the keywords match OR the model is
//      confident. This matters because the model only knows what was in
//      its training data (suicide-related Reddit posts), so it has never
//      seen eating-disorder terms like "thinspo"; the keyword list covers
//      that gap.
//   C. PROTECTIVE-CONTENT ALLOWLIST: suppresses a flag when the text
//      contains crisis-resource / prevention language. This is the
//      "short-term fix" for the false positives found in testing.
//      It is OFF by default because it has a real cost: someone in
//      distress may also mention a hotline. The evaluation measures
//      that tradeoff instead of assuming it.

// KEYWORD LIST, built from published research rather than guesswork.
// Each entry: term, how it is matched, and where it comes from.
//   match "token":  the term appears INSIDE a single word, so compound
//                   hashtags count (#thinspogoals contains "thinspo").
//                   Only used for coined words that never occur inside
//                   ordinary English words.
//   match "phrase": the term must appear as whole word(s).
// Before matching, text is lowercased, punctuation/#/-/_ become spaces,
// and repeated letters are collapsed ("selfharmmm" -> "selfharm"),
// because both studies below found communities stretch spellings to
// get around platform bans.
//
// Sources:
//   [C16] Chancellor, Pater, Clear, Gilbert & De Choudhury (2016),
//         "#thyghgapp: Instagram Content Moderation and Lexical Variation
//         in Pro-Eating Disorder Communities," CSCW '16, pp. 1199-1211.
//   [M16] Moreno, Ton, Selkie & Evans (2016), "Secret Society 123:
//         Understanding the Language of Self-Harm on Instagram,"
//         Journal of Adolescent Health 58(1), 78-84.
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
];
const KEYWORDS = KEYWORD_TERMS.map((k) => k.term);

function normalizeForKeywords(text) {
  return " " + String(text || "").toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .replace(/([a-z])\1+/g, "$1")
    .trim() + " ";
}
const NORMALIZED_TERMS = KEYWORD_TERMS.map((k) => ({
  ...k, norm: normalizeForKeywords(k.term).trim(),
}));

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

// Probability (0..1) that the text belongs to the positive class.
// Reproduces scikit-learn's TfidfVectorizer (raw counts x smoothed idf,
// then L2 normalisation) followed by LogisticRegression.
function mlScore(text, model) {
  const counts = new Map();
  for (const g of ngrams(tokenize(text), model.ngram_max)) {
    const idx = model.vocab[g];
    if (idx !== undefined) counts.set(idx, (counts.get(idx) || 0) + 1);
  }
  let norm = 0;
  const weighted = [];
  for (const [idx, c] of counts) {
    const w = c * model.idf[idx];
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

// Whole web pages are much longer and messier than the posts the model was
// trained on, and menus/buttons/comments dilute the signal (measured in
// research/results/page_clutter_test.csv). So pages are scored in
// overlapping windows of WINDOW_TOKENS words. Window size was fixed in
// advance, not tuned on the test set.
const WINDOW_TOKENS = 100;
const WINDOW_STRIDE = 50;

// The score of every window on the page.
function windowScores(text, model) {
  const tokens = tokenize(text);
  if (tokens.length <= WINDOW_TOKENS) return [mlScore(text, model)];
  const scores = [];
  for (let start = 0; start < tokens.length; start += WINDOW_STRIDE) {
    scores.push(mlScore(tokens.slice(start, start + WINDOW_TOKENS).join(" "), model));
    if (start + WINDOW_TOKENS >= tokens.length) break;
  }
  return scores;
}

// Turn the window scores into one page score.
//   "max":    the highest window (one suspicious stretch is enough).
//   "second": the second-highest window on pages with 3+ windows, so a
//             single borderline stretch cannot flag a long page by itself.
function pageScoreFromWindows(scores, rule) {
  const sorted = scores.slice().sort((a, b) => b - a);
  if (rule === "second" && sorted.length >= 3) return sorted[1];
  return sorted[0];
}

function mlScorePage(text, model) {
  return pageScoreFromWindows(windowScores(text, model), model.page_rule || "max");
}

// The words that pushed the page's highest-scoring window toward "distress".
// Used to explain a flag (and to debug false alarms). Returns single words
// or two-word phrases, never the page text.
function topWords(text, model, n) {
  const tokens = tokenize(text);
  let bestText = tokens.join(" "), bestScore = -1;
  if (tokens.length > WINDOW_TOKENS) {
    for (let start = 0; start < tokens.length; start += WINDOW_STRIDE) {
      const w = tokens.slice(start, start + WINDOW_TOKENS).join(" ");
      const sc = mlScore(w, model);
      if (sc > bestScore) { bestScore = sc; bestText = w; }
      if (start + WINDOW_TOKENS >= tokens.length) break;
    }
  }
  if (!model._byIdx) {
    model._byIdx = {};
    for (const k of Object.keys(model.vocab)) model._byIdx[model.vocab[k]] = k;
  }
  const toks = tokenize(bestText), counts = new Map();
  for (const g of ngrams(toks, model.ngram_max)) {
    const i = model.vocab[g];
    if (i !== undefined) counts.set(i, (counts.get(i) || 0) + 1);
  }
  let norm = 0; const weighted = [];
  for (const [i, c] of counts) { const v = c * model.idf[i]; weighted.push([i, v]); norm += v * v; }
  norm = Math.sqrt(norm) || 1;
  return weighted
    .map(([i, v]) => [model._byIdx[i], (v / norm) * model.coef[i]])
    .filter((x) => x[1] > 0)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n || 5)
    .map((x) => x[0]);
}

function keywordMatches(text) {
  const norm = normalizeForKeywords(text);
  const found = [];
  for (const k of NORMALIZED_TERMS) {
    if (k.match === "phrase") {
      if (norm.includes(" " + k.norm + " ")) found.push(k.term);
    } else if (norm.includes(k.norm)) {
      found.push(k.term); // token match: the term sits inside a word
    }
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

// options: { model: <model.json object or null>,
//            hybrid: bool (needs model), useAllowlist: bool }
function classify(text, hostname, options) {
  options = options || {};
  const model = options.model || null;
  const matchedTerms = keywordMatches(text);
  const domainHit = DOMAIN_BLOCKLIST.some((d) => String(hostname || "").includes(d));

  let method, score = null, flagged, words = [];
  if (model) {
    score = mlScorePage(text, model);
    const mlHit = score >= model.threshold;
    if (mlHit && options.explain !== false) words = topWords(text, model, 5);
    if (options.hybrid) {
      method = "hybrid";
      flagged = mlHit || matchedTerms.length > 0 || domainHit;
    } else {
      method = "ml";
      flagged = mlHit || domainHit;
    }
  } else {
    method = "keywords";
    flagged = matchedTerms.length > 0 || domainHit;
  }

  let suppressedBy = [];
  if (flagged && options.useAllowlist) {
    suppressedBy = protectiveMatches(text, hostname);
    if (suppressedBy.length > 0) flagged = false;
  }

  return { flagged, method, score, matchedTerms, suppressedBy, topWords: words };
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    classify, mlScore, mlScorePage, windowScores, pageScoreFromWindows, topWords, tokenize, WINDOW_TOKENS, WINDOW_STRIDE, keywordMatches, protectiveMatches,
    KEYWORDS, KEYWORD_TERMS, normalizeForKeywords, PROTECTIVE_PHRASES, SAFE_DOMAINS, DOMAIN_BLOCKLIST,
  };
}
