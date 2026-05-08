# CJSON-MAST 实施计划

**对应设计文档**: `design.md`  
**预计总工期**: 4 天（2-3人小组）  
**验收标准**: 见第 7 节

---

## 0. 前置准备

### 0.1 环境检查清单

- [ ] Python 3.10+ 已安装
- [ ] Docker 已安装并可运行
- [ ] Git 已配置
- [ ] IDE/编辑器就绪

### 0.2 创建项目目录

```bash
mkdir -p /Users/andrewli/Desktop/test/cjson_mast
cd /Users/andrewli/Desktop/test/cjson_mast
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
```

### 0.3 初始依赖安装

```bash
pip install langgraph langchain jinja2 docker matplotlib openai
# 注：langchain 为 langgraph 的依赖，本项目不使用其 LLM 链式调用功能
```

### 0.4 下载 cJSON 源码

```bash
mkdir -p vendor
cd vendor
wget https://github.com/DaveGamble/cJSON/archive/refs/tags/v1.7.18.tar.gz
tar -xzf v1.7.18.tar.gz
mv cJSON-1.7.18 cjson
cd ..
```

---

## 1. Phase 1: 基础骨架（Day 1 上午，~3小时）

**目标**: 搭建项目结构，验证 Docker 编译环境，编写 C 测试 harness。

### 1.1 创建目录结构

```bash
mkdir -p cjson_mast/{graph/{nodes,edges},agents,llm/{prompts},models,executor,reporter,templates,tests}
touch cjson_mast/__init__.py
touch cjson_mast/graph/__init__.py
touch cjson_mast/agents/__init__.py
touch cjson_mast/models/__init__.py
touch cjson_mast/executor/__init__.py
touch cjson_mast/reporter/__init__.py
touch cjson_mast/tests/__init__.py
```

### 1.2 编写配置模块

文件: `cjson_mast/config.py`

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class MASTConfig:
    """全局配置"""
    max_rounds: int = 50
    total_budget_per_round: int = 100
    convergence_window: int = 5
    seed_pool_max_size: int = 10000
    docker_image: str = "cjson-test-env"
    use_docker: bool = True
    timeout_seconds: int = 5
    valgrind_timeout: int = 10

@dataclass
class StructureConfig:
    """StructureAgent配置"""
    max_depth: int = 100
    max_properties: int = 5
    max_array_length: int = 10

@dataclass
class BoundaryConfig:
    """BoundaryAgent配置"""
    max_string_length: int = 10000
    max_number_magnitude: float = 1e309

@dataclass
class MutationConfig:
    """MutationAgent配置"""
    mutation_operators: list = None
    def __post_init__(self):
        if self.mutation_operators is None:
            self.mutation_operators = [
                "increase_nesting",
                "change_type",
                "truncate",
                "insert_special_char",
                "corrupt_structure",
                "unicode_escape",
                "number_overflow"
            ]

@dataclass
class LLMConfig:
    """LLM增强模块配置"""
    enabled: bool = True               # 是否启用LLM增强
    api_key: str = ""                  # OpenAI API Key（或环境变量OPENAI_API_KEY）
    model: str = "gpt-4o-mini"         # 模型选择（成本低、速度快）
    base_url: str = "https://api.openai.com/v1"  # API基础URL
    timeout: int = 30                  # LLM调用超时（秒）
    max_tokens: int = 2048             # 最大输出token数
    temperature: float = 0.7           # 输出随机性
    llm_ratio: float = 0.2             # LLM轨道配额比例（20%）
    advisor_interval: int = 5          # Coordinator策略顾问触发间隔（轮）
    max_suggestions: int = 3           # 每轮最多采纳的LLM建议数
```


### 1.3 编写数据模型

文件: `cjson_mast/models/seed.py`

```python
from dataclasses import dataclass, field
from typing import Optional, Set, Dict, Any
import uuid

@dataclass
class Seed:
    """测试种子"""
    raw_input: str
    source: str  # "whitebox" | "greybox"
    agent_type: str
    roundtrip_valid: bool = False
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    parent_seed: Optional[str] = None
    mutation_operator: Optional[str] = None
    coverage_set: Set[int] = field(default_factory=set)
    found_crash: bool = False
    execution_time_ms: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
```

文件: `cjson_mast/models/coverage.py`

```python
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
```

文件: `cjson_mast/models/performance.py`

```python
from dataclasses import dataclass, field

