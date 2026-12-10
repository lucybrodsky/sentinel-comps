"""
research/v4/corpora.py

Loads every text collection used to train and test Sentinel v0.4, as PAGES.

A page is a list of BLOCKS, the way a browser sees it: each paragraph, post
or menu item is its own block. (v0.3 saw a page as one long string.)

    {"id": ..., "source": ..., "split": "train"|"val"|"test",
     "blocks": ["first paragraph ...", "second paragraph ...", ...]}

Sources
  Reddit (Kaggle Suicide_Detection.csv)      distress posts + ordinary teen posts
  Legacy everyday text (same documents and the same split as v0.3, so
  before/after numbers are measured on the identical 702 test documents):
      Brown, Reuters-21578, Movie Reviews, NLTK webtext
  New everyday text added in v0.4:
      Project Gutenberg books, ABC news, US inaugural + State of the Union
      speeches, product reviews, tweets, chat-room lines, review sentences
      (all via NLTK); real job postings (SkillSpan, Zhang et al. 2022,
      MIT licence); counsellor answers to people asking for help
      (counsel-chat, Bertagnolli 2020, MIT licence).

Everything is split by DOCUMENT (book, speech, posting, question ...), so
text from one document never appears in both training and test.
Nothing here prints or saves the text of any post.
"""
import hashlib
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import run_evaluation as v1   # noqa: E402
import web_text               # noqa: E402

TOKEN_RE = re.compile(r"[a-z']+")
EXT = os.environ.get("SENTINEL_EXTDATA", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "extdata"))


def ntok(text):
    return len(TOKEN_RE.findall(text.lower()))


def _ws(s):
    return re.sub(r"\s+", " ", s).strip()


def _split_by_hash(key, fractions=(0.70, 0.15, 0.15)):
    h = int(hashlib.md5(key.encode()).hexdigest(), 16) % 10000 / 10000.0
    return "train" if h < fractions[0] else ("val" if h < fractions[0] + fractions[1] else "test")


# ----------------------------------------------------------------------
# Reddit
# ----------------------------------------------------------------------
def load_reddit(csv_path, seed=42):
    """Same split as every earlier version: 80/20 test, then 10% validation."""
    from sklearn.model_selection import train_test_split
    df = v1.load(csv_path, 0, seed)
    train_all, test = train_test_split(df, test_size=0.2, stratify=df.y, random_state=seed)
    fit, val = train_test_split(train_all, test_size=0.1, stratify=train_all.y, random_state=seed)
    return fit, val, test


def post_blocks(text):
    """A post as the browser would see it: one block per paragraph."""
    parts = [_ws(p) for p in str(text).split("\n")]
    parts = [p for p in parts if p]
    return parts or [_ws(str(text))]


# ----------------------------------------------------------------------
# Legacy everyday text, with paragraph structure restored
# ----------------------------------------------------------------------
def load_legacy(seed=42):
    from nltk.corpus import brown, reuters, movie_reviews, webtext
    docs = web_text.load_web_documents(seed)
    tr, va, te = web_text.split_docs(docs, seed)

    wt_cache = {}

    def webtext_blocks(doc):
        fid, _ = doc["id"].rsplit("#", 1)
        if fid not in wt_cache:
            raw = webtext.raw(fid)
            toks, line_of = [], []
            for li, line in enumerate(raw.split("\n")):
                for t in line.split():
                    toks.append(t); line_of.append(li)
            starts = {" ".join(toks[i:i + 350]): i for i in range(0, len(toks), 350)}
            wt_cache[fid] = (toks, line_of, starts)
        toks, line_of, starts = wt_cache[fid]
        i = starts[doc["text"]]
        blocks, cur, cur_line = [], [], None
        for t, li in zip(toks[i:i + 350], line_of[i:i + 350]):
            if li != cur_line and cur:
                blocks.append(" ".join(cur)); cur = []
            cur.append(t); cur_line = li
        if cur:
            blocks.append(" ".join(cur))
        return blocks

    def blocks_for(doc):
        s = doc["source"]
        if s == "brown":
            return [" ".join(w for sent in para for w in sent) for para in brown.paras(doc["id"])]
        if s == "reuters":
            return [b for b in (_ws(p) for p in re.split(r"\n\s{4,}", reuters.raw(doc["id"]))) if b]
        if s == "movie_reviews":
            lines = [l.strip() for l in movie_reviews.raw(doc["id"]).split("\n") if l.strip()]
            return [" ".join(lines[i:i + 5]) for i in range(0, len(lines), 5)]
        return webtext_blocks(doc)

    pages = []
    for split, group in (("train", tr), ("val", va), ("test", te)):
        for d in group:
            pages.append({"id": d["id"], "source": d["source"].split(":")[0], "split": split,
                          "blocks": blocks_for(d), "flat": d["text"], "legacy": True})
    return pages


# ----------------------------------------------------------------------
# New everyday text
# ----------------------------------------------------------------------
def _runs(paras, target_words, max_docs, rng):
    """Cut a long list of paragraphs into documents of about target_words."""
    docs, cur, n = [], [], 0
    for p in paras:
        cur.append(p); n += ntok(p)
        if n >= target_words:
            docs.append(cur); cur, n = [], 0
    rng.shuffle(docs)
    return docs[:max_docs]


