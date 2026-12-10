# Everyday-text data

Used as "ordinary" (not distress) training and test examples, so the model
learns what everyday writing looks like. Loaded by
`sentinel-extension/research/v4/corpora.py`.

| Folder | What it is | Source | Licence |
|---|---|---|---|
| `counsel/20200325_counsel_chat.csv` | questions people asked licensed counsellors, and the counsellors' answers | counsel-chat, Bertagnolli (2020), <https://github.com/nbertagnolli/counsel-chat> | MIT (`counsel/LICENSE`) |
| `skillspan/data/json/` | real English job postings | SkillSpan, Zhang et al. (NAACL 2022), <https://github.com/kris927b/SkillSpan> | MIT (`skillspan/LICENSE`) |

Only counsellor *answers* (and questions on topics unrelated to self-harm,
suicide, eating or mood) are used as ordinary examples. Questions on all topics are
kept apart as a separate, harder test group.

The rest of the everyday text (books, news, speeches, reviews, tweets, chat)
comes from NLTK corpora, downloaded in README step 1.
