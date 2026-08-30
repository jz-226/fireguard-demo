"""Small, local, explainable hybrid-retrieval baseline.

It scores keyword overlap plus character bigram overlap against a versioned
demo knowledge base.  The adapter boundary allows Milvus/embedding retrieval
to be added later; no external model download is required to run this demo.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from app.schemas import Citation

KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "demo_knowledge.json"


def _terms(text: str) -> set[str]:
    normalized = re.sub(r"\s+", "", text)
    bigrams = {normalized[index:index + 2] for index in range(max(0, len(normalized) - 1))}
    keywords = set(re.findall(r"[\u4e00-\u9fff]{2,}", normalized))
    return bigrams | keywords


@lru_cache(maxsize=1)
def documents() -> list[dict[str, str]]:
    return json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))


def search(query: str, limit: int = 3, document_set: list[dict[str, str]] | None = None) -> list[Citation]:
    query_terms = _terms(query)
    ranked: list[tuple[float, dict[str, str]]] = []
    for document in document_set if document_set is not None else documents():
        content = " ".join((document["title"], document["section"], document["excerpt"], " ".join(document["keywords"])))
        doc_terms = _terms(content)
        union = query_terms | doc_terms
        score = len(query_terms & doc_terms) / len(union) if union else 0.0
        if any(keyword in query for keyword in document["keywords"]):
            score += 0.25
        ranked.append((round(score, 4), document))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [
        Citation(
            document_id=document["id"], title=document["title"], source_type=document["source_type"],
            section=document["section"], excerpt=document["excerpt"], score=score, source_url=document.get("source_url"),
        )
        for score, document in ranked[:limit] if score > 0
    ]