@dataclass
class AgentPerformance:
    agent_id: str
    budget_used: int = 0
    new_paths_found: int = 0
    crashes_found: int = 0
    
    @property
    def efficiency_score(self) -> float:
        if self.budget_used == 0:
            return 1.0
        return self.new_paths_found / self.budget_used
```

### 1.4 编写 C 测试 harness

文件: `cjson_mast/templates/harness.c`

复制 design.md 中的 harness.c 代码。

### 1.5 创建 Dockerfile

文件: `docker/Dockerfile`

```dockerfile
FROM debian:bookworm-slim

RUN apt-get update && apt-get install -y \
    gcc \
    libc-dev \
    valgrind \
    python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

ENV CFLAGS="-fprofile-arcs -ftest-coverage -g -O0"
```

### 1.6 验证 Docker 环境

```bash
docker build -f docker/Dockerfile -t cjson-test-env .
```

**验收标准 Phase 1**:
- [ ] 项目目录结构完整
- [ ] `config.py` 可导入无报错
- [ ] `Seed`, `CoverageMap`, `AgentPerformance` 可实例化
- [ ] `harness.c` 可在 Docker 中编译通过
- [ ] Docker 镜像构建成功

---

## 2. Phase 2: Agent 核心（Day 1 下午 ~ Day 2 上午，~6小时）

**目标**: 实现 4 个 Agent + 种子池。这是系统的核心。

### 2.1 BaseAgent 抽象类

文件: `cjson_mast/agents/base.py`

```python
from abc import ABC, abstractmethod
from typing import List
from ..models.seed import Seed

class BaseAgent(ABC):
    @abstractmethod
    def generate(self, budget: int, **kwargs) -> List[Seed]:
        pass
    
    @abstractmethod
    def get_specialty(self) -> List[str]:
        pass
```

### 2.2 种子池

文件: `cjson_mast/agents/seed_pool.py`

实现 design.md 中定义的 `SeedPool` 类。

**关键点**:
- 必须实现 `select_for_mutation()` 方法（只从 whitebox_seeds 选取）
- 必须实现 `_compute_crash_hash()` 方法
- 必须实现 `_maintain_size()` 方法

### 2.3 CoordinatorAgent

文件: `cjson_mast/agents/coordinator.py`

实现 design.md 中定义的 `CoordinatorAgent` 类。

**关键点**:
- `allocate_budget()` 必须包含 Softmax 分配逻辑
- `should_continue()` 必须实现收敛判断
- `apply_llm_strategy_params()` 必须严格校验LLM参数（范围检查、未知参数过滤）

### 2.4 LLM增强模块（新增）

文件: `cjson_mast/llm/generator.py`

```python
import openai
from typing import Optional

class LLMGenerator:
    """统一封装LLM调用"""
    
    def __init__(self, config: LLMConfig):
        self.config = config
        self.client = openai.OpenAI(
            api_key=config.api_key,
            base_url=config.base_url
        )
    
    def complete(self, prompt: str) -> str:
        """调用LLM生成内容"""
        if not self.config.enabled:
            return ""
        
        try:
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature,
                timeout=self.config.timeout
            )
            return response.choices[0].message.content
        except Exception as e:
            # LLM调用失败时返回空字符串，规则引擎兜底
            print(f"LLM call failed: {e}")
            return ""
```

文件: `cjson_mast/llm/validators.py`

```python
def validate_budget_ratios(ratios: dict) -> dict:
    """验证预算比例参数"""
    if not isinstance(ratios, dict):
        return {}
    clamped = {
        k: max(0.05, min(0.80, float(v)))
        for k, v in ratios.items()
    }
    total = sum(clamped.values())
    return {k: v / total for k, v in clamped.items()} if total > 0 else {}

def validate_depth(depth: int) -> int:
    """验证嵌套深度参数"""
    return max(1, min(200, int(depth)))
