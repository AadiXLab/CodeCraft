"""End-to-end local RAG: load -> chunk -> embed -> store -> retrieve."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config.settings import PROJECT_ROOT
from app.rag.chunker import chunk_text
from app.rag.documents import KnowledgeBaseLoader
from app.rag.embeddings import FeatureHashEmbedder
from app.rag.vector_store import SQLiteVectorStore

POLICY_PATTERN = re.compile(r"CODECRAFT_POLICY:\s*([a-z0-9_]+)", re.IGNORECASE)


@dataclass(frozen=True)
class RetrievalContext:
    query: str
    results: list[dict[str, Any]]
    policy_ids: list[str]
    embedding_model: str
    retrieval_method: str = "sqlite_cosine_similarity"

    @property
    def sources(self) -> list[str]:
        return list(dict.fromkeys(item["source"] for item in self.results))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["sources"] = self.sources
        return data


class RAGService:
    """Manage CodeCraft's offline, auditable retrieval pipeline."""

    def __init__(
        self,
        knowledge_base_dir: Path | None = None,
        database_path: Path | None = None,
    ):
        self.knowledge_base_dir = knowledge_base_dir or (PROJECT_ROOT / "knowledge_base")
        self.database_path = database_path or (PROJECT_ROOT / "data" / "rag" / "codecraft_vectors.sqlite3")
        self.loader = KnowledgeBaseLoader(self.knowledge_base_dir)
        self.embedder = FeatureHashEmbedder()
        self.store = SQLiteVectorStore(self.database_path)

    def stats(self) -> dict[str, Any]:
        return self.store.stats()

    def index_knowledge_base(self, max_words: int = 180, overlap_words: int = 35) -> dict[str, Any]:
        documents = self.loader.load()
        if not documents:
            raise ValueError("No .md or .txt documents were found in knowledge_base/.")

        chunks: list[dict[str, Any]] = []
        for document in documents:
            for index, content in enumerate(chunk_text(document.content, max_words, overlap_words)):
                chunks.append({
                    "source": document.source,
                    "title": document.title,
                    "chunk_index": index,
                    "content": content,
                    "embedding": self.embedder.embed(content),
                    "metadata": {"file_type": Path(document.source).suffix.lower()},
                })

        indexed_at = datetime.now(timezone.utc).isoformat()
        self.store.replace_chunks(
            chunks,
            {
                "embedding_model": self.embedder.model_name,
                "embedding_dimension": self.embedder.dimension,
                "indexed_at": indexed_at,
                "document_count": len(documents),
                "chunk_count": len(chunks),
                "retrieval_method": "sqlite_cosine_similarity",
            },
        )
        return self.stats()

    def retrieve(self, query: str, top_k: int = 5, auto_index: bool = True) -> RetrievalContext:
        cleaned_query = query.strip()
        if len(cleaned_query) < 3:
            raise ValueError("Enter at least three characters for a retrieval query.")
        if self.store.count() == 0:
            if not auto_index:
                raise ValueError("The knowledge base has not been indexed yet.")
            self.index_knowledge_base()

        results = self.store.search(self.embedder.embed(cleaned_query), top_k=top_k)
        policies: list[str] = []
        for result in results:
            for policy_id in POLICY_PATTERN.findall(result["content"]):
                if policy_id not in policies:
                    policies.append(policy_id)

        return RetrievalContext(
            query=cleaned_query,
            results=results,
            policy_ids=policies,
            embedding_model=self.embedder.model_name,
        )

    def retrieve_for_architecture(self, architecture: Any, top_k: int = 8) -> RetrievalContext:
        """Build a query from application details plus relevant engineering concepts."""
        table_terms = []
        for table in architecture.database.tables:
            table_terms.append(table.table_name)
            table_terms.extend(column.name for column in table.columns)
        page_terms = [page.name for page in architecture.frontend.pages]
        endpoint_terms = [endpoint.summary for endpoint in architecture.backend.endpoints]
        query = " ".join([
            architecture.application_name,
            architecture.architecture_summary,
            "FastAPI REST CRUD API create HTTP 201 status code request validation typed endpoints",
            "SQLite database foreign keys indexes searchable columns parameterized SQL",
            "HTML CSS JavaScript frontend forms fetch JSON error handling",
            "Python project structure testing pytest API smoke tests",
            "security input validation path traversal dependency allowlist",
            " ".join(table_terms),
            " ".join(page_terms),
            " ".join(endpoint_terms),
        ])
        return self.retrieve(query, top_k=top_k, auto_index=True)
