"""The embedding model: turns text into a list of numbers so that texts with a similar MEANING get similar numbers.

It runs on your own machine. No text leaves it. Layers 6 and 7 both use it.
`get_embedder()` loads the model the first time it is needed (this takes a few seconds), then reuses it.
Tests put a tiny fake in its place with `set_embedder()`, so they never download or load the real model.
"""
import numpy as np

from app.core.config import get_settings

_embedder = None


class RealEmbedder:
    def __init__(self, model_name: str, cache_dir: str):
        from sentence_transformers import SentenceTransformer  # imported here so tests don't need it

        self.model = SentenceTransformer(model_name, cache_folder=cache_dir)
        self.model.max_seq_length = 256

    def encode(self, texts: list) -> np.ndarray:
        vectors = self.model.encode(texts, normalize_embeddings=True, batch_size=16, show_progress_bar=False)
        return np.asarray(vectors, dtype=np.float32)


def get_embedder():
    global _embedder
    if _embedder is None:
        settings = get_settings()
        _embedder = RealEmbedder(settings.embedding_model, settings.embedding_cache_dir)
    return _embedder


def set_embedder(embedder) -> None:
    global _embedder
    _embedder = embedder
