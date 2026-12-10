# Sentinel: a time-aware content monitor

**Lucy Brodsky - Occidental College, Computer Science Comprehensive Project (COMP 490), Fall 2026**

Sentinel is a Chrome extension that notices when content about eating
disorders, self-harm or suicide is **on your screen** and counts how long it
stays there. You choose a weekly limit (at most 30 minutes). The first time you
pass it you get a private nudge; after three strikes, Sentinel offers to open a
pre-written message to someone you trust, in your own email or messages app.
It never sends anything by itself, and all page text is analysed on your own
computer and never stored.

| | |
|---|---|
| Paper (LaTeX source) | [`paper/`](paper/) - `document.tex`, `references.bib`, figures |
| The extension | [`sentinel-extension/`](sentinel-extension/) |
| Training and evaluation code | [`sentinel-extension/research/`](sentinel-extension/research/) |
| Raw results (every number in the paper) | [`sentinel-extension/research/results/`](sentinel-extension/research/results/) |
| Everyday-text data used for training | [`extdata/`](extdata/) |
| Poster | [`poster/Sentinel_Poster.pdf`](poster/Sentinel_Poster.pdf) |

---

## 1. Try the extension (5 minutes)

Requirements: Google Chrome (tested with Chromium 141 via Playwright; any
current Chrome works), on macOS, Windows or Linux.

1. Download this repository (green **Code** button → **Download ZIP**) and unzip it.
2. Open `chrome://extensions` and turn on **Developer mode** (top right).
3. Click **Load unpacked** and choose the `sentinel-extension` folder.
4. Click **Details** on Sentinel and turn on **Allow access to file URLs**
   (needed only for the local demo page).
5. The setup page opens: choose a weekly limit and, optionally, a trusted person.
6. Open `sentinel-extension/demo.html` in Chrome. It has eight scenarios made
   of synthetic text (no real posts). Click the Sentinel icon in the toolbar to
   see what was flagged and why. `sentinel-extension/DEMO-SCRIPT.md` walks
   through a full demo.

---

## 2. Replication instructions

### Software (versions used for the paper)

| Software | Version | Used for |
|---|---|---|
| Python | 3.13 | training and evaluation |
| scikit-learn / NumPy / SciPy / pandas | 1.9.1 / 2.5.3 / 1.18.1 / 3.0.5 | model training (`requirements.txt`) |
| NLTK | 3.10.4 | everyday-text corpora |
| matplotlib | 3.11.2 | paper figures |
| Node.js | 22 | runs the extension's own JavaScript in tests |
| Playwright | 1.63.0 | real-browser tests (`package.json`) |
| LaTeX (TeX Live with biblatex + biber) | 2024 | the paper |

Hardware: any laptop runs the extension and the tests. Rebuilding the model
from scratch (step 3 below) needs about 8 GB of RAM and 20-30 minutes.

### Step 1 - install

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
npm install                      # installs Playwright 1.63.0 from package.json
npx playwright install chromium  # the browser used by the tests
python3 -m nltk.downloader brown reuters movie_reviews webtext gutenberg abc \
    inaugural state_union nps_chat twitter_samples sentence_polarity \
    product_reviews_1 product_reviews_2
```

### Step 2 - get the Reddit dataset (not included in this repository)

Download **Suicide and Depression Detection** by Nikhileswar Komati from Kaggle
(<https://www.kaggle.com/datasets/nikhileswarkomati/suicide-watch>) and save
`Suicide_Detection.csv` anywhere (below it is assumed to be in the repository
root). It is not included because it is 159 MB (over GitHub's 100 MB file
limit) and because it contains people's posts about suicidal feelings, which
should not be redistributed. It has 232,074 posts, half labelled `suicide` and
half `non-suicide`, with columns `text` and `class`.

The other training data, everyday writing that is not about distress, is
included in `extdata/` (see `extdata/README.md`) or downloaded by NLTK in step 1.

### Step 3 - reproduce the results

Run from inside `sentinel-extension/`. Each script prints a table and writes a
JSON file to `research/results/`. No script prints or saves the text of any post.

```bash
cd sentinel-extension

# quick checks (about 2 minutes, no dataset needed)
node test/run-tests.js                 # hand-made edge cases
node test/e2e.js                       # 18 checks in a real browser, incl. known-answer timing tests
node research/v4/disguise_test.js      # disguised spellings + hand-written challenge set

# held-out evaluation of the shipped model (about 10 minutes each)
python3 research/v4/final_eval4.py --csv ../Suicide_Detection.csv     # all four versions, held-out test data
python3 research/v4/busy_pages4.py --csv ../Suicide_Detection.csv --per-bucket 800 --ordinary 2000

# rebuild the model from scratch (optional, 20-30 minutes, about 8 GB RAM)
python3 research/v4/build_cache.py --csv ../Suicide_Detection.csv --out ../cache
python3 research/v4/tune.py --cache ../cache --variants shipped,B,E,B40,Bsub,E40,BC3,E40C3,E40sub,B40C3
python3 research/v4/export_model.py --cache ../cache --variant E40sub   # writes model/model.json

