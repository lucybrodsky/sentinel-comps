# Sentinel v0.4: results on held-out test data

Every choice (model variant, cutoff, minimum length, page rule) was made on validation data. The numbers below come from test data that was not used for any choice. Both versions were run through their real JavaScript in hybrid mode (keyword list OR text model). Regenerate with `research/v4/final_eval.py`, `busy_pages.py`, `disguise_test.js`, and `test/e2e.js`.

- **v0.3** read the whole page as one long string (cutoff 0.50).
- **v0.4** splits the page into pieces and judges each piece of writing on its own (cutoff 0.44, pieces under 8 words are not scored by the model, 40,000 words and word pairs).

## 1. Posts and everyday pages, one at a time

| | v0.3 | v0.4 |
|---|---|---|
| Distress posts caught | 92.4% (21,437/23,207) | 92.2% (21,406/23,207) [95% CI 91.9–92.6] |
| Ordinary Reddit posts flagged | 5.2% (1,217/23,208) | 5.3% (1,239/23,208) [95% CI 5.1–5.6] |
| Everyday pages flagged, same 702 documents as before | 0.4% (3/702) | 0.1% (1/702) [95% CI 0.0–0.8] |
| Everyday pages flagged, all 13 sources | 4.3% (77/1,794) | 1.5% (26/1,794) [95% CI 1.0–2.1] |
| Counselling questions flagged (in-between case) | 47.2% (59/125) | 32.8% (41/125) [95% CI 25.2–41.4] |
| Flags that are real (precision), F1 | 0.946, 0.935 | 0.945, 0.934 |
| Everyday pages flagged, average over the 13 sources | 4.0% | 1.4% |

Everyday pages by source (v0.3 → v0.4): books 4.4% → 1.1% (n=90); chat 0.0% → 5.7% (n=35); help_answers 15.2% → 1.7% (n=303); job_postings 0.0% → 0.0% (n=65); news_abc 0.6% → 0.0% (n=160); product_reviews 0.0% → 0.0% (n=103); review_sentences 0.0% → 0.8% (n=120); speeches 18.8% → 0.0% (n=16); tweets 10.0% → 8.0% (n=200); brown 2.7% → 0.0% (n=75); movie_reviews 0.7% → 0.7% (n=150); reuters 0.0% → 0.0% (n=375); webtext 0.0% → 0.0% (n=102).

## 2. A distress post on a busy web page (real browser)

Each post was placed on a generated page with 300 words of menus, sidebars and buttons, in three page styles, and opened in headless Chromium. Percent caught, v0.3 → v0.4. All three styles gave the same v0.4 result.

| Post length | n posts | Post by itself | On a busy page |
|---|---|---|---|
| under 30 words | 800 | 71.8% → 69.0% | 10.3% → 69.0% |
| 30 to 59 | 800 | 87.0% → 88.2% | 29.8% → 88.2% |
| 60 to 119 | 800 | 95.0% → 94.9% | 50.6% → 94.9% |
| 120 or more | 800 | 96.6% → 96.8% | 95.1% → 96.8% |
| Ordinary posts (false alarms) | 2000 | 5.1% → 5.4% | 2.2% → 5.4% |

## 3. A distress post in a feed of ordinary posts

1,500 feeds of 8 ordinary Reddit posts with one distress post inserted, and 1,500 feeds of 8 ordinary posts only.

| | v0.3 | v0.4 |
|---|---|---|
| Feed with one distress post: page flagged | 80.2% (1,203/1,500) | 94.1% (1,411/1,500) |
| ... when that post is under 30 words | 34.2% (50/146) | 75.3% (110/146) |
| ... when that post is 30 to 59 | 52.9% (109/206) | 91.8% (189/206) |
| ... when that post is 60 to 119 | 77.9% (271/348) | 96.0% (334/348) |
| ... when that post is 120 or more | 96.6% (773/800) | 97.2% (778/800) |
| The distress post itself is the flagged piece | not possible (whole page) | 91.5% (1,373/1,500) |
| Feed of 8 ordinary posts: at least one post flagged | 18.2% (273/1,500) | 34.2% (513/1,500) |

