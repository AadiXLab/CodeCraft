"""Save validated CodeCraft application specifications as local JSON files."""

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.config.settings import PROJECT_ROOT
from app.schemas.requirement_analysis import ApplicationSpec


def save_analysis(
    analysis: ApplicationSpec,
    output_dir: Path | None = None,
) -> Path:
    """Write one validated specification to disk and return its path."""
    destination = output_dir or (PROJECT_ROOT / "data" / "analyses")
    destination.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    unique_id = uuid4().hex[:8]
    output_path = destination / f"analysis_{timestamp}_{unique_id}.json"
    output_path.write_text(analysis.model_dump_json(indent=2), encoding="utf-8")
    return output_path
