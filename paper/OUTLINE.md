# Paper outline: the points to hit in each section

Citation keys in [brackets] are entries in `references.bib`. Use them as `\cite{key}`.
The rubric wants at least one citation in every section except the two appendices.

## Abstract (150-200 words)

- The problem: content about eating disorders, self-harm and suicide reaches young people fast, and time spent with it adds up. No consumer tool measures that time.
- What you built: Sentinel, a Chrome extension. It detects this content on ordinary web pages and counts only the seconds it is on screen. It supports a weekly limit the user sets, and a path to reach out to a trusted person. Everything runs on the user's own computer.
- How it detects content: a 22-term keyword list from published research, plus a text model (TF-IDF + logistic regression) trained on 232,074 Reddit posts and about 70,000 pieces of everyday writing. Each post on a page is judged separately.
- Headline results (held-out data): 92% of distress posts caught; 1.5% of everyday pages falsely flagged; short posts on busy pages caught 69% of the time, up from 10%; 18 of 18 timer checks pass.
- One sentence of limits: no eating-disorder training data, and testing used generated pages, not real websites.

## 1. Introduction and Problem Context

- Open with the problem: CCDH's "Deadly by Design" study found TikTok showed suicide content to new accounts posing as 13-year-olds within 2.6 minutes, and eating-disorder content within 8 minutes [ccdh2022deadly].
- Why it matters: give one statistic on youth self-harm or eating disorders [mercado2017trends, neda2024statistics]. Open the papers and quote the exact figure you use.
- Why blocking alone fails: these communities respell banned words and invent new tags to dodge moderation [chancellor2016thyghgapp, moreno2016secret, gerrard2018beyond, steen2023algospeak]. A filter that blocks individual posts is always one step behind.
- The gap: existing tools block posts or whole sites, show help resources on searches, track a person's own behaviour, or are clinical-trial apps [rpple2021, sentivisor2026, harmless2026app, bodyscreen2025nct]. None measures how much time a person spends exposed to this content.
- Your idea: treat exposure like screen time. Measure the "dose" (time on screen), let the user set a limit, and give them a gentle path to support. Note the parallel with research that measures exposure to content rather than clicks [gonzalezbailon2023asymmetric].
- State the three questions the project answers:
  1. Can a browser extension recognise this content on real-looking web pages accurately, without many false alarms?
  2. Can it time exposure accurately, counting only what is actually on screen?
  3. Can it do both privately, on the user's device?
- Don't overstate it (the rubric penalises this): it is a prototype, not a clinical tool, and it was not tested with users.
- End with one sentence on what each later section covers.

## 2. Technical Background

Define every term the first time you use it. Assume the reader knows data structures but not machine learning.

- **Browser extension:** a small program added to Chrome. A content script runs inside each web page and can read its visible text; a background script keeps state; a popup shows the interface [chrome2026extensions]. Keep this short: the rubric allows at most about 200 words on languages and frameworks.
- **Supervised text classification:** learn from labelled examples (here, posts labelled distress / not distress), then predict labels for new text.
- **Training / validation / test split:**
  - The model learns from the training set.
  - Settings (like the cutoff) are chosen on the validation set.
  - The test set is used once, at the end, so the reported numbers are not tuned to it.
- **Bag of words and n-grams:** text becomes counts of words (unigrams) and two-word phrases (bigrams), ignoring order.
- **TF-IDF** [salton1988term]:
  - Each word's count (TF, term frequency) is multiplied by how rare the word is across all documents (IDF, inverse document frequency), so common words like "the" count for little.
  - Give the formula: idf(w) = log((1+N)/(1+df(w))) + 1, where N is the number of documents and df(w) the number containing w.
  - Mention "sublinear TF": using 1 + log(count) so repeating a word ten times doesn't count ten times as much.
  - Each text's vector is then scaled to length 1 (L2 normalisation). This matters later: adding menu words to a short post shrinks the share of its distress words.
