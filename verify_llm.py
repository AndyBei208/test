#!/usr/bin/env python3
"""LLM 功能验证脚本 - 验证百炼平台 qwen 模型调用和各 Agent LLM 轨道"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cjson_mast.llm.generator import LLMGenerator
from cjson_mast.config import LLMConfig


def test_llm_connection():
    """测试 LLM 基本连接"""
    print("=" * 60)
    print("1. LLM 基本连接测试")
    print("=" * 60)

    config = LLMConfig()
    print(f"   enabled={config.enabled}")
    print(f"   model={config.model}")
    print(f"   base_url={config.base_url}")
    print(f"   api_key set={bool(config.api_key)}")

    if not config.api_key:
        print("   ERROR: API key 未设置！")
        print("   请设置环境变量: export DASHSCOPE_API_KEY='你的key'")
        return False

    gen = LLMGenerator(config)
    try:
        result = gen.complete("请只回复一个JSON对象: {\"status\": \"ok\"}")
        print(f"   LLM 响应: {result[:200]}...")
        if result.strip():
            print("   PASSED: LLM 连接正常")
            return True
        else:
            print("   FAILED: LLM 返回空字符串")
            return False
    except Exception as e:
        print(f"   FAILED: {type(e).__name__}: {e}")
        return False


def test_structure_agent_llm():
    """测试 StructureAgent LLM 轨道"""
    print("\n" + "=" * 60)
    print("2. StructureAgent LLM 轨道测试")
    print("=" * 60)

    from cjson_mast.agents.structure import StructureAgent
    from cjson_mast.config import StructureConfig, LLMConfig

    config = LLMConfig()
    agent = StructureAgent(config=StructureConfig(max_depth=5), llm_config=config)

    # 模拟覆盖率缺口
    coverage_map = {"parse_object": 0.3, "parse_array": 0.2}

    try:
        seeds = agent._llm_generate(budget=2, coverage_map=coverage_map)
        print(f"   生成种子数: {len(seeds)}")
        for i, s in enumerate(seeds):
            print(f"   #{i}: agent_type={s.agent_type}, len={len(s.raw_input)}, valid={s.roundtrip_valid}")
        if seeds:
            print("   PASSED: StructureAgent LLM 轨道正常")
            return True
        else:
            print("   INFO: LLM 未返回有效种子（可能返回格式不符合预期）")
            return False
    except Exception as e:
        print(f"   FAILED: {type(e).__name__}: {e}")
        return False


def test_boundary_agent_llm():
    """测试 BoundaryAgent LLM 轨道"""
    print("\n" + "=" * 60)
    print("3. BoundaryAgent LLM 轨道测试")
    print("=" * 60)

    from cjson_mast.agents.boundary import BoundaryAgent
    from cjson_mast.config import BoundaryConfig, LLMConfig

    config = LLMConfig()
    agent = BoundaryAgent(config=BoundaryConfig(), llm_config=config)

    try:
        seeds = agent._llm_generate(budget=2)
        print(f"   生成种子数: {len(seeds)}")
        for i, s in enumerate(seeds):
            print(f"   #{i}: agent_type={s.agent_type}, len={len(s.raw_input)}, valid={s.roundtrip_valid}")
        if seeds:
            print("   PASSED: BoundaryAgent LLM 轨道正常")
            return True
        else:
            print("   INFO: LLM 未返回有效种子")
            return False
    except Exception as e:
        print(f"   FAILED: {type(e).__name__}: {e}")
        return False


def test_mutation_agent_llm():
    """测试 MutationAgent LLM 轨道"""
    print("\n" + "=" * 60)
    print("4. MutationAgent LLM 轨道测试")
    print("=" * 60)

    from cjson_mast.agents.mutation import MutationAgent
    from cjson_mast.agents.seed_pool import SeedPool
    from cjson_mast.models.seed import Seed
    from cjson_mast.config import MutationConfig, LLMConfig

    config = LLMConfig()
    agent = MutationAgent(config=MutationConfig(), llm_config=config)

    # 准备种子池
    pool = SeedPool()
    pool.add(Seed(raw_input='{"a":1,"b":"test"}', source="whitebox", agent_type="StructureAgent", roundtrip_valid=True))
    pool.add(Seed(raw_input='[1,2,3,4,5]', source="whitebox", agent_type="BoundaryAgent", roundtrip_valid=True))

    try:
        seeds = agent._llm_generate(budget=2, valid_seeds=pool.whitebox_seeds, crash_history=[])
        print(f"   生成种子数: {len(seeds)}")
        for i, s in enumerate(seeds):
            print(f"   #{i}: agent_type={s.agent_type}, len={len(s.raw_input)}")
        if seeds:
            print("   PASSED: MutationAgent LLM 轨道正常")
            return True
        else:
            print("   INFO: LLM 未返回有效种子")
            return False
    except Exception as e:
        print(f"   FAILED: {type(e).__name__}: {e}")
        return False


def test_coordinator_llm():
    """测试 CoordinatorAgent LLM 轨道"""
    print("\n" + "=" * 60)
    print("5. CoordinatorAgent LLM 轨道测试")
    print("=" * 60)

    from cjson_mast.agents.coordinator import CoordinatorAgent
    from cjson_mast.config import LLMConfig

    config = LLMConfig()
    coord = CoordinatorAgent(llm_config=config)

    # 模拟 LLM 输出的策略参数
    mock_llm_params = {
        "budget_ratios": {
            "StructureAgent": 0.5,
            "BoundaryAgent": 0.3,
            "MutationAgent": 0.2
        },
        "structure_max_depth": 300,  # 应被裁剪到 200
        "unknown_param": "should_be_ignored"
    }

    try:
        validated = coord.apply_llm_strategy_params(mock_llm_params)
        print(f"   验证后的参数: {validated}")
        assert "budget_ratios" in validated
        assert validated["structure_max_depth"] == 200
        assert "unknown_param" not in validated
        print("   PASSED: CoordinatorAgent LLM 参数校验正常")
        return True
    except Exception as e:
        print(f"   FAILED: {type(e).__name__}: {e}")
        return False


def main():
    print("\n" + "=" * 60)
    print("CJSON-MAST LLM 功能验证")
    print("=" * 60)
    print(f"\n环境变量检查:")
    print(f"  DASHSCOPE_API_KEY set: {bool(os.environ.get('DASHSCOPE_API_KEY'))}")
    print(f"  OPENAI_API_KEY set: {bool(os.environ.get('OPENAI_API_KEY'))}")

    results = []
    results.append(("LLM 连接", test_llm_connection()))

    if results[0][1]:  # 只有连接成功才测试 Agent
        results.append(("StructureAgent LLM", test_structure_agent_llm()))
        results.append(("BoundaryAgent LLM", test_boundary_agent_llm()))
        results.append(("MutationAgent LLM", test_mutation_agent_llm()))
    else:
        print("\n跳过 Agent LLM 测试（LLM 连接失败）")

    results.append(("CoordinatorAgent LLM", test_coordinator_llm()))

    print("\n" + "=" * 60)
    print("验证结果汇总")
    print("=" * 60)
    for name, passed in results:
        status = "PASSED" if passed else "FAILED"
        print(f"  [{status}] {name}")

    all_passed = all(p for _, p in results)
    print(f"\n总计: {sum(1 for _, p in results if p)}/{len(results)} 通过")

    if all_passed:
        print("\n所有 LLM 功能验证通过！")
        return 0
    else:
        print("\n部分测试失败，请检查配置或网络连接。")
        return 1


if __name__ == "__main__":
    sys.exit(main())
