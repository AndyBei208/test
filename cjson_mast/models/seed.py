from dataclasses import dataclass, field
from typing import Optional, Set, Dict, Any
import uuid


@dataclass
class Seed:
    """测试种子"""
    raw_input: str
    source: str  # "whitebox" | "greybox"
    agent_type: str
    roundtrip_valid: bool = False
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    parent_seed: Optional[str] = None
    mutation_operator: Optional[str] = None
    coverage_set: Set[int] = field(default_factory=set)
    found_crash: bool = False
    execution_time_ms: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)