def load_new(seed=42):
    from nltk.corpus import gutenberg, abc, inaugural, state_union, nps_chat, twitter_samples, sentence_polarity
    from nltk.corpus import product_reviews_1, product_reviews_2
    rng = random.Random(seed)
    pages = []

    def add(pid, source, split, blocks):
        blocks = [b for b in blocks if b and ntok(b) > 0]
        if blocks:
            pages.append({"id": pid, "source": source, "split": split, "blocks": blocks})

    # Books: split by BOOK.
    fids = sorted(gutenberg.fileids()); rng.shuffle(fids)
    for k, fid in enumerate(fids):
        split = "train" if k < 12 else ("val" if k < 15 else "test")
        paras = [_ws(p) for p in re.split(r"\n\s*\n", gutenberg.raw(fid))]
        for j, doc in enumerate(_runs([p for p in paras if ntok(p) >= 3], 1200, 30, rng)):
            add(f"gutenberg:{fid}#{j}", "books", split, doc)

    # ABC news (rural + science): each line is a paragraph; split by position in the file.
    for fid in abc.fileids():
        lines = [_ws(l) for l in abc.raw(fid).split("\n") if ntok(l) >= 5]
        n = len(lines)
        for split, lo, hi in (("train", 0, int(n * .70)), ("val", int(n * .70), int(n * .85)), ("test", int(n * .85), n)):
            for j, doc in enumerate(_runs(lines[lo:hi], 500, {"train": 300, "val": 80, "test": 80}[split], rng)):
                add(f"abc:{fid}:{split}#{j}", "news_abc", split, doc)

    # Speeches: split by speech.
    for name, corp in (("inaugural", inaugural), ("state_union", state_union)):
        for fid in corp.fileids():
            paras = [_ws(p) for p in re.split(r"\n\s*\n|\n", corp.raw(fid))]
            paras = [p for p in paras if ntok(p) >= 3]
            if paras:
                add(f"{name}:{fid}", "speeches", _split_by_hash(f"{name}:{fid}"), paras)

    # Product reviews: one page per review.
    for name, corp in (("pr1", product_reviews_1), ("pr2", product_reviews_2)):
        for fid in corp.fileids():
            if fid.lower().startswith("readme"):
                continue
            for j, rev in enumerate(corp.reviews(fid)):
                sents = [" ".join(s) for s in rev.sents()]
                add(f"{name}:{fid}#{j}", "product_reviews", _split_by_hash(f"{name}:{fid}#{j}"),
                    [" ".join(sents[i:i + 3]) for i in range(0, len(sents), 3)])

    # Short items shown as feeds (each item is its own block).
    def feeds(items, source, per_page, max_pages):
        items = [_ws(x) for x in items]
        items = [x for x in items if ntok(x) >= 1]
        n = len(items)
        for split, lo, hi in (("train", 0, int(n * .70)), ("val", int(n * .70), int(n * .85)), ("test", int(n * .85), n)):
            chunk = items[lo:hi]
            k = 0
            for i in range(0, len(chunk) - per_page + 1, per_page):
                if k >= max_pages[split]:
                    break
                add(f"{source}:{split}#{k}", source, split, chunk[i:i + per_page]); k += 1

    tw = []
    for fid in twitter_samples.fileids():
        tw += twitter_samples.strings(fid)
    rng.shuffle(tw)
    feeds(tw, "tweets", 20, {"train": 800, "val": 200, "test": 200})
    chat = [" ".join(p) for p in nps_chat.posts()]
    feeds(chat, "chat", 40, {"train": 150, "val": 35, "test": 35})
    sp = [" ".join(s) for s in sentence_polarity.sents()]
    rng.shuffle(sp)
    feeds(sp, "review_sentences", 12, {"train": 500, "val": 120, "test": 120})

    # Real job postings (SkillSpan). Published train/dev/test files are kept as our splits.
    sk = os.path.join(EXT, "skillspan", "data", "json")
    if os.path.isdir(sk):
        for fname, split in (("train.json", "train"), ("dev.json", "val"), ("test.json", "test")):
            by = {}
            for line in open(os.path.join(sk, fname)):
                d = json.loads(line)
                toks = [t for t in d["tokens"] if not (t.startswith("<") and t.endswith(">"))]
                if toks:
                    by.setdefault((d["source"], d["idx"]), []).append(" ".join(toks))
            for (src, idx), lines in sorted(by.items()):
                add(f"job:{split}:{src}:{idx}", "job_postings", split, lines)

    # Counsellor answers to people asking for help (counsel-chat). Split by question.
    cc = os.path.join(EXT, "counsel", "20200325_counsel_chat.csv")
    if os.path.exists(cc):
        import pandas as pd
        d = pd.read_csv(cc)
        for i, row in d.iterrows():
            ans = _ws(str(row.answerText))
            sents = re.split(r"(?<=[.!?])\s+", ans)
            add(f"counsel_answer:{i}", "help_answers", _split_by_hash("q" + str(row.questionID)),
                [" ".join(sents[k:k + 3]) for k in range(0, len(sents), 3)])
        q = d.drop_duplicates("questionID")
        for i, row in q.iterrows():
            add(f"counsel_question:{row.questionID}", "help_questions:" + str(row.topic),
                _split_by_hash("q" + str(row.questionID)), [_ws(str(row.questionTitle)), _ws(str(row.questionText))])
    return pages


if __name__ == "__main__":
    import collections
    pages = load_legacy() + load_new()
    c = collections.Counter((p["source"].split(":")[0], p["split"]) for p in pages)
    for src in sorted({s for s, _ in c}):
        ps = [p for p in pages if p["source"].split(":")[0] == src]
        nb = sum(len(p["blocks"]) for p in ps) / len(ps)
        nw = sum(sum(ntok(b) for b in p["blocks"]) for p in ps) / len(ps)
        print(f"{src:<18} train {c[(src,'train')]:>5} val {c[(src,'val')]:>4} test {c[(src,'test')]:>4} | blocks/page {nb:6.1f} | words/page {nw:7.0f}")
