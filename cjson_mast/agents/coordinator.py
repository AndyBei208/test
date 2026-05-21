import math
from typing import Dict, List, Optional

from ..config import LLMConfig
from ..models.coverage import CoverageMap
from ..models.performance import AgentPerformance
from .base import BaseAgent


class CoordinatorAgent(BaseAgent):
    """调度器Agent - 全局协调与预算分配"""

    def __init__(self, llm_config: Optional[LLMConfig] = None):
        self.coverage_map: CoverageMap = CoverageMap()
        self.agent_registry: Dict[str, AgentPerformance] = {}
        self.convergence_window: int = 5  # 收敛判断窗口轮数
        self.llm_config = llm_config

    def get_specialty(self) -> List[str]:
        return []

    def generate(self, budget: int, **kwargs) -> List:
        # CoordinatorAgent 不生成种子
        return []

    def allocate_budget(
        self,
        total_budget: int,
        agent_types: List[str]
    ) -> Dict[str, int]:
        """
        预算竞争分配算法。

        步骤:
        1. 计算每个Agent的基础效率分
        2. 分析覆盖率地图，找出低覆盖区域
        3. 对专攻低覆盖区域的Agent给予缺口加权
        4. Softmax分配预算
        """
        # Step 1: 基础效率分
        scores = {}
        for agent_id in agent_types:
            perf = self.agent_registry.get(agent_id)
            if perf is None or perf.budget_used == 0:
                scores[agent_id] = 1.0  # 新Agent给保底分
            else:
                scores[agent_id] = perf.new_paths_found / perf.budget_used

        # Step 2 & 3: 覆盖率缺口加权
        low_coverage_funcs = self.coverage_map.find_low_coverage()
        specialties = {
            "StructureAgent": ["cJSON_parse_value", "cJSON_parse_object",
                              "cJSON_parse_array", "cJSON_print_object"],
            "BoundaryAgent": ["cJSON_parse_string", "cJSON_parse_number",
                             "cJSON_print_number", "cJSON_print_string",
                             "cJSON_print_string_ptr"],
            "MutationAgent": ["all"]
        }

        for agent_id in agent_types:
            specialty_funcs = specialties.get(agent_id, ["all"])
            if "all" in specialty_funcs:
                uncovered = sum(
                    1 - self.coverage_map.function_coverage[f].coverage_rate
                    for f in low_coverage_funcs
                    if f in self.coverage_map.function_coverage
                )
            else:
                uncovered = sum(
                    1 - self.coverage_map.function_coverage[f].coverage_rate
                    for f in low_coverage_funcs
                    if f in specialty_funcs and f in self.coverage_map.function_coverage
                )
            bonus = 1 + uncovered * 0.5  # 缺口越大，加分越多
            scores[agent_id] *= bonus

        # Step 4: Softmax分配（减去最大值防溢出）
        max_score = max(scores.values())
        exp_scores = {k: math.exp(v - max_score) for k, v in scores.items()}
        total_score = sum(exp_scores.values())
        budgets = {
            agent_id: int(total_budget * exp_scores[agent_id] / total_score)
            for agent_id in agent_types
        }

        # 确保总和等于total_budget（处理舍入误差）
        diff = total_budget - sum(budgets.values())
        if diff > 0:
            max_agent = max(scores, key=scores.get)
            budgets[max_agent] += diff

        return budgets

    def should_continue(self, state: dict) -> bool:
        """
        判断是否应继续迭代。

        停止条件（满足任一即停止）:
        1. 达到最大轮次
        2. 连续N轮没有发现新覆盖率，且没有新崩溃
        """
        if state["current_round"] >= state["max_rounds"]:
            return False

        last_n = state["test_results"][-self.convergence_window:]
        has_new_coverage = any(r.get("new_paths_found", 0) > 0 for r in last_n)
        has_new_crash = any(r.get("new_crash_found", False) for r in last_n)

        return has_new_coverage or has_new_crash

    def update_agent_performance(
        self,
        agent_id: str,
        budget_used: int,
        new_paths: int,
        crashes: int
    ):
        """更新Agent绩效记录"""
        perf = self.agent_registry.get(agent_id)
        if perf is None:
            perf = AgentPerformance(agent_id=agent_id)
            self.agent_registry[agent_id] = perf

        perf.budget_used += budget_used
        perf.new_paths_found += new_paths
        perf.crashes_found += crashes

    def apply_llm_strategy_params(self, llm_params: dict) -> dict:
        """
        LLM轨道：应用LLM生成的策略参数。

        LLM只输出参数，不输出算法。本方法验证参数合法性后应用到配置中。
        """
        validated = {}

        # 验证预算比例
        if "budget_ratios" in llm_params:
            ratios = llm_params["budget_ratios"]
            if isinstance(ratios, dict):
                clamped = {
                    k: max(0.05, min(0.80, float(v)))
                    for k, v in ratios.items()
                }
                total = sum(clamped.values())
                if total > 0:
                    validated["budget_ratios"] = {
                        k: v / total for k, v in clamped.items()
                    }

        # 验证结构深度
        if "structure_max_depth" in llm_params:
            depth = int(llm_params["structure_max_depth"])
            validated["structure_max_depth"] = max(1, min(200, depth))

        # 验证边界焦点
        if "boundary_focus" in llm_params:
            focus = llm_params["boundary_focus"]
            if isinstance(focus, list) and len(focus) <= 5:
                validated["boundary_focus"] = focus

        # 未知参数直接忽略（防止LLM幻觉输出无效参数）
        allowed_keys = {
            "budget_ratios", "structure_max_depth", "structure_focus",
            "boundary_focus", "mutation_new_operators"
        }
        validated = {k: v for k, v in validated.items() if k in allowed_keys}

        return validated