The last row is the cost of judging every post separately: each ordinary Reddit post has about a 5% chance of being flagged, so a feed of eight often contains one. In v0.4 time is counted only while the flagged post is on screen, not for the whole page as in v0.3.

## 4. Disguised spellings (keyword list only; not a blind test)

| Disguise | v0.3 | v0.4 |
|---|---|---|
| plain | 20/20 | 20/20 |
| mixed capitals | 20/20 | 20/20 |
| stretched letters | 20/20 | 20/20 |
| spaced-out letters | 0/20 | 16/20 |
| dots between letters | 0/20 | 16/20 |
| leetspeak | 0/20 | 20/20 |
| masked vowel (*) | 0/20 | 18/20 |
| accented vowel | 0/20 | 20/20 |
| hyphen or underscore | 9/20 | 9/20 |
| hidden zero-width space | 3/20 | 20/20 |
| **all disguised forms** | **52/180** | **159/180** |

Hand-written challenge set (94 items, written by the developer, not blind): 78/94 → 83/94 judged right; ordinary-type pages 43/50 → 45/50; spelling evasion 6/10 → 10/10; non-English 1/4 → 0/4.

## 5. Does the timer count the right amount? (known-answer tests in a real browser)

- PASS: everyday page is not flagged
- PASS: research-listed term is flagged by the keyword list
- PASS: disguised spelling (th1nsp0, t h i n s p o) is flagged
- PASS: going back to an everyday page clears the flag
- PASS: short post inside 400 words of menus is flagged (v0.3 missed it)
- PASS: timing: post on screen 10 s is counted within 2 s (about 1.5 s start-up lag) (on screen 10 s, counted 8.5 s)
- PASS: feed: exactly one of eight posts is flagged
- PASS: feed: nothing counted while the flagged post is off screen
- PASS: feed: indicator appears when the post scrolls into view
- PASS: timing: post scrolled into view for 8 s is counted within 1.5 s (counted 8.0 s)
- PASS: timing: 0 s counted for 4 s scrolled away
- PASS: blur: flagged post is blurred, and 0 s counted while blurred
- PASS: blur: after clicking to show it, 5 s on screen is counted within 1.5 s (counted 5.0 s)
- PASS: timing: 0 s counted while another tab is in front
- PASS: timing: counting resumes when the tab comes back
- PASS: never-read list: page is not read and not counted
- PASS: three passes of the 30-minute limit give three strikes and the reach-out prompt
- PASS: stored data contains no page text

18 of 18 checks passed in headless Chromium (Playwright), Linux.

## What these numbers do not show

- The labels come from which subreddit a post was in, not from a clinician. "Ordinary" Reddit posts are from one teen subreddit.
- There is still no eating-disorder training data; that content is covered only by the keyword list.
- Busy pages and feeds were generated by a script. Real sites were not tested, and neither was a real Mac.
- The model reads vocabulary, not intent: a crisis-hotline page can still be flagged.
- English only.

## 6. All four versions side by side

v0.1 = original keyword list only (substring match). v0.2 = first Reddit-only model, cutoff 0.24, highest 100-word chunk wins, plus the v0.1 list. v0.3 and v0.4 as above. Same held-out test data and the same busy-page browser test for all four (`research/v4/final_eval4.py`, `busy_pages4.py`).

| | v0.1 | v0.2 | v0.3 | v0.4 |
|---|---|---|---|---|
| Distress posts caught, post by itself | 39.8% | 97.9% | 92.4% | 92.2% |
| On a busy page, post under 30 words | 15.4% | 31.1% | 10.3% | 69.0% |
| On a busy page, post 30 to 59 | 25.1% | 82.5% | 29.8% | 88.2% |
| On a busy page, post 60 to 119 | 33.2% | 98.5% | 50.6% | 94.9% |
| On a busy page, post 120 or more | 49.4% | 99.5% | 95.1% | 96.8% |
| Everyday pages falsely flagged (1,794) | 1.9% | 57.4% | 4.3% | 1.5% |
| Ordinary Reddit posts flagged | 1.4% | 14.6% | 5.2% | 5.3% |

v0.2 catches the most posts, but it flags over half of everyday pages, which is why it was replaced.
