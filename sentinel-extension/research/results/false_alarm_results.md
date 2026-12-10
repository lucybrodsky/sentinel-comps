# False-alarm reduction: results

Run date 2026-11-03. Reddit test posts: 46415. Ordinary web-text test documents: 702 (never used for training or for choosing anything). The cutoff for each model was chosen on separate validation documents so that the model flags at most 1.0% of ordinary pages.

Shipped setting: cutoff 0.50, page rule 'second'. JS/Python score parity (model B): max difference 2.3e-07.

## Comparison (hybrid decision: model score OR kept keywords)

| Setup | Cutoff | Reddit recall | Reddit precision | Normal Reddit posts flagged | Ordinary web pages flagged | The 3 real false alarms still flagged | Recall inside page clutter |
|---|---|---|---|---|---|---|---|
| v1: Reddit-only model, old cutoff, original keywords | 0.24 | 0.98 | 0.87 | 14.6% | 40.5% | 3 of 3 | 88.7% |
| Reddit-only model, cutoff from false-alarm budget | 0.81 | 0.83 | 0.97 | 2.3% | 1.6% | 0 of 3 | 69.8% |
| v2: + everyday web text | 0.59 | 0.91 | 0.95 | 4.6% | 1.1% | 0 of 3 | 76.4% |
| v2 + two-window rule **(ships)** | 0.50 | 0.92 | 0.95 | 5.2% | 0.4% | 0 of 3 | 67.2% |

The three 'real false alarms' are pages that were falsely flagged during real use (two Handshake job listings and a bank posting with a wellbeing paragraph). They were never used in training.

## Ordinary web pages flagged, by kind of text (test documents)

| Setup | brown | movie_reviews | reuters | webtext |
|---|---|---|---|---|
| v1: Reddit-only model, old cutoff, original keywords | 94.7% | 78.0% | 12.5% | 48.0% |
| Reddit-only model, cutoff from false-alarm budget | 5.3% | 4.0% | 0.0% | 1.0% |
| v2: + everyday web text | 6.7% | 1.3% | 0.0% | 1.0% |
| v2 + two-window rule | 2.7% | 0.7% | 0.0% | 0.0% |

## Pick your own tradeoff (shipped model; model score only)

| False-alarm budget on ordinary pages | Cutoff | Ordinary pages flagged (test) | Distress posts caught (test) |
|---|---|---|---|
| 0.5% | 0.55 | 0.4% | 0.91 |
| 1.0% | 0.50 | 0.4% | 0.92 |
| 2.0% | 0.37 | 2.3% | 0.95 |
| 5.0% | 0.25 | 4.0% | 0.97 |

## The pages that were falsely flagged in real use (page score; flagged if at or above the cutoff)

| Page | v1: Reddit-only model, old cutoff, original keywords (cutoff 0.24) | Reddit-only model, cutoff from false-alarm budget (cutoff 0.81) | v2: + everyday web text (cutoff 0.59) | v2 + two-window rule (cutoff 0.50) |
|---|---|---|---|---|
| Google financial-analyst posting (Handshake) | 0.27 | 0.27 | 0.13 | 0.08 |
| Sales-rep job listing (Handshake) | 0.26 | 0.26 | 0.16 | 0.13 |
| Bank posting with wellbeing-benefits paragraph | 0.39 | 0.39 | 0.20 | 0.10 |

## Stand-in pages (my guesses at page text; illustrative only, not real captures)

| Setup | Flagged (of 4) |
|---|---|
| v1: Reddit-only model, old cutoff, original keywords | 1 |
| Reddit-only model, cutoff from false-alarm budget | 0 |
| v2: + everyday web text | 0 |
| v2 + two-window rule | 1 |

## Keywords had to earn their place (validation data only)

| Term | Source | Share of all distress posts it appears in | Extra distress caught beyond the model | False alarms on ordinary validation pages | Decision |
|---|---|---|---|---|---|
| thinspo | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| thinspiration | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| proana | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| pro ana | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| proanorexia | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| thighgap | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| thigh gap | C16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| promia | SEED | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| bonespo | SEED | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| meanspo | SEED | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| selfharm | M16 | 0.1% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| self harm | M16 | 1.9% | 0.09 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| selfinjury | M16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| self injury | M16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| secretsociety | M16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| ehtilb | M16 | 0.0% | 0.00 pts | 0 | kept: published-research or seed term; the model has no training data for this language |
| suicide | AUDIT | 21.8% | 0.34 pts | 9 | dropped: adds only 0.34 points of recall beyond the model, but fires on 9 ordinary validation page(s) |
| suicidal | AUDIT | 14.0% | 0.22 pts | 2 | dropped: adds only 0.22 points of recall beyond the model, but fires on 2 ordinary validation page(s) |
| want to die | AUDIT | 8.6% | 0.13 pts | 0 | kept: adds 0.13 points of recall beyond the model; 0 false alarm(s) on ordinary validation pages |
| kill myself | AUDIT | 16.5% | 0.20 pts | 0 | kept: adds 0.20 points of recall beyond the model; 0 false alarm(s) on ordinary validation pages |
| cut myself | AUDIT | 1.0% | 0.05 pts | 0 | kept: adds 0.05 points of recall beyond the model; 0 false alarm(s) on ordinary validation pages |
| cutting myself | AUDIT | 0.6% | 0.02 pts | 0 | kept: adds 0.02 points of recall beyond the model; 0 false alarm(s) on ordinary validation pages |
| kms | AUDIT | 0.2% | 0.04 pts | 0 | dropped: has an everyday meaning (kilometers) |

## How the model's view of individual words changed

Note: single words like 'job' and 'work' did NOT become less suspicious (their weights rose slightly). The improvement comes from the model learning that much ordinary vocabulary is normal, which dilutes pages made of everyday words. See research/plot_word_weights.py.

| Word | Before | After |
|---|---|---|
| job | +5.06 | +5.50 |
| work | +2.68 | +3.18 |
| financial | +1.02 | +0.80 |
| planning | +2.80 | +2.86 |
| decision | +1.75 | +1.54 |
| support | +2.22 | +2.38 |
| help | +3.43 | +3.69 |
| to | +4.34 | +3.36 |
| money | +0.26 | +0.42 |
| school | -4.88 | -4.23 |
| game | -2.05 | -1.96 |
| minecraft | -4.92 | -4.50 |

## What real use looks like (the base-rate problem)

Harmful pages are rare in real browsing. If 1 in 1,000 pages visited were truly harmful, the share of flags that are real would be:

| Setup | Ordinary pages flagged | Recall | Flags that are real if 1 in 1,000 pages is harmful | If 1 in 100 |
|---|---|---|---|---|
| v1: Reddit-only model, old cutoff, original keywords | 40.5% | 0.98 | 0.2% | 2.4% |
| Reddit-only model, cutoff from false-alarm budget | 1.6% | 0.83 | 5.0% | 34.9% |
| v2: + everyday web text | 1.1% | 0.91 | 7.4% | 44.8% |
| v2 + two-window rule | 0.4% | 0.92 | 17.8% | 68.6% |

(The 1-in-1,000 and 1-in-100 rates are assumptions for illustration, not measurements.)

## Limits of this evaluation

- 'Ordinary web pages' here are news, reviews, forum posts and general prose from standard text collections, not modern web pages with menus, ads and app interfaces. Real-page behavior is only partly measured.
- Job-listing, email and calculator text is covered only by the few pages in the real/stand-in sets.
- Everything is English, and the harmful class is suicide-related Reddit posts only.
- The false-alarm budget is a policy choice. The tradeoff table shows the alternatives.
