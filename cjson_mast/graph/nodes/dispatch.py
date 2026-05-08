from ...agents.coordinator import CoordinatorAgent
from ...models.coverage import CoverageMap
from ...models.performance import AgentPerformance
from ..state import MASTState


def _dict_to_coverage_map(cov_dict: dict) -> CoverageMap:
    """从 dict 恢复 CoverageMap"""
    cm = CoverageMap()
    from ...models.coverage import FunctionCoverage
    for func_name, data in cov_dict.get("function_coverage", {}).items():
        cm.function_coverage[func_name] = FunctionCoverage(
            total_lines=data.get("total_lines", 0),
            covered_lines=set(data.get("covered_lines", []))
        )
    return cm


def _dict_to_agent_registry(scores: dict) -> dict:
    """从 dict 恢复 AgentPerformance 注册表"""
    registry = {}
    for agent_id, data in scores.items():
        registry[agent_id] = AgentPerformance(
            agent_id=agent_id,
            budget_used=data.get("budget_used", 0),
            new_paths_found=data.get("new_paths_found", 0),
            crashes_found=data.get("crashes_found", 0)
        )
    return registry


def coordinator_dispatch(state: MASTState) -> MASTState:
    """CoordinatorAgent 分配预算"""
    coord = CoordinatorAgent()
    coord.coverage_map = _dict_to_coverage_map(state.get("coverage_map", {}))
    coord.agent_registry = _dict_to_agent_registry(state.get("agent_scores", {}))

    budgets = coord.allocate_budget(
        state["total_budget_per_round"],
        ["StructureAgent", "BoundaryAgent", "MutationAgent"]
    )

    state["agent_budgets"] = budgets
    state["current_round"] = state.get("current_round", 0) + 1
    return state