# re-draw the paper's charts from the result files
cd .. && python3 paper/figures/make_figures.py
```

| Script | Writes | Used in the paper for |
|---|---|---|
| `research/v4/final_eval4.py` | `four_versions_final_eval.json` | Table 1, Figure 6 (detection, everyday false alarms, feeds) |
| `research/v4/busy_pages4.py` | `four_versions_busy_pages.json` | Table 1, Figure 5 (busy pages) |
| `research/v4/final_eval.py` | `v04_final_eval.json` | v0.3 vs v0.4 only (same numbers as above) |
| `research/v4/disguise_test.js` | `v04_disguise_and_challenge.json` | Table 2 |
| `test/e2e.js` | `v04_e2e_results.json` | Table 2, timing results |
| `research/v4/tune.py` | `cache/tuning.json` | model selection (Section 4) |
| `research/v4/export_model.py` | `model/model.json`, `v04_model_choice.json` | the shipped model |

Small differences (well under a percentage point) can appear if library
versions differ; the train/validation/test split itself is fixed by a random
seed (42).

### Step 4 - build the paper

```bash
cd paper && latexmk -pdf document.tex      # or: make
```

Or upload the `paper/` folder to Overleaf and compile there.

---

## 3. Code architecture overview

```
web page --> blocks.js --> content.js --PAGE_BLOCKS--> background.js --> classifier.js + model/model.json
             (split)       (in page)  <--flagged idx--  (service       (keyword list + text model)
                                      --VIEW on/off-->   worker)  --> chrome.storage.local --> popup / options
```

A diagram is in `paper/figures/architecture.pdf`.

**Inside each web page (content scripts)**
- `blocks.js` splits the visible page into *blocks*: each paragraph, post, headline or
  menu item. Each block is `{t: text, c: true if page furniture (menu, button, link
  list, label), s: true if a new post starts here}`.
- `content.js` sends the blocks to the background script, receives the indexes of the
  flagged blocks, and watches (IntersectionObserver) whether a flagged block is on
  screen. It reports that as a `VIEW` message, shows the small indicator, and can blur
  flagged blocks.

**Background (service worker)**
- `background.js` owns all state: the timer (counts only while a flagged block is on
  screen, in the active tab, in a focused window), daily and weekly totals, the
  limit, and strikes. State that must survive Chrome stopping the worker is kept in
  `chrome.storage.session`.
- `classifier.js` is the single source of truth for detection. It is used by the
  extension and, unchanged, by every test and evaluation script (it also runs
  under Node). `classifyPage(blocks, hostname, options)` returns
  `{flagged, flaggedBlocks, score, matchedTerms, topWords, ...}`.
- `model/model.json` holds the trained model: 40,000 words and word pairs with an IDF
  value and a weight each, the intercept, the cutoff (0.44), and the page rules.

**Interface**
- `popup.html/js/css` is the panel: this week's minutes, the live counter, strikes,
  why the last page was flagged, and the reach-out panel.
- `options.html/js/css` is the setup page: limit, trusted person (with consent box),
  never-read sites, and delete-all-data.
- `shared.js` holds date helpers, the limit rules, and the trusted-person message.

**What is stored** (`chrome.storage.local`, on the user's computer only):
`weeklyExposure`, `dailyExposure` (seconds), `settings`, `profile`, `notifyState`
(strikes), `lastResult` (site name, flagged or not, score, a few words that raised the
score). **Page text is never stored.**

**Research pipeline** (`sentinel-extension/research/v4/`):
`corpora.py` (load all text, split by document) → `build_cache.py` (word counts) →
`tune.py` + `select_config.py` (train variants, choose settings on validation data
only) → `export_model.py` (write `model.json`, check JavaScript matches Python) →
`final_eval4.py`, `busy_pages4.py`, `disguise_test.js` (held-out tests through the
extension's real JavaScript) → `research/results/*.json` → `paper/figures/make_figures.py`.
Older experiments (v0.2/v0.3) are in `research/*.py`; the hand-written challenge set
is in `research/challenge/`.

**How to extend it**
- New model: train it, then run `export_model.py`; the extension loads whatever is in
  `model/model.json` (same format).
- New keyword: add it to `KEYWORD_TERMS` in `classifier.js` (with its source), then
  run `node test/run-tests.js`.
- New default never-read site: `DEFAULT_IGNORED_SITES` in `shared.js`.
- New test: copy `research/v4/disguise_test.js` (it loads `classifier.js` directly).

---

## Data availability

- `sentinel-extension/research/results/` - every result file behind the paper's
  tables and figures (JSON and Markdown summaries), plus earlier versions' models.
- `sentinel-extension/research/challenge/challenge_set.json` - the 94-item
  hand-written challenge set (all text written for testing; no real posts).
- `sentinel-extension/research/data/` - the real pages that caused false alarms in
  daily use (job postings), and stand-in pages.
- `extdata/` - everyday writing used as training data (with licences).
- The Reddit dataset is not redistributed; see Step 2.

## Acknowledgments and AI use

Prof. Teddy Pozo and the COMP 490 seminar. Coding and analysis were done with
substantial assistance from Claude (Anthropic).

If you or someone you know is struggling, call or text **988** (U.S. Suicide &
Crisis Lifeline).
