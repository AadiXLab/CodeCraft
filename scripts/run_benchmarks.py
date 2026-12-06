r"""Run CodeCraft's five-case offline benchmark suite.

Usage (Windows PowerShell):
  & ".\.venv\Scripts\python.exe" scripts/run_benchmarks.py
  & ".\.venv\Scripts\python.exe" scripts/run_benchmarks.py --case library_management
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.evaluation.cases import get_benchmark_cases
from app.evaluation.runner import BenchmarkRunner


def main() -> int:
    parser = argparse.ArgumentParser(description="Run CodeCraft offline application benchmarks.")
    parser.add_argument("--case", action="append", dest="cases", help="Benchmark case ID; repeat to select multiple.")
    parser.add_argument("--debug-failures", action="store_true", help="Run the controlled Debugging Agent for failed cases.")
    args = parser.parse_args()

    print("Available benchmark cases:")
    for case in get_benchmark_cases():
        print(f"  - {case.case_id}: {case.title}")
    print("\nRunning offline benchmark suite (no Gemini API call)...")
    report = BenchmarkRunner(project_root=ROOT).run_suite(args.cases, debug_failures=args.debug_failures)
    print(json.dumps(report.metrics.model_dump(), indent=2))
    print(f"\nJSON: {report.json_path}\nCSV: {report.csv_path}\nMarkdown: {report.markdown_path}")
    return 0 if report.metrics.end_to_end_success_rate == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
