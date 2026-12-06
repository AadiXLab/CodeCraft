"""Store and summarize human evaluation scores separately from automated metrics."""
from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import mean
from uuid import uuid4

from app.config.settings import PROJECT_ROOT
from app.evaluation.models import HumanReview


def save_human_review(review: HumanReview, output_dir: Path | None = None) -> Path:
    root = Path(output_dir or (PROJECT_ROOT / "data" / "evaluation" / "human_reviews")).resolve()
    root.mkdir(parents=True, exist_ok=True)
    safe_case = re.sub(r"[^a-zA-Z0-9_-]+", "_", review.case_id).strip("_") or "case"
    path = root / f"review_{safe_case}_{uuid4().hex[:8]}.json"
    path.write_text(review.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_human_reviews(output_dir: Path | None = None) -> list[HumanReview]:
    root = Path(output_dir or (PROJECT_ROOT / "data" / "evaluation" / "human_reviews")).resolve()
    if not root.is_dir():
        return []
    reviews: list[HumanReview] = []
    for path in sorted(root.glob("review_*.json")):
        try:
            reviews.append(HumanReview.model_validate_json(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return reviews


def summarize_human_reviews(output_dir: Path | None = None) -> dict:
    reviews = load_human_reviews(output_dir)
    return {
        "review_count": len(reviews),
        "mean_score": round(mean(review.average_score for review in reviews), 2) if reviews else None,
        "by_case": {
            case_id: round(mean(review.average_score for review in reviews if review.case_id == case_id), 2)
            for case_id in sorted({review.case_id for review in reviews})
        },
    }