- **Logistic regression** [jurafsky2025slp]:
  - Each feature (word or phrase) has a learned weight w.
  - Score z = w·x + b. Probability p = 1 / (1 + e^(-z)).
  - Positive weights push toward "distress", negative toward "ordinary".
  - It is trained by minimising log loss with regularisation (C controls how strongly).
  - It is interpretable: you can list which words raised a score.
- **Cutoff (threshold):** flag if p ≥ t. A lower t catches more distress but flags more ordinary text. This trade-off drives the whole project.
- **Sliding windows:** long text is scored in 100-word windows that overlap by 50 words. Explain the "second-highest window" rule for long pieces: two windows must agree before a long piece is flagged.
- **Domain shift:** a model trained on one kind of text behaves differently on another kind [quinonero2009dataset]. Name it here; Methods tells the story.
- Define precision, recall, F1 and false-positive rate here or in Section 5. Pick one place, and refer to it from the other.

## 3. Prior Work

Organise by theme, and end each theme with one sentence on how it shaped Sentinel (the rubric asks for this).

- **Theme 1: harmful communities and moderation evasion.**
  - Chancellor et al. found that after Instagram banned pro-eating-disorder tags, users made more variant spellings, not fewer [chancellor2016thyghgapp].
  - Moreno et al. documented coded self-harm hashtags like #secretsociety123 [moreno2016secret].
  - Gerrard shows evasion goes beyond hashtags [gerrard2018beyond].
  - Steen et al. describe "algospeak" such as "unalive" [steen2023algospeak].
  - Influence: these papers are the sources of your keyword list, and the reason Sentinel undoes disguised spellings and measures exposure instead of blocking.
- **Theme 2: detecting mental-health risk from text.**
  - The CLPsych 2019 shared task predicted suicide risk from Reddit posts with expert labels [zirikly2019clpsych].
  - eRisk built a test collection for early depression detection [losada2016test].
  - Chancellor & De Choudhury's critical review warns that many studies use proxy labels (like which subreddit someone posted in) that don't match clinical reality [chancellor2020methods].
  - Influence: you used Reddit data like these studies, but a public dataset with subreddit labels [komati2021kaggle], because the expert-labelled datasets require data agreements you couldn't get in time. Say openly that this makes your labels proxies.
- **Theme 3: existing tools and interventions.**
  - R;pple shows help resources when someone searches for harmful terms [rpple2021].
  - Sentivisor filters stressful content [sentivisor2026].
  - HarmLess tracks a person's own self-harm behaviour [harmless2026app].
  - BodyScreen is a research app that interrupts social media use [bodyscreen2025nct].
  - Covenant Eyes uses an accountability partner [covenanteyes].
  - Influence: the trusted-person feature borrows the accountability idea, but adds consent and keeps the user in control.
- **Theme 4: how to evaluate text classifiers** (or move this to Section 5):
  - CheckList-style behavioural tests [ribeiro2020checklist] inspired your hand-written challenge set.
  - Precision is misleading when the thing you're looking for is rare [saito2015precision].
- **Close by stating what is new.** Others detect risk in single posts or block content. Sentinel combines detection with time-on-screen measurement, privately and under the user's control, and is evaluated on web-like pages rather than single posts.

## 4. Methods

This is your biggest section. Methods + Evaluation + Results must be at least half the paper. Explain each decision, and the evidence that led to it.

- **Overview:** the five-step pipeline: split the page → judge each piece → watch what's on screen → count seconds → respond (Figure 1). Show the interface screenshots (Figures 2-3).
- **Platform decision:**
  - You first imagined phone + desktop, then chose a Chrome extension because it can read a page's text and could be built in a semester.
  - Phone screen-time tools see which apps are used, not what's on the screen.
  - Name the known weakness: it can be bypassed with another browser or an incognito window.
