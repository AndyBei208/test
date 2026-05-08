#!/usr/bin/env python3
import argparse
import json
import os
import time
from datetime import datetime

from cjson_mast.config import MASTConfig
from cjson_mast.graph.builder import build_test_graph


def main():
    parser = argparse.ArgumentParser(description="CJSON-MAST Testing Agent")
    parser.add_argument("--rounds", type=int, default=10, help="最大迭代轮次")
    parser.add_argument("--budget", type=int, default=20, help="每轮预算")
    parser.add_argument("--output", type=str, default="./output", help="输出目录")
    parser.add_argument("--no-docker", action="store_true", help="禁用 Docker，使用本地执行")
    args = parser.parse_args()

    # 初始状态
    initial_state = {
        "current_round": 0,
        "max_rounds": args.rounds,
        "total_budget_per_round": args.budget,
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

    # 运行
    graph = build_test_graph()
    start = time.time()
    final_state = graph.invoke(initial_state)
    elapsed = time.time() - start

    final_state["execution_time_total"] = elapsed
    final_state["end_time"] = datetime.now().isoformat()

    # 输出
    os.makedirs(args.output, exist_ok=True)

    with open(os.path.join(args.output, "results.json"), "w") as f:
        f.write(final_state["results_json"])

    with open(os.path.join(args.output, "report.html"), "w") as f:
        f.write(final_state["report_html"])

    print(f"Done! Results saved to {args.output}")
    print(f"Total time: {elapsed:.1f}s")
    print(f"Rounds: {final_state['current_round']}")
    print(f"Seeds: whitebox={len(final_state['seed_pool'].get('whitebox_seeds', []))}, "
          f"greybox={len(final_state['seed_pool'].get('greybox_seeds', []))}")


if __name__ == "__main__":
    main()
