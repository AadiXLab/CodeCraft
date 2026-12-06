"""Compare a real Requirement Agent specification with a curated benchmark reference.

The comparison reports separate dimensions (entity, field, feature and page coverage).
It intentionally avoids collapsing them into a misleading single 'accuracy' score.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

from app.evaluation.cases import BenchmarkCase
from app.schemas.requirement_analysis import ApplicationSpec


class RequirementComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comparison_id: str
    case_id: str
    reference_application: str
    candidate_application: str
    reference_entities: int
    candidate_entities: int
    matched_entities: list[str]
    entity_precision: float
    entity_recall: float
    entity_f1: float
    reference_fields: int
    candidate_fields: int
    matched_fields: list[str]
    field_precision: float
    field_recall: float
    reference_features: int
    candidate_features: int
    matched_features: list[str]
    feature_recall: float
    reference_pages: int
    candidate_pages: int
    matched_pages: list[str]
    page_recall: float
    created_at: datetime


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def compare_requirement_specifications(
    reference: BenchmarkCase,
    candidate: ApplicationSpec,
) -> RequirementComparison:
    ref_entities = {entity.name.casefold(): entity for entity in reference.specification.data_entities}
    cand_entities = {entity.name.casefold(): entity for entity in candidate.data_entities}
    matched_entities = sorted(set(ref_entities) & set(cand_entities))

    ref_fields = {f"{name}.{field.name}" for name, entity in ref_entities.items() for field in entity.fields}
    cand_fields = {f"{name}.{field.name}" for name, entity in cand_entities.items() for field in entity.fields}
    matched_fields = sorted(ref_fields & cand_fields)

    ref_features = {item.strip().casefold() for item in reference.expected_features}
    cand_feature_text = " ".join(candidate.core_features).casefold()
    matched_features = sorted(feature for feature in ref_features if feature in cand_feature_text)

    ref_pages = {page.name.casefold() for page in reference.specification.pages}
    cand_pages = {page.name.casefold() for page in candidate.pages}
    matched_pages = sorted(ref_pages & cand_pages)

    entity_precision = _ratio(len(matched_entities), len(cand_entities))
    entity_recall = _ratio(len(matched_entities), len(ref_entities))
    entity_f1 = (
        2 * entity_precision * entity_recall / (entity_precision + entity_recall)
        if entity_precision + entity_recall else 0.0
    )
    return RequirementComparison(
        comparison_id=uuid4().hex[:12],
        case_id=reference.case_id,
        reference_application=reference.specification.application_name,
        candidate_application=candidate.application_name,
        reference_entities=len(ref_entities),
        candidate_entities=len(cand_entities),
        matched_entities=matched_entities,
        entity_precision=entity_precision,
        entity_recall=entity_recall,
        entity_f1=entity_f1,
        reference_fields=len(ref_fields),
        candidate_fields=len(cand_fields),
        matched_fields=matched_fields,
        field_precision=_ratio(len(matched_fields), len(cand_fields)),
        field_recall=_ratio(len(matched_fields), len(ref_fields)),
        reference_features=len(ref_features),
        candidate_features=len(candidate.core_features),
        matched_features=matched_features,
        feature_recall=_ratio(len(matched_features), len(ref_features)),
        reference_pages=len(ref_pages),
        candidate_pages=len(cand_pages),
        matched_pages=matched_pages,
        page_recall=_ratio(len(matched_pages), len(ref_pages)),
        created_at=datetime.now(),
    )


def save_requirement_comparison(result: RequirementComparison, output_dir: Path) -> Path:
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"requirement_comparison_{result.case_id}_{result.comparison_id}.json"
    path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return path
