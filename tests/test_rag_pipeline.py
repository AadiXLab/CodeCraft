from __future__ import annotations

import importlib.util
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from app.generator.application_generator import ApplicationGenerator
from app.rag.chunker import chunk_text
from app.rag.documents import KnowledgeBaseLoader
from app.rag.embeddings import FeatureHashEmbedder
from app.rag.pipeline import RAGService
from tests.architecture_samples import sample_architecture_plan


def test_chunker_creates_overlapping_chunks():
    words = [f"word{i}" for i in range(260)]
    chunks = chunk_text(" ".join(words), max_words=100, overlap_words=20)
    assert len(chunks) == 3
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]
    assert chunks[1].split()[-20:] == chunks[2].split()[:20]


def test_feature_hash_embeddings_are_deterministic_and_normalized():
    embedder = FeatureHashEmbedder()
    first = embedder.embed("FastAPI SQLite CRUD endpoints")
    second = embedder.embed("FastAPI SQLite CRUD endpoints")
    assert len(first) == 384
    assert first == second
    assert abs(sum(value * value for value in first) - 1.0) < 1e-9


def test_loader_reads_seeded_knowledge_documents(tmp_path: Path):
    (tmp_path / "fastapi.md").write_text("# FastAPI\nUse explicit routes.", encoding="utf-8")
    (tmp_path / "skip.json").write_text("{}", encoding="utf-8")
    loaded = KnowledgeBaseLoader(tmp_path).load()
    assert len(loaded) == 1
    assert loaded[0].title == "FastAPI"
    assert loaded[0].source == "fastapi.md"


def test_rag_index_and_retrieve_returns_relevant_sources(tmp_path: Path):
    kb = tmp_path / "knowledge_base"
    kb.mkdir()
    (kb / "fastapi.md").write_text(
        "# FastAPI CRUD\nFastAPI REST API endpoints use HTTP 201 Created for resource creation.\n",
        encoding="utf-8",
    )
    (kb / "sqlite.md").write_text(
        "# SQLite Search\nSQLite database search columns should have indexes. Enable foreign keys.\n",
        encoding="utf-8",
    )
    service = RAGService(kb, tmp_path / "rag.sqlite3")
    stats = service.index_knowledge_base()
    assert stats["source_count"] == 2
    assert stats["chunk_count"] == 2
    result = service.retrieve("FastAPI REST API HTTP 201 create endpoint", top_k=1)
    assert result.results
    assert result.results[0]["source"] == "fastapi.md"
    assert "rest_create_status_201" not in result.policy_ids


def test_seeded_architecture_retrieval_identifies_generation_policies(tmp_path: Path):
    service = RAGService(
        Path(__file__).resolve().parents[1] / "knowledge_base",
        tmp_path / "vectors.sqlite3",
    )
    context = service.retrieve_for_architecture(sample_architecture_plan(), top_k=8)
    assert context.results
    assert "rest_create_status_201" in context.policy_ids
    assert "sqlite_index_search_fields" in context.policy_ids
    assert context.embedding_model == FeatureHashEmbedder.model_name


def test_rag_context_is_saved_and_changes_generated_api_and_sql(tmp_path: Path):
    plan = sample_architecture_plan()
    rag_context = {
        "query": "FastAPI create HTTP 201 SQLite search indexes",
        "retrieval_method": "sqlite_cosine_similarity",
        "embedding_model": "codecraft-feature-hash-384-v1",
        "policy_ids": ["rest_create_status_201", "sqlite_index_search_fields"],
        "results": [
            {
                "source": "fastapi_crud_patterns.md",
                "title": "FastAPI CRUD and REST API Patterns",
                "content": "CODECRAFT_POLICY: rest_create_status_201",
                "score": 0.91,
            },
            {
                "source": "sqlite_search_and_indexes.md",
                "title": "SQLite Search, Foreign Keys and Indexing",
                "content": "CODECRAFT_POLICY: sqlite_index_search_fields",
                "score": 0.87,
            },
        ],
    }
    generated = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        plan, rag_context=rag_context
    )

    config = json.loads((generated.project_dir / "application_config.json").read_text(encoding="utf-8"))
    assert config["rag_generation"]["enabled"] is True
    assert config["rag_generation"]["policy_ids"] == sorted(rag_context["policy_ids"])
    assert all(table["create_status_code"] == 201 for table in config["tables"])

    backend = (generated.project_dir / "backend" / "main.py").read_text(encoding="utf-8")
    assert 'status_code=int(table.get("create_status_code", 200))' in backend

    sql = (generated.project_dir / "database_schema.sql").read_text(encoding="utf-8")
    assert "CREATE INDEX IF NOT EXISTS" in sql
    assert "idx_cc_books_author_search" in sql
    assert (generated.project_dir / "RAG_CONTEXT.md").is_file()
    assert (generated.project_dir / "rag_context.json").is_file()

    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(sql)
    indexes = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
        ).fetchall()
    }
    assert "idx_cc_books_author_search" in indexes
    connection.close()

    manifest = json.loads((generated.project_dir / ".codecraft-manifest.json").read_text(encoding="utf-8"))
    assert "RAG_CONTEXT.md" in manifest["files"]
    assert "rag_context.json" in manifest["files"]


def test_generator_without_rag_context_keeps_default_contract(tmp_path: Path):
    generated = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        sample_architecture_plan()
    )
    config = json.loads((generated.project_dir / "application_config.json").read_text(encoding="utf-8"))
    assert config["rag_generation"]["enabled"] is False
    assert all(table["create_status_code"] == 200 for table in config["tables"])
    rag_context = json.loads((generated.project_dir / "rag_context.json").read_text(encoding="utf-8"))
    assert rag_context["enabled"] is False


@pytest.mark.skipif(
    not all(importlib.util.find_spec(name) is not None for name in ("fastapi", "httpx")),
    reason="Generated API integration requires FastAPI and HTTPX.",
)
def test_rag_generated_application_api_suite_passes_with_policy_changes(tmp_path: Path):
    plan = sample_architecture_plan()
    service = RAGService(
        Path(__file__).resolve().parents[1] / "knowledge_base",
        tmp_path / "vectors.sqlite3",
    )
    context = service.retrieve_for_architecture(plan, top_k=8)
    generated = ApplicationGenerator(output_root=tmp_path / "generated").generate(
        plan, rag_context=context.to_dict()
    )
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_api.py"],
        cwd=generated.project_dir,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + "\n" + completed.stderr
    assert "passed in" in completed.stdout
