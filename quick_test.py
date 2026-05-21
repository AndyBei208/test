import json, time, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cjson_mast.config import LLMConfig as _LC
_LC.enabled = False

from cjson_mast.executor.docker_runner import DockerRunner
_orig_docker_init = DockerRunner.__init__
def _patched_docker_init(self, *a, **kw):
    _orig_docker_init(self, *a, **kw)
    self.client = None
DockerRunner.__init__ = _patched_docker_init

from cjson_mast.graph.builder import build_test_graph
g = build_test_graph()

s = dict(
    current_round=0, max_rounds=2, total_budget_per_round=5,
    agent_budgets={},
    seed_pool=dict(max_size=10000, whitebox_seeds=[], greybox_seeds=[], crashes={}, _seen_inputs=[]),
    test_results=[], crash_reports=[],
    coverage_map=dict(function_coverage={}), coverage_trend=[],
    agent_scores={}, results_json="", report_html="",
)

t0 = time.time()
f = g.invoke(s)
e = time.time() - t0

cov = f["coverage_map"]["function_coverage"]
n = len(cov)

print(f"Time: {e:.1f}s | Rounds: {f['current_round']} | Functions: {n}")
for name, data in sorted(cov.items()):
    c = len(data.get("covered_lines", []))
    t = data.get("total_lines", 1)
    if c > 0:
        print(f"  {name}: {c}/{t}")
