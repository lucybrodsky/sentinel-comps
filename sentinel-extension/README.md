# Sentinel - Browser Extension Prototype (v0.4)

A Chrome extension that counts the time that content about eating disorders,
self-harm, and suicide is **on your screen**, helps you stay within a weekly
limit **you** choose, and, if you pass it repeatedly, helps you reach out to
someone you trust. All analysis happens on your computer.

> **Presenting this?** Read `DEMO-SCRIPT.md` first: install checklist, a
> step-by-step demo with what to say, and honest answers to likely questions.

## What changed in v0.4

**The problem.** v0.3 read a whole web page as one long string. A short post
was mixed in with every menu and button around it, so the page's ordinary
words drowned it out. Placed inside 300 words of menus, a post under 30
words was caught only **10%** of the time.

**The fix: read the page the way a person does.**

1. `blocks.js` splits the page into pieces: each paragraph, post, headline
   or menu item. Menus, buttons, link lists and labels are marked as page
   furniture and are not scored.
2. Each piece of writing is judged on its own words. A long article still
   needs two 100-word stretches over the cutoff, which is what keeps false
   alarms low on long pages.
3. Sentinel now knows **which** piece was flagged, so it counts time only
   while that piece is actually on screen, and can blur it until you click.
4. The text model was retrained with nine more kinds of everyday writing
   (books, news, speeches, product reviews, tweets, chat, real job postings,
   counsellor answers), so fewer ordinary pages look like distress.
5. The keyword list now undoes common disguises before matching (th1nsp0,
   t h i n s p o, thinspooo, thínspo, th*nspo).
6. At three strikes, one button opens your own email or messages app with a
   note to your trusted person already written. Nothing is sent until you
   press send.

**Measured on held-out test data** (full tables: `research/results/v04_results.md`):

| | v0.3 | v0.4 |
|---|---|---|
| Distress posts caught, post by itself (23,207 posts) | 92.4% | 92.2% |
| Ordinary Reddit posts flagged (23,208 posts) | 5.2% | 5.3% |
| Everyday pages flagged (1,794 pages, 13 kinds of writing) | 4.3% | 1.5% |
| Short post (under 30 words) on a busy page, still caught | 10% | 69% |
| Post of 30 to 59 words on a busy page | 30% | 88% |
| Distress post inside a feed of 8 ordinary posts | 80% | 94% |
| Disguised spellings of listed terms (180 forms) | 52 | 159 |
| Feed of 8 ordinary posts with at least one post flagged | 18% | 34% |

The last row is the cost. Judging every post separately gives every ordinary
post its own roughly 5% chance of a false flag, so a feed of eight often has
one. The difference is that v0.4 counts only the seconds that one post is on
screen, where v0.3 counted the whole page.

## Install (2 minutes)

1. Unzip this folder.
2. Open `chrome://extensions`, turn on **Developer mode** (top right).
3. Click **Load unpacked** and choose this folder. If v0.3 is installed,
   remove it first, or click its reload arrow after replacing the folder.
4. Click **Details** on Sentinel and turn on **Allow access to file URLs**
   (needed only for the local demo page).
5. The setup page opens. Choose a limit and, if you like, a trusted person.
6. Pin Sentinel: click the puzzle-piece icon in the toolbar, then the pin.

## Try it

Open `demo.html` from this folder in Chrome. It has eight scenarios made of
synthetic text. The two new ones worth showing:

- **6. Short post on a busy page**: the case v0.3 missed.
- **7. A feed: scroll to the post**: nothing is counted at the top of the
  page. Scroll down and the indicator appears when the flagged post comes
  into view; scroll past and it stops. Turn on "Blur flagged posts" in the
  popup and the post is blurred until you click it.

## How it works

```
web page ──► blocks.js ──► classifier.js ──► content.js ──► background.js ──► popup
             split into    keyword list +    is a flagged    count seconds,    weekly total,
             pieces        text model, per   piece on        limit, strikes    reach-out
                           piece             screen?
```

