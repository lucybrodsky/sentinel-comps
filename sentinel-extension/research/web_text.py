"""
research/web_text.py

Builds a collection of ordinary, real-world text (news, reviews, forum and
general prose) to use as "normal" examples.

WHY: the Kaggle training data's "normal" class is a single teen subreddit.
A model trained only on that learns "anything that does not sound like a
teen is suspicious", so job listings, email, and tools get flagged. These
documents show it what everyday adult text looks like.

SOURCES (all via NLTK; research use):
  - Brown Corpus: 500 samples across news, editorials, reviews, government,
    hobbies, fiction, and more (Francis & Kucera, 1961/1979).
  - Reuters-21578: news wire stories, many about business and finance.
  - Movie Reviews (Pang & Lee): informal adult writing.
  - NLTK webtext: Firefox forum posts, overheard conversations, personal
    ads, wine reviews, and other informal web text.

None of this text is shipped with Sentinel; only the trained model weights.
Splits are made by DOCUMENT, so text from one document never lands in both
training and test.

Requires:  pip install nltk
"""
import random
import re

TOKEN_RE = re.compile(r"[a-z']+")


def _tokens(text):
    return TOKEN_RE.findall(text.lower())


def load_web_documents(seed=42, max_reuters=2500, max_movie=1000, webtext_chunk=350, webtext_per_file=250):
    import nltk
    for pkg in ("brown", "reuters", "movie_reviews", "webtext"):
        nltk.download(pkg, quiet=True)
    from nltk.corpus import brown, reuters, movie_reviews, webtext

    rng = random.Random(seed)
    docs = []

    for fid in brown.fileids():
        docs.append({"source": "brown", "id": fid, "text": " ".join(brown.words(fid))})

    rids = [f for f in reuters.fileids() if len(reuters.words(f)) >= 60]
    rng.shuffle(rids)
    for fid in rids[:max_reuters]:
        docs.append({"source": "reuters", "id": fid, "text": " ".join(reuters.words(fid))})

    mids = list(movie_reviews.fileids())
    rng.shuffle(mids)
    for fid in mids[:max_movie]:
        docs.append({"source": "movie_reviews", "id": fid, "text": movie_reviews.raw(fid)})

    for fid in webtext.fileids():
        toks = webtext.raw(fid).split()
        chunks = [" ".join(toks[i:i + webtext_chunk]) for i in range(0, len(toks), webtext_chunk)]
        chunks = [c for c in chunks if len(_tokens(c)) >= 80]
        rng.shuffle(chunks)
        for k, c in enumerate(chunks[:webtext_per_file]):
            docs.append({"source": "webtext:" + fid, "id": f"{fid}#{k}", "text": c})

    return docs


def split_docs(docs, seed=42, fractions=(0.70, 0.15, 0.15)):
    """Split by document, stratified by source so every split sees every kind of text."""
    rng = random.Random(seed)
    by_source = {}
    for d in docs:
        by_source.setdefault(d["source"], []).append(d)
    train, val, test = [], [], []
    for _, group in sorted(by_source.items()):
        rng.shuffle(group)
        n = len(group)
        a, b = int(n * fractions[0]), int(n * (fractions[0] + fractions[1]))
        train += group[:a]
        val += group[a:b]
        test += group[b:]
    return train, val, test


def training_windows(docs, window=100, per_doc=8, seed=42):
    """Cut documents into 100-word windows (the size the extension scores)
    and keep up to `per_doc` random ones per document."""
    rng = random.Random(seed)
    out = []
    for d in docs:
        toks = _tokens(d["text"])
        starts = list(range(0, max(1, len(toks) - window + 1), window))
        if not starts:
            continue
        rng.shuffle(starts)
        for s in starts[:per_doc]:
            out.append(" ".join(toks[s:s + window]))
    return out
