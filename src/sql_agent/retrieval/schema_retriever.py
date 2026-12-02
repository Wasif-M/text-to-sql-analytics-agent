"""Schema linking: pick the tables relevant to a question before prompting the LLM.

Sending only relevant DDL keeps prompts small (cost, latency) and reduces wrong-table
hallucinations. BM25 over table/column names and comments is fast, deterministic and works
well for schemas with descriptive comments; FK neighbours are added so joins stay possible.
"""

from __future__ import annotations

import re

from rank_bm25 import BM25Plus

from sql_agent.db.catalog import SchemaCatalog

_SYNONYMS: dict[str, tuple[str, ...]] = {
    "spend": ("amount", "transaction"),
    "spent": ("amount", "transaction"),
    "revenue": ("amount",),
    "volume": ("amount", "transaction"),
    "client": ("customer",),
    "user": ("customer",),
    "shop": ("merchant",),
    "store": ("merchant",),
    "payment": ("transaction",),
    "transfer": ("transaction", "channel"),
    "city": ("city",),
    "region": ("city",),
}


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for raw in re.findall(r"[a-z0-9]+", text.lower().replace("_", " ")):
        token = raw[:-1] if len(raw) > 3 and raw.endswith("s") else raw  # naive singular
        tokens.append(token)
        tokens.extend(_SYNONYMS.get(token, ()))
    return tokens


class SchemaRetriever:
    def __init__(self, catalog: SchemaCatalog, top_k: int = 3) -> None:
        self._catalog = catalog
        self._names = list(catalog.tables)
        corpus = [tokenize(catalog.tables[n].search_text()) for n in self._names]
        self._vocab = [set(doc) for doc in corpus]
        # BM25Plus keeps IDF positive on tiny corpora (Okapi's IDF can hit 0 with few tables).
        self._bm25 = BM25Plus(corpus) if corpus else None
        self._top_k = top_k

    def retrieve(self, question: str) -> list[str]:
        if not self._names or self._bm25 is None:
            return []
        query = tokenize(question)
        scores = self._bm25.get_scores(query)
        ranked = sorted(
            (
                (name, score)
                for name, score, vocab in zip(self._names, scores, self._vocab, strict=True)
                if vocab.intersection(query)  # require at least one shared term
            ),
            key=lambda x: x[1],
            reverse=True,
        )
        hits = [name for name, _ in ranked[: self._top_k]]
        if not hits:  # nothing matched: small schemas are cheaper to send whole than to guess
            return list(self._names)

        selected = list(hits)
        for name in hits:
            info = self._catalog.get(name)
            if info is None:
                continue
            for neighbour in sorted(info.related_tables):
                if neighbour not in selected:
                    selected.append(neighbour)
        return selected
