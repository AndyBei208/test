from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class MASTConfig:
    """全局配置"""
    max_rounds: int = 50
    total_budget_per_round: int = 100
    convergence_window: int = 5
    seed_pool_max_size: int = 10000
    docker_image: str = "cjson-test-env"
    use_docker: bool = True
    timeout_seconds: int = 5
    valgrind_timeout: int = 10


@dataclass
class StructureConfig:
    """StructureAgent配置"""
    max_depth: int = 100
    max_properties: int = 5
    max_array_length: int = 10


@dataclass
class BoundaryConfig:
    """BoundaryAgent配置"""
    max_string_length: int = 10000
    max_number_magnitude: float = 1e309


@dataclass
class MutationConfig:
    """MutationAgent配置"""
    mutation_operators: List[str] = field(default_factory=lambda: [
        "increase_nesting",
        "change_type",
        "truncate",
        "insert_special_char",
        "corrupt_structure",
        "unicode_escape",
        "number_overflow"
    ])


import os

@dataclass
class LLMConfig:
    """LLM增强模块配置"""
    enabled: bool = True
    api_key: str = field(default_factory=lambda: os.environ.get("DASHSCOPE_API_KEY", os.environ.get("BAILIAN_API_KEY", os.environ.get("OPENAI_API_KEY", ""))))
    model: str = "qwen-plus"  # 阿里云百炼平台默认模型
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"  # 百炼 OpenAI 兼容模式
    timeout: int = 30
    max_tokens: int = 2048
    temperature: float = 0.7
    llm_ratio: float = 0.2
    advisor_interval: int = 5
    max_suggestions: int = 3