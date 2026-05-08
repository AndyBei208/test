from typing import Dict, List, Optional, TypedDict


class MASTState(TypedDict):
    """LangGraph 全局状态"""

    # ========== 调度层 ==========
    current_round: int
    max_rounds: int
    total_budget_per_round: int
    agent_budgets: Dict[str, int]

    # ========== 种子层 ==========
    seed_pool: dict  # SeedPool 的 dict 表示

    # ========== 执行结果层 ==========
    test_results: List[dict]
    crash_reports: List[dict]

    # ========== 覆盖率层 ==========
    coverage_map: dict
    coverage_trend: List[dict]

    # ========== Agent 绩效层 ==========
    agent_scores: Dict[str, dict]

    # ========== 输出层 ==========
    results_json: str
    report_html: str

    # ========== 元数据 ==========
    execution_time_total: float
    start_time: str
    end_time: str
