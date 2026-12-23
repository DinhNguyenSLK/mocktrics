"""Evaluate four fixed public retrieval probes against the local pgvector index."""

import json

from mocktrics.retrieval.encoder import Jina
from mocktrics.retrieval.postgres import Database
from mocktrics.retrieval.search import Search, ranked

# Paraphrases with hand-selected targets. Search the whole role and level.
CASES = [
    (
        "backend",
        "intern",
        "Lọc dữ liệu SQL trước và sau GROUP BY bằng WHERE hay HAVING",
        "BE-DB-INTERN-B01-01-VI",
    ),
    (
        "backend",
        "junior",
        "Giảm dung lượng image Docker bằng cách build nhiều giai đoạn",
        "BE-OPS-JUNIOR-B01-01-VI",
    ),
    (
        "frontend",
        "intern",
        "Rủi ro XSS khi hiển thị bình luận bằng innerHTML",
        "FE-SEC-INTERN-B01-01-VI",
    ),
    (
        "frontend",
        "junior",
        "Tách trình soạn thảo khỏi bundle ban đầu và chỉ tải khi cần",
        "FE-PO-JUNIOR-B01-01-VI",
    ),
]


def evaluate(db: Database, encoder: Jina) -> dict:
    vectors = encoder.encode([case[2] for case in CASES], "query")
    ranks = {}
    for (role, level, text, target), vector in zip(CASES, vectors, strict=True):
        results = ranked(db, Search(query=text, role=role, level=level), vector)
        ranks[target] = next(
            (i for i, hit in enumerate(results, 1) if hit.key == target), None
        )
    return {
        "ranks": ranks,
        "hit_rate_at_5": sum(bool(n) for n in ranks.values()) / len(ranks),
        "mrr_at_5": sum(1 / n for n in ranks.values() if n) / len(ranks),
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(Database(), Jina())))
