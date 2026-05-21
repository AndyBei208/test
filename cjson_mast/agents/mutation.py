import json
import random
import re
from typing import Callable, List, Optional

from ..config import LLMConfig, MutationConfig
from ..llm.generator import LLMGenerator
from ..llm.validators import extract_json_objects
from ..models.seed import Seed
from .base import BaseAgent
from .seed_pool import SeedPool


class MutationAgent(BaseAgent):
    """变异专家Agent - 基于合法种子做结构化变异"""

    def __init__(self, config: MutationConfig = None, llm_config: Optional[LLMConfig] = None):
        self.config = config or MutationConfig()
        self.llm = LLMGenerator(llm_config) if llm_config and llm_config.enabled else None

        # 规则轨道：预定义变异算子
        self.mutation_operators = [
            self._mutate_increase_nesting,
            self._mutate_change_type,
            self._mutate_truncate,
            self._mutate_insert_special_char,
            self._mutate_corrupt_structure,
            self._mutate_unicode_escape,
            self._mutate_number_overflow,
        ]
        self.operator_success_rate = {op.__name__: 1.0 for op in self.mutation_operators}

        # LLM轨道：动态变异参数
        self.llm_mutation_params: dict = {}

    def get_specialty(self) -> List[str]:
        return ["all"]  # 通用，不特定于某个函数

    def generate(self, budget: int, seed_pool: SeedPool, **kwargs) -> List[Seed]:
        """
        生成变异种子（双轨制）。

        关键约束:
        - 只能从 whitebox_seeds 中选取原材料
        - 变异后的种子标记为 greybox，不再保证合法
        """
        seeds = []
        valid_seeds = seed_pool.whitebox_seeds

        if not valid_seeds:
            return self._generate_fallback_seeds(budget)

        # 规则轨道（80%配额）
        rule_budget = int(budget * 0.8)
        for _ in range(rule_budget):
            base_seed = self._select_seed_by_priority(valid_seeds)
            operator = self._select_operator_by_success_rate()
            mutated = operator(base_seed.raw_input)

            seeds.append(Seed(
                raw_input=mutated,
                source="greybox",
                agent_type="MutationAgent",
                roundtrip_valid=False,
                parent_seed=base_seed.id,
                mutation_operator=operator.__name__
            ))

        # LLM轨道（20%配额）
        llm_budget = budget - rule_budget
        if self.llm and llm_budget > 0:
            crash_history = kwargs.get("crash_history", [])
            llm_seeds = self._llm_generate(llm_budget, valid_seeds, crash_history)
            seeds.extend(llm_seeds)

        return seeds

    def _llm_generate(self, budget: int, valid_seeds: List[Seed], crash_history: list) -> List[Seed]:
        """
        LLM轨道：基于崩溃模式生成精准变异参数。
        """
        # 选取覆盖率最高的种子作为原材料
        base_seed = self._select_seed_by_priority(valid_seeds)

        # 构造崩溃上下文
        crash_context = ""
        if crash_history:
            last_crash = crash_history[-1]
            crash_context = f"最近崩溃：{last_crash.get('type', 'unknown')}，输入：{last_crash.get('input', '')[:50]}"

        # 截断过长的种子（降低 prompt 大小，避免超时）
        seed_str = base_seed.raw_input
        if len(seed_str) > 500:
            seed_str = seed_str[:500] + "..."

        prompt = f"""你是一个JSON模糊测试专家。请对以下JSON种子进行针对性变异：

原始种子：{seed_str}
{crash_context}

请生成{budget}个变异后的JSON字符串。变异策略：
1. 针对字符串解析边界（Unicode、转义、截断）
2. 针对数字解析边界（溢出、精度丢失）
3. 针对结构边界（循环引用、极深嵌套）

只输出JSON字符串，每行一个，不要解释。"""

        response = self.llm.complete(prompt)
        json_strings = extract_json_objects(response)

        seeds = []
        for s in json_strings[:budget]:
            seeds.append(Seed(
                raw_input=s,
                source="greybox",
                agent_type="MutationAgent-LLM",
                roundtrip_valid=False,
                parent_seed=base_seed.id,
                mutation_operator="llm_targeted",
                metadata={"llm_prompt": prompt[:100]}
            ))
        return seeds

    def _mutate_increase_nesting(self, json_str: str) -> str:
        """增加嵌套深度"""
        # 在字符串中找一个简单的键值对，将其值替换为嵌套对象
        if '"a":1' in json_str:
            return json_str.replace('"a":1', '"a":{"nested":1}', 1)
        # 尝试在其他位置插入嵌套
        return json_str.replace('""', '"{"a":1}"', 1) if '""' in json_str else json_str

    def _mutate_change_type(self, json_str: str) -> str:
        """改变值类型"""
        replacements = [
            ('"string_value"', '123'),
            ('123', '"now_a_string"'),
            ('true', '"true"'),
            ('[]', '{}'),
            ('{}', '[]'),
        ]
        for old, new in replacements:
            if old in json_str:
                return json_str.replace(old, new, 1)
        return json_str

    def _mutate_truncate(self, json_str: str) -> str:
        """截断JSON"""
        if len(json_str) > 5:
            cut_point = random.randint(1, len(json_str) - 1)
            return json_str[:cut_point]
        return json_str

    def _mutate_insert_special_char(self, json_str: str) -> str:
        """插入特殊字符"""
        special_chars = ['\x00', '\x01', '\xff', '\n', '\t']
        char = random.choice(special_chars)
        pos = random.randint(0, len(json_str))
        return json_str[:pos] + char + json_str[pos:]

    def _mutate_corrupt_structure(self, json_str: str) -> str:
        """破坏JSON结构"""
        corruptions = [
            lambda s: s.replace('{', '}', 1),
            lambda s: s.replace('[', ']', 1),
            lambda s: s.replace('"', '', 1),
            lambda s: s.replace(':', '', 1),
            lambda s: s.replace(',', '', 1),
        ]
        corruption = random.choice(corruptions)
        return corruption(json_str)

    def _mutate_unicode_escape(self, json_str: str) -> str:
        """变异Unicode转义序列"""
        if '\\u' in json_str:
            return json_str.replace('\\u', '\\x', 1)
        return json_str

    def _mutate_number_overflow(self, json_str: str) -> str:
        """制造数字溢出"""
        def magnify(match):
            num = match.group()
            if 'e' in num.lower():
                return num.replace('308', '309')
            return num + '0' * 10

        return re.sub(r'-?\d+\.?\d*([eE][+-]?\d+)?', magnify, json_str)

    def _select_seed_by_priority(self, seeds: List[Seed]) -> Seed:
        """按覆盖率优先级选取种子"""
        weights = [len(s.coverage_set) + 1 for s in seeds]
        return random.choices(seeds, weights=weights)[0]

    def _select_operator_by_success_rate(self) -> Callable:
        """根据历史成功率选择变异算子"""
        names = list(self.operator_success_rate.keys())
        weights = list(self.operator_success_rate.values())
        selected_name = random.choices(names, weights=weights)[0]
        return getattr(self, selected_name)

    def _generate_fallback_seeds(self, budget: int) -> List[Seed]:
        """种子池为空时的备选生成策略"""
        basics = ['{}', '[]', '{"a":1}', '[1,2,3]']
        seeds = []
        for _ in range(budget):
            base = random.choice(basics)
            mutated = self._mutate_truncate(base)
            seeds.append(Seed(
                raw_input=mutated,
                source="greybox",
                agent_type="MutationAgent",
                roundtrip_valid=False
            ))
        return seeds
