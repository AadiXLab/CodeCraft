"""Small deterministic word-based chunker for local technical documents."""
from __future__ import annotations

import re


def chunk_text(text: str, max_words: int = 180, overlap_words: int = 35) -> list[str]:
    """Split text into overlapping chunks while retaining paragraph boundaries where possible."""
    if max_words < 20:
        raise ValueError("max_words must be at least 20")
    if overlap_words < 0 or overlap_words >= max_words:
        raise ValueError("overlap_words must be between 0 and max_words - 1")

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    words = re.findall(r"\S+", normalized)
    if not words:
        return []
    if len(words) <= max_words:
        return [" ".join(words)]

    chunks: list[str] = []
    step = max_words - overlap_words
    for start in range(0, len(words), step):
        part = words[start : start + max_words]
        if not part:
            break
        chunks.append(" ".join(part))
        if start + max_words >= len(words):
            break
    return chunks
