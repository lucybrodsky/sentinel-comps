model.json is the text model Sentinel v0.4 uses.

It is a list of 40,000 words and two-word phrases, each with a weight
(TF-IDF + logistic regression). It was trained by research/v4/ on 167,093
Reddit posts (Kaggle "Suicide and Depression Detection") plus about 69,600
pieces of everyday writing (news, books, speeches, reviews, tweets, chat,
job postings, counsellor answers).

Settings stored in the file: cutoff 0.44, pieces under 8 words are not
scored, and a long piece needs two 100-word stretches over the cutoff.
All three were chosen on validation data (research/results/v04_model_choice.json).

It contains no text from any post: only words, word pairs and numbers.
