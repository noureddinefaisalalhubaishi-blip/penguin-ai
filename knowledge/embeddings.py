"""Embeddings without a model, and without a network call.

A real embedding model arrives in Phase 2's local runner. Until then this module
gives the knowledge base an honest, deterministic alternative: a hashed bag of
words. It is weaker than a learned model — it matches words, not meaning — and
that weakness is written here rather than hidden, because a retrieval system that
pretends to understand is worse than one that admits what it counts.

Properties that matter for the owner:

- deterministic: the same text always gives the same vector, on any machine;
- local: no package, no download, no service;
- comparable: cosine similarity works because every vector is normalised.
"""

from __future__ import annotations

import hashlib
import math
import re

DIMENSIONS = 256

_WORD = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in _WORD.findall(text)]


def embed(text: str) -> list[float]:
    """A unit-length hashed vector of the words in ``text``.

    Each word is hashed to a dimension and a sign, so the vector is stable
    across runs (``hash()`` is not: it is salted per process, ``sha256`` is).
    """
    vector = [0.0] * DIMENSIONS
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % DIMENSIONS
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return vector
    return [value / norm for value in vector]


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))
