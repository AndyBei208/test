from ...agents.boundary import BoundaryAgent
from ...agents.mutation import MutationAgent
from ...agents.seed_pool import SeedPool
from ...agents.structure import StructureAgent
from ...config import BoundaryConfig, LLMConfig, MASTConfig, MutationConfig, StructureConfig
from ..state import MASTState


def _dict_to_seed_pool(pool_dict: dict) -> SeedPool:
    """从 dict 恢复 SeedPool"""
    pool = SeedPool(max_size=pool_dict.get("max_size", 10000))
    pool.whitebox_seeds = pool_dict.get("whitebox_seeds", [])
    pool.greybox_seeds = pool_dict.get("greybox_seeds", [])
    pool.crashes = pool_dict.get("crashes", {})
    pool._seen_inputs = set(pool_dict.get("_seen_inputs", []))
    return pool


def _seed_pool_to_dict(pool: SeedPool) -> dict:
    """将 SeedPool 序列化为 dict"""
    return {
        "max_size": pool.max_size,
        "whitebox_seeds": pool.whitebox_seeds,
        "greybox_seeds": pool.greybox_seeds,
        "crashes": pool.crashes,
        "_seen_inputs": list(pool._seen_inputs),
    }


def generate_node(state: MASTState) -> MASTState:
    """所有 Agent 生成种子"""
    budgets = state["agent_budgets"]
    pool_dict = state.get("seed_pool", {})
    seed_pool = _dict_to_seed_pool(pool_dict) if pool_dict else SeedPool()

    llm_config = LLMConfig(enabled=False)  # 默认禁用，避免依赖 openai

    # 白盒引擎组
    if budgets.get("StructureAgent", 0) > 0:
        agent = StructureAgent(config=StructureConfig(), llm_config=llm_config)
        seeds = agent.generate(budgets["StructureAgent"])
        for s in seeds:
            seed_pool.add(s)

    if budgets.get("BoundaryAgent", 0) > 0:
        agent = BoundaryAgent(config=BoundaryConfig(), llm_config=llm_config)
        seeds = agent.generate(budgets["BoundaryAgent"])
        for s in seeds:
            seed_pool.add(s)

    # 灰盒引擎
    if budgets.get("MutationAgent", 0) > 0:
        agent = MutationAgent(config=MutationConfig(), llm_config=llm_config)
        seeds = agent.generate(budgets["MutationAgent"], seed_pool)
        for s in seeds:
            seed_pool.add(s)

    state["seed_pool"] = _seed_pool_to_dict(seed_pool)
    return state
