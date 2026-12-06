"""Persistence helpers for Phase 3 architecture plans and generated SQL."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.config.settings import PROJECT_ROOT
from app.generator.sql_renderer import render_sqlite_ddl
from app.schemas.architecture_plan import ArchitecturePlan


def save_architecture_plan(
    plan: ArchitecturePlan,
    output_dir: Path | None = None,
) -> tuple[Path, Path]:
    """Save a validated architecture JSON and its corresponding SQLite DDL."""
    destination = output_dir or (PROJECT_ROOT / "data" / "architectures")
    destination.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = uuid4().hex[:8]
    stem = f"{plan.application_slug}_architecture_{timestamp}_{unique_id}"
    json_path = destination / f"{stem}.json"
    sql_path = destination / f"{stem}.sql"
    json_path.write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    sql_path.write_text(render_sqlite_ddl(plan), encoding="utf-8")
    return json_path, sql_path


def load_architecture_plan(path: Path) -> ArchitecturePlan:
    """Load and revalidate an architecture plan from a JSON file."""
    return ArchitecturePlan.model_validate_json(path.read_text(encoding="utf-8"))
