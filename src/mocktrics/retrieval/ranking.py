"""Fuse pgvector semantic ranking with BM25 lexical ranking via weighted RRF."""

import math
import re
import unicodedata
from collections import Counter

from .chunks import Chunk

# Favor dense semantic ranking while letting strong rare-term BM25 matches break ties.
RRF_K = 15
SEMANTIC_WEIGHT = 0.85
LEXICAL_WEIGHT = 0.15
LEXICAL_TOP_K = 20

# Standard Okapi BM25 parameters.
BM25_K1 = 1.5
BM25_B = 0.75

_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_TOKEN_RE = re.compile(r"[^\W_]{2,}")

# High-frequency Vietnamese and English function words that add lexical noise.
_STOPWORDS = frozenset(
    {
        "và",
        "của",
        "các",
        "cho",
        "với",
        "trong",
        "khi",
        "nào",
        "như",
        "thế",
        "từ",
        "để",
        "là",
        "có",
        "được",
        "một",
        "những",
        "này",
        "đó",
        "thì",
        "mà",
        "bị",
        "bởi",
        "về",
        "đến",
        "trên",
        "dưới",
        "sau",
        "trước",
        "giữa",
        "cần",
        "nên",
        "bạn",
        "hay",
        "hoặc",
        "nhưng",
        "vì",
        "do",
        "nếu",
        "lại",
        "ra",
        "vào",
        "lên",
        "xuống",
        "đi",
        "đang",
        "đã",
        "sẽ",
        "rồi",
        "hơn",
        "rất",
        "chỉ",
        "cũng",
        "còn",
        "theo",
        "qua",
        "tại",
        "nhiều",
        "ít",
        "mỗi",
        "từng",
        "cùng",
        "khác",
        "gì",
        "sao",
        "bao",
        "nhiêu",
        "lúc",
        "lần",
        "cách",
        "việc",
        "phần",
        "loại",
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "not",
        "but",
        "how",
        "what",
        "when",
        "why",
        "you",
        "your",
        "can",
        "into",
    }
)


def tokenize(text: str) -> list[str]:
    """Normalize Unicode, split camelCase/snake_case tokens, and drop stopwords."""
    normalized = unicodedata.normalize("NFC", text)
    split = _CAMEL_BOUNDARY.sub(" ", normalized)
    raw = [token.casefold() for token in _TOKEN_RE.findall(split)]
    filtered = [token for token in raw if token not in _STOPWORDS]
    return filtered or raw


def lexical_scores(query: str, chunks: list[Chunk]) -> list[float]:
    """Score candidate chunks against ``query`` using Okapi BM25."""
    if not chunks:
        return []
    query_terms = set(tokenize(query))
    if not query_terms:
        return [0.0] * len(chunks)

    doc_counts = [Counter(tokenize(chunk.body)) for chunk in chunks]
    doc_lengths = [sum(counts.values()) for counts in doc_counts]
    avgdl = sum(doc_lengths) / len(chunks)
    if avgdl == 0.0:
        return [0.0] * len(chunks)

    n = len(chunks)
    idf: dict[str, float] = {}
    for term in query_terms:
        df = sum(1 for counts in doc_counts if term in counts)
        if df > 0:
            idf[term] = math.log(1.0 + (n - df + 0.5) / (df + 0.5))

    if not idf:
        return [0.0] * len(chunks)

    scores: list[float] = []
    for counts, dl in zip(doc_counts, doc_lengths, strict=True):
        denom_base = BM25_K1 * (1.0 - BM25_B + BM25_B * (dl / avgdl))
        total = 0.0
        for term, term_idf in idf.items():
            tf = counts.get(term, 0)
            if tf > 0:
                total += term_idf * (tf * (BM25_K1 + 1.0)) / (tf + denom_base)
        scores.append(total)
    return scores


def rerank(query: str, semantic: list[Chunk]) -> list[Chunk]:
    """Combine semantic ordering with top-K BM25 matches via weighted RRF."""
    if not semantic:
        return []
    bm25 = lexical_scores(query, semantic)
    matches = sorted(
        (i for i, score in enumerate(bm25) if score > 0.0), key=lambda i: -bm25[i]
    )[:LEXICAL_TOP_K]
    scores = [
        SEMANTIC_WEIGHT / (RRF_K + i) for i in range(1, len(semantic) + 1)
    ]
    for rank, i in enumerate(matches, 1):
        scores[i] += LEXICAL_WEIGHT / (RRF_K + rank)
    return [semantic[i] for i in sorted(range(len(scores)), key=lambda i: -scores[i])]
