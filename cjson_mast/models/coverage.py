from dataclasses import dataclass, field
from typing import Dict, Set


@dataclass
class FunctionCoverage:
    total_lines: int = 0
    covered_lines: Set[int] = field(default_factory=set)

    @property
    def coverage_rate(self) -> float:
        return len(self.covered_lines) / max(self.total_lines, 1)


@dataclass
class CoverageMap:
    function_coverage: Dict[str, FunctionCoverage] = field(default_factory=dict)

    def find_low_coverage(self, threshold: float = 0.6) -> list:
        return [
            name for name, cov in self.function_coverage.items()
            if cov.coverage_rate < threshold
        ]

    def update(self, function_name: str, covered_lines: Set[int], total_lines: int):
        if function_name not in self.function_coverage:
            self.function_coverage[function_name] = FunctionCoverage()
        fc = self.function_coverage[function_name]
        fc.covered_lines.update(covered_lines)
        fc.total_lines = max(fc.total_lines, total_lines)