- **Data:**
  - Kaggle "Suicide and Depression Detection" [komati2021kaggle]: 232,074 Reddit posts, half labelled "suicide" and half "non-suicide". Labels come from the subreddit a post came from. Check the Kaggle page for the exact subreddit list.
  - Split: 20% held out as the test set (46,415 posts); 10% of the rest for validation (18,566); 167,093 for training. The split is stratified (each part keeps the 50/50 balance) with a fixed random seed.
  - Everyday text was added as extra "ordinary" examples: news, books, speeches, product reviews, tweets, chat, movie reviews, real job postings [zhang2022skillspan] and counsellor answers [bertagnolli2020counsel], mostly via NLTK [bird2009nltk]. That's about 70,000 pieces, split by document so no document appears in both training and test.
  - Say that no post text was ever printed or put in the paper or poster.
- **Detector:**
  - A page is flagged if the keyword list OR the model flags it.
  - Keyword list: 22 terms, from [chancellor2016thyghgapp, moreno2016secret, steen2023algospeak] plus an audit of the dataset.
    - You dropped "suicide", "suicidal", "kms" and "kys" after the audit, because they flagged news and help pages.
    - Matching undoes disguises first: digits for letters, spaced or dotted letters, stretched letters, accents, masked vowels.
  - Model: TF-IDF over 40,000 words and word pairs, sublinear TF, logistic regression [pedregosa2011sklearn]. It was exported to a file and re-implemented in the browser; it matches Python to within 0.00000002.
- **The four versions** (the heart of Methods; this is your "intermediate decisions + evidence"):
  - **v0.1, keyword list only:** precise, but catches only a minority of distress posts, because most distress doesn't use listed words.
  - **v0.2, first model:**
    - Trained on Reddit only, with a low cutoff (0.24) chosen to catch as much as possible.
    - It caught 98% of test posts, but in daily use it flagged your Gmail, a Handshake job listing and a Google job posting.
    - Diagnosis: domain shift. Every "ordinary" example was a teenager's post, so adult words (job, work, planning) looked unusual.
    - Show the word-weights figure. The fix worked mainly by pulling everyday words like "film" and "company" toward ordinary, rather than by lowering the job words.
  - **v0.3:**
    - Added everyday text as "ordinary" examples.
    - Chose the cutoff with a false-alarm budget (at most 1% of everyday pages flagged, on validation data) instead of maximising recall: 0.50.
    - Long pages needed two windows over the cutoff.
    - New problem found: a short post inside a page full of menus was caught only 10% of the time.
  - **v0.4:**
    - Read the page like a person: split it into pieces, recognise menus, buttons, link lists and labels as page furniture, and score each post separately. Pieces under 8 words are not scored.
    - Retrained with more everyday sources.
    - Model selection: compared about nine model variants (vocabulary size, sublinear counts, regularisation, extra counselling questions) under rules fixed in advance:
      - at most 1% of the original everyday pages flagged,
      - at most 2% averaged across sources,
      - at most 5% of ordinary Reddit posts flagged,
      - then pick the highest recall averaged over four post lengths.
    - All variants were within about 1.3 points of each other. You chose the one that also flagged fewer counselling questions about everyday problems (22% vs 39% on validation), and its cutoff of 0.44.
    - Lesson: how the page was fed to the model mattered more than which model.
- **Timing and response:**
  - Seconds count only when a flagged piece is at least 25% visible (or 48 pixels tall), in the active tab, in a focused window.
  - Weekly limit: at most 30 minutes, and the user can only lower it.
  - First pass of the limit gives a private nudge; later passes are strikes. At 3 strikes, a button opens the user's own email or text app with a note already written, and the user decides whether to send.
  - Optional blur: blurred posts are not counted.
- **Privacy decisions:** text is analysed on the device and never stored; webmail, calendars and documents are never read; the user can add sites to the never-read list.
- **Alternatives you rejected, and why:**
  - A large transformer model: too big and slow to run privately in the browser, and model choice turned out not to be the bottleneck.
  - Image detection: dropped for scope.
  - A user study: needed IRB approval and time, so you replaced it with technical evaluation (Section 5).
