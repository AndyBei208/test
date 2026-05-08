from dataclasses import dataclass, field


@dataclass
class AgentPerformance:
    agent_id: str
    budget_used: int = 0
    new_paths_found: int = 0
    crashes_found: int = 0

    @property
    def efficiency_score(self) -> float:
        if self.budget_used == 0:
            return 1.0
        return self.new_paths_found / self.budget_used