```

### 2.5 StructureAgent

文件: `cjson_mast/agents/structure.py`

实现 design.md 中定义的 `StructureAgent` 类。

**关键点**:
- `_generate_nested_json()` 必须支持对象和数组递归
- 产出必须通过 Round-trip 验证
- `_llm_generate()` 必须根据覆盖率缺口调用LLM

### 2.6 BoundaryAgent

文件: `cjson_mast/agents/boundary.py`

实现 design.md 中定义的 `BoundaryAgent` 类。

**关键点**:
- 边界值池必须覆盖字符串和数字的主要边界
- `_embed_in_valid_structure()` 必须将边界值嵌入合法结构
- `_llm_generate()` 必须分析源码发现隐藏阈值

### 2.7 MutationAgent

文件: `cjson_mast/agents/mutation.py`

实现 design.md 中定义的 `MutationAgent` 类。

**关键点**:
- `generate()` 必须从 `seed_pool.whitebox_seeds` 选取原材料
- 规则轨道：至少实现 5 种预定义变异算子
- LLM 轨道：基于崩溃历史调用 LLM 生成针对性变异，产出标记为 `MutationAgent-LLM`
- 变异后的种子 `roundtrip_valid=False`

### 2.7 单元测试

文件: `cjson_mast/tests/test_seed_pool.py`

```python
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
```

文件: `cjson_mast/tests/test_coordinator.py`

```python
def test_budget_allocation_sums_to_total():
    coord = CoordinatorAgent()
    budgets = coord.allocate_budget(100, ["StructureAgent", "BoundaryAgent", "MutationAgent"])
    assert sum(budgets.values()) == 100

def test_budget_prefers_efficient_agent():
    coord = CoordinatorAgent()
    # 模拟 StructureAgent 效率更高
    coord.agent_registry["StructureAgent"] = AgentPerformance(
        agent_id="StructureAgent", budget_used=100, new_paths_found=50
    )
    coord.agent_registry["BoundaryAgent"] = AgentPerformance(
        agent_id="BoundaryAgent", budget_used=100, new_paths_found=10
    )
    coord.agent_registry["MutationAgent"] = AgentPerformance(
        agent_id="MutationAgent", budget_used=100, new_paths_found=20
    )
    
    budgets = coord.allocate_budget(100, ["StructureAgent", "BoundaryAgent", "MutationAgent"])
    assert budgets["StructureAgent"] > budgets["BoundaryAgent"]
```

**验收标准 Phase 2**:
- [ ] 4 个 Agent 均可独立实例化
- [ ] StructureAgent 能生成深度 1-100 的嵌套 JSON（规则轨道）
- [ ] StructureAgent LLM轨道能调用LLM生成高难度JSON
- [ ] BoundaryAgent 能生成字符串和数字边界值（规则轨道）
- [ ] BoundaryAgent LLM轨道能分析源码发现阈值
- [ ] MutationAgent 能从种子池选取并变异（规则轨道）
- [ ] MutationAgent LLM轨道能基于崩溃模式生成变异
- [ ] CoordinatorAgent 预算分配总和严格等于 total_budget
- [ ] CoordinatorAgent 能校验并应用LLM策略参数
- [ ] LLMGenerator 调用失败时返回空字符串（规则引擎兜底）
- [ ] 种子池单元测试全部通过

---

## 3. Phase 3: 执行环境（Day 2 下午，~3小时）

**目标**: 实现 Docker 编译执行 + 覆盖率收集 + Valgrind 检测。

### 3.1 DockerRunner

文件: `cjson_mast/executor/docker_runner.py`

```python
import docker
import tempfile
import os
import subprocess
from typing import Optional

