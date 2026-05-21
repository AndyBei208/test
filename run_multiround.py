#!/usr/bin/env python3
"""多轮测试 - 本地执行，验证函数级覆盖率调度效果"""
import json
import time
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 禁用 LLM，用本地编译加速
from cjson_mast.config import LLMConfig as _LC
_LC.enabled = False

from cjson_mast.graph.builder import build_test_graph

# 强制本地执行
from cjson_mast.executor.docker_runner import DockerRunner
_orig_init = DockerRunner.__init__
def _local_init(self, *a, **kw):
    _orig_init(self, *a, **kw)
    self.client = None
DockerRunner.__init__ = _local_init

graph = build_test_graph()
state = {
    "current_round": 0, "max_rounds": 3, "total_budget_per_round": 8,
    "agent_budgets": {},
    "seed_pool": {
        "max_size": 10000, "whitebox_seeds": [], "greybox_seeds": [],
        "crashes": {}, "_seen_inputs": [],
    },
    "test_results": [], "crash_reports": [],
    "coverage_map": {"function_coverage": {}}, "coverage_trend": [],
    "agent_scores": {}, "results_json": "", "report_html": "",
}

t0 = time.time()
print(f"Running 3 rounds, budget=8, local, no LLM...")
final = graph.invoke(state)
elapsed = time.time() - t0

os.makedirs("my_output", exist_ok=True)
with open("my_output/results.json", "w") as f:
    f.write(final['results_json'])

with open("my_output/results.json") as f:
    r = json.load(f)

cov = r["coverage"]["final"]["function_coverage"]
total_covered = sum(len(d["covered_lines"]) for d in cov.values())
total_lines = sum(d["total_lines"] for d in cov.values())

print(f"\nDone in {elapsed:.1f}s")
print(f"Rounds completed: {r['meta']['total_rounds']}")
print(f"Functions tracked: {len(cov)}")
print(f"Overall coverage: {total_covered}/{total_lines} ({total_covered/total_lines:.1%})")

print(f"\nPer-round trend:")
for e in r["coverage"]["trend"]:
    items = {k: f"{v:.1%}" for k, v in e.items() if k != "round"}
    print(f"  Round {e['round']}: {items}")

# cJSON functions with any coverage
items = []
for name, data in cov.items():
    covered = len(data.get("covered_lines", []))
    total = data.get("total_lines", 1)
    rate = covered / max(total, 1)
    if rate > 0 and name.startswith("cJSON_"):
        items.append((name, covered, total, rate))
items.sort(key=lambda x: -x[1])

print(f"\ncJSON functions with coverage ({len(items)} of {len(cov)-1} cJSON funcs):")
for name, covered, total, rate in items[:12]:
    print(f"  {name:50s} {covered:4d}/{total:4d} lines  {rate:.1%}")

if len(items) > 12:
    print(f"  ... and {len(items)-12} more")

print(f"\nReport: my_output/results.json")
