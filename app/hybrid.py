"""Hybrid retrieval: BM25 (exact terms, IDs, numbers) + dense vectors (meaning), fused with
Reciprocal Rank Fusion, and filtered by the caller's groups BEFORE anything reaches the LLM."""
from __future__ import annotations

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi


def _tok(text: str) -> list[str]:
    return [t for t in "".join(c.lower() if c.isalnum() else " " for c in text).split() if len(t) > 1]


class HybridRetriever:
    def __init__(self, docs: list[Document], vector_store, rrf_k: int = 60):
        self.docs = docs
        self.vs = vector_store
        self.rrf_k = rrf_k
        self.bm25 = BM25Okapi([_tok(d.page_content) for d in docs])
        self._key = lambda d: (d.metadata.get("source"), d.metadata.get("chunk"))

    @staticmethod
    def _allowed(doc: Document, groups: set[str]) -> bool:
        return bool(set(doc.metadata.get("groups", [])) & groups)

    def search(self, query: str, groups: set[str], k: int = 4, fetch: int = 20) -> list[Document]:
        scores = self.bm25.get_scores(_tok(query))
        bm25_ranked = [self.docs[i] for i in sorted(range(len(self.docs)), key=lambda i: -scores[i])
                       if scores[i] > 0][:fetch]
        dense_ranked = self.vs.similarity_search(query, k=fetch)

        fused: dict[tuple, float] = {}
        by_key: dict[tuple, Document] = {}
        for ranked in (bm25_ranked, dense_ranked):
            for rank, d in enumerate(ranked):
                if not self._allowed(d, groups):        # access control is enforced here
                    continue
                key = self._key(d)
                by_key[key] = d
                fused[key] = fused.get(key, 0.0) + 1.0 / (self.rrf_k + rank + 1)
        return [by_key[key] for key in sorted(fused, key=lambda x: -fused[x])[:k]]