class DockerRunner:
    def __init__(self, image: str = "cjson-test-env"):
        self.image = image
        try:
            self.client = docker.from_env()
        except Exception:
            self.client = None
    
    def compile_and_run(self, harness_code: str, input_data: str, 
                        mode: str = "--execute") -> dict:
        """
        在 Docker 中编译并执行测试。
        
        Returns:
            dict: {
                "compile_ok": bool,
                "compile_stderr": str,
                "returncode": int,
                "stdout": str,
                "stderr": str,
                "crashed": bool,
                "timeout": bool,
                "valgrind_xml": str,
                "gcov_data": str
            }
        """
        if self.client is None:
            return self._local_fallback(harness_code, input_data, mode)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            # 写入文件
            harness_path = os.path.join(tmpdir, "harness.c")
            with open(harness_path, "w") as f:
                f.write(harness_code)
            
            input_path = os.path.join(tmpdir, "input.txt")
            with open(input_path, "w") as f:
                f.write(input_data)
            
            # 编译
            compile_result = self._docker_run(
                ["gcc", "-fprofile-arcs", "-ftest-coverage", "-g", "-O0",
                 "harness.c", "/workspace/cjson/cJSON.c", "-o", "test", "-I/workspace/cjson"],
                tmpdir
            )
            
            if compile_result["returncode"] != 0:
                return {"compile_ok": False, "compile_stderr": compile_result["stderr"]}
            
            # 执行
            exec_result = self._docker_run(["./test", mode, "input.txt"], tmpdir, timeout=5)
            
            # Valgrind
            valgrind_result = self._docker_run(
                ["valgrind", "--xml=yes", "--xml-file=valgrind.xml", "./test", mode, "input.txt"],
                tmpdir, timeout=10
            )
            
            # gcov
            self._docker_run(["gcov", "harness.c"], tmpdir)
            
            # 读取结果
            return self._collect_results(tmpdir, exec_result)
    
    def _docker_run(self, cmd, workdir, timeout=30) -> dict:
        try:
            output = self.client.containers.run(
                self.image,
                command=cmd,
                volumes={workdir: {"bind": "/workspace", "mode": "rw"}},
                working_dir="/workspace",
                remove=True,
                timeout=timeout,
                stdout=True,
                stderr=True
            )
            return {
                "returncode": 0,
                "stdout": output.decode("utf-8", errors="replace"),
                "stderr": "",
                "timeout": False
            }
        except Exception as e:
            return {
                "returncode": -1,
                "stdout": "",
                "stderr": str(e),
                "timeout": "timeout" in str(e).lower()
            }
    
    def _local_fallback(self, harness_code, input_data, mode):
        """本地执行fallback（Docker不可用时）"""
        # 实现本地subprocess执行
        pass
```

### 3.2 覆盖率解析

文件: `cjson_mast/graph/nodes/coverage.py`

```python
import re
import os
from ...models.coverage import CoverageMap, FunctionCoverage

def parse_gcov_file(gcov_path: str) -> tuple:
    """解析单个 .gcov 文件"""
    covered_lines = set()
    total_lines = 0
    
    with open(gcov_path) as f:
        for line in f:
            match = re.match(r'^\s*([0-9#]+):\s*(\d+):', line)
            if match:
                count_str, line_no = match.groups()
                total_lines += 1
                if count_str.strip() not in ('#####', '====='):
                    covered_lines.add(int(line_no))
    
    return covered_lines, total_lines

def collect_coverage(gcda_dir: str, source_files: list) -> CoverageMap:
    """收集所有源文件的覆盖率"""
    coverage_map = CoverageMap()
    
    for source_file in source_files:
        gcov_file = os.path.join(gcda_dir, f"{os.path.basename(source_file)}.gcov")
        if not os.path.exists(gcov_file):
            continue
        
        covered_lines, total_lines = parse_gcov_file(gcov_file)
        func_name = os.path.basename(source_file).replace('.c', '')
        coverage_map.update(func_name, covered_lines, total_lines)
    
    return coverage_map
```

### 3.3 Valgrind 解析

文件: `cjson_mast/graph/nodes/valgrind.py`

```python
import xml.etree.ElementTree as ET

def parse_valgrind_xml(xml_path: str) -> dict:
    """解析 Valgrind XML 输出"""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    
    result = {
        "definitely_lost": 0,
        "indirectly_lost": 0,
        "possibly_lost": 0,
        "invalid_reads": 0,
        "invalid_writes": 0,
        "errors": [],
        "ok": True
    }
    
    for error in root.findall("./error"):
        kind = error.find("kind")
        if kind is None:
            continue
        
        kind_text = kind.text
        
        if "Leak" in kind_text:
            leaked = error.find("xwhat/leakedbytes")
            bytes_val = int(leaked.text) if leaked is not None else 0
            if "DefinitelyLost" in kind_text:
                result["definitely_lost"] += bytes_val
            elif "IndirectlyLost" in kind_text:
                result["indirectly_lost"] += bytes_val
            elif "PossiblyLost" in kind_text:
                result["possibly_lost"] += bytes_val
        elif "InvalidRead" in kind_text:
            result["invalid_reads"] += 1
        elif "InvalidWrite" in kind_text:
            result["invalid_writes"] += 1
        
        result["errors"].append({
            "kind": kind_text,
            "summary": error.find("xwhat/text").text if error.find("xwhat/text") is not None else ""
        })
    
    result["ok"] = (
        result["definitely_lost"] == 0 and
        result["invalid_reads"] == 0 and
        result["invalid_writes"] == 0
    )
    
    return result
