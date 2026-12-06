from pathlib import Path

from app.agents.offline_architecture import OfflineArchitecturePlanner
from app.evaluation.cases import get_benchmark_cases, get_case
from app.evaluation.models import HumanReview
from app.evaluation.requirement_comparison import compare_requirement_specifications
from app.evaluation.review import load_human_reviews, save_human_review, summarize_human_reviews
from app.evaluation.runner import BenchmarkRunner


def test_benchmark_catalog_contains_five_valid_cases():
    cases = get_benchmark_cases()
    assert len(cases) == 5
    assert len({case.case_id for case in cases}) == 5
    assert all(case.validate_reference() == [] for case in cases)


def test_offline_planner_builds_architecture_for_every_benchmark_case():
    planner = OfflineArchitecturePlanner()
    plans = [planner.run(case.specification) for case in get_benchmark_cases()]
    assert len(plans) == 5
    assert all(plan.database.tables for plan in plans)


def test_quiz_case_uses_correct_plural_table_name():
    plan = OfflineArchitecturePlanner().run(get_case("quiz_application").specification)
    assert plan.database.tables[0].table_name == "quizzes"


def test_aggregate_metrics_are_calculated_without_claiming_requirement_accuracy():
    from app.evaluation.models import BenchmarkCaseResult
    result = BenchmarkCaseResult(
        case_id="x", application_name="X", status="passed", generation_succeeded=True,
        preflight_passed=True, testing_status="passed", api_tests_total=4,
        api_tests_passed=3, api_tests_failed=1, api_test_pass_rate=0.75,
        expected_source_recall_at_k=0.5, average_retrieval_score=0.2,
        end_to_end_seconds=2.0,
    )
    metrics = BenchmarkRunner.aggregate([result])
    assert metrics.generation_success_rate == 1.0
    assert metrics.end_to_end_success_rate == 1.0
    assert metrics.api_test_pass_rate == 0.75
    assert metrics.requirement_understanding_accuracy is None
    assert metrics.requirement_accuracy_status == "not_measured"


def test_single_case_benchmark_runs_end_to_end_and_writes_reports(tmp_path: Path):
    source_root = Path(__file__).resolve().parents[1]
    runner = BenchmarkRunner(
        project_root=tmp_path,
        knowledge_base_dir=source_root / "knowledge_base",
        rag_database_path=tmp_path / "data" / "rag" / "test_vectors.sqlite3",
        timeout_seconds=60,
    )
    report = runner.run_suite(["expense_tracker"])
    assert report.metrics.cases_total == 1
    assert report.cases[0].generation_succeeded is True
    assert report.cases[0].testing_status == "passed"
    assert report.cases[0].api_tests_total > 0
    assert report.cases[0].api_test_pass_rate == 1.0
    assert Path(report.json_path).is_file()
    assert Path(report.csv_path).is_file()
    assert Path(report.markdown_path).is_file()


def test_requirement_comparison_reports_separate_dimensions():
    case = get_case("expense_tracker")
    comparison = compare_requirement_specifications(case, case.specification)
    assert comparison.entity_precision == 1.0
    assert comparison.entity_recall == 1.0
    assert comparison.field_precision == 1.0
    assert comparison.field_recall == 1.0
    assert comparison.feature_recall == 1.0
    assert comparison.page_recall == 1.0


def test_human_review_is_saved_and_summarized(tmp_path: Path):
    review = HumanReview(
        review_id="review1", run_id="run1", case_id="expense_tracker",
        requirement_match=4, functional_completeness=5, usability=4,
        code_readability=3, documentation_quality=4,
    )
    path = save_human_review(review, tmp_path)
    assert path.is_file()
    loaded = load_human_reviews(tmp_path)
    assert len(loaded) == 1
    assert loaded[0].average_score == 4.0
    summary = summarize_human_reviews(tmp_path)
    assert summary["review_count"] == 1
    assert summary["mean_score"] == 4.0


def test_get_case_rejects_unknown_id():
    try:
        get_case("not_a_case")
    except KeyError as exc:
        assert "Unknown CodeCraft benchmark case" in str(exc)
    else:
        raise AssertionError("Expected unknown benchmark case to raise KeyError")
