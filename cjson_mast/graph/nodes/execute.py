import os

from ...executor.docker_runner import DockerRunner
from ..state import MASTState


def execute_tests(state: MASTState) -> MASTState:
    """执行所有种子"""
    runner = DockerRunner()
    pool_dict = state.get("seed_pool", {})

    # 读取 harness 模板
    harness_path = os.path.join(
        os.path.dirname(__file__), "..", "..", "templates", "harness.c"
    )
    harness_path = os.path.abspath(harness_path)
    with open(harness_path) as f:
        harness_code = f.read()

    all_seeds = (
        pool_dict.get("whitebox_seeds", [])
        + pool_dict.get("greybox_seeds", [])
    )

    results = []
    for seed in all_seeds:
        if hasattr(seed, "raw_input"):
            raw_input = seed.raw_input
            seed_id = getattr(seed, "id", "unknown")
            agent_type = getattr(seed, "agent_type", "unknown")
        else:
            raw_input = seed["raw_input"]
            seed_id = seed.get("id", "unknown")
            agent_type = seed.get("agent_type", "unknown")

        result = runner.compile_and_run(harness_code, raw_input)
        results.append({
            "seed_id": seed_id,
            "agent_type": agent_type,
            **result
        })

    state["test_results"] = results
    return state