```

**验收标准 Phase 3**:
- [ ] DockerRunner 能编译 harness.c + cJSON.c
- [ ] 能执行测试并捕获 stdout/stderr
- [ ] 能运行 Valgrind 并输出 XML
- [ ] 能解析 gcov 输出并生成 CoverageMap
- [ ] 能解析 Valgrind XML 并检测泄漏
- [ ] 本地 fallback 可用（当 Docker 不可用时）

---

## 4. Phase 4: LangGraph 编排（Day 2 下午 ~ Day 3 上午，~5小时）

**目标**: 用 LangGraph 将所有组件编排成可运行的状态机。

### 4.1 State 定义

文件: `cjson_mast/graph/state.py`

```python
from typing import TypedDict, List, Dict, Set, Optional

class MASTState(TypedDict):
    current_round: int
    max_rounds: int
    total_budget_per_round: int
    agent_budgets: Dict[str, int]
    seed_pool: list  # Seed 的 dict 表示
    test_results: list
    crash_reports: list
    coverage_map: dict
    coverage_trend: list
    agent_scores: dict
    results_json: str
    report_html: str
    execution_time_total: float
    start_time: str
```

### 4.2 各 Node 实现

文件: `cjson_mast/graph/nodes/dispatch.py`

```python
from ...agents.coordinator import CoordinatorAgent
from ..state import MASTState

def coordinator_dispatch(state: MASTState) -> MASTState:
    """CoordinatorAgent 分配预算"""
    coord = CoordinatorAgent()
    # 恢复覆盖率地图
    coord.coverage_map = state["coverage_map"]
    coord.agent_registry = state["agent_scores"]
    
    budgets = coord.allocate_budget(
        state["total_budget_per_round"],
        ["StructureAgent", "BoundaryAgent", "MutationAgent"]
    )
    
    state["agent_budgets"] = budgets
    state["current_round"] += 1
    return state
```

文件: `cjson_mast/graph/nodes/generate.py`

```python
from ...agents.structure import StructureAgent
from ...agents.boundary import BoundaryAgent
from ...agents.mutation import MutationAgent
from ...agents.seed_pool import SeedPool
from ..state import MASTState

def generate_node(state: MASTState) -> MASTState:
    """所有 Agent 生成种子"""
    budgets = state["agent_budgets"]
    seed_pool = SeedPool()
    seed_pool.__dict__ = state["seed_pool"]
    
    # 白盒引擎组
    if budgets.get("StructureAgent", 0) > 0:
        agent = StructureAgent()
        seeds = agent.generate(budgets["StructureAgent"])
        for s in seeds:
            seed_pool.add(s)
    
    if budgets.get("BoundaryAgent", 0) > 0:
        agent = BoundaryAgent()
        seeds = agent.generate(budgets["BoundaryAgent"])
        for s in seeds:
            seed_pool.add(s)
    
    # 灰盒引擎
    if budgets.get("MutationAgent", 0) > 0:
        agent = MutationAgent()
        seeds = agent.generate(budgets["MutationAgent"], seed_pool)
        for s in seeds:
            seed_pool.add(s)
    
    state["seed_pool"] = seed_pool.__dict__
    return state
```

文件: `cjson_mast/graph/nodes/execute.py`

```python
from ...executor.docker_runner import DockerRunner
from ..state import MASTState

def execute_tests(state: MASTState) -> MASTState:
    """执行所有种子"""
    runner = DockerRunner()
    seed_pool = state["seed_pool"]
    
    # 读取 harness 模板
    with open("cjson_mast/templates/harness.c") as f:
        harness_code = f.read()
    
    results = []
    for seed_dict in seed_pool.get("whitebox_seeds", []) + seed_pool.get("greybox_seeds", []):
        result = runner.compile_and_run(harness_code, seed_dict["raw_input"])
        results.append({
            "seed_id": seed_dict["id"],
            **result
        })
    
    state["test_results"] = results
    return state
```

文件: `cjson_mast/graph/nodes/analyze.py`

```python
from ...agents.coordinator import CoordinatorAgent
from ..state import MASTState

def analyze_results(state: MASTState) -> MASTState:
    """分析结果，更新 Agent 绩效和崩溃报告"""
    results = state["test_results"]
    
    # 统计
    new_paths = 0  # TODO: 从覆盖率对比计算
    crashes = [r for r in results if r.get("crashed")]
    
    # 更新 Agent 绩效
    for agent_type in ["StructureAgent", "BoundaryAgent", "MutationAgent"]:
        # TODO: 按 agent_type 统计
        pass
    
    state["crash_reports"] = crashes
    return state
