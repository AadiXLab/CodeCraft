"""Load local Markdown/text documents for CodeCraft's RAG knowledge base."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class KnowledgeDocument:
    source: str
    title: str
    content: str


class KnowledgeBaseLoader:
    """Load only local .md/.txt files from the configured knowledge-base folder."""

    ALLOWED_SUFFIXES = {".md", ".txt"}

    def __init__(self, knowledge_base_dir: Path):
        self.root = Path(knowledge_base_dir).resolve()

    def load(self) -> list[KnowledgeDocument]:
        if not self.root.exists() or not self.root.is_dir():
            raise FileNotFoundError(f"Knowledge-base directory does not exist: {self.root}")

        documents: list[KnowledgeDocument] = []
        for path in sorted(self.root.rglob("*")):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in self.ALLOWED_SUFFIXES:
                continue
            resolved = path.resolve()
            if self.root not in resolved.parents:
                continue
            content = resolved.read_text(encoding="utf-8").strip()
            if not content:
                continue
            first_heading = next(
                (line.lstrip("# ").strip() for line in content.splitlines() if line.startswith("#")),
                path.stem.replace("_", " ").replace("-", " ").title(),
            )
            documents.append(
                KnowledgeDocument(
                    source=resolved.relative_to(self.root).as_posix(),
                    title=first_heading,
                    content=content,
                )
            )
        return documents
