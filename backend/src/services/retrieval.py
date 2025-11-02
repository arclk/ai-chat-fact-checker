import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

# Stopword minime italiano/inglese: bastano a non premiare parole vuote
STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "di", "a", "da", "in",
    "con", "su", "per", "tra", "fra", "e", "o", "ma", "che", "chi", "cui", "non",
    "come", "dove", "quando", "quale", "quali", "quanto", "del", "della", "dei",
    "delle", "degli", "al", "alla", "ai", "alle", "nel", "nella", "nei", "nelle",
    "sul", "sulla", "è", "sono", "era", "ha", "hanno", "si", "mi", "ti", "ci",
    "vi", "questo", "questa", "quello", "quella", "anche", "più", "the", "a",
    "an", "of", "to", "and", "or", "is", "are", "was", "were", "in", "on", "for",
    "with", "what", "which", "who", "how", "when", "where", "does", "do", "it",
}

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text.lower())
    return [t for t in _TOKEN_RE.findall(text) if t not in STOPWORDS and len(t) > 1]


@dataclass
class ScoredChunk:
    chunk: dict  # {"text", "page_number", "filename", ...}
    score: float  # 0..1


def keyword_search(query: str, chunks: list[dict], top_k: int = 3) -> list[ScoredChunk]:
    """Ranking BM25 dei chunk rispetto alla query, con punteggio normalizzato 0..1"""
    q_terms = set(tokenize(query))
    if not q_terms or not chunks:
        return []

    docs = [tokenize(c["text"]) for c in chunks]
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / n or 1
    df = Counter(t for d in docs for t in set(d))
    k1, b = 1.5, 0.75

    scored = []
    for chunk, tokens in zip(chunks, docs):
        tf = Counter(tokens)
        score = 0.0
        for term in q_terms:
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            score += idf * freq * (k1 + 1) / (freq + k1 * (1 - b + b * len(tokens) / avgdl))
        if score > 0:
            coverage = len(q_terms & set(tokens)) / len(q_terms)
            scored.append((chunk, score, coverage))

    if not scored:
        return []

    best = max(s for _, s, _ in scored)
    # confidenza = mix tra copertura dei termini della query e score relativo
    results = [
        ScoredChunk(chunk=c, score=round(0.6 * cov + 0.4 * (s / best), 4))
        for c, s, cov in scored
    ]
    results.sort(key=lambda r: r.score, reverse=True)
    return results[:top_k]