```

文件: `cjson_mast/graph/nodes/report.py`

```python
from ..state import MASTState

def generate_report(state: MASTState) -> MASTState:
    """生成 JSON + HTML 报告"""
    # TODO: 调用 reporter 模块
    return state
```

### 4.3 Graph 组装

文件: `cjson_mast/graph/builder.py`

```python
from langgraph.graph import StateGraph, END
from .state import MASTState
from .nodes.dispatch import coordinator_dispatch
from .nodes.generate import generate_node
from .nodes.execute import execute_tests
from .nodes.coverage import collect_coverage
from .nodes.valgrind import parse_valgrind_xml
from .nodes.analyze import analyze_results
from .nodes.report import generate_report
from .edges.routers import should_continue_router

def build_test_graph() -> StateGraph:
    """构建测试状态机"""
    builder = StateGraph(MASTState)
    
    # 添加节点
    builder.add_node("dispatch", coordinator_dispatch)
    builder.add_node("generate", generate_node)
    builder.add_node("execute", execute_tests)
    builder.add_node("analyze", analyze_results)
    builder.add_node("report", generate_report)
    
    # 设置入口
    builder.set_entry_point("dispatch")
    
    # 添加边
    builder.add_edge("dispatch", "generate")
    builder.add_edge("generate", "execute")
    builder.add_edge("execute", "analyze")
    
    # 条件边
    builder.add_conditional_edges(
        "analyze",
        should_continue_router,
        {
            "dispatch": "dispatch",
            "report": "report"
        }
    )
    
    builder.add_edge("report", END)
    
    return builder.compile()
```

文件: `cjson_mast/graph/edges/routers.py`

```python
from ..state import MASTState

def should_continue_router(state: MASTState) -> str:
    """判断继续迭代还是输出报告"""
    if state["current_round"] >= state["max_rounds"]:
        return "report"
    
    # 检查最近 5 轮是否有进展
    last_n = state["test_results"][-5:]
    has_new_coverage = any(r.get("new_paths_found", 0) > 0 for r in last_n)
    has_new_crash = any(r.get("new_crash_found", False) for r in last_n)
    
    if not has_new_coverage and not has_new_crash:
        return "report"
    
    return "dispatch"
```

### 4.4 CLI 入口

文件: `cjson_mast/cli.py`

```python
#!/usr/bin/env python3
import argparse
import json
import time
from datetime import datetime
from .graph.builder import build_test_graph
from .config import MASTConfig

def main():
    parser = argparse.ArgumentParser(description="CJSON-MAST Testing Agent")
    parser.add_argument("--rounds", type=int, default=50, help="最大迭代轮次")
    parser.add_argument("--budget", type=int, default=100, help="每轮预算")
    parser.add_argument("--output", type=str, default="./output", help="输出目录")
    args = parser.parse_args()
    
    # 初始状态
    initial_state = {
        "current_round": 0,
        "max_rounds": args.rounds,
        "total_budget_per_round": args.budget,
        "agent_budgets": {},
        "seed_pool": {"whitebox_seeds": [], "greybox_seeds": [], "crashes": {}},
        "test_results": [],
        "crash_reports": [],
        "coverage_map": {},
        "coverage_trend": [],
        "agent_scores": {},
        "results_json": "",
        "report_html": "",
        "execution_time_total": 0,
        "start_time": datetime.now().isoformat()
    }
    
    # 运行
    graph = build_test_graph()
    start = time.time()
    final_state = graph.invoke(initial_state)
    elapsed = time.time() - start
    
    final_state["execution_time_total"] = elapsed
    
    # 输出
    import os
    os.makedirs(args.output, exist_ok=True)
    
    with open(os.path.join(args.output, "results.json"), "w") as f:
        json.dump(final_state["results_json"], f, indent=2)
    
    with open(os.path.join(args.output, "report.html"), "w") as f:
        f.write(final_state["report_html"])
    
    print(f"Done! Results saved to {args.output}")
    print(f"Total time: {elapsed:.1f}s")
    print(f"Rounds: {final_state['current_round']}")

if __name__ == "__main__":
    main()