- **Prior vs current work, and AI use:** say what existed at proposal time and what you built this semester. State plainly that you used Claude (Anthropic) heavily for coding and analysis, and what you decided and checked yourself. The rubric penalises overstated work, so honesty protects you here.

## 5. Evaluation Metrics

- Tie each goal to a metric:
  - **Detection:** recall (share of distress posts caught), precision (share of flags that are real), F1.
  - **False alarms:** share of everyday pages flagged, for each source and averaged across sources.
  - **Busy pages:** recall by post length, when the post sits on a page with 300 words of menus.
  - **Feeds:** a feed of 8 ordinary posts with one distress post (caught?) and without one (false flag?).
  - **Disguises:** keyword matches across 10 kinds of respelling.
  - **Timer:** known-answer tests: keep a post on screen for a known number of seconds and check the count.
- Why recall matters but is capped by a false-alarm budget: a missed post means uncounted exposure, but frequent false flags make people stop trusting (or uninstall) the tool, and can feel stigmatising.
- Why not plain accuracy, or ROC-AUC (a common threshold-free score):
  - The test set is 50/50, but on the real web harmful content is rare, so precision would be much lower in practice [saito2015precision].
  - A deployed tool uses one cutoff, so you report results at that cutoff.
- How the data was collected:
  - Held-out test set used once.
  - 1,794 everyday pages from 13 sources.
  - Busy pages built as real HTML in three layout styles and opened in a real (headless) Chrome browser: 800 posts per length group, 2,000 ordinary posts.
  - 1,500 feeds of each kind.
  - 180 disguised spellings.
  - A 94-item hand-written challenge set in the style of CheckList [ribeiro2020checklist].
  - 18 end-to-end browser checks.
- Uncertainty: report 95% Wilson confidence intervals [wilson1927probable] for rates.
- Rules were fixed before testing: the false-alarm limits were set before the test set was used.
- Metrics considered but not used, and why:
  - Real-world reduction in exposure, or wellbeing outcomes: needs a user study and IRB approval; future work.
  - Agreement with expert labels: needs data-access agreements (eRisk, CLPsych).

## 6. Results and Discussion

- Present Table 1 (four versions) and the two version charts, then walk through what changed and why.
  - v0.2 caught the most posts (97.9%) but flagged 57.4% of everyday pages and 14.6% of ordinary Reddit posts, so it was unusable.
  - v0.3 cut everyday false alarms to 4.3%, but short posts on busy pages fell to 10%.
  - v0.4 kept 92.2% overall recall, cut everyday false alarms to 1.5% (95% CI 1.0-2.1%), and raised busy-page catch rates:
    - under 30 words: 10% → 69%
    - 30-59 words: 30% → 88%
    - 60-119 words: 51% → 95%
  - Precision 0.945, F1 0.934 on the balanced Reddit test set.
- Explain the busy-page jump using your methods: TF-IDF vectors are scaled to length 1, so in v0.3 every menu word shrank the share of the post's distress words. Splitting the page removes that dilution.
- More results:
  - Distress post inside a feed of 8: 80% → 94% caught.
  - Disguised spellings: 52 → 159 of 180.
  - Challenge set: 78 → 83 of 94 judged right.
  - Timer: 18 of 18 checks pass. 8 s on screen was counted as 8.0 s, and 0 s while off screen, blurred or in a background tab. The 10 s test counted 8.5 s, because Sentinel waits 1.5 s for a page to settle before reading it.
  - Speed: a 2,000-post page was split in about 48 ms and judged in about 99 ms.
- What got worse, and the trade-off:
  - Feeds of 8 ordinary posts containing at least one false flag rose from 18% to 34%, because every post now gets its own roughly 5% chance.
  - The timer counts only that post's seconds, but it is still a cost.
