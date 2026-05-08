from cjson_mast.agents.coordinator import CoordinatorAgent
from cjson_mast.models.coverage import CoverageMap, FunctionCoverage
from cjson_mast.models.performance import AgentPerformance


def test_budget_allocation_sums_to_total():
    coord = CoordinatorAgent()
    budgets = coord.allocate_budget(100, ["StructureAgent", "BoundaryAgent", "MutationAgent"])
    assert sum(budgets.values()) == 100


def test_budget_prefers_efficient_agent():
    coord = CoordinatorAgent()
    # 模拟 StructureAgent 效率更高
    coord.agent_registry["StructureAgent"] = AgentPerformance(
        agent_id="StructureAgent", budget_used=100, new_paths_found=50
    )
    coord.agent_registry["BoundaryAgent"] = AgentPerformance(
        agent_id="BoundaryAgent", budget_used=100, new_paths_found=10
    )
    coord.agent_registry["MutationAgent"] = AgentPerformance(
        agent_id="MutationAgent", budget_used=100, new_paths_found=20
    )

    budgets = coord.allocate_budget(100, ["StructureAgent", "BoundaryAgent", "MutationAgent"])
    assert budgets["StructureAgent"] > budgets["BoundaryAgent"]


def test_llm_params_validation():
    coord = CoordinatorAgent()
    params = {
        "budget_ratios": {
            "StructureAgent": 0.5,
            "BoundaryAgent": 0.3,
            "MutationAgent": 0.2
        },
        "structure_max_depth": 300,  # 超出范围，应被裁剪
        "unknown_param": "should_be_ignored"
    }
    validated = coord.apply_llm_strategy_params(params)
    assert "budget_ratios" in validated
    assert validated["structure_max_depth"] == 200  # 被裁剪到上限
    assert "unknown_param" not in validated


def test_should_continue_when_coverage_stalls():
    coord = CoordinatorAgent()
    state = {
        "current_round": 10,
        "max_rounds": 50,
        "test_results": [
            {"new_paths_found": 0, "new_crash_found": False},
            {"new_paths_found": 0, "new_crash_found": False},
            {"new_paths_found": 0, "new_crash_found": False},
            {"new_paths_found": 0, "new_crash_found": False},
            {"new_paths_found": 0, "new_crash_found": False},
        ]
    }
    assert coord.should_continue(state) == False


def test_should_continue_when_new_coverage_found():
    coord = CoordinatorAgent()
    state = {
        "current_round": 10,
        "max_rounds": 50,
        "test_results": [
            {"new_paths_found": 0, "new_crash_found": False},
            {"new_paths_found": 5, "new_crash_found": False},
        ]
    }
    assert coord.should_continue(state) == True
