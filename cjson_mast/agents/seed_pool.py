import hashlib
import random
from typing import Dict, List, Set

from ..models.seed import Seed


class SeedPool:
    """
    共享种子池。

    分区设计:
    - whitebox_seeds: 白盒引擎产出，已通过Round-trip验证，合法JSON
    - greybox_seeds: 灰盒引擎产出，可能不合法
    - crashes: 触发崩溃的种子（按栈哈希去重）
    """

    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self.whitebox_seeds: List[Seed] = []
        self.greybox_seeds: List[Seed] = []
        self.crashes: Dict[str, Seed] = {}  # key: stack_hash
        self._seen_inputs: Set[str] = set()  # 去重集合

    def add(self, seed: Seed) -> bool:
        """添加种子，自动去重"""
        if seed.raw_input in self._seen_inputs:
            return False

        self._seen_inputs.add(seed.raw_input)

        if seed.found_crash:
            # 崩溃种子单独存储
            crash_hash = self._compute_crash_hash(seed)
            if crash_hash not in self.crashes:
                self.crashes[crash_hash] = seed
        elif seed.source == "whitebox":
            self.whitebox_seeds.append(seed)
            self._maintain_size(self.whitebox_seeds)
        else:
            self.greybox_seeds.append(seed)
            self._maintain_size(self.greybox_seeds)

        return True

    def select_for_mutation(self, n: int = 1) -> List[Seed]:
        """
        为灰盒引擎选取变异原材料。

        约束: 只能从 whitebox_seeds 中选取
        """
        if not self.whitebox_seeds:
            return []

        # 按覆盖率加权选取（覆盖率高的种子变异潜力大）
        weights = [len(s.coverage_set) + 1 for s in self.whitebox_seeds]
        return random.choices(self.whitebox_seeds, weights=weights, k=min(n, len(self.whitebox_seeds)))

    def get_stats(self) -> dict:
        """获取种子池统计"""
        return {
            "whitebox_count": len(self.whitebox_seeds),
            "greybox_count": len(self.greybox_seeds),
            "unique_crashes": len(self.crashes),
            "total_unique_inputs": len(self._seen_inputs)
        }

    def _compute_crash_hash(self, seed: Seed) -> str:
        """计算崩溃的栈回溯哈希（用于去重）"""
        # 提取关键信息：崩溃类型 + 栈顶函数名
        crash_type = seed.metadata.get("crash_type", "unknown")
        stack_top = seed.metadata.get("stack_top", "unknown")
        return hashlib.md5(f"{crash_type}:{stack_top}".encode()).hexdigest()[:16]

    def _maintain_size(self, pool: List[Seed]):
        """维护种子池大小，超出时移除低质量种子"""
        if len(pool) > self.max_size:
            # 按覆盖率排序，保留覆盖率高的
            pool.sort(key=lambda s: len(s.coverage_set), reverse=True)
            removed = pool[self.max_size:]
            pool[:] = pool[:self.max_size]
            for seed in removed:
                self._seen_inputs.discard(seed.raw_input)