```

**验收标准 Phase 4**:
- [ ] `build_test_graph()` 返回可编译的 StateGraph
- [ ] Graph 能完成至少 1 轮迭代（dispatch → generate → execute → analyze）
- [ ] 条件边能正确判断收敛
- [ ] CLI 能运行并输出结果

---

## 5. Phase 5: 报告系统（Day 3 下午，~3小时）

**目标**: 生成 JSON 数据 + HTML 可视化报告。

### 5.1 JSON 报告生成器

文件: `cjson_mast/reporter/json_reporter.py`

```python
import json
from typing import Any

def generate_json_report(state: dict) -> str:
    """生成 results.json"""
    report = {
        "meta": {
            "start_time": state.get("start_time", ""),
            "end_time": state.get("end_time", ""),
            "total_duration_seconds": state.get("execution_time_total", 0),
            "total_rounds": state.get("current_round", 0),
        },
        "summary": {
            "passed": len([r for r in state.get("test_results", []) if not r.get("crashed")]),
            "crashes": len(state.get("crash_reports", [])),
            "unique_crashes": len(state.get("crash_reports", [])),
        },
        "coverage": {
            "final": state.get("coverage_map", {}),
            "trend": state.get("coverage_trend", [])
        },
        "agent_performance": state.get("agent_scores", {}),
        "crashes": state.get("crash_reports", []),
        "seed_pool_stats": {
            "whitebox_seeds": len(state.get("seed_pool", {}).get("whitebox_seeds", [])),
            "greybox_seeds": len(state.get("seed_pool", {}).get("greybox_seeds", [])),
            "unique_crashes": len(state.get("seed_pool", {}).get("crashes", {}))
        }
    }
    return json.dumps(report, indent=2, default=str)
```

### 5.2 HTML 报告生成器

文件: `cjson_mast/reporter/html_reporter.py`

```python
import jinja2
import matplotlib.pyplot as plt
import io
import base64
from typing import Any

def generate_html_report(state: dict) -> str:
    """生成 report.html"""
    # 1. 生成覆盖率趋势图
    coverage_trend = state.get("coverage_trend", [])
    if coverage_trend:
        fig, ax = plt.subplots(figsize=(10, 6))
        for func_name in coverage_trend[0].keys():
            if func_name == "round":
                continue
            rounds = [t["round"] for t in coverage_trend]
            rates = [t.get(func_name, 0) for t in coverage_trend]
            ax.plot(rounds, rates, label=func_name, marker="o")
        ax.set_xlabel("Round")
        ax.set_ylabel("Coverage Rate")
        ax.set_title("Coverage Trend")
        ax.legend()
        ax.grid(True)
        
        buf = io.BytesIO()
        plt.savefig(buf, format="png")
        buf.seek(0)
        coverage_img = base64.b64encode(buf.read()).decode()
        plt.close()
    else:
        coverage_img = ""
    
    # 2. 渲染模板
    template_str = """
    <!DOCTYPE html>
    <html>
    <head><title>CJSON-MAST Report</title></head>
    <body>
        <h1>CJSON-MAST Test Report</h1>
        <p>Total Rounds: {{ meta.total_rounds }}</p>
        <p>Duration: {{ meta.total_duration_seconds }}s</p>
        
        <h2>Coverage Trend</h2>
        {% if coverage_img %}
        <img src="data:image/png;base64,{{ coverage_img }}" />
        {% endif %}
        
        <h2>Agent Performance</h2>
        <table border="1">
            <tr><th>Agent</th><th>Budget</th><th>New Paths</th><th>Efficiency</th></tr>
            {% for name, perf in agent_performance.items() %}
            <tr>
                <td>{{ name }}</td>
                <td>{{ perf.budget_used }}</td>
                <td>{{ perf.new_paths_found }}</td>
                <td>{{ "%.3f" | format(perf.efficiency_score) }}</td>
            </tr>
            {% endfor %}
        </table>
        
        <h2>Crashes</h2>
        {% for crash in crashes %}
        <div style="border: 1px solid red; margin: 10px; padding: 10px;">
            <strong>{{ crash.id }}</strong> - {{ crash.type }}<br>
            Found by: {{ crash.found_by }}<br>
            Input: <code>{{ crash.input[:100] }}</code>
        </div>
        {% endfor %}
    </body>
    </html>
    """
    
    template = jinja2.Template(template_str)
    return template.render(
        meta=report["meta"],
        agent_performance=report["agent_performance"],
        crashes=report["crashes"],
        coverage_img=coverage_img
    )
