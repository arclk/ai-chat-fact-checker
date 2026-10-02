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


def keyword_scores(query: str, texts: list[str]) -> list[float]:
    """Punteggio BM25 di ogni testo rispetto alla query, normalizzato 0..1
    (mix tra copertura dei termini della query e score relativo al migliore)"""
    q_terms = set(tokenize(query))
    if not q_terms or not texts:
        return [0.0] * len(texts)

    docs = [tokenize(t) for t in texts]
    n = len(docs)
    avgdl = sum(len(d) for d in docs) / n or 1
    df = Counter(t for d in docs for t in set(d))
    k1, b = 1.5, 0.75

    raw: list[tuple[float, float]] = []
    for tokens in docs:
        tf = Counter(tokens)
        score = 0.0
        for term in q_terms:
            if term not in tf:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            freq = tf[term]
            score += idf * freq * (k1 + 1) / (freq + k1 * (1 - b + b * len(tokens) / avgdl))
        coverage = len(q_terms & set(tokens)) / len(q_terms)
        raw.append((score, coverage))

    best = max(score for score, _ in raw)
    if best == 0:
        return [0.0] * n
    return [round(0.6 * cov + 0.4 * (score / best), 4) if score > 0 else 0.0 for score, cov in raw]


def keyword_search(query: str, chunks: list[dict], top_k: int = 3) -> list[ScoredChunk]:
    """Ranking BM25 dei chunk rispetto alla query, con punteggio normalizzato 0..1"""
    scores = keyword_scores(query, [c["text"] for c in chunks])
    results = [ScoredChunk(chunk=c, score=s) for c, s in zip(chunks, scores) if s > 0]
    results.sort(key=lambda r: r.score, reverse=True)
    return results[:top_k]


def to_confidence(score: float, midpoint: float = 0.2, steepness: float = 12.0) -> float:
    """Converte il punteggio di pertinenza (0..1) in una percentuale leggibile: una
    logistica centrata su `midpoint` distribuisce i punteggi mantenendo l'ordinamento."""
    return 1.0 / (1.0 + math.exp(-steepness * (score - midpoint)))
