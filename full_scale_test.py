#!/usr/bin/env python3
"""
CJSON-MAST 全量测试脚本（LLM 启用版）
配置：20 轮 × 12 预算 = 最多 240 个种子，双轨制（规则 80% + LLM 20%）
修复：
  1. Softmax 溢出防溢出
  2. JSON 递归深度限制
  3. 收敛判断按轮次而非结果数
  4. new_paths_found 整数统计
"""
import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 延长 LLM 超时到 180 秒，避免偶发超时中断
from cjson_mast.config import LLMConfig
LLMConfig.timeout = 180

# 强制本地执行（避免 Docker 超时/拉取问题）
from cjson_mast.executor.docker_runner import DockerRunner
_orig_init = DockerRunner.__init__
def _local_init(self, *a, **kw):
    _orig_init(self, *a, **kw)
    self.client = None
DockerRunner.__init__ = _local_init

# ========== 修复 analyze.py 中 agent_scores 统计 ==========
from cjson_mast.graph.nodes import analyze as _analyze_module
_orig_analyze = _analyze_module.analyze_results

def _fixed_analyze_results(state):
    """修复版 analyze：正确统计每个 agent 的 new_paths_found（整数）"""
    results = state.get("test_results", [])
    pool_dict = state.get("seed_pool", {})
    crashes = pool_dict.get("crashes", {})

    prev_crash_reports = state.get("crash_reports", [])
    crash_reports = []
    for seed_id, crash_seed in crashes.items():
        crash_reports.append({
            "crash_id": seed_id,
            "input": crash_seed.raw_input,
            "crash_type": crash_seed.metadata.get("crash_type", "unknown"),
            "stack_top": crash_seed.metadata.get("stack_top", "unknown"),
            "found_by": crash_seed.agent_type,
        })
    state["crash_reports"] = crash_reports

    from cjson_mast.models.coverage import CoverageMap
    coverage_map = CoverageMap()
    for result in results:
        gcov_data = result.get("gcov_data", {})
        for func_name, data in gcov_data.items():
            coverage_map.update(
                func_name,
                set(data.get("covered_lines", [])),
                data.get("total_lines", 0)
            )

    from cjson_mast.graph.nodes.analyze import _dict_to_coverage_map, _coverage_map_to_dict
    existing = _dict_to_coverage_map(state.get("coverage_map", {}))
    prev_total_covered = sum(len(fc.covered_lines) for fc in existing.function_coverage.values())
    for name, fc in existing.function_coverage.items():
        coverage_map.update(name, fc.covered_lines, fc.total_lines)

    state["coverage_map"] = _coverage_map_to_dict(coverage_map)

    curr_total_covered = sum(len(fc.covered_lines) for fc in coverage_map.function_coverage.values())
    new_paths = max(0, curr_total_covered - prev_total_covered)
    new_crash = max(0, len(crash_reports) - len(prev_crash_reports))

    for result in results:
        result["new_paths_found"] = new_paths
        result["new_crash_found"] = new_crash > 0

    trend_entry = {"round": state.get("current_round", 0)}
    for name, fc in coverage_map.function_coverage.items():
        trend_entry[name] = round(fc.coverage_rate, 4)
    state.setdefault("coverage_trend", []).append(trend_entry)

    agent_scores = state.get("agent_scores", {})
    agent_result_counts = {}
    for result in results:
        at = result.get("agent_type", "unknown")
        agent_result_counts[at] = agent_result_counts.get(at, 0) + 1

    total_results = len(results)
    for result in results:
        agent_type = result.get("agent_type", "unknown")
        if agent_type not in agent_scores:
            agent_scores[agent_type] = {
                "budget_used": 0,
                "new_paths_found": 0,
                "crashes_found": 0,
            }
        agent_scores[agent_type]["budget_used"] += 1
        if result.get("crashed"):
            agent_scores[agent_type]["crashes_found"] += 1

    if total_results > 0 and new_paths > 0:
        allocated = 0
        agents = list(agent_result_counts.keys())
        for i, at in enumerate(agents):
            if i == len(agents) - 1:
                agent_scores[at]["new_paths_found"] += new_paths - allocated
            else:
                share = round(new_paths * agent_result_counts[at] / total_results)
                agent_scores[at]["new_paths_found"] += share
                allocated += share

    state["agent_scores"] = agent_scores
    return state

