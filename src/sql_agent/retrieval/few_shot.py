"""Dynamic few-shot selection: show the LLM the most similar verified question→SQL pairs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Plus

from sql_agent.retrieval.schema_retriever import tokenize


@dataclass(frozen=True, slots=True)
class FewShotExample:
    question: str
    sql: str


class FewShotSelector:
    def __init__(self, examples: list[FewShotExample], k: int = 3) -> None:
        self._examples = examples
        self._k = k
        self._bm25 = BM25Plus([tokenize(e.question) for e in examples]) if examples else None

    @classmethod
    def from_file(cls, path: Path, k: int = 3) -> FewShotSelector:
        if not path.exists():
            return cls([], k)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls([FewShotExample(d["question"], d["sql"]) for d in data], k)

    def select(self, question: str) -> list[FewShotExample]:
        if not self._examples or self._bm25 is None or self._k == 0:
            return []
        scores = self._bm25.get_scores(tokenize(question))
        ranked = sorted(zip(self._examples, scores, strict=True), key=lambda x: x[1], reverse=True)
        return [ex for ex, _ in ranked[: self._k]]
