from ...agents.coordinator import CoordinatorAgent
from ...models.coverage import CoverageMap, FunctionCoverage
from ..state import MASTState


def _dict_to_coverage_map(cov_dict: dict) -> CoverageMap:
    cm = CoverageMap()
    for func_name, data in cov_dict.get("function_coverage", {}).items():
        cm.function_coverage[func_name] = FunctionCoverage(
            total_lines=data.get("total_lines", 0),
            covered_lines=set(data.get("covered_lines", []))
        )
    return cm


def _coverage_map_to_dict(cm: CoverageMap) -> dict:
    return {
        "function_coverage": {
            name: {
                "total_lines": fc.total_lines,
                "covered_lines": list(fc.covered_lines),
            }
            for name, fc in cm.function_coverage.items()
        }
    }


def analyze_results(state: MASTState) -> MASTState:
    """分析结果，更新 Agent 绩效和崩溃报告"""
    results = state.get("test_results", [])
    pool_dict = state.get("seed_pool", {})
    crashes = pool_dict.get("crashes", {})

    # 统计崩溃
    crash_reports = []
    for seed_id, crash_seed in crashes.items():
        crash_reports.append({
            "crash_id": seed_id,
            "input": crash_seed.raw_input,
            "crash_type": crash_seed.metadata.get("crash_type", "unknown"),
            "stack_top": crash_seed.metadata.get("stack_top", "unknown"),
            "found_by": crash_seed.agent_type,
        })

    state["crash_reports"] = crash_reports

    # 从 gcov 数据构建覆盖率地图
    coverage_map = CoverageMap()
    for result in results:
        gcov_data = result.get("gcov_data", {})
        for func_name, data in gcov_data.items():
            coverage_map.update(
                func_name,
                set(data.get("covered_lines", [])),
                data.get("total_lines", 0)
            )

    # 合并已有覆盖率
    existing = _dict_to_coverage_map(state.get("coverage_map", {}))
    prev_total_covered = sum(len(fc.covered_lines) for fc in existing.function_coverage.values())
    for name, fc in existing.function_coverage.items():
        coverage_map.update(name, fc.covered_lines, fc.total_lines)

    state["coverage_map"] = _coverage_map_to_dict(coverage_map)

    # 计算新增覆盖率
    curr_total_covered = sum(len(fc.covered_lines) for fc in coverage_map.function_coverage.values())
    new_paths = max(0, curr_total_covered - prev_total_covered)

    # 计算新增崩溃
    prev_crash_count = len(state.get("crash_reports", []))
    new_crash = max(0, len(crash_reports) - prev_crash_count)

    # 标记 test_results（供路由器使用）
    for result in results:
        result["new_paths_found"] = new_paths
        result["new_crash_found"] = new_crash > 0

    # 记录覆盖率趋势
    trend_entry = {"round": state.get("current_round", 0)}
    for name, fc in coverage_map.function_coverage.items():
        trend_entry[name] = round(fc.coverage_rate, 4)
    state.setdefault("coverage_trend", []).append(trend_entry)

    # 更新 Agent 绩效（简化：按 agent_type 统计）
    agent_scores = state.get("agent_scores", {})
    for result in results:
        agent_type = result.get("agent_type", "unknown")
        if agent_type not in agent_scores:
            agent_scores[agent_type] = {
                "budget_used": 0,
                "new_paths_found": 0,
                "crashes_found": 0,
            }
        agent_scores[agent_type]["budget_used"] += 1
        if result.get("crashed"):
            agent_scores[agent_type]["crashes_found"] += 1

    state["agent_scores"] = agent_scores
    return state
