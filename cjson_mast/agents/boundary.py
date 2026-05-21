import json
import os
import random
from typing import List, Optional, Set

from ..config import BoundaryConfig, LLMConfig
from ..llm.generator import LLMGenerator
from ..models.seed import Seed
from .base import BaseAgent


class BoundaryAgent(BaseAgent):
    """边界专家Agent - 生成边界值和极端输入"""

    def __init__(self, config: BoundaryConfig = None, llm_config: Optional[LLMConfig] = None):
        self.config = config or BoundaryConfig()
        self.llm = LLMGenerator(llm_config) if llm_config and llm_config.enabled else None

        # 硬编码边界值池（规则轨道）
        self.boundary_patterns = {
            "string": [
                ('""', "empty_string"),
                ('"' + 'a' * 1000 + '"', "long_string"),
                ('"\\u0000"', "unicode_null"),
                ('"\\uFFFF"', "unicode_max"),
                ('"\\uD800"', "unicode_surrogate"),
                ('"\\\\"', "escaped_backslash"),
                ('"\\""', "escaped_quote"),
                ('"\\n"', "escaped_newline"),
                ('"a\\x00b"', "embedded_null"),
                ('"\\u0041"', "unicode_A"),
            ],
            "number": [
                ("0", "zero"),
                ("-0", "negative_zero"),
                ("0.0", "zero_float"),
                ("1e308", "float_large_positive"),
                ("1e-308", "float_small_positive"),
                ("1.7976931348623157e+308", "double_max"),
                ("-1.7976931348623157e+308", "double_min"),
                ("1e309", "overflow_inf"),
                ("-1e309", "overflow_neg_inf"),
                ("NaN", "nan_value"),
                ("Infinity", "infinity"),
                ("1.", "incomplete_decimal"),
                ("01", "leading_zero"),
                ("-01", "negative_leading_zero"),
                ("1e", "incomplete_exponent"),
                ("1e+", "incomplete_exponent_sign"),
            ]
        }
        self.tested_boundaries: Set[str] = set()
        self.llm_discovered_boundaries: list = []  # LLM发现的动态边界值

    def get_specialty(self) -> List[str]:
        return ["parse_string", "parse_number"]

    def generate(self, budget: int, **kwargs) -> List[Seed]:
        """
        生成边界值JSON种子（双轨制）。

        策略:
        - 规则轨道（80%）：硬编码边界值池
        - LLM轨道（20%）：分析源码发现隐藏阈值
        """
        seeds = []

        # 规则轨道（80%配额）
        rule_budget = int(budget * 0.8)
        for _ in range(rule_budget):
            boundary_type = random.choice(["string", "number"])
            boundary_value, boundary_name = self._select_untested_boundary(boundary_type)
            json_str = self._embed_in_valid_structure(boundary_value, boundary_type)

            if self._roundtrip_valid(json_str):
                seeds.append(Seed(
                    raw_input=json_str,
                    source="whitebox",
                    agent_type="BoundaryAgent",
                    roundtrip_valid=True,
                    metadata={"boundary_type": boundary_type, "boundary_name": boundary_name}
                ))
                self.tested_boundaries.add(boundary_name)

        # LLM轨道（20%配额）
        llm_budget = budget - rule_budget
        if self.llm and llm_budget > 0:
            llm_seeds = self._llm_generate(llm_budget)
            seeds.extend(llm_seeds)

        return seeds

    def _llm_generate(self, budget: int) -> List[Seed]:
        """
        LLM轨道：分析cJSON源码发现隐藏阈值，生成精准边界值。
        """
        # 读取parse_string和parse_number的源码片段
        source_snippets = self._read_source_snippets()

        prompt = f"""你是一个C语言安全分析师。请分析以下cJSON解析代码，找出所有数值边界和阈值：

{source_snippets}

请输出JSON格式：
{{
  "thresholds": [
    {{"name": "缓冲区大小", "value": 64, "boundaries": [63, 64, 65]}},
    {{"name": "double最大值", "value": "1.797e+308", "boundaries": ["1.796e+308", "1.797e+308", "1.798e+308"]}}
  ],
  "suggested_inputs": ["{{\\"key\\": \"边界值1\"}}", "{{\\"key\\": \"边界值2\"}}"]
}}

只输出JSON，不要解释。"""

        response = self.llm.complete(prompt)
        try:
            data = json.loads(response)
            new_boundaries = data.get("thresholds", [])
            suggested_inputs = data.get("suggested_inputs", [])

            # 将LLM发现的阈值加入动态边界值池
            for t in new_boundaries:
                for b in t.get("boundaries", []):
                    self.llm_discovered_boundaries.append((str(b), f"llm_{t['name']}"))

            # 验证并包装LLM生成的输入
            seeds = []
            for s in suggested_inputs[:budget]:
                if self._roundtrip_valid(s):
                    seeds.append(Seed(
                        raw_input=s,
                        source="whitebox",
                        agent_type="BoundaryAgent-LLM",
                        roundtrip_valid=True,
                        metadata={"llm_discovered": True}
                    ))
            return seeds
        except (json.JSONDecodeError, KeyError, TypeError):
            return []

    def _select_untested_boundary(self, boundary_type: str) -> tuple:
        """优先选择未测试过的边界值"""
        pool = self.boundary_patterns.get(boundary_type, [])
        # 先尝试找未测试的
        untested = [(v, n) for v, n in pool if n not in self.tested_boundaries]
        if untested:
            return random.choice(untested)
        return random.choice(pool)

    def _embed_in_valid_structure(self, value: str, value_type: str) -> str:
        """将边界值嵌入合法JSON结构"""
        structures = [
            f'{{"key": {value}}}',
            f'[{value}]',
            f'{{"a": {{"b": {value}}}}}',
            f'[{value}, {value}, {value}]',
        ]
        return random.choice(structures)

    def _read_source_snippets(self) -> str:
        """读取cJSON源码中与字符串/数字解析相关的片段"""
        cjson_path = os.path.join(os.path.dirname(__file__), "..", "..", "vendor", "cjson", "cJSON.c")
        cjson_path = os.path.abspath(cjson_path)
        if not os.path.exists(cjson_path):
            return ""

        with open(cjson_path, "r") as f:
            lines = f.readlines()

        # 提取 parse_string 和 parse_number 函数
        snippets = []
        for func_name in ["parse_string", "parse_number"]:
            snippet = self._extract_function(lines, func_name)
            if snippet:
                snippets.append(f"// {func_name}\n{snippet}")

        return "\n\n".join(snippets)

    def _extract_function(self, lines: list, func_name: str) -> str:
        """从源码行列表中提取指定函数"""
        result = []
        in_function = False
        brace_count = 0

        for line in lines:
            if f"static {func_name}(" in line or f"{func_name}(" in line:
                in_function = True

            if in_function:
                result.append(line)
                brace_count += line.count("{")
                brace_count -= line.count("}")
                if brace_count == 0 and any("{" in ln for ln in result):
                    break

        return "".join(result)

    def _roundtrip_valid(self, json_str: str) -> bool:
        """Round-trip验证"""
        try:
            parsed = json.loads(json_str)
            printed = json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
            reparsed = json.loads(printed)
            return parsed == reparsed
        except (json.JSONDecodeError, TypeError, ValueError):
            return False
