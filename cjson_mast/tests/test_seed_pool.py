from cjson_mast.agents.seed_pool import SeedPool
from cjson_mast.models.seed import Seed


def test_seed_pool_adds_whitebox_seed():
    pool = SeedPool()
    seed = Seed(raw_input='{"a":1}', source="whitebox", agent_type="StructureAgent", roundtrip_valid=True)
    pool.add(seed)
    assert len(pool.whitebox_seeds) == 1


def test_seed_pool_selects_for_mutation_only_from_whitebox():
    pool = SeedPool()
    pool.add(Seed(raw_input='{"a":1}', source="whitebox", agent_type="StructureAgent", roundtrip_valid=True))
    pool.add(Seed(raw_input='{}{', source="greybox", agent_type="MutationAgent", roundtrip_valid=False))
    selected = pool.select_for_mutation(1)
    assert len(selected) == 1
    assert selected[0].source == "whitebox"


def test_crash_deduplication():
    pool = SeedPool()
    seed1 = Seed(raw_input='{"a":1}', source="greybox", agent_type="MutationAgent", found_crash=True)
    seed1.metadata = {"crash_type": "SIGSEGV", "stack_top": "parse_string"}
    pool.add(seed1)

    seed2 = Seed(raw_input='{"b":2}', source="greybox", agent_type="MutationAgent", found_crash=True)
    seed2.metadata = {"crash_type": "SIGSEGV", "stack_top": "parse_string"}
    pool.add(seed2)

    assert len(pool.crashes) == 1  # 同一栈哈希去重


def test_seed_pool_deduplicates_inputs():
    pool = SeedPool()
    s1 = Seed(raw_input='{"a":1}', source="whitebox", agent_type="StructureAgent", roundtrip_valid=True)
    s2 = Seed(raw_input='{"a":1}', source="whitebox", agent_type="BoundaryAgent", roundtrip_valid=True)
    pool.add(s1)
    result = pool.add(s2)
    assert result == False
    assert len(pool.whitebox_seeds) == 1