```

**验收标准 Phase 5**:
- [ ] `generate_json_report()` 输出合法 JSON
- [ ] `generate_html_report()` 输出可浏览器打开的 HTML
- [ ] HTML 包含覆盖率趋势图（matplotlib 生成）
- [ ] HTML 包含 Agent 绩效对比表
- [ ] HTML 包含崩溃列表

---

## 6. Phase 6: 集成测试与验证（Day 3 下午 ~ Day 4，~6小时）

**目标**: 端到端验证，修复 bug，准备实验报告材料。

### 6.1 端到端测试

```bash
# 运行完整流程
python -m cjson_mast --rounds 10 --budget 20 --output ./test_output

# 验证输出
ls test_output/results.json
ls test_output/report.html
```

### 6.2 预期验证结果

| 检查项 | 预期结果 |
|--------|---------|
| 总轮次 | 10 轮完成 |
| 总用例 | 200 个 |
| 覆盖率提升 | 从 ~15% 提升到 ~50%+ |
| 崩溃发现 | 如被测程序存在缺陷则予以发现；如未发现新缺陷，覆盖率应有可见提升 |
| HTML 报告 | 可浏览器打开，含图表 |

### 6.3 单元测试清单

```bash
# 运行所有测试
pytest cjson_mast/tests/ -v

# 预期全部通过
```

**验收标准 Phase 6**:
- [ ] 端到端运行 10 轮无报错
- [ ] 覆盖率有可见提升
- [ ] 至少发现 1 个崩溃或内存问题
- [ ] HTML 报告可正常打开
- [ ] 所有单元测试通过

---

## 7. 最终验收标准

### 7.1 功能验收

| 验收项 | 标准 | 验证方法 |
|--------|------|---------|
| 自动生成测试用例 | Agent 能自主生成 JSON 输入，无需人工预设 | 运行后检查 seed_pool |
| 自动执行 | Docker 中自动编译执行 | 检查 test_results |
| 自动记录 | 输出 JSON + HTML 报告 | 检查 output/ 目录 |
| 多 Agent 协作 | 3 个 Agent 均参与生成 | 检查 agent_performance |
| 预算竞争 | Coordinator 动态分配预算 | 检查 agent_budgets 变化 |
| 覆盖率反馈 | 收集并更新覆盖率地图 | 检查 coverage_trend |
| LLM增强 | LLM轨道产出数据和参数 | 检查 seed_pool 中 agent_type 含 "-LLM" 的种子 |
| LLM兜底 | LLM调用失败时规则引擎接管 | 断开网络运行，验证系统不崩溃 |
| 崩溃检测 | 检测 SIGSEGV/SIGABRT | 检查 crash_reports |
| 内存检测 | Valgrind 检测泄漏 | 检查 valgrind 结果 |

### 7.2 实验报告材料

实施完成后，以下材料可用于撰写实验报告：

1. **系统架构图**: `design.md` 中的架构图
2. **代码截图**: 关键模块（Coordinator、Agent）的代码
3. **覆盖率曲线**: `report.html` 中的趋势图截图
4. **崩溃列表**: `results.json` 中的 crash 数据
5. **Agent 绩效对比**: HTML 报告中的表格截图
6. **执行日志**: CLI 输出或日志文件

### 7.3 提交清单

```
cjson_mast/                    # 源代码
├── 所有 Python 文件
├── templates/harness.c
├── docker/Dockerfile
└── tests/

output/                        # 测试结果（运行后生成）
├── results.json
└── report.html

docs/                          # 文档
├── design.md                  # 本设计文档
└── plan.md                    # 本实施计划

实验报告.pdf                    # 课程实验报告（需包含外部框架/工具参考声明）
```

---

## 8. 时间线汇总

| 阶段 | 内容 | 预计时间 |
|------|------|---------|
| Phase 1 | 基础骨架 + Docker + LLM配置 | Day 1 上午 |
| Phase 2 | Agent 核心 + LLM模块 + 种子池 | Day 1 下午 ~ Day 2 上午 |
| Phase 3 | 执行环境 | Day 2 下午 |
| Phase 4 | LangGraph 编排 | Day 2 下午 ~ Day 3 上午 |
| Phase 5 | 报告系统 | Day 3 下午 |
| Phase 6 | 集成测试（含LLM兜底测试） | Day 3 下午 ~ Day 4 |

---

*本计划基于 `design.md` 中确认的所有设计决策，实施时必须严格对照设计文档，不依赖对话记忆。*
