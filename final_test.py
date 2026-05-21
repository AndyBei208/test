#!/usr/bin/env python3
"""最终测试脚本：纯规则轨道多轮运行，生成报告数据"""
import json, os, time, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 禁用 LLM
os.environ["LLM_DISABLED"] = "1"
from cjson_mast.config import LLMConfig as _LC
_LC.enabled = False

# 本地执行
from cjson_mast.executor.docker_runner import DockerRunner
_orig = DockerRunner.__init__
def _p(self, *a, **kw): _orig(self, *a, **kw); self.client = None
DockerRunner.__init__ = _p

from cjson_mast.graph.builder import build_test_graph

print("CJSON-MAST Final Test")
print("=" * 60)
print("Config: 5 rounds, budget=10, rules-only, local execution")
print()

g = build_test_graph()
s = dict(current_round=0, max_rounds=5, total_budget_per_round=10,
    agent_budgets={},
    seed_pool=dict(max_size=10000, whitebox_seeds=[], greybox_seeds=[], crashes={}, _seen_inputs=[]),
    test_results=[], crash_reports=[],
    coverage_map=dict(function_coverage={}), coverage_trend=[],
    agent_scores={}, results_json="", report_html="")

t0 = time.time()
f = g.invoke(s)
elapsed = time.time() - t0

os.makedirs("my_output", exist_ok=True)
with open("my_output/results.json", "w") as fh:
    fh.write(f["results_json"])
with open("my_output/report.html", "w") as fh:
    fh.write(f["report_html"])

print(f"Done in {elapsed:.1f}s")
print(f"Rounds: {f['current_round']}")
print(f"Scores: {json.dumps(f['agent_scores'], indent=2)}")

# 覆盖率统计
cov = f["coverage_map"]["function_coverage"]
total_cov = sum(len(d["covered_lines"]) for d in cov.values())
total_ln = sum(d["total_lines"] for d in cov.values())
cjson_funcs = [(k,d) for k,d in cov.items() if k.startswith("cJSON_")]

print(f"\nFunctions: {len(cov)} (cJSON: {len(cjson_funcs)})")
print(f"Overall: {total_cov}/{total_ln} ({total_cov/total_ln:.1%})")

# 覆盖率最高的
items = [(k, len(d["covered_lines"]), d["total_lines"])
         for k,d in cov.items()]
items.sort(key=lambda x: -x[1]/max(x[2],1))
print(f"\nTop 10 by coverage:")
for name, c, t in items[:10]:
    print(f"  {name:45s} {c:4d}/{t:4d}  {c/t:.1%}")

print(f"\nResult files:")
print(f"  my_output/results.json")
print(f"  my_output/report.html")