- Caveats and alternative explanations (the rubric's Excellent column asks for these):
  - Labels are proxies (subreddit, not expert judgement), so some "false alarms" on r/teenagers posts may be real distress.
  - Busy pages were generated, and real sites may be built in ways the page splitter doesn't expect. All three layout styles gave the same result, but that's still not the real web.
  - The challenge set and disguise test were written by the developer, so they are not blind.
  - Base rate: precision on the real web will be lower than 0.945.
  - Gaps that remain:
    - Counselling questions about personal problems are flagged about 33% of the time.
    - Hotline pages can be flagged.
    - Non-English text fails (0 of 4).
    - Nothing was tested on a Mac or on real browsing.
- Answer your three questions from Section 1 directly, one or two sentences each.

## 7. Ethical Considerations

- **Surveillance vs support:** a trusted-person feature could become a monitoring tool for parents or partners.
  - Mitigations: the user sets it up; the trusted person must agree; nothing is sent automatically; the message never says what was viewed; it's easy to turn off.
  - Connect to the tensions Chancellor et al. describe around inferring mental-health states and intervening [chancellor2019taxonomy, chancellor2019human].
- **Privacy:** browsing is extremely sensitive. Analysis is on-device, page text is never stored, and webmail is excluded by default.
- **Bias and diversity:**
  - English only.
  - Training data is Reddit, which skews toward certain ages, regions and dialects.
  - Text classifiers can misread dialects such as African American English [sap2019risk].
  - Recovery and help content can be flagged, which could discourage people who are seeking help.
  - Eating-disorder content is covered only by keywords, so protection is uneven across the three harms.
- **Data consent:** the Reddit posts were collected without their authors' explicit consent, and many describe suicidal feelings. You never displayed post text, and the repository does not redistribute the dataset.
- **Harm from errors:** a false negative can create false reassurance; false positives can stigmatise. Sentinel is not a medical device and always points to 988.
- **Inequity and solutionism:**
  - It needs Chrome on a computer, but many teens mainly use phones.
  - It puts responsibility on individuals while the root problem is platform recommendation design [ccdh2022deadly].
  - Say what policy or platform changes would matter more.

## 8. Conclusion and Future Work

- One paragraph: what you built, the main finding (reading the page piece by piece mattered more than model choice), and the main trade-off.
- Future work, in order:
  1. Test on real websites, and a self field test.
  2. Add eating-disorder training data.
  3. Reduce per-post false flags in feeds.
  4. Try a small transformer that fits in the browser.
  5. Mobile support.
  6. A user study with IRB approval.

## Appendix A: Replication Instructions (not counted in page limits)

- Point to `README.md`, and list:
  - software versions (Chrome, Node 22, Python 3.13, scikit-learn 1.9, NLTK 3.10, Playwright 1.63),
  - how to install the extension,
  - how to get the Kaggle data and the NLTK corpora,
  - the order to run the scripts,
  - which results file each script writes.
- Say the raw results are in `sentinel-extension/research/results/` (the rubric requires telling readers where the data is).
- Say the Kaggle dataset is not included (size and privacy) and give its link.

## Appendix B: Code Architecture Overview (not counted in page limits)

- Use the architecture diagram.
- Explain each part and what is passed between them:
  - Page splitter → blocks: each block is text plus a "menu?" flag and a "new post?" flag.
  - Content script ↔ background: two messages:
    - PAGE_BLOCKS sends the blocks; the reply says which blocks are flagged.
    - VIEW reports whether a flagged block is on screen.
  - The classifier, the model file, and storage. Storage keeps minutes per day and week, settings, strikes, and the last result, never page text.
- Research pipeline order: corpora → build_cache → tune → export_model → evaluation scripts → JSON results → make_figures.
- How to extend it: replace `model.json`, add a keyword, add a site to the default never-read list, or add a new evaluation script.
- This is the only section where you may talk about code (assignment rule).