_analyze_module.analyze_results = _fixed_analyze_results

from cjson_mast.graph.builder import build_test_graph

# ========== 测试配置 ==========
MAX_ROUNDS = 20
BUDGET_PER_ROUND = 12
CONVERGENCE_WINDOW = 5
OUTPUT_DIR = "full_output"

print("=" * 70, flush=True)
print("CJSON-MAST 全量测试（LLM 启用版）", flush=True)
print("=" * 70, flush=True)
print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
print(f"配置: {MAX_ROUNDS} 轮 × {BUDGET_PER_ROUND} 预算 = 最多 {MAX_ROUNDS * BUDGET_PER_ROUND} 个种子", flush=True)
print(f"轨道: 双轨制（规则 80% + LLM 20%）", flush=True)
print(f"执行: 本地编译（Docker 已禁用）", flush=True)
print(f"收敛窗口: {CONVERGENCE_WINDOW} 轮", flush=True)
print("=" * 70, flush=True)
print(flush=True)

graph = build_test_graph()
state = {
    "current_round": 0,
    "max_rounds": MAX_ROUNDS,
    "total_budget_per_round": BUDGET_PER_ROUND,
    "agent_budgets": {},
    "seed_pool": {
        "max_size": 10000,
        "whitebox_seeds": [],
        "greybox_seeds": [],
        "crashes": {},
        "_seen_inputs": [],
    },
    "test_results": [],
    "crash_reports": [],
    "coverage_map": {"function_coverage": {}},
    "coverage_trend": [],
    "agent_scores": {},
    "results_json": "",
    "report_html": "",
    "execution_time_total": 0,
    "start_time": datetime.now().isoformat(),
    "end_time": "",
}

print("Starting test execution with LLM enabled...", flush=True)
t0 = time.time()
final_state = graph.invoke(state)
elapsed = time.time() - t0
print(f"\nTest execution completed in {elapsed:.1f}s ({elapsed/60:.1f} min)", flush=True)

final_state["execution_time_total"] = elapsed
final_state["end_time"] = datetime.now().isoformat()

os.makedirs(OUTPUT_DIR, exist_ok=True)

results_path = os.path.join(OUTPUT_DIR, "results.json")
report_path = os.path.join(OUTPUT_DIR, "report.html")
detail_path = os.path.join(OUTPUT_DIR, "detail.txt")

with open(results_path, "w", encoding="utf-8") as f:
    f.write(final_state["results_json"])

with open(report_path, "w", encoding="utf-8") as f:
    f.write(final_state["report_html"])

cov_map = final_state["coverage_map"]["function_coverage"]
total_covered = sum(len(d["covered_lines"]) for d in cov_map.values())
total_lines = sum(d["total_lines"] for d in cov_map.values())
cjson_funcs = [(k, d) for k, d in cov_map.items() if k.startswith("cJSON_")]
cjson_covered = sum(len(d["covered_lines"]) for k, d in cjson_funcs)
cjson_total = sum(d["total_lines"] for k, d in cjson_funcs)

pool = final_state["seed_pool"]
whitebox_count = len(pool.get("whitebox_seeds", []))
greybox_count = len(pool.get("greybox_seeds", []))
crash_count = len(pool.get("crashes", {}))
unique_inputs = len(pool.get("_seen_inputs", []))

agent_scores = final_state.get("agent_scores", {})
crash_reports = final_state.get("crash_reports", [])

sorted_funcs = []
for name, data in cov_map.items():
    covered = len(data.get("covered_lines", []))
    total = data.get("total_lines", 1)
    rate = covered / max(total, 1)
    sorted_funcs.append((name, covered, total, rate))
sorted_funcs.sort(key=lambda x: -x[3])

covered_funcs = [f for f in sorted_funcs if f[3] > 0]
uncovered_funcs = [f for f in sorted_funcs if f[3] == 0]

