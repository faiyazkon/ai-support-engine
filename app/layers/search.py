"""LAYER 7: search the shop's policy text, on your own machine.

The knowledge base is a list of small public chunks (knowledge/kb.json). Each chunk is turned into numbers once,
when the server first needs it. A message is turned into numbers too, and we pick the 3 chunks with the closest numbers.

Only chunks marked "public" are searched. A chunk marked anything else can never reach a customer.
If even the best chunk is not close enough (below SEARCH_CUTOFF), the pipeline replies with a fixed
"I couldn't find that" message and Gemini is never called. That is how off-topic questions cost nothing.
"""
import json
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from app.core.config import get_settings
from app.layers.embedder import get_embedder


@dataclass(frozen=True)
class Hit:
    id: str
    title: str
    text: str
    score: float  # 0 to 1, higher means closer in meaning


class KnowledgeBase:
    def __init__(self, chunks: list, embedder):
        self.chunks = []
        for chunk in chunks:
            if chunk.get("access", "public") == "public":
                self.chunks.append(chunk)

        documents = []
        for chunk in self.chunks:
            documents.append(chunk["title"] + ". " + chunk["text"])
        self.vectors = embedder.encode(documents)

    def search(self, message_vector, top_k: int) -> list:
        scores = self.vectors @ message_vector
        best_first = np.argsort(-scores)

        hits = []
        for index in best_first[:top_k]:
            chunk = self.chunks[int(index)]
            hits.append(Hit(id=chunk["id"], title=chunk["title"], text=chunk["text"], score=float(scores[index])))
        return hits

    def best_score(self, message_vector) -> float:
        return float(np.max(self.vectors @ message_vector))


@lru_cache
def get_knowledge() -> KnowledgeBase:
    with open(get_settings().kb_path, encoding="utf-8") as file:
        chunks = json.load(file)
    return KnowledgeBase(chunks, get_embedder())
