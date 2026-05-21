import json
import random
from typing import Dict, List, Optional

from ..config import LLMConfig, StructureConfig
from ..llm.generator import LLMGenerator
from ..llm.validators import extract_json_objects
from ..models.coverage import CoverageMap
from ..models.seed import Seed
from .base import BaseAgent


class StructureAgent(BaseAgent):
    """结构专家Agent - 生成嵌套JSON对象和数组"""

    def __init__(self, config: StructureConfig = None, llm_config: Optional[LLMConfig] = None):
        self.config = config or StructureConfig()
        self.llm = LLMGenerator(llm_config) if llm_config and llm_config.enabled else None
        self.depth_success_rate: Dict[int, float] = {}  # 各深度成功率
        self.key_pool = [
            "a", "name", "data", "config", "items",
            "nested", "children", "value", "id"
        ]

    def get_specialty(self) -> List[str]:
        return ["parse_object", "parse_array"]

    def generate(self, budget: int, **kwargs) -> List[Seed]:
        """
        生成嵌套结构JSON种子（双轨制）。

        策略:
        - 规则轨道（80%）：快速批量生成基础结构
        - LLM轨道（20%）：基于覆盖率缺口生成高难度结构
        """
        seeds = []

        # 规则轨道（80%配额）
        rule_budget = int(budget * 0.8)
        for _ in range(rule_budget):
            depth = self._select_depth_by_success_rate()
            json_str = self._generate_nested_json(depth)
            if self._roundtrip_valid(json_str):
                seeds.append(Seed(
                    raw_input=json_str,
                    source="whitebox",
                    agent_type="StructureAgent",
                    roundtrip_valid=True
                ))

        # LLM轨道（20%配额）
        llm_budget = budget - rule_budget
        if self.llm and llm_budget > 0:
            coverage_map = kwargs.get("coverage_map")
            llm_seeds = self._llm_generate(llm_budget, coverage_map)
            seeds.extend(llm_seeds)

        return seeds

    def _llm_generate(self, budget: int, coverage_map: dict) -> List[Seed]:
        """
        LLM轨道：基于覆盖率缺口生成高难度JSON。

        输入：当前覆盖率最低的函数名和覆盖率
        输出：高难度JSON字符串列表
        """
        if not coverage_map:
            return []

        # 找出覆盖率最低的函数
        low_coverage = min(coverage_map.items(), key=lambda x: x[1])
        func_name, rate = low_coverage

        prompt = f"""你是一个JSON测试专家。cJSON的{func_name}函数覆盖率只有{rate:.0%}。
请生成{budget}个JSON对象，专门测试该函数的边界情况。
要求：包含复杂嵌套结构（深度5-10），键名具有语义意义，值包含边界情况。
只输出JSON字符串，每行一个，不要解释。"""

        # 调用LLM API
        response = self.llm.complete(prompt)
        json_strings = extract_json_objects(response)

        # 验证并包装为Seed
        seeds = []
        for s in json_strings[:budget]:
            if self._roundtrip_valid(s):
                seeds.append(Seed(
                    raw_input=s,
                    source="whitebox",
                    agent_type="StructureAgent-LLM",
                    roundtrip_valid=True,
                    metadata={"llm_target": func_name, "llm_prompt": prompt[:100]}
                ))
        return seeds

    def _select_depth_by_success_rate(self) -> int:
        """根据历史成功率加权随机选择深度"""
        available_depths = list(range(1, self.config.max_depth + 1))
        weights = [
            self.depth_success_rate.get(d, 1.0) / max(d, 1)
            for d in available_depths
        ]
        return random.choices(available_depths, weights=weights)[0]

    def _generate_nested_json(self, max_depth: int, current_depth: int = 0) -> str:
        """递归生成嵌套JSON"""
        if current_depth >= max_depth:
            # 叶子节点：基础类型
            return random.choice([
                self._generate_primitive_string(),
                self._generate_primitive_number(),
                "true", "false", "null"
            ])

        # 非叶子节点：对象或数组
        node_type = random.choice(["object", "array"])

        if node_type == "object":
            num_props = random.randint(1, self.config.max_properties)
            obj = {}
            for _ in range(num_props):
                key = random.choice(self.key_pool)
                obj[key] = json.loads(self._generate_nested_json(max_depth, current_depth + 1))
            return json.dumps(obj)
        else:
            length = random.randint(0, self.config.max_array_length)
            arr = [
                json.loads(self._generate_nested_json(max_depth, current_depth + 1))
                for _ in range(length)
            ]
            return json.dumps(arr)

    def _generate_primitive_string(self) -> str:
        """生成基础字符串值"""
        patterns = [
            '"hello"',
            '""',  # 空串
            '"a"',
            '"test_string"',
            '"string_with_123"'
        ]
        return random.choice(patterns)

    def _generate_primitive_number(self) -> str:
        """生成基础数字值"""
        return str(random.choice([
            0, 1, -1, 42, -100,
            3.14, -2.5, 0.0
        ]))

    def _roundtrip_valid(self, json_str: str) -> bool:
        """Round-trip验证：parse → print → re-parse 对比"""
        try:
            parsed = json.loads(json_str)
            printed = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
            reparsed = json.loads(printed)
            return parsed == reparsed
        except (json.JSONDecodeError, TypeError, ValueError):
            return False
