"""SQLite-backed local vector store with cosine-similarity retrieval."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


class SQLiteVectorStore:
    """Persist text chunks and their vectors in SQLite; rank locally by cosine similarity."""

    def __init__(self, database_path: Path):
        self.database_path = Path(database_path).resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """CREATE TABLE IF NOT EXISTS rag_chunks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    UNIQUE(source, chunk_index)
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS rag_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )"""
            )

    def replace_chunks(self, chunks: list[dict[str, Any]], metadata: dict[str, Any]) -> None:
        """Atomically replace the indexed chunks and metadata."""
        with self._connect() as connection:
            connection.execute("DELETE FROM rag_chunks")
            connection.execute("DELETE FROM rag_metadata")
            connection.executemany(
                """INSERT INTO rag_chunks
                   (source, title, chunk_index, content, embedding_json, metadata_json)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (
                        item["source"], item["title"], int(item["chunk_index"]),
                        item["content"], json.dumps(item["embedding"]),
                        json.dumps(item.get("metadata", {})),
                    )
                    for item in chunks
                ],
            )
            connection.executemany(
                "INSERT INTO rag_metadata(key, value) VALUES (?, ?)",
                [(key, json.dumps(value)) for key, value in metadata.items()],
            )

    def count(self) -> int:
        with self._connect() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM rag_chunks").fetchone()[0])

    def stats(self) -> dict[str, Any]:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS chunks, COUNT(DISTINCT source) AS sources FROM rag_chunks").fetchone()
            meta = {
                item["key"]: json.loads(item["value"])
                for item in connection.execute("SELECT key, value FROM rag_metadata").fetchall()
            }
        return {
            "chunk_count": int(row["chunks"]),
            "source_count": int(row["sources"]),
            "embedding_model": meta.get("embedding_model", "not indexed"),
            "indexed_at": meta.get("indexed_at"),
        }

    def search(self, query_vector: list[float], top_k: int = 5) -> list[dict[str, Any]]:
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        matches: list[dict[str, Any]] = []
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM rag_chunks").fetchall()

        for row in rows:
            vector = json.loads(row["embedding_json"])
            if len(vector) != len(query_vector):
                continue
            score = sum(float(a) * float(b) for a, b in zip(query_vector, vector))
            matches.append({
                "source": row["source"],
                "title": row["title"],
                "chunk_index": row["chunk_index"],
                "content": row["content"],
                "score": float(score),
                "metadata": json.loads(row["metadata_json"]),
            })
        matches.sort(key=lambda item: item["score"], reverse=True)
        return matches[:top_k]
