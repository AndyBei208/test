from ..state import MASTState


def should_continue_router(state: MASTState) -> str:
    """判断继续迭代还是输出报告

    修复：按轮次检查收敛，而非按单个结果检查。
    通过 coverage_trend 比较最近 N 轮的整体覆盖率变化。
    """
    if state["current_round"] >= state["max_rounds"]:
        return "report"

    convergence_window = 5
    coverage_trend = state.get("coverage_trend", [])

    # 轮次不足，继续迭代
    if len(coverage_trend) < convergence_window + 1:
        return "dispatch"

    # 计算每轮的整体平均覆盖率（排除 round 键）
    recent = coverage_trend[-(convergence_window + 1):]
    total_rates = []
    for entry in recent:
        rates = [v for k, v in entry.items() if k != "round"]
        total_rates.append(sum(rates) / max(len(rates), 1))

    # 最近 N 轮平均覆盖率是否严格增长
    has_growth = any(total_rates[i] < total_rates[i + 1]
                     for i in range(len(total_rates) - 1))

    # 同时检查是否有新崩溃
    crash_reports = state.get("crash_reports", [])
    has_new_crash = len(crash_reports) > 0  # 简化：只要有崩溃就继续

    if not has_growth and not has_new_crash:
        return "report"

    return "dispatch"
