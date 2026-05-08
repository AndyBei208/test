import json
from typing import Any


def generate_json_report(state: dict) -> str:
    """生成 results.json"""
    report = {
        "meta": {
            "start_time": state.get("start_time", ""),
            "end_time": state.get("end_time", ""),
            "total_duration_seconds": state.get("execution_time_total", 0),
            "total_rounds": state.get("current_round", 0),
        },
        "summary": {
            "passed": len([r for r in state.get("test_results", []) if not r.get("crashed")]),
            "crashes": len(state.get("crash_reports", [])),
            "unique_crashes": len(state.get("crash_reports", [])),
        },
        "coverage": {
            "final": state.get("coverage_map", {}),
            "trend": state.get("coverage_trend", [])
        },
        "agent_performance": state.get("agent_scores", {}),
        "crashes": state.get("crash_reports", []),
        "seed_pool_stats": {
            "whitebox_seeds": len(state.get("seed_pool", {}).get("whitebox_seeds", [])),
            "greybox_seeds": len(state.get("seed_pool", {}).get("greybox_seeds", [])),
            "unique_crashes": len(state.get("seed_pool", {}).get("crashes", {}))
        }
    }
    return json.dumps(report, indent=2, default=str)
