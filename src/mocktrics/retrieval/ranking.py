"""Fuse cosine similarity and Vietnamese token overlap by reciprocal rank."""

import math
import re
import unicodedata
from collections import Counter

from .chunks import Chunk

# Preserve the rank smoothing used by the original scenario planner.
RRF_K = 60


def _terms(text: str) -> dict[str, float]:
    words = re.findall(r"[^\W_]{2,}", unicodedata.normalize("NFC", text).casefold())
    counts = Counter(words)
    length = math.hypot(*counts.values())
    return {word: count / length for word, count in counts.items()}


def rerank(query: str, semantic: list[Chunk]) -> list[Chunk]:
    terms = _terms(query)
    overlap = []
    for chunk in semantic:
        doc = _terms(chunk.body)
        overlap.append(sum(weight * doc.get(word, 0) for word, weight in terms.items()))
    matches = sorted(
        (i for i, score in enumerate(overlap) if score > 0), key=lambda i: -overlap[i]
    )
    scores = [1 / (RRF_K + i) for i in range(1, len(semantic) + 1)]
    for rank, i in enumerate(matches, 1):
        scores[i] += 1 / (RRF_K + rank)
    return [semantic[i] for i in sorted(range(len(scores)), key=lambda i: -scores[i])]
