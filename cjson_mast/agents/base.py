from abc import ABC, abstractmethod
from typing import List

from ..models.seed import Seed


class BaseAgent(ABC):
    """所有Agent的抽象基类"""

    @abstractmethod
    def generate(self, budget: int, **kwargs) -> List[Seed]:
        """生成测试用例，返回种子列表"""
        pass

    @abstractmethod
    def get_specialty(self) -> List[str]:
        """返回该Agent专攻的cJSON函数名列表"""
        pass

    def update_performance(self, new_paths: int, crashes: int, budget_used: int):
        """更新Agent绩效（由Coordinator调用）"""
        pass
