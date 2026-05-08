import json

from cjson_mast.reporter.html_reporter import generate_html_report
from cjson_mast.reporter.json_reporter import generate_json_report


def _mock_state() -> dict:
    return {
        "start_time": "2026-05-08T10:00:00",
        "current_round": 3,
        "execution_time_total": 15.5,
        "test_results": [
            {"crashed": False},
            {"crashed": False},
            {"crashed": True},
        ],
        "crash_reports": [
            {
                "crash_id": "abc123",
                "crash_type": "SIGSEGV",
                "input": '{"a":"\\uD800"}',
                "found_by": "BoundaryAgent",
            }
        ],
        "coverage_map": {
            "function_coverage": {
                "harness": {"total_lines": 73, "covered_lines": [1, 2, 3]},
                "cJSON": {"total_lines": 1000, "covered_lines": list(range(1, 501))},
            }
        },
        "coverage_trend": [
            {"round": 1, "harness": 0.15, "cJSON": 0.10},
            {"round": 2, "harness": 0.35, "cJSON": 0.25},
            {"round": 3, "harness": 0.51, "cJSON": 0.50},
        ],
        "agent_scores": {
            "StructureAgent": {"budget_used": 60, "new_paths_found": 30, "crashes_found": 1},
            "BoundaryAgent": {"budget_used": 50, "new_paths_found": 25, "crashes_found": 1},
            "MutationAgent": {"budget_used": 40, "new_paths_found": 15, "crashes_found": 1},
        },
        "seed_pool": {
            "whitebox_seeds": [1, 2, 3],
            "greybox_seeds": [4, 5],
            "crashes": {},
        },
    }


def test_json_report_valid():
    state = _mock_state()
    report_str = generate_json_report(state)
    report = json.loads(report_str)
    assert "meta" in report
    assert "summary" in report
    assert "coverage" in report
    assert len(report["coverage"]["trend"]) == 3
    assert report["summary"]["crashes"] == 1


def test_json_report_with_empty_state():
    state = {
        "current_round": 0,
        "execution_time_total": 0,
        "test_results": [],
        "crash_reports": [],
        "coverage_map": {},
        "coverage_trend": [],
        "agent_scores": {},
        "seed_pool": {},
    }
    report_str = generate_json_report(state)
    report = json.loads(report_str)
    assert report["summary"]["crashes"] == 0
    assert report["summary"]["passed"] == 0


def test_html_report_contains_image():
    state = _mock_state()
    html = generate_html_report(state)
    assert "<!DOCTYPE html>" in html
    assert "data:image/png;base64," in html
    assert "Coverage Trend" in html
    assert "Agent Performance" in html
    assert "SIGSEGV" in html
    assert "StructureAgent" in html


def test_html_report_without_coverage_trend():
    state = _mock_state()
    state["coverage_trend"] = []
    html = generate_html_report(state)
    assert "No coverage data available" in html or "Coverage Trend" in html
    assert "<!DOCTYPE html>" in html
