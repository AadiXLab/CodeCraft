"""Dependency-free, deterministic feature-hashed text embeddings.

These are lexical vector embeddings (unigrams + bigrams), not transformer or
semantic embeddings. They provide a lightweight offline RAG baseline and can
later be replaced by Sentence Transformers without changing the vector-store API.
"""
from __future__ import annotations

import hashlib
import math
import re


class FeatureHashEmbedder:
    """Map text to a normalized fixed-width vector using signed feature hashing."""

    model_name = "codecraft-feature-hash-384-v1"
    dimension = 384
    _token_pattern = re.compile(r"[a-zA-Z][a-zA-Z0-9_+#.-]*")

    def embed(self, text: str) -> list[float]:
        tokens = [token.lower() for token in self._token_pattern.findall(text)]
        if not tokens:
            return [0.0] * self.dimension

        features = list(tokens)
        features.extend(f"{left}_{right}" for left, right in zip(tokens, tokens[1:]))
        vector = [0.0] * self.dimension
        for feature in features:
            digest = hashlib.blake2b(
                feature.encode("utf-8"), digest_size=8, person=b"CodeCraftRAG"
            ).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign

        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector

    @staticmethod
    def similarity(left: list[float], right: list[float]) -> float:
        if len(left) != len(right):
            raise ValueError("Embedding dimensions do not match")
        return sum(a * b for a, b in zip(left, right))
