import os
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
    max_depth: int = 10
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


def _get_api_key() -> str:
    """按优先级读取 LLM API key，兼容多种环境变量"""
    for var in ("ANTHROPIC_AUTH_TOKEN", "DASHSCOPE_API_KEY",
                "BAILIAN_API_KEY", "OPENAI_API_KEY"):
        val = os.environ.get(var, "")
        if val:
            return val
    return ""


def _get_api_base() -> str:
    """读取 API base URL"""
    return os.environ.get("ANTHROPIC_BASE_URL", "https://api.kimi.com/coding/")


def _get_provider() -> str:
    """根据 base_url 判断协议类型"""
    base = _get_api_base()
    if "kimi.com" in base or "anthropic" in base.lower():
        return "anthropic"
    return "openai"


@dataclass
class LLMConfig:
    """LLM增强模块配置"""
    enabled: bool = True
    api_key: str = field(default_factory=_get_api_key)
    api_base: str = field(default_factory=_get_api_base)
    provider: str = field(default_factory=_get_provider)
    model: str = "claude-3-5-sonnet-20241022"
    timeout: int = 180
    max_tokens: int = 4096
    temperature: float = 0.7
    llm_ratio: float = 0.2
    advisor_interval: int = 5
    max_suggestions: int = 3
