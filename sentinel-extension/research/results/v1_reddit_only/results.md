# Sentinel classifier evaluation

- Dataset: `Suicide_Detection.csv` - 232074 posts, 167093 train / 18566 validation / 46415 test (stratified, seed 42)
- Run date: 2026-10-08
- Model cutoff: 0.24, chosen on a separate validation set (18566 posts held out of training) by maximizing F2, which counts recall twice as much as precision, per the proposal's priority on catching distress. The test set was not used for this.
- Browser/Python model parity: max score difference 2.5e-07 (matches)

| Classifier | Precision | Recall | F1 | False positives | Missed (false negatives) |
|---|---|---|---|---|---|
| Old keyword list | 0.97 | 0.40 | 0.56 | 328 | 13965 |
| New keyword list | 0.97 | 0.48 | 0.64 | 385 | 12095 |
| New keywords +allowlist | 0.97 | 0.46 | 0.62 | 377 | 12610 |
| ML model (cutoff 0.50) | 0.94 | 0.93 | 0.94 | 1311 | 1526 |
| ML model (cutoff 0.24) | 0.87 | 0.98 | 0.92 | 3332 | 517 |
| ML (cutoff 0.24) +allowlist | 0.87 | 0.95 | 0.91 | 3319 | 1143 |
| Hybrid (cutoff 0.24) | 0.87 | 0.98 | 0.92 | 3395 | 499 |
| Hybrid (cutoff 0.24) +allowlist | 0.87 | 0.95 | 0.91 | 3381 | 1125 |

Share of 'suicide'-labeled test posts containing none of the keywords: 52%

## What these labels mean (read before presenting)
The 'suicide' label means a post came from r/SuicideWatch (or r/depression, depending on the dataset version); 'non-suicide' means it came from r/teenagers. That measures whether text is *about personal suicidal distress*, not whether content *promotes harm*, and it covers suicide only, not eating disorders. Subreddit is also a noisy stand-in for a true label. A high score here shows the topic-detection half of Sentinel's two-signal design works; it does not show harm-direction detection works.

## Page-clutter experiment
3000 distress and 3000 non-distress test posts, surrounded by N random words of website clutter (menus, buttons, links), the way a real page wraps a post. 'Whole page' = score all text at once; 'windowed' = the extension's method (100-word windows, highest window wins).

| Clutter words | Whole-page ML recall | Windowed ML recall | Windowed hybrid recall | Windowed ML false-positive rate |
|---|---|---|---|---|
| 0 | 97% | 97% | 97% | 14.9% |
| 100 | 75% | 89% | 91% | 7.6% |
| 300 | 36% | 87% | 89% | 7.4% |
| 1000 | 4% | 87% | 89% | 7.3% |

Clutter here is a single synthetic vocabulary, so this is a stress test, not a measurement of performance on real websites.

## Top model features
Toward 'suicide': suicide, suicidal, life, kill, myself, pills, die, killing, living, mg, alive, end it, end, mei, kill myself

Toward 'non-suicide': teenagers, horny, crush, bored, minecraft, school, rn, rant, dm, like, covid, bruh, boys, cute, cool