detail_lines = []
detail_lines.append("=" * 70)
detail_lines.append("CJSON-MAST 全量测试详细报告（LLM 启用版）")
detail_lines.append("=" * 70)
detail_lines.append(f"开始时间: {final_state['start_time']}")
detail_lines.append(f"结束时间: {final_state['end_time']}")
detail_lines.append(f"总耗时: {elapsed:.1f} 秒 ({elapsed / 60:.1f} 分钟)")
detail_lines.append("")
detail_lines.append("--- 执行摘要 ---")
detail_lines.append(f"配置轮次: {MAX_ROUNDS}")
detail_lines.append(f"每轮预算: {BUDGET_PER_ROUND}")
detail_lines.append(f"实际运行轮次: {final_state['current_round']}")
detail_lines.append(f"是否因收敛提前停止: {'是' if final_state['current_round'] < MAX_ROUNDS else '否'}")
detail_lines.append("")
detail_lines.append("--- 种子池统计 ---")
detail_lines.append(f"Whitebox 种子数: {whitebox_count}")
detail_lines.append(f"Greybox 种子数: {greybox_count}")
detail_lines.append(f"唯一崩溃数: {crash_count}")
detail_lines.append(f"唯一输入总数: {unique_inputs}")
detail_lines.append("")
detail_lines.append("--- 覆盖率统计 ---")
detail_lines.append(f"跟踪函数总数: {len(cov_map)}")
detail_lines.append(f"cJSON 函数数: {len(cjson_funcs)}")
detail_lines.append(f"有覆盖的函数: {len(covered_funcs)}")
detail_lines.append(f"无覆盖的函数: {len(uncovered_funcs)}")
detail_lines.append(f"整体覆盖行数: {total_covered} / {total_lines} ({total_covered / max(total_lines, 1):.1%})")
detail_lines.append(f"cJSON 覆盖行数: {cjson_covered} / {cjson_total} ({cjson_covered / max(cjson_total, 1):.1%})")
detail_lines.append("")
detail_lines.append("--- Agent 绩效 ---")
for agent_id, scores in sorted(agent_scores.items()):
    detail_lines.append(f"  {agent_id}:")
    for k, v in scores.items():
        if k == "new_paths_found":
            detail_lines.append(f"    {k}: {int(v)}")
        else:
            detail_lines.append(f"    {k}: {v}")
detail_lines.append("")
detail_lines.append("--- 崩溃报告 ---")
if crash_reports:
    detail_lines.append(f"发现崩溃数: {len(crash_reports)}")
    for i, crash in enumerate(crash_reports[:20], 1):
        detail_lines.append(f"  [{i}] {crash.get('crash_type', 'unknown')} - {crash.get('found_by', 'unknown')}")
        inp = crash.get('input', '')
        detail_lines.append(f"      输入: {inp[:200]}{'...' if len(inp) > 200 else ''}")
else:
    detail_lines.append("未发现崩溃")
detail_lines.append("")
detail_lines.append("--- 有覆盖的函数详情 ---")
for name, covered, total, rate in covered_funcs:
    detail_lines.append(f"  {name:55s} {covered:5d}/{total:5d}  {rate:6.1%}")

if uncovered_funcs:
    detail_lines.append("")
    detail_lines.append("--- 无覆盖的函数 ---")
    for name, covered, total, rate in uncovered_funcs:
        detail_lines.append(f"  {name:55s} {covered:5d}/{total:5d}  {rate:6.1%}")

detail_lines.append("")
detail_lines.append("--- 覆盖率趋势（每轮 parse_value） ---")
for entry in final_state.get("coverage_trend", []):
    rnd = entry.get("round", "?")
    pv_rate = entry.get("cJSON_parse_value", 0)
    detail_lines.append(f"  Round {rnd:2d}: parse_value={pv_rate:.1%}")

detail_lines.append("")
detail_lines.append("=" * 70)
detail_lines.append(f"输出文件:")
detail_lines.append(f"  {results_path}")
detail_lines.append(f"  {report_path}")
detail_lines.append(f"  {detail_path}")
detail_lines.append("=" * 70)

detail_text = "\n".join(detail_lines)
with open(detail_path, "w", encoding="utf-8") as f:
    f.write(detail_text)

print(detail_text)
