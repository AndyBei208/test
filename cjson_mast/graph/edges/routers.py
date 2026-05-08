from ..state import MASTState


def should_continue_router(state: MASTState) -> str:
    """判断继续迭代还是输出报告"""
    if state["current_round"] >= state["max_rounds"]:
        return "report"

    # 检查最近 5 轮是否有进展
    convergence_window = 5
    last_n = state.get("test_results", [])[-convergence_window:]

    if not last_n:
        # 首轮，继续迭代
        return "dispatch"

    has_new_coverage = any(r.get("new_paths_found", 0) > 0 for r in last_n)
    has_new_crash = any(r.get("new_crash_found", False) for r in last_n)

    if not has_new_coverage and not has_new_crash:
        return "report"

    return "dispatch"
