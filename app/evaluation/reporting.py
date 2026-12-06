"""Export benchmark results to JSON, CSV and Markdown without fabricated metrics."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from app.evaluation.models import EvaluationReport


def write_evaluation_report(report: EvaluationReport, output_dir: Path) -> EvaluationReport:
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"codecraft_benchmark_{report.run_id}"
    json_path = output_dir / f"{stem}.json"
    csv_path = output_dir / f"{stem}.csv"
    markdown_path = output_dir / f"{stem}.md"

    report.json_path = str(json_path)
    report.csv_path = str(csv_path)
    report.markdown_path = str(markdown_path)
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "case_id", "application_name", "status", "generation_succeeded",
            "preflight_passed", "testing_status", "api_tests_total", "api_tests_passed",
            "api_tests_failed", "api_test_pass_rate", "expected_source_recall_at_k",
            "average_retrieval_score", "architecture_seconds", "rag_seconds",
            "code_generation_seconds", "testing_seconds", "end_to_end_seconds",
            "debugging_status", "debugging_succeeded", "project_path", "archive_path", "error",
        ])
        writer.writeheader()
        for item in report.cases:
            row = item.model_dump()
            row["retrieved_sources"] = ";".join(item.retrieved_sources)
            row["expected_sources"] = ";".join(item.expected_sources)
            row["rag_policy_ids"] = ";".join(item.rag_policy_ids)
            writer.writerow({key: row.get(key) for key in writer.fieldnames})

    metrics = report.metrics
    lines = [
        f"# CodeCraft Benchmark Report — {report.run_id}",
        "",
        f"- Mode: `{report.benchmark_mode}`",
        f"- Started: {report.started_at.isoformat()}",
        f"- Completed: {report.completed_at.isoformat()}",
        f"- Total duration: {report.total_duration_seconds:.2f} seconds",
        "",
        "## Aggregate metrics",
        "",
        "| Metric | Result |",
        "|---|---:|",
        f"| Benchmark cases passed | {metrics.cases_passed}/{metrics.cases_total} |",
        f"| Generation success rate | {metrics.generation_success_rate:.1%} |",
        f"| End-to-end success rate | {metrics.end_to_end_success_rate:.1%} |",
        f"| API test pass rate | {metrics.api_test_pass_rate:.1%}" if metrics.api_test_pass_rate is not None else "| API test pass rate | Not measured |",
        f"| Mean expected-source recall@k | {metrics.average_expected_source_recall_at_k:.3f}" if metrics.average_expected_source_recall_at_k is not None else "| Mean expected-source recall@k | Not measured |",
        f"| Mean retrieval score | {metrics.average_retrieval_score:.3f}" if metrics.average_retrieval_score is not None else "| Mean retrieval score | Not measured |",
        f"| Mean end-to-end time | {metrics.average_end_to_end_seconds:.2f} seconds" if metrics.average_end_to_end_seconds is not None else "| Mean end-to-end time | Not measured |",
        f"| Debugging success rate | {metrics.debugging_success_rate:.1%}" if metrics.debugging_success_rate is not None else "| Debugging success rate | Not measured (no eligible failed cases) |",
        "| Requirement-understanding accuracy | Not measured in offline fixture mode |",
        "",
        "## Per-case results",
        "",
        "| Case | Status | API tests | RAG expected-source recall | Duration |",
        "|---|---|---:|---:|---:|",
    ]
    for item in report.cases:
        test_text = f"{item.api_tests_passed}/{item.api_tests_total}" if item.api_tests_total else "Not run"
        recall_text = f"{item.expected_source_recall_at_k:.3f}" if item.expected_source_recall_at_k is not None else "N/A"
        lines.append(f"| {item.application_name} | {item.status} | {test_text} | {recall_text} | {item.end_to_end_seconds:.2f}s |")
    lines.extend(["", "## Limitations and interpretation", ""])
    lines.extend(f"- {note}" for note in report.limitations)
    lines.extend([
        "",
        "## Reproducibility",
        "",
        "The raw JSON report contains case-level timings, output paths, source names, policy IDs and test counts. "
        "The CSV supports external analysis. Re-run the same benchmark suite after code changes and compare reports; "
        "do not combine runs from different environments without recording the environment and dependency versions.",
        "",
    ])
    markdown_path.write_text("\n".join(lines), encoding="utf-8")
    return report