| File | What it does |
|---|---|
| `blocks.js` | Splits a page into pieces of visible text and marks menus/buttons/labels. |
| `classifier.js` | Judges each piece: research-based keyword list (with disguise undoing) and the text model. Shared by the extension and every test. |
| `model/model.json` | The trained text model: 40,000 words and word pairs with a weight each. |
| `content.js` | Runs in each page: sends pieces to be judged, watches whether a flagged piece is on screen, shows the indicator, blurs if asked. |
| `background.js` | Counts time, keeps the weekly total, runs the limit and strikes. |
| `popup.*`, `options.*` | The Sentinel panel and the setup page. |
| `shared.js` | Dates, limits, the trusted-person message. |
| `demo.html` | Eight synthetic scenarios for demos. |
| `test/e2e.js` | End-to-end tests in a real browser, including known-answer timing tests. |
| `research/v4/` | Training, tuning and evaluation scripts for this version. |

## Privacy

- Page text is analyzed on this computer and is never stored or sent anywhere.
- Webmail, calendars and documents are never read (editable list in Settings).
- Saved on this computer only: minutes per day, your settings, and for the
  last page checked: its site name, whether it was flagged, and the few
  words that raised its score.
- Nothing leaves the computer unless you send the note to your trusted person yourself.
- Incognito windows are not monitored unless you turn that on in Chrome.

## Known limits (please read before trusting a number)

- **No eating-disorder training data.** That content is caught only by the
  keyword list. The text model was trained on suicide-related Reddit posts.
- **It reads vocabulary, not intent.** A crisis-hotline page, a news story
  or a recovery post can be flagged. About 1 in 20 ordinary teen Reddit
  posts is flagged.
- **Labels are approximate.** A post counts as "distress" because of the
  subreddit it was posted in, not because a clinician read it.
- **Very short posts.** Pieces under 8 words are not scored by the model.
  Posts under 30 words are caught about 69% of the time.
- **Real sites were not tested.** Busy pages and feeds were generated by a
  script and opened in headless Chromium on Linux. Real sites build pages
  in ways the splitter may not expect, and nothing was tested on a Mac.
- **Images and video are not read.** English only.
- **Easy to switch off**, by design: it is a tool for someone who wants it.

## Reproduce the results

```
pip install scikit-learn pandas nltk scipy ; npm i playwright
python3 research/v4/build_cache.py --csv Suicide_Detection.csv --out cache/
python3 research/v4/tune.py --cache cache/ --variants B,E,B40,E40,E40sub,B40C3   # choices on validation data
python3 research/v4/export_model.py --cache cache/ --variant E40sub              # writes model/model.json
python3 research/v4/final_eval.py --csv Suicide_Detection.csv                    # held-out test, v0.3 vs v0.4
python3 research/v4/busy_pages.py --csv Suicide_Detection.csv --per-bucket 800 --ordinary 2000
node research/v4/disguise_test.js
node test/e2e.js
```

The everyday-text collections come from NLTK, SkillSpan (job postings, MIT
licence) and counsel-chat (counsellor answers, MIT licence); see
`research/v4/corpora.py`. The Reddit dataset is Kaggle's "Suicide and
Depression Detection". No post text is printed or saved by any script.

**How the model was chosen.** Rules were fixed before looking: at most 1% of
the original 702 everyday documents flagged, at most 2% averaged over all
everyday sources, at most 5% of ordinary Reddit posts. Among settings that
met all three on validation data, the one catching the most distress posts
(averaged over four post lengths) was kept. Nine model variants landed
within about 1.3 points of each other; ties were broken toward the variant
that flagged fewer counselling questions about everyday problems.

## Earlier versions

- **v0.3**: fixed false alarms on everyday pages (40.5% → 0.4% of 702
  documents) by adding everyday text to training and requiring two chunks
  to agree on long pages. See `research/results/false_alarm_results.md`.
- **v0.2**: first trained model, hybrid detection, reliability fixes.
- **v0.1**: keyword list only.

Built with help from Claude (Anthropic) for coding and analysis.
