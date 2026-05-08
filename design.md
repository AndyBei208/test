# CJSON-MAST 设计文档

## Multi-Agent System for Automated cJSON Testing

**版本**: 1.0  
**日期**: 2026-05-08  
**状态**: 已确认（基于多轮对话最终架构）  
**被测对象**: cJSON (DaveGamble/cJSON)  
**实现语言**: Python 3.10+  
**编排框架**: LangGraph  

---

## 1. 设计决策清单（Decision Log）

以下决策均通过多轮对话确认，是本系统的唯一真实来源（Source of Truth）。

| 决策项 | 最终选择 | 否决选项 | 决策依据 |
|--------|---------|---------|---------|
| 被测对象 | **cJSON** (~1000行C) | tinyexpr, tomlc99, miniz, yyjson, stb_image | 功能边界清晰、构建简单、内存安全问题丰富、有已知CVE |
| 智能体语言 | **Python 3.10+** | Java | 实验开放性、Fuzzing生态丰富 |
| 编排框架 | **LangGraph** | 无编排（纯脚本） | 状态机流转清晰、适合迭代执行、报告可画架构图 |
| 架构模式 | **Multi-Agent 双引擎** | 单Agent、纯LLM驱动 | 双引擎协作是核心创新点 |
| 白盒引擎 | **StructureAgent + BoundaryAgent** | - | 结构生成+边界值生成 |
| 灰盒引擎 | **MutationAgent** | - | 基于合法种子做结构化变异 |
| Gherkin | **❌ 去掉** | ✅ 保留 | 与"自动生成"核心要求冲突，增加开发负担 |
| 报告格式 | **JSON + HTML** | JUnit XML | JSON灵活、HTML可视化效果好、实现简单 |
| LLM角色 | **协作者模式** | 不使用、Planner+CodeGen | 核心自行实现，LLM产出数据和参数，不出"怎么做"的代码 |
| 执行环境 | **Docker** | 本地直接执行 | 隔离安全、环境一致 |
| 内存检测 | **Valgrind** | AddressSanitor (ASan) | Valgrind输出结构化XML，易解析 |
| 覆盖率工具 | **gcov** | LLVM coverage | gcc原生支持，零配置 |
| C测试harness | **学生自行编写模板** | LLM生成 | 核心功能自行实现 |

---

## 2. 系统概述

CJSON-MAST 是一个针对 cJSON 库的自动化测试智能体系统，采用 **Multi-Agent 双引擎协作架构**。

### 2.1 核心思想

系统包含 **1个调度器 + 2个引擎组 + 1个共享种子池**，每个 Agent 内部采用**双轨制**：

- **白盒引擎组**（WhiteBox Engine）：生成**高质量、合法**的 JSON 输入，通过 Round-trip 验证后进入种子池
- **灰盒引擎**（GreyBox Engine）：从种子池消费合法种子，做**结构化变异**，生成畸形/边界输入探索深层缺陷
- **CoordinatorAgent**：根据实时覆盖率地图动态分配测试预算，采用**预算竞争机制**——效率高的引擎获得更多配额

**关键设计：LLM 作为"协作者"而非"顾问"**

每个 Agent 内部有两条轨道：
- **规则轨道（80% 配额）**：快速、确定、批量生成，由纯 Python 代码实现
- **LLM 轨道（20% 配额）**：推理、精准、突破，由 LLM 直接产出**数据**（JSON 字符串、边界值、变异参数），不产出"建议"

> LLM 只出"是什么"（JSON 字符串、阈值列表、预算比例），不出"怎么做"（生成算法、变异逻辑、调度代码）。"怎么做"全部由学生自行实现。

### 2.2 与工业工具的差异化

| 工具 | 生成策略 | 本系统差异 |
|------|---------|-----------|
| AFL | 字节级变异 | 本系统采用**JSON结构感知变异**（理解key-value、嵌套、类型） |
| libFuzzer | 覆盖导向 | 本系统增加**多引擎竞争调度**和**预算分配算法** |
| 传统单元测试 | 人工写用例 | 本系统**完全自主生成**，无人工预设场景 |

---

## 3. 系统架构

### 3.1 整体架构图

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         CJSON-MAST 系统架构                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │                     CoordinatorAgent (调度器)                        │   │
│   │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────────┐ │   │
│   │  │ CoverageMap │  │ BudgetPool  │  │ AgentPerformanceRegistry    │ │   │
│   │  │ (覆盖率地图) │  │ (预算池)    │  │ (Agent绩效登记簿)            │ │   │
│   │  └─────────────┘  └─────────────┘  └─────────────────────────────┘ │   │
│   └──────────────────────────┬──────────────────────────────────────────┘   │
│                              │                                               │
│              ┌───────────────┴───────────────┐                              │
│              │                               │                              │
│              ▼                               ▼                              │
│   ┌─────────────────────┐         ┌─────────────────────┐                   │
│   │   白盒引擎组         │         │   灰盒引擎           │                   │
│   │   (WhiteBox)        │         │   (GreyBox)          │                   │
│   │                      │         │                      │                   │
│   │  ┌──────────────┐   │         │  ┌──────────────┐    │                   │
│   │  │StructureAgent│   │         │  │MutationAgent │    │                   │
│   │  │ 结构生成专家 │   │         │  │ 变异专家     │    │                   │
│   │  └──────────────┘   │         │  └──────────────┘    │                   │
│   │  ┌──────────────┐   │         │                      │                   │
│   │  │BoundaryAgent │   │         │  输入: whitebox_seeds│                   │
│   │  │ 边界生成专家 │   │         │  策略: 结构变异      │                   │
│   │  └──────────────┘   │         │  产出: 畸形JSON      │                   │
│   │                      │         │                      │                   │
│   │  产出: 合法JSON种子  │         │                      │                   │
│   │  验证: Round-trip通过│         │                      │                   │
│   └──────────┬──────────┘         └──────────┬──────────┘                   │
│              │                               │                              │
│              └───────────────┬───────────────┘                              │
│                              │                                               │
│                              ▼                                               │
│                    ┌─────────────────┐                                      │
│                    │   Shared Seed   │                                      │
│                    │      Pool       │                                      │
│                    │  (共享种子池)    │                                      │
│                    │                  │                                      │
│                    │  whitebox_seeds │ ← 合法种子（Round-trip验证通过）     │
│                    │  greybox_seeds  │ ← 变异种子（可能不合法）             │
│                    │  crashes        │ ← 触发崩溃的种子                     │
│                    └────────┬────────┘                                      │
│                             │                                               │
│                             ▼                                               │
│                    ┌─────────────────┐                                      │
│                    │   执行与验证层   │                                      │
│                    │  (Docker环境)   │                                      │
│                    │                  │                                      │
│                    │  1. gcc编译      │                                      │
│                    │  2. 运行测试     │                                      │
│                    │  3. gcov收集     │                                      │
│                    │  4. valgrind检测 │                                      │
│                    └────────┬────────┘                                      │
│                             │                                               │
│                             ▼                                               │
│                    ┌─────────────────┐                                      │
│                    │   分析层         │                                      │
│                    │                  │                                      │
│                    │  - 崩溃检测      │                                      │
│                    │  - Round-trip验证│                                      │
│                    │  - 覆盖率更新    │                                      │
│                    │  - Agent绩效更新 │                                      │
│                    └────────┬────────┘                                      │
│                             │                                               │
│                             ▼                                               │
│                    ┌─────────────────┐                                      │
│                    │   报告层         │                                      │
│                    │  (JSON + HTML)  │                                      │
│                    └─────────────────┘                                      │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 LangGraph 状态机

```
                    ┌─────────────────────────┐
                    │    CoordinatorAgent     │
                    │    (分配预算 + 调度)     │
                    └───────────┬─────────────┘
                                │
              ┌─────────────────┼─────────────────┐
              │                 │                 │
              ▼                 ▼                 ▼
    ┌─────────────────┐ ┌─────────────┐ ┌─────────────────┐
    │ StructureAgent  │ │BoundaryAgent│ │  MutationAgent  │
    │  生成嵌套结构    │ │ 生成边界值  │ │  变异已有种子   │
    └────────┬────────┘ └──────┬──────┘ └────────┬────────┘
             │                 │                 │
             └─────────────────┼─────────────────┘
                               │
                               ▼
                    ┌─────────────────────────┐
                    │    Docker 执行环境       │
                    │  (编译 + 运行 + Valgrind)│
                    └───────────┬─────────────┘
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
           ┌─────────────┐          ┌─────────────┐
           │ gcov 覆盖率  │          │ 崩溃/泄漏检测 │
           └──────┬──────┘          └──────┬──────┘
                  │                        │
                  └──────────┬─────────────┘
                             ▼
                    ┌─────────────────────────┐
                    │    更新 Agent 绩效       │
                    │  (效率分 + 覆盖率地图)    │
                    └───────────┬─────────────┘
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
              继续迭代?                  输出报告
           (覆盖率未饱和)              (JSON + HTML)
```

---

## 4. 核心概念定义

### 4.1 种子（Seed）

种子是 Fuzzing 测试中的基本单位，代表一个**测试用例**。但在本系统中，种子不是随意生成的，而是经过筛选保留在种子池中的、**已经被证明有价值**的测试输入。

```python
@dataclass
class Seed:
    """测试种子"""
    id: str                      # 唯一标识（UUID或序号）
    raw_input: str               # JSON输入字符串（如 '{"a":1}'）
    source: str                  # 来源: "whitebox" | "greybox"
    agent_type: str              # "StructureAgent" | "StructureAgent-LLM" | "BoundaryAgent" | "BoundaryAgent-LLM" | "MutationAgent" | "MutationAgent-LLM"
    roundtrip_valid: bool        # 是否通过Round-trip验证
    parent_seed: Optional[str]   # 父种子ID（变异时记录）
    mutation_operator: Optional[str]  # 变异算子名称
    coverage_set: Set[int]       # 该种子触发的代码行号集合
    found_crash: bool            # 是否触发崩溃
    execution_time_ms: int       # 执行耗时（毫秒）
```

**好种子 vs 坏种子示例**（以cJSON的 `cJSON_Parse()` 为例）：

| 用例 | 内容 | cJSON解析结果 | 走了哪些代码 | 是否好种子 |
|-----|------|-------------|------------|----------|
| A | `}{{"a":1}` | 第1个字符解析失败 | 只走错误处理分支 | ❌ |
| B | `{"name":"test","age":25}` | 成功解析为对象 | 对象解析、字符串解析、数字解析、键值对插入 | ✅ |

用例B是好种子——它让cJSON执行了很多代码。如果在这个种子上做变异（如把 `25` 改成 `null`，或增加嵌套），新生成的用例很可能走到更深或不同的代码路径。

### 4.2 覆盖率地图（Coverage Map）

覆盖率地图记录 cJSON 源码中**每个函数**的覆盖状态，不是简单的"覆盖/未覆盖"，而是"该函数中哪些分支被覆盖了"。

```python
@dataclass
class CoverageMap:
    """覆盖率地图"""
    function_coverage: Dict[str, FunctionCoverage]  # key: 函数名
    
    def find_low_coverage(self) -> List[str]:
        """找出覆盖率低于阈值的函数"""
        return [
            name for name, cov in self.function_coverage.items()
            if cov.coverage_rate < 0.6
        ]
    
    def update(self, function_name: str, covered_lines: Set[int]):
        """更新某个函数的覆盖率"""
        ...

@dataclass
class FunctionCoverage:
    """单个函数的覆盖率状态"""
    total_lines: int             # 总行数
    covered_lines: Set[int]      # 已覆盖行号
    coverage_rate: float         # 覆盖率（0.0 ~ 1.0）
```

### 4.3 Agent 绩效（Agent Performance）

```python
@dataclass
class AgentPerformance:
    """Agent历史绩效"""
    agent_id: str                # Agent标识
    budget_used: int             # 历史消耗的总配额
    new_paths_found: int         # 历史发现的新代码路径数
    crashes_found: int           # 历史发现的崩溃数
    efficiency_score: float      # 效率分 = new_paths_found / budget_used
```

---

## 5. Agent 详细设计

### 5.1 CoordinatorAgent（调度器）

**职责**：不亲自生成测试用例，而是**动态分配测试预算**。根据全局覆盖率状态决定"现在该派谁上场"。

**双轨制设计**：

```
CoordinatorAgent
├── 规则轨道（每轮执行）
│   └── Softmax预算竞争算法（学生自行实现）
└── LLM轨道（每N轮触发）
    └── LLM输出策略参数，代码验证并应用参数
```

> **关键原则**：LLM只出"是什么"（预算比例、深度范围等参数），不出"怎么做"（预算分配算法本身）。Softmax预算竞争算法始终由学生代码实现。

**核心算法：预算竞争分配（规则轨道，始终执行）**

```python
class CoordinatorAgent:
    """调度器Agent - 全局协调与预算分配"""
    
    def __init__(self, config: CoordinatorConfig):
        self.coverage_map: CoverageMap = CoverageMap()
        self.agent_registry: Dict[str, AgentPerformance] = {}
        self.convergence_window: int = 5  # 收敛判断窗口轮数
    
    def allocate_budget(
        self, 
        total_budget: int,
        agent_types: List[str]
    ) -> Dict[str, int]:
        """
        预算竞争分配算法。
        
        步骤:
        1. 计算每个Agent的基础效率分
        2. 分析覆盖率地图，找出低覆盖区域
        3. 对专攻低覆盖区域的Agent给予缺口加权
        4. Softmax分配预算
        
        Args:
            total_budget: 本轮总配额（如100个用例）
            agent_types: 参与竞争的Agent类型列表
            
        Returns:
            Dict[agent_type, budget] - 各Agent分配的配额
        """
        # Step 1: 基础效率分
        scores = {}
        for agent_id in agent_types:
            perf = self.agent_registry.get(agent_id)
            if perf is None or perf.budget_used == 0:
                scores[agent_id] = 1.0  # 新Agent给保底分
            else:
                scores[agent_id] = perf.new_paths_found / perf.budget_used
        
        # Step 2 & 3: 覆盖率缺口加权
        low_coverage_funcs = self.coverage_map.find_low_coverage()
        specialties = {
            "StructureAgent": ["parse_object", "parse_array"],
            "BoundaryAgent": ["parse_string", "parse_number"],
            "MutationAgent": ["all"]
        }
        
        for agent_id in agent_types:
            specialty_funcs = specialties.get(agent_id, ["all"])
            if "all" in specialty_funcs:
                uncovered = sum(
                    1 - self.coverage_map.function_coverage[f].coverage_rate
                    for f in low_coverage_funcs
                )
            else:
                uncovered = sum(
                    1 - self.coverage_map.function_coverage[f].coverage_rate
                    for f in low_coverage_funcs
                    if f in specialty_funcs
                )
            bonus = 1 + uncovered * 0.5  # 缺口越大，加分越多
            scores[agent_id] *= bonus
        
        # Step 4: Softmax分配
        total_score = sum(math.exp(s) for s in scores.values())
        budgets = {
            agent_id: int(total_budget * math.exp(score) / total_score)
            for agent_id, score in scores.items()
        }
        
        # 确保总和等于total_budget（处理舍入误差）
        diff = total_budget - sum(budgets.values())
        if diff > 0:
            max_agent = max(scores, key=scores.get)
            budgets[max_agent] += diff
        
        return budgets
    
    def should_continue(self, state: "MASTState") -> bool:
        """
        判断是否应继续迭代。
        
        停止条件（满足任一即停止）:
        1. 达到最大轮次
        2. 连续N轮没有发现新覆盖率，且没有新崩溃
        """
        if state["current_round"] >= state["max_rounds"]:
            return False
        
        last_n = state["test_results"][-self.convergence_window:]
        has_new_coverage = any(r["new_paths_found"] > 0 for r in last_n)
        has_new_crash = any(r["new_crash_found"] for r in last_n)
        
        return has_new_coverage or has_new_crash
    
    def update_agent_performance(
        self, 
        agent_id: str, 
        budget_used: int,
        new_paths: int,
        crashes: int
    ):
        """更新Agent绩效记录"""
        perf = self.agent_registry.get(agent_id)
        if perf is None:
            perf = AgentPerformance(agent_id=agent_id)
            self.agent_registry[agent_id] = perf
        
        perf.budget_used += budget_used
        perf.new_paths_found += new_paths
        perf.crashes_found += crashes
    
    def apply_llm_strategy_params(self, llm_params: dict) -> dict:
        """
        LLM轨道：应用LLM生成的策略参数。
        
        LLM只输出参数，不输出算法。本方法验证参数合法性后应用到配置中。
        
        Args:
            llm_params: LLM生成的策略参数JSON，如：
                {
                    "budget_ratios": {
                        "StructureAgent": 0.20,
                        "BoundaryAgent": 0.65,
                        "MutationAgent": 0.15
                    },
                    "structure_max_depth": 60,
                    "structure_focus": "wide_object",
                    "boundary_focus": ["unicode_surrogate", "long_string"],
                    "mutation_new_operators": ["string_truncation"]
                }
        
        Returns:
            验证后的参数（非法参数被过滤）
        """
        validated = {}
        
        # 验证预算比例
        if "budget_ratios" in llm_params:
            ratios = llm_params["budget_ratios"]
            if isinstance(ratios, dict):
                # 确保每个比例在 [0.05, 0.80] 之间
                clamped = {
                    k: max(0.05, min(0.80, float(v)))
                    for k, v in ratios.items()
                }
                # 归一化到总和为1.0
                total = sum(clamped.values())
                if total > 0:
                    validated["budget_ratios"] = {
                        k: v / total for k, v in clamped.items()
                    }
        
        # 验证结构深度
        if "structure_max_depth" in llm_params:
            depth = int(llm_params["structure_max_depth"])
            if 1 <= depth <= 200:
                validated["structure_max_depth"] = depth
        
        # 验证边界焦点
        if "boundary_focus" in llm_params:
            focus = llm_params["boundary_focus"]
            if isinstance(focus, list) and len(focus) <= 5:
                validated["boundary_focus"] = focus
        
        # 未知参数直接忽略（防止LLM幻觉输出无效参数）
        allowed_keys = {
            "budget_ratios", "structure_max_depth", "structure_focus",
            "boundary_focus", "mutation_new_operators"
        }
        validated = {k: v for k, v in validated.items() if k in allowed_keys}
        
        return validated
```

**预算竞争机制设计动机**：

| 问题 | 为什么固定分配不行 | 预算竞争如何解决 |
|-----|------------------|----------------|
| 不同阶段效率不同 | 初期StructureAgent能大幅提升覆盖率，后期只有MutationAgent能找到深层bug | 根据历史效率动态调整 |
| 资源错配 | parse_object已100%覆盖后，StructureAgent继续生成嵌套对象就是浪费 | 效率低的Agent自动减少配额 |
| 局部最优 | 只看历史效率会忽略新出现的覆盖率缺口 | 缺口加权确保资源流向未覆盖区域 |

### 5.2 StructureAgent（结构专家）- 白盒引擎组

**独立目标**：最大化 cJSON 中 `parse_object` 和 `parse_array` 的分支覆盖率。

**双轨制设计**：

```
StructureAgent
├── 规则轨道（80% 配额）
│   └── random.choice + json.dumps 递归生成
└── LLM轨道（20% 配额）
    └── 根据覆盖率缺口生成高难度JSON字符串
```

#### 规则轨道（80% 配额）

**策略状态**：

```python
class StructureAgent(BaseAgent):
    """结构专家Agent - 生成嵌套JSON对象和数组"""
    
    def __init__(self, config: StructureConfig = None):
        self.config = config or StructureConfig()
        self.depth_success_rate: Dict[int, float] = {}  # 各深度成功率
        self.key_pool = [
            "a", "name", "data", "config", "items", 
            "nested", "children", "value", "id"
        ]
    
    def get_specialty(self) -> List[str]:
        return ["parse_object", "parse_array"]
    
    def generate(self, budget: int, **kwargs) -> List[Seed]:
        """
        生成嵌套结构JSON种子（双轨制）。
        
        策略:
        - 规则轨道（80%）：快速批量生成基础结构
        - LLM轨道（20%）：基于覆盖率缺口生成高难度结构
        """
        seeds = []
        
        # 规则轨道（80%配额）
        rule_budget = int(budget * 0.8)
        for _ in range(rule_budget):
            depth = self._select_depth_by_success_rate()
            json_str = self._generate_nested_json(depth)
            if self._roundtrip_valid(json_str):
                seeds.append(Seed(
                    raw_input=json_str,
                    source="whitebox",
                    agent_type="StructureAgent",
                    roundtrip_valid=True
                ))
        
        # LLM轨道（20%配额）
        llm_budget = budget - rule_budget
        if self.llm and llm_budget > 0:
            coverage_map = kwargs.get("coverage_map")
            llm_seeds = self._llm_generate(llm_budget, coverage_map)
            seeds.extend(llm_seeds)
        
        return seeds
    
    def _llm_generate(self, budget: int, coverage_map: dict) -> List[Seed]:
        """
        LLM轨道：基于覆盖率缺口生成高难度JSON。
        
        输入：当前覆盖率最低的函数名和覆盖率
        输出：高难度JSON字符串列表
        """
        if not coverage_map:
            return []
        
        # 找出覆盖率最低的函数
        low_coverage = min(coverage_map.items(), key=lambda x: x[1])
        func_name, rate = low_coverage
        
        prompt = f"""你是一个JSON测试专家。cJSON的{func_name}函数覆盖率只有{rate:.0%}。
请生成{budget}个JSON对象，专门测试该函数的边界情况。
要求：包含复杂嵌套结构（深度5-10），键名具有语义意义，值包含边界情况。
只输出JSON字符串，每行一个，不要解释。"""
        
        # 调用LLM API
        response = self.llm.complete(prompt)
        json_strings = [line.strip() for line in response.split("\n") if line.strip().startswith("{")]
        
        # 验证并包装为Seed
        seeds = []
        for s in json_strings[:budget]:
            if self._roundtrip_valid(s):
                seeds.append(Seed(
                    raw_input=s,
                    source="whitebox",
                    agent_type="StructureAgent-LLM",
                    roundtrip_valid=True,
                    metadata={"llm_target": func_name, "llm_prompt": prompt[:100]}
                ))
        return seeds
    
    def _select_depth_by_success_rate(self) -> int:
        """根据历史成功率加权随机选择深度"""
        available_depths = range(1, self.config.max_depth + 1)
        weights = [
            self.depth_success_rate.get(d, 1.0)
            for d in available_depths
        ]
        return random.choices(available_depths, weights=weights)[0]
    
    def _generate_nested_json(self, max_depth: int, current_depth: int = 0) -> str:
        """递归生成嵌套JSON"""
        if current_depth >= max_depth:
            # 叶子节点：基础类型
            return random.choice([
                self._generate_primitive_string(),
                self._generate_primitive_number(),
                "true", "false", "null"
            ])
        
        # 非叶子节点：对象或数组
        node_type = random.choice(["object", "array"])
        
        if node_type == "object":
            num_props = random.randint(1, self.config.max_properties)
            obj = {}
            for _ in range(num_props):
                key = random.choice(self.key_pool)
                obj[key] = self._generate_nested_json(max_depth, current_depth + 1)
            return json.dumps(obj)
        else:
            length = random.randint(0, self.config.max_array_length)
            arr = [
                self._generate_nested_json(max_depth, current_depth + 1)
                for _ in range(length)
            ]
            return json.dumps(arr)
    
    def _generate_primitive_string(self) -> str:
        """生成基础字符串值"""
        patterns = [
            '"hello"',
            '""',  # 空串
            '"a"',
            '"test_string"',
            '"string_with_123"'
        ]
        return random.choice(patterns)
    
    def _generate_primitive_number(self) -> str:
        """生成基础数字值"""
        return str(random.choice([
            0, 1, -1, 42, -100,
            3.14, -2.5, 0.0
        ]))
    
    def _roundtrip_valid(self, json_str: str) -> bool:
        """Round-trip验证：parse → print → re-parse 对比"""
        # 通过Docker执行harness验证
        result = self.executor.validate_roundtrip(json_str)
        return result.passed
```

### 5.3 BoundaryAgent（边界专家）- 白盒引擎组

**独立目标**：最大化 `parse_string` 和 `parse_number` 的边界条件覆盖。

**双轨制设计**：

```
BoundaryAgent
├── 规则轨道（80% 配额）
│   └── 硬编码边界值池 + 随机选取
└── LLM轨道（20% 配额）
    └── 分析cJSON源码发现隐藏阈值，生成精准边界值
```

#### 规则轨道（80% 配额）

```python
class BoundaryAgent(BaseAgent):
    """边界专家Agent - 生成边界值和极端输入"""
    
    def __init__(self, config: BoundaryConfig = None, llm_config: Optional[LLMConfig] = None):
        self.config = config or BoundaryConfig()
        self.llm = LLMGenerator(llm_config) if llm_config else None
        
        # 硬编码边界值池（规则轨道）
        self.boundary_patterns = {
            "string": [
                ("", "empty_string"),
                ("a" * 10000, "ultra_long_string"),
                ('"\\u0000"', "unicode_null"),
                ('"\\uFFFF"', "unicode_max"),
                ('"\\uD800"', "unicode_surrogate"),
                ('"\\\\"', "escaped_backslash"),
                ('"\\""', "escaped_quote"),
                ('"\\n"', "escaped_newline"),
                ('"a\\x00b"', "embedded_null"),
                ('"\\u0041"', "unicode_A"),
            ],
            "number": [
                ("0", "zero"),
                ("-0", "negative_zero"),
                ("0.0", "zero_float"),
                ("1e308", "float_large_positive"),
                ("1e-308", "float_small_positive"),
                ("1.7976931348623157e+308", "double_max"),
                ("-1.7976931348623157e+308", "double_min"),
                ("1e309", "overflow_inf"),
                ("-1e309", "overflow_neg_inf"),
                ("NaN", "nan_value"),
                ("Infinity", "infinity"),
                ("1.", "incomplete_decimal"),
                ("01", "leading_zero"),
                ("-01", "negative_leading_zero"),
                ("1e", "incomplete_exponent"),
                ("1e+", "incomplete_exponent_sign"),
            ]
        }
        self.tested_boundaries: Set[str] = set()
        self.llm_discovered_boundaries: list = []  # LLM发现的动态边界值
    
    def get_specialty(self) -> List[str]:
        return ["parse_string", "parse_number"]
    
    def generate(self, budget: int, **kwargs) -> List[Seed]:
        """
        生成边界值JSON种子（双轨制）。
        
        策略:
        - 规则轨道（80%）：硬编码边界值池
        - LLM轨道（20%）：分析源码发现隐藏阈值
        """
        seeds = []
        
        # 规则轨道（80%配额）
        rule_budget = int(budget * 0.8)
        for _ in range(rule_budget):
            boundary_type = random.choice(["string", "number"])
            boundary_value, boundary_name = self._select_untested_boundary(boundary_type)
            json_str = self._embed_in_valid_structure(boundary_value, boundary_type)
            
            if self._roundtrip_valid(json_str):
                seeds.append(Seed(
                    raw_input=json_str,
                    source="whitebox",
                    agent_type="BoundaryAgent",
                    roundtrip_valid=True,
                    metadata={"boundary_type": boundary_type, "boundary_name": boundary_name}
                ))
                self.tested_boundaries.add(boundary_name)
        
        # LLM轨道（20%配额）
        llm_budget = budget - rule_budget
        if self.llm and llm_budget > 0:
            llm_seeds = self._llm_generate(llm_budget)
            seeds.extend(llm_seeds)
        
        return seeds
    
    def _llm_generate(self, budget: int) -> List[Seed]:
        """
        LLM轨道：分析cJSON源码发现隐藏阈值，生成精准边界值。
        """
        # 读取parse_string和parse_number的源码片段
        source_snippets = self._read_source_snippets()
        
        prompt = f"""你是一个C语言安全分析师。请分析以下cJSON解析代码，找出所有数值边界和阈值：

{source_snippets}

请输出JSON格式：
{{
  "thresholds": [
    {{"name": "缓冲区大小", "value": 64, "boundaries": [63, 64, 65]}},
    {{"name": "double最大值", "value": "1.797e+308", "boundaries": ["1.796e+308", "1.797e+308", "1.798e+308"]}}
  ],
  "suggested_inputs": ["{{\\"key\\": \\"边界值1\\"}}", "{{\\"key\\": \\"边界值2\\"}}"]
}}

只输出JSON，不要解释。"""
        
        response = self.llm.complete(prompt)
        try:
            data = json.loads(response)
            new_boundaries = data.get("thresholds", [])
            suggested_inputs = data.get("suggested_inputs", [])
            
            # 将LLM发现的阈值加入动态边界值池
            for t in new_boundaries:
                for b in t.get("boundaries", []):
                    self.llm_discovered_boundaries.append((str(b), f"llm_{t['name']}"))
            
            # 验证并包装LLM生成的输入
            seeds = []
            for s in suggested_inputs[:budget]:
                if self._roundtrip_valid(s):
                    seeds.append(Seed(
                        raw_input=s,
                        source="whitebox",
                        agent_type="BoundaryAgent-LLM",
                        roundtrip_valid=True,
                        metadata={"llm_discovered": True}
                    ))
            return seeds
        except json.JSONDecodeError:
            return []
    
    def _embed_in_valid_structure(self, value: str, value_type: str) -> str:
        """将边界值嵌入合法JSON结构"""
        structures = [
            f'{{"key": {value}}}',
            f'[{value}]',
            f'{{"a": {{"b": {value}}}}}',
            f'[{value}, {value}, {value}]',
        ]
        return random.choice(structures)
    
    def _read_source_snippets(self) -> str:
        """读取cJSON源码中与字符串/数字解析相关的片段"""
        # 实现：读取vendor/cjson/cJSON.c中parse_string和parse_number函数
        pass
```

### 5.4 MutationAgent（变异专家）- 灰盒引擎

**独立目标**：从种子池选取已有种子做**结构化变异**，发现边界崩溃。

**关键约束**：只能从 `whitebox_seeds` 中选取种子（保证原材料是合法的）。

**双轨制设计**：

```
MutationAgent
├── 规则轨道（80% 配额）
│   └── 7种预定义变异算子
└── LLM轨道（20% 配额）
    └── 基于崩溃模式直接生成针对性变异后的JSON字符串
```

```python
class MutationAgent(BaseAgent):
    """变异专家Agent - 基于合法种子做结构化变异"""
    
    def __init__(self, config: MutationConfig = None, llm_config: Optional[LLMConfig] = None):
        self.config = config or MutationConfig()
        self.llm = LLMGenerator(llm_config) if llm_config else None
        
        # 规则轨道：预定义变异算子
        self.mutation_operators = [
            self._mutate_increase_nesting,
            self._mutate_change_type,
            self._mutate_duplicate_key,
            self._mutate_truncate,
            self._mutate_insert_special_char,
            self._mutate_corrupt_structure,
            self._mutate_unicode_escape,
            self._mutate_number_overflow,
        ]
        self.operator_success_rate = {op.__name__: 1.0 for op in self.mutation_operators}
        
        # LLM轨道：动态变异参数
        self.llm_mutation_params: dict = {}  # LLM生成的变异参数
    
    def get_specialty(self) -> List[str]:
        return ["all"]  # 通用，不特定于某个函数
    
    def generate(self, budget: int, seed_pool: SeedPool, **kwargs) -> List[Seed]:
        """
        生成变异种子（双轨制）。
        
        关键约束:
        - 只能从 whitebox_seeds 中选取原材料
        - 变异后的种子标记为 greybox，不再保证合法
        """
        seeds = []
        valid_seeds = seed_pool.whitebox_seeds
        
        if not valid_seeds:
            return self._generate_fallback_seeds(budget)
        
        # 规则轨道（80%配额）
        rule_budget = int(budget * 0.8)
        for _ in range(rule_budget):
            base_seed = self._select_seed_by_priority(valid_seeds)
            operator = self._select_operator_by_success_rate()
            mutated = operator(base_seed.raw_input)
            
            seeds.append(Seed(
                raw_input=mutated,
                source="greybox",
                agent_type="MutationAgent",
                roundtrip_valid=False,
                parent_seed=base_seed.id,
                mutation_operator=operator.__name__
            ))
        
        # LLM轨道（20%配额）
        llm_budget = budget - rule_budget
        if self.llm and llm_budget > 0:
            crash_history = kwargs.get("crash_history", [])
            llm_seeds = self._llm_generate(llm_budget, valid_seeds, crash_history)
            seeds.extend(llm_seeds)
        
        return seeds
    
    def _llm_generate(self, budget: int, valid_seeds: List[Seed], crash_history: list) -> List[Seed]:
        """
        LLM轨道：基于崩溃模式生成精准变异参数。
        """
        # 选取覆盖率最高的种子作为原材料
        base_seed = self._select_seed_by_priority(valid_seeds)
        
        # 构造崩溃上下文
        crash_context = ""
        if crash_history:
            last_crash = crash_history[-1]
            crash_context = f"最近崩溃：{last_crash.get('type', 'unknown')}，输入：{last_crash.get('input', '')[:50]}"
        
        prompt = f"""你是一个JSON模糊测试专家。请对以下JSON种子进行针对性变异：

原始种子：{base_seed.raw_input}
{crash_context}

请生成{budget}个变异后的JSON字符串。变异策略：
1. 针对字符串解析边界（Unicode、转义、截断）
2. 针对数字解析边界（溢出、精度丢失）
3. 针对结构边界（循环引用、极深嵌套）

只输出JSON字符串，每行一个，不要解释。"""
        
        response = self.llm.complete(prompt)
        json_strings = [line.strip() for line in response.split("\n") if line.strip().startswith("{") or line.strip().startswith("[")]
        
        seeds = []
        for s in json_strings[:budget]:
            seeds.append(Seed(
                raw_input=s,
                source="greybox",
                agent_type="MutationAgent-LLM",
                roundtrip_valid=False,
                parent_seed=base_seed.id,
                mutation_operator="llm_targeted",
                metadata={"llm_prompt": prompt[:100]}
            ))
        return seeds
    
    def _mutate_increase_nesting(self, json_str: str) -> str:
        """增加嵌套深度"""
        # 在最深层插入一个新的嵌套对象
        return json_str.replace(
            '"a":1',
            '"a":{"nested":1}'
        ) if '"a":1' in json_str else json_str
    
    def _mutate_change_type(self, json_str: str) -> str:
        """改变值类型"""
        replacements = [
            ('"string_value"', '123'),
            ('123', '"now_a_string"'),
            ('true', '"true"'),
            ('[]', '{}'),
            ('{}', '[]'),
        ]
        for old, new in replacements:
            if old in json_str:
                return json_str.replace(old, new, 1)
        return json_str
    
    def _mutate_truncate(self, json_str: str) -> str:
        """截断JSON"""
        # 随机截断字符串尾部
        if len(json_str) > 5:
            cut_point = random.randint(1, len(json_str) - 1)
            return json_str[:cut_point]
        return json_str
    
    def _mutate_insert_special_char(self, json_str: str) -> str:
        """插入特殊字符"""
        special_chars = ['\x00', '\x01', '\xff', '\n', '\t']
        char = random.choice(special_chars)
        pos = random.randint(0, len(json_str))
        return json_str[:pos] + char + json_str[pos:]
    
    def _mutate_corrupt_structure(self, json_str: str) -> str:
        """破坏JSON结构"""
        corruptions = [
            lambda s: s.replace('{', '}', 1),
            lambda s: s.replace('[', ']', 1),
            lambda s: s.replace('"', '', 1),
            lambda s: s.replace(':', '', 1),
            lambda s: s.replace(',', '', 1),
        ]
        corruption = random.choice(corruptions)
        return corruption(json_str)
    
    def _mutate_unicode_escape(self, json_str: str) -> str:
        """变异Unicode转义序列"""
        # 将合法转义改为非法
        if '\\u' in json_str:
            return json_str.replace('\\u', '\\x', 1)
        return json_str
    
    def _mutate_number_overflow(self, json_str: str) -> str:
        """制造数字溢出"""
        import re
        # 找到数字并放大
        def magnify(match):
            num = match.group()
            if 'e' in num.lower():
                return num.replace('308', '309')
            return num + '0' * 10
        
        return re.sub(r'-?\d+\.?\d*([eE][+-]?\d+)?', magnify, json_str)
    
    def _select_seed_by_priority(self, seeds: List[Seed]) -> Seed:
        """按覆盖率优先级选取种子"""
        # 优先选取覆盖率高的种子（它们有更多深层代码可以触发）
        weights = [len(s.coverage_set) + 1 for s in seeds]
        return random.choices(seeds, weights=weights)[0]
    
    def _select_operator_by_success_rate(self) -> Callable:
        """根据历史成功率选择变异算子"""
        names = list(self.operator_success_rate.keys())
        weights = list(self.operator_success_rate.values())
        selected_name = random.choices(names, weights=weights)[0]
        return getattr(self, selected_name)
    
    def _generate_fallback_seeds(self, budget: int) -> List[Seed]:
        """种子池为空时的备选生成策略"""
        # 生成一些基础JSON并做简单变异
        basics = ['{}', '[]', '{"a":1}', '[1,2,3]']
        seeds = []
        for _ in range(budget):
            base = random.choice(basics)
            mutated = self._mutate_truncate(base)
            seeds.append(Seed(
                raw_input=mutated,
                source="greybox",
                agent_type="MutationAgent",
                roundtrip_valid=False
            ))
        return seeds
```

### 5.5 BaseAgent 抽象类

```python
from abc import ABC, abstractmethod
from typing import List

class BaseAgent(ABC):
    """所有Agent的抽象基类"""
    
    @abstractmethod
    def generate(self, budget: int, **kwargs) -> List[Seed]:
        """生成测试用例，返回种子列表"""
        pass
    
    @abstractmethod
    def get_specialty(self) -> List[str]:
        """返回该Agent专攻的cJSON函数名列表"""
        pass
    
    def update_performance(self, new_paths: int, crashes: int, budget_used: int):
        """更新Agent绩效（由Coordinator调用）"""
        pass
```

---

## 6. LangGraph 状态与节点

### 6.1 State 定义（TypedDict）

```python
from typing import TypedDict, List, Dict, Set, Optional

class MASTState(TypedDict):
    """LangGraph 全局状态"""
    
    # ========== 调度层 ==========
    current_round: int                   # 当前迭代轮次（从1开始）
    max_rounds: int                      # 最大轮次（如50）
    total_budget_per_round: int          # 每轮总配额（如100个用例）
    agent_budgets: Dict[str, int]        # 各Agent本轮配额分配
    
    # ========== 种子层 ==========
    seed_pool: List[dict]                # 共享种子池（Seed的dict表示）
    # 种子池内部分区通过Seed.source字段区分:
    # - "whitebox": 白盒引擎产出（合法种子）
    # - "greybox": 灰盒引擎产出（变异种子）
    
    # ========== 执行结果层 ==========
    test_results: List[dict]             # 本轮所有测试结果
    # 每个结果包含:
    # - seed_id: 种子标识
    # - returncode: 进程返回码
    # - stdout: 标准输出
    # - stderr: 标准错误
    # - crashed: 是否崩溃
    # - timeout: 是否超时
    # - valgrind_ok: Valgrind是否通过
    # - definitely_lost: 确认泄漏字节数
    
    crash_reports: List[dict]            # 崩溃报告（去重后）
    # 每个报告包含:
    # - crash_id: 唯一标识
    # - input: 触发输入
    # - crash_type: 崩溃类型
    # - stack_hash: 栈回溯哈希（用于去重）
    # - found_by: 发现Agent
    
    # ========== 覆盖率层 ==========
    coverage_map: dict                   # 函数级覆盖率地图
    # 格式: {"parse_object": 0.82, "parse_string": 0.75, ...}
    coverage_trend: List[dict]           # 覆盖率历史趋势
    # 格式: [{"round": 1, "parse_object": 0.45, ...}, ...]
    
    # ========== Agent 绩效层 ==========
    agent_scores: Dict[str, dict]        # 各Agent历史绩效
    # 格式: {"StructureAgent": {"budget_used": 500, "new_paths": 45, "efficiency": 0.09}, ...}
    
    # ========== 输出层 ==========
    results_json: str                    # results.json 文件内容
    report_html: str                     # report.html 文件内容
    
    # ========== 元数据 ==========
    execution_time_total: float          # 总执行时间（秒）
    start_time: str                      # 开始时间（ISO格式）
```

### 6.2 Node 清单

| Node | 输入 | 输出 | 职责 |
|-----|------|------|------|
| `coordinator_dispatch` | `MASTState` | `MASTState` (更新agent_budgets) | CoordinatorAgent分配预算 |
| `whitebox_generate` | `MASTState` | `MASTState` (添加whitebox_seeds) | StructureAgent + BoundaryAgent生成合法种子 |
| `greybox_generate` | `MASTState` | `MASTState` (添加greybox_seeds) | MutationAgent消费合法种子做变异 |
| `execute_tests` | `MASTState` | `MASTState` (更新test_results) | Docker中批量编译执行 |
| `collect_coverage` | `MASTState` | `MASTState` (更新coverage_map) | 解析gcov输出 |
| `valgrind_check` | `MASTState` | `MASTState` (更新内存检测结果) | 解析Valgrind XML |
| `analyze_results` | `MASTState` | `MASTState` (更新agent_scores, crash_reports) | 崩溃去重、Agent绩效更新 |
| `should_continue` | `MASTState` | 条件边判断 | 判断是否继续迭代 |
| `generate_report` | `MASTState` | `MASTState` (生成results_json, report_html) | 输出JSON + HTML报告 |

### 6.3 条件边（Conditional Edges）

```python
# should_continue → dispatch 或 generate_report
def router_should_continue(state: MASTState) -> str:
    """
    路由决策：继续迭代还是输出报告
    
    返回:
        "dispatch": 继续下一轮迭代
        "report": 收敛或达到最大轮次，输出报告
    """
    coordinator = CoordinatorAgent()
    
    if state["current_round"] >= state["max_rounds"]:
        return "report"
    
    # 检查最近N轮是否有进展
    last_n = state["test_results"][-5:]
    has_new_coverage = any(r.get("new_paths_found", 0) > 0 for r in last_n)
    has_new_crash = any(r.get("new_crash_found", False) for r in last_n)
    
    if not has_new_coverage and not has_new_crash:
        return "report"
    
    return "dispatch"
```

---

## 7. 种子池设计

### 7.1 种子池结构

```python
class SeedPool:
    """
    共享种子池。
    
    分区设计:
    - whitebox_seeds: 白盒引擎产出，已通过Round-trip验证，合法JSON
    - greybox_seeds: 灰盒引擎产出，可能不合法
    - crashes: 触发崩溃的种子（按栈哈希去重）
    """
    
    def __init__(self, max_size: int = 10000):
        self.max_size = max_size
        self.whitebox_seeds: List[Seed] = []
        self.greybox_seeds: List[Seed] = []
        self.crashes: Dict[str, Seed] = {}  # key: stack_hash
        self._seen_inputs: Set[str] = set()  # 去重集合
    
    def add(self, seed: Seed) -> bool:
        """添加种子，自动去重"""
        if seed.raw_input in self._seen_inputs:
            return False
        
        self._seen_inputs.add(seed.raw_input)
        
        if seed.found_crash:
            # 崩溃种子单独存储
            crash_hash = self._compute_crash_hash(seed)
            if crash_hash not in self.crashes:
                self.crashes[crash_hash] = seed
        elif seed.source == "whitebox":
            self.whitebox_seeds.append(seed)
            self._maintain_size(self.whitebox_seeds)
        else:
            self.greybox_seeds.append(seed)
            self._maintain_size(self.greybox_seeds)
        
        return True
    
    def select_for_mutation(self, n: int = 1) -> List[Seed]:
        """
        为灰盒引擎选取变异原材料。
        
        约束: 只能从 whitebox_seeds 中选取
        """
        if not self.whitebox_seeds:
            return []
        
        # 按覆盖率加权选取（覆盖率高的种子变异潜力大）
        weights = [len(s.coverage_set) + 1 for s in self.whitebox_seeds]
        return random.choices(self.whitebox_seeds, weights=weights, k=min(n, len(self.whitebox_seeds)))
    
    def get_stats(self) -> dict:
        """获取种子池统计"""
        return {
            "whitebox_count": len(self.whitebox_seeds),
            "greybox_count": len(self.greybox_seeds),
            "unique_crashes": len(self.crashes),
            "total_unique_inputs": len(self._seen_inputs)
        }
    
    def _compute_crash_hash(self, seed: Seed) -> str:
        """计算崩溃的栈回溯哈希（用于去重）"""
        # 提取关键信息：崩溃类型 + 栈顶函数名
        crash_type = seed.metadata.get("crash_type", "unknown")
        stack_top = seed.metadata.get("stack_top", "unknown")
        return hashlib.md5(f"{crash_type}:{stack_top}".encode()).hexdigest()[:16]
    
    def _maintain_size(self, pool: List[Seed]):
        """维护种子池大小，超出时移除低质量种子"""
        if len(pool) > self.max_size:
            # 按覆盖率排序，保留覆盖率高的
            pool.sort(key=lambda s: len(s.coverage_set), reverse=True)
            removed = pool[self.max_size:]
            pool[:] = pool[:self.max_size]
            for seed in removed:
                self._seen_inputs.discard(seed.raw_input)
```

### 7.2 种子流动规则

```
白盒引擎组 (StructureAgent + BoundaryAgent)
    │
    │ 产出: 合法JSON
    │ 验证: Round-trip通过
    ▼
┌─────────────────┐
│ whitebox_seeds  │ ← 只有合法种子能进入
└────────┬────────┘
         │
         │ MutationAgent选取做变异
         ▼
┌─────────────────┐
│ greybox_seeds   │ ← 变异产出，可能不合法
└─────────────────┘
         │
         │ 执行测试
         ▼
┌─────────────────┐
│   测试结果       │
│  - 通过 → 保留  │
│  - 崩溃 → 去重存储│
└─────────────────┘
```

---

## 8. 预算竞争算法详解

### 8.1 算法步骤

```
输入: total_budget (如100), agent_types (如["StructureAgent", "BoundaryAgent", "MutationAgent"])
输出: budget分配 (如{"StructureAgent": 43, "BoundaryAgent": 30, "MutationAgent": 27})

Step 1: 基础效率分
    对每个Agent:
        如果该Agent历史消耗为0:
            score = 1.0  (新Agent保底分)
        否则:
            score = new_paths_found / budget_used

Step 2: 覆盖率缺口分析
    找出覆盖率低于60%的所有函数
    对每个Agent:
        计算其专长函数中未覆盖的比例
        bonus = 1 + uncovered_ratio * 0.5
        score *= bonus

Step 3: Softmax分配
    对每个Agent:
        weight = exp(score)
    budget = total_budget * weight / sum(all_weights)

Step 4: 舍入修正
    确保预算总和严格等于total_budget
```

### 8.2 设计动机

**为什么用 Softmax？**

| 特性 | 作用 |
|-----|------|
| 指数放大差异 | 效率0.5和0.1的差距，经过exp()后变成1.648 vs 1.162，差距更大。高效Agent确实获得更多资源 |
| 保证非零 | 即使Agent效率为0，exp(0)=1，仍获得约26%配额。防止"饿死"——低效Agent可能在下一轮突然找到新路径 |

**为什么加覆盖率缺口加权？**

如果只按历史效率分配，会出现"局部最优"陷阱：StructureAgent 已经让 `parse_object` 覆盖率达到90%，它再生成更多嵌套对象也不会发现新路径了。但 Coordinator 如果只看历史效率，可能会继续给 StructureAgent 大量配额（因为它过去表现好）。

缺口加权确保：**资源始终流向"当前最需要覆盖"的方向**。

---

## 9. Test Oracle 定义

Oracle（测试预言机）是判断测试结果是否正确的机制。本系统采用**多层Oracle**设计：

### 9.1 L1: 崩溃检测（Crash Detection）

```python
def detect_crash(result: subprocess.CompletedProcess) -> Optional[CrashInfo]:
    """
    检测进程是否崩溃。
    
    判定标准:
    - 进程收到 SIGSEGV (11): 段错误
    - 进程收到 SIGABRT (6): 断言失败/异常终止
    - 进程返回非零退出码且stderr包含"Assertion"
    """
    signal_map = {
        -11: "SIGSEGV",
        -6: "SIGABRT",
        -8: "SIGFPE",
    }
    
    if result.returncode < 0:
        signal_name = signal_map.get(result.returncode, f"SIGNAL_{-result.returncode}")
        return CrashInfo(type=signal_name, stderr=result.stderr)
    
    if result.returncode != 0 and "Assertion" in result.stderr:
        return CrashInfo(type="ASSERTION_FAILURE", stderr=result.stderr)
    
    return None
```

### 9.2 L2: Round-trip 一致性验证

```python
def validate_roundtrip(json_str: str, harness_path: str) -> RoundtripResult:
    """
    Round-trip验证: parse → print → re-parse，对比两次结构是否一致。
    
    实现方式:
    1. 调用C harness: harness --roundtrip '{"a":1}'
    2. harness内部执行:
       root1 = cJSON_Parse(input)
       printed = cJSON_Print(root1)
       root2 = cJSON_Parse(printed)
    3. 对比 root1 和 root2 的结构
    4. 返回对比结果
    """
    result = subprocess.run(
        [harness_path, "--roundtrip", json_str],
        capture_output=True,
        text=True,
        timeout=5
    )
    
    if result.returncode != 0:
        return RoundtripResult(passed=False, error="Parse failed")
    
    output = json.loads(result.stdout)
    tree1 = output["first_parse"]
    tree2 = output["second_parse"]
    
    if not trees_equivalent(tree1, tree2):
        return RoundtripResult(
            passed=False,
            error="Round-trip mismatch",
            tree1=tree1,
            tree2=tree2
        )
    
    return RoundtripResult(passed=True)

def trees_equivalent(a: Any, b: Any) -> bool:
    """
    判定两棵cJSON树是否语义等价。
    
    注意: cJSON的对象key顺序可能不保留，所以不能用字符串比对。
    """
    if type(a) != type(b):
        return False
    
    if isinstance(a, dict):
        if set(a.keys()) != set(b.keys()):
            return False
        return all(trees_equivalent(a[k], b[k]) for k in a.keys())
    
    elif isinstance(a, list):
        if len(a) != len(b):
            return False
        return all(trees_equivalent(x, y) for x, y in zip(a, b))
    
    elif isinstance(a, float):
        # 浮点精度容忍
        return abs(a - b) < 1e-10
    
    else:
        return a == b
```

### 9.3 L3: Valgrind 内存检测

```python
def parse_valgrind_xml(xml_path: str) -> ValgrindResult:
    """
    解析Valgrind XML输出，提取内存泄漏信息。
    
    检测项:
    - definitely_lost: 确认泄漏（一定有问题）
    - indirectly_lost: 间接泄漏
    - possibly_lost: 可能泄漏
    - invalid_read/write: 非法读写
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()
    
    result = ValgrindResult(
        definitely_lost=0,
        indirectly_lost=0,
        possibly_lost=0,
        invalid_reads=0,
        invalid_writes=0,
        errors=[]
    )
    
    for error in root.findall("./error"):
        kind = error.find("kind")
        if kind is None:
            continue
        
        kind_text = kind.text
        
        if "Leak" in kind_text:
            # 解析泄漏大小
            leaked_bytes = error.find("xwhat/leakedbytes")
            if leaked_bytes is not None:
                bytes_val = int(leaked_bytes.text)
                if "DefinitelyLost" in kind_text:
                    result.definitely_lost += bytes_val
                elif "IndirectlyLost" in kind_text:
                    result.indirectly_lost += bytes_val
                elif "PossiblyLost" in kind_text:
                    result.possibly_lost += bytes_val
        
        elif "InvalidRead" in kind_text:
            result.invalid_reads += 1
        elif "InvalidWrite" in kind_text:
            result.invalid_writes += 1
        
        result.errors.append({
            "kind": kind_text,
            "summary": error.find("xwhat/text").text if error.find("xwhat/text") is not None else ""
        })
    
    result.ok = (
        result.definitely_lost == 0 and
        result.invalid_reads == 0 and
        result.invalid_writes == 0
    )
    
    return result
```

### 9.4 L4: gcov 覆盖率收集

```python
def collect_coverage(gcda_dir: str, source_files: List[str]) -> CoverageMap:
    """
    收集gcov覆盖率数据。
    
    步骤:
    1. 运行 gcov 解析 .gcda 文件
    2. 解析 .gcov 输出文件
    3. 统计每个函数的行覆盖情况
    """
    coverage_map = CoverageMap()
    
    for source_file in source_files:
        gcov_file = f"{source_file}.gcov"
        if not os.path.exists(gcov_file):
            continue
        
        covered_lines = set()
        total_lines = 0
        
        with open(gcov_file) as f:
            for line in f:
                # .gcov 格式: "    #####:  123:    code..."
                # 或 "        1:  123:    code..."
                match = re.match(r'^\s*([0-9#]+):\s*(\d+):', line)
                if match:
                    count_str, line_no = match.groups()
                    total_lines += 1
                    if count_str.strip() not in ('#####', '====='):
                        covered_lines.add(int(line_no))
        
        func_name = os.path.basename(source_file).replace('.c', '')
        coverage_map.function_coverage[func_name] = FunctionCoverage(
            total_lines=total_lines,
            covered_lines=covered_lines,
            coverage_rate=len(covered_lines) / max(total_lines, 1)
        )
    
    return coverage_map
```

---

## 10. 执行环境

### 10.1 Docker 镜像

```dockerfile
# docker/Dockerfile.test
FROM debian:bookworm-slim

# 安装编译工具和依赖
RUN apt-get update && apt-get install -y \
    gcc \
    libc-dev \
    valgrind \
    python3 \
    && rm -rf /var/lib/apt/lists/*

# 下载并安装 cJSON
WORKDIR /tmp
RUN apt-get update && apt-get install -y wget \
    && wget https://github.com/DaveGamble/cJSON/archive/refs/tags/v1.7.18.tar.gz \
    && tar -xzf v1.7.18.tar.gz \
    && cd cJSON-1.7.18 \
    && mkdir build && cd build \
    && cmake .. -DENABLE_CJSON_TEST=OFF \
    && make && make install \
    && cd / && rm -rf /tmp/cJSON-*

# 工作目录
WORKDIR /workspace

# 编译时启用覆盖率
ENV CFLAGS="-fprofile-arcs -ftest-coverage -g -O0"
ENV LDFLAGS="-lgcov"
```

### 10.2 C 测试 Harness

```c
// templates/harness.c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"

// 读取文件内容
char* read_file(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) return NULL;
    
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    
    char* buf = malloc(size + 1);
    fread(buf, 1, size, f);
    buf[size] = '\0';
    fclose(f);
    return buf;
}

// Round-trip验证模式
int mode_roundtrip(const char* input) {
    cJSON* root1 = cJSON_Parse(input);
    if (!root1) {
        printf("{\"error\":\"parse_failed\"}\n");
        return 1;
    }
    
    char* printed = cJSON_Print(root1);
    if (!printed) {
        cJSON_Delete(root1);
        printf("{\"error\":\"print_failed\"}\n");
        return 1;
    }
    
    cJSON* root2 = cJSON_Parse(printed);
    if (!root2) {
        free(printed);
        cJSON_Delete(root1);
        printf("{\"error\":\"reparse_failed\"}\n");
        return 1;
    }
    
    // 输出两次解析的结果供Python端对比
    char* tree1 = cJSON_Print(root1);
    char* tree2 = cJSON_Print(root2);
    
    printf("{\"first_parse\":%s, \"second_parse\":%s, \"print_output\":%s}\n",
           tree1, tree2, printed);
    
    free(tree1);
    free(tree2);
    free(printed);
    cJSON_Delete(root1);
    cJSON_Delete(root2);
    
    return 0;
}

// 普通执行模式
int mode_execute(const char* input) {
    cJSON* root = cJSON_Parse(input);
    if (!root) {
        printf("PARSE_FAILED\n");
        return 1;
    }
    
    char* printed = cJSON_Print(root);
    if (printed) {
        printf("PRINT_OK: %s\n", printed);
        free(printed);
    }
    
    cJSON_Delete(root);
    printf("SUCCESS\n");
    return 0;
}

int main(int argc, char** argv) {
    if (argc < 3) {
        fprintf(stderr, "Usage: %s [--roundtrip|--execute] <input_file>\n", argv[0]);
        return 1;
    }
    
    const char* mode = argv[1];
    const char* input_file = argv[2];
    
    char* input = read_file(input_file);
    if (!input) {
        fprintf(stderr, "Failed to read input file\n");
        return 1;
    }
    
    int result;
    if (strcmp(mode, "--roundtrip") == 0) {
        result = mode_roundtrip(input);
    } else if (strcmp(mode, "--execute") == 0) {
        result = mode_execute(input);
    } else {
        fprintf(stderr, "Unknown mode: %s\n", mode);
        result = 1;
    }
    
    free(input);
    return result;
}
```

### 10.3 执行流程

```python
class DockerRunner:
    """Docker执行器"""
    
    def __init__(self, image: str = "cjson-test-env"):
        self.image = image
        self.client = docker.from_env()
    
    def compile_and_run(
        self, 
        c_code: str, 
        input_data: str,
        mode: str = "--execute"
    ) -> ExecutionResult:
        """
        编译并执行测试。
        
        步骤:
        1. 创建临时目录
        2. 写入C代码和输入数据
        3. Docker中编译: gcc -fprofile-arcs -ftest-coverage harness.c cJSON.c -o test
        4. Docker中执行: ./test --execute input.txt
        5. Docker中运行Valgrind: valgrind --xml=yes ./test --execute input.txt
        6. 收集结果
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            # 写入文件
            harness_path = os.path.join(tmpdir, "harness.c")
            with open(harness_path, "w") as f:
                f.write(c_code)
            
            input_path = os.path.join(tmpdir, "input.txt")
            with open(input_path, "w") as f:
                f.write(input_data)
            
            # 编译
            compile_result = self._run_in_docker(
                ["gcc", "-fprofile-arcs", "-ftest-coverage", "-g", "-O0",
                 "harness.c", "cJSON.c", "-o", "test"],
                tmpdir
            )
            
            if compile_result.returncode != 0:
                return ExecutionResult(
                    success=False,
                    error=f"Compilation failed: {compile_result.stderr}"
                )
            
            # 执行
            exec_result = self._run_in_docker(
                ["./test", mode, "input.txt"],
                tmpdir,
                timeout=5
            )
            
            # Valgrind
            valgrind_result = self._run_in_docker(
                ["valgrind", "--xml=yes", "--xml-file=valgrind.xml",
                 "./test", mode, "input.txt"],
                tmpdir,
                timeout=10
            )
            
            # 收集gcov
            self._run_in_docker(["gcov", "harness.c"], tmpdir)
            
            # 读取结果文件
            return self._collect_results(tmpdir, exec_result)
    
    def _run_in_docker(
        self, 
        cmd: List[str], 
        workdir: str,
        timeout: int = 30
    ) -> subprocess.CompletedProcess:
        """在Docker容器中执行命令"""
        return self.client.containers.run(
            self.image,
            command=cmd,
            volumes={workdir: {"bind": "/workspace", "mode": "rw"}},
            working_dir="/workspace",
            remove=True,
            timeout=timeout,
            stdout=True,
            stderr=True
        )
```

---

## 11. 报告系统

### 11.1 JSON 报告格式

```json
{
  "meta": {
    "start_time": "2026-05-08T10:00:00Z",
    "end_time": "2026-05-08T10:05:30Z",
    "total_duration_seconds": 330,
    "total_rounds": 50,
    "total_tests": 5000
  },
  "summary": {
    "passed": 4982,
    "crashes": 12,
    "unique_crashes": 3,
    "memory_leaks": 0,
    "semantic_errors": 6
  },
  "coverage": {
    "final": {
      "parse_object": 0.82,
      "parse_array": 0.78,
      "parse_string": 0.75,
      "parse_number": 0.68,
      "cJSON_Parse": 0.85,
      "cJSON_Print": 0.72
    },
    "trend": [
      {"round": 1, "parse_object": 0.45, "parse_string": 0.30},
      {"round": 2, "parse_object": 0.60, "parse_string": 0.55},
      {"round": 5, "parse_object": 0.72, "parse_string": 0.65},
      {"round": 10, "parse_object": 0.78, "parse_string": 0.70},
      {"round": 25, "parse_object": 0.82, "parse_string": 0.75}
    ]
  },
  "agent_performance": {
    "StructureAgent": {
      "total_budget": 1800,
      "new_paths_found": 145,
      "crashes_found": 2,
      "efficiency": 0.081
    },
    "BoundaryAgent": {
      "total_budget": 1500,
      "new_paths_found": 180,
      "crashes_found": 8,
      "efficiency": 0.120
    },
    "MutationAgent": {
      "total_budget": 1700,
      "new_paths_found": 95,
      "crashes_found": 2,
      "efficiency": 0.056
    }
  },
  "crashes": [
    {
      "id": "crash_001",
      "type": "heap-buffer-overflow",
      "input": "{\"a\":\"\\uD800\"}",
      "stack_top": "parse_string",
      "found_by": "BoundaryAgent",
      "round": 12
    },
    {
      "id": "crash_002",
      "type": "stack-overflow",
      "input": "{\"a\":{\"b\":{\"c\":...}}}",
      "stack_top": "parse_object",
      "found_by": "MutationAgent",
      "round": 35
    }
  ],
  "seed_pool_stats": {
    "whitebox_seeds": 450,
    "greybox_seeds": 3200,
    "unique_crashes": 3,
    "total_unique_inputs": 4982
  }
}
```

### 11.2 HTML 报告模板

```html
<!-- report.html (jinja2模板) -->
<!DOCTYPE html>
<html>
<head>
    <title>CJSON-MAST 测试报告</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 40px; }
        .summary { background: #f0f0f0; padding: 20px; border-radius: 8px; }
        .metric { display: inline-block; margin: 10px 20px; }
        .metric .value { font-size: 2em; font-weight: bold; color: #333; }
        .metric .label { font-size: 0.9em; color: #666; }
        .crash { background: #ffe0e0; padding: 10px; margin: 10px 0; border-left: 4px solid #ff4444; }
        table { border-collapse: collapse; width: 100%; margin: 20px 0; }
        th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
        th { background: #4CAF50; color: white; }
        .agent-structure { color: #2196F3; }
        .agent-boundary { color: #FF9800; }
        .agent-mutation { color: #9C27B0; }
    </style>
</head>
<body>
    <h1>CJSON-MAST 测试报告</h1>
    
    <div class="summary">
        <h2>执行摘要</h2>
        <div class="metric">
            <div class="value">{{ summary.total_tests }}</div>
            <div class="label">总测试数</div>
        </div>
        <div class="metric">
            <div class="value">{{ summary.crashes }}</div>
            <div class="label">崩溃数</div>
        </div>
        <div class="metric">
            <div class="value">{{ summary.unique_crashes }}</div>
            <div class="label">唯一崩溃</div>
        </div>
        <div class="metric">
            <div class="value">{{ meta.total_duration_seconds }}s</div>
            <div class="label">执行时间</div>
        </div>
    </div>
    
    <h2>覆盖率趋势</h2>
    <img src="coverage_trend.png" alt="覆盖率趋势图" style="max-width: 100%;">
    
    <h2>Agent 绩效对比</h2>
    <table>
        <tr>
            <th>Agent</th>
            <th>总配额</th>
            <th>新路径</th>
            <th>崩溃</th>
            <th>效率</th>
        </tr>
        {% for name, perf in agent_performance.items() %}
        <tr class="agent-{{ name.lower().replace('agent', '') }}">
            <td>{{ name }}</td>
            <td>{{ perf.total_budget }}</td>
            <td>{{ perf.new_paths_found }}</td>
            <td>{{ perf.crashes_found }}</td>
            <td>{{ "%.3f" | format(perf.efficiency) }}</td>
        </tr>
        {% endfor %}
    </table>
    
    <h2>崩溃列表</h2>
    {% for crash in crashes %}
    <div class="crash">
        <strong>{{ crash.id }}</strong> - {{ crash.type }}<br>
        发现Agent: <span class="agent-{{ crash.found_by.lower().replace('agent', '') }}">{{ crash.found_by }}</span> | 
        轮次: {{ crash.round }} | 
        栈顶: {{ crash.stack_top }}<br>
        触发输入: <code>{{ crash.input[:100] }}{% if crash.input|length > 100 %}...{% endif %}</code>
    </div>
    {% endfor %}
</body>
</html>
```

---

## 12. 文件结构

```
cjson_mast/
├── __init__.py
├── cli.py                              # 入口: python -m cjson_mast
├── config.py                           # 配置类 (MASTConfig, AgentConfig, LLMConfig等)
│
├── graph/                              # LangGraph 编排层
│   ├── __init__.py
│   ├── state.py                        # MASTState TypedDict
│   ├── builder.py                      # build_test_graph() - 组装状态机
│   ├── nodes/                          # 各节点实现
│   │   ├── __init__.py
│   │   ├── dispatch.py                 # coordinator_dispatch节点
│   │   ├── generate.py                 # whitebox_generate + greybox_generate节点
│   │   ├── execute.py                  # execute_tests节点
│   │   ├── coverage.py                 # collect_coverage节点
│   │   ├── valgrind.py                 # valgrind_check节点
│   │   ├── analyze.py                  # analyze_results节点
│   │   └── report.py                   # generate_report节点
│   └── edges/
│       └── routers.py                  # 条件边路由逻辑
│
├── agents/                             # Multi-Agent 核心
│   ├── __init__.py
│   ├── base.py                         # BaseAgent 抽象类
│   ├── coordinator.py                  # CoordinatorAgent
│   ├── structure.py                    # StructureAgent
│   ├── boundary.py                     # BoundaryAgent
│   └── mutation.py                     # MutationAgent
│
├── llm/                                # LLM增强模块
│   ├── __init__.py
│   ├── generator.py                    # LLMGenerator - 统一封装LLM调用
│   ├── prompts/                        # Prompt模板
│   │   ├── structure_seed.txt          # StructureAgent LLM Prompt
│   │   ├── boundary_threshold.txt      # BoundaryAgent LLM Prompt
│   │   ├── mutation_targeted.txt       # MutationAgent LLM Prompt
│   │   └── coordinator_strategy.txt    # CoordinatorAgent LLM Prompt
│   └── validators.py                   # LLM输出校验器
│
├── models/                             # 数据模型
│   ├── __init__.py
│   ├── seed.py                         # Seed 数据类
│   ├── coverage.py                     # CoverageMap, FunctionCoverage
│   ├── performance.py                  # AgentPerformance
│   └── results.py                      # ExecutionResult, RoundtripResult等
│
├── executor/                           # 执行环境
│   ├── __init__.py
│   ├── base.py                         # Executor抽象接口
│   ├── docker_runner.py                # Docker编译执行
│   └── local_runner.py                 # 本地subprocess执行(fallback)
│
├── templates/                          # C测试harness + HTML报告模板
│   ├── harness.c.j2                    # C测试harness模板
│   └── report.html.j2                  # HTML报告jinja2模板
│
├── reporter/                           # 报告生成
│   ├── __init__.py
│   ├── json_reporter.py                # results.json生成
│   └── html_reporter.py                # report.html生成(matplotlib画图)
│
└── tests/                              # Agent自身单元测试
    ├── __init__.py
    ├── test_coordinator.py             # 测试预算分配算法
    ├── test_structure_agent.py         # 测试StructureAgent生成
    ├── test_boundary_agent.py          # 测试BoundaryAgent生成
    ├── test_mutation_agent.py          # 测试MutationAgent变异
    ├── test_seed_pool.py               # 测试种子池
    ├── test_coverage.py                # 测试覆盖率解析
    ├── test_valgrind.py                # 测试Valgrind解析
    └── test_llm_validator.py           # 测试LLM输出校验器
```

---

## 13. 关键数据流示例

### 场景：第12轮迭代，发现 Unicode 代理对崩溃

```
Step 1: CoordinatorAgent 分配预算 (Round 12)
    覆盖率地图: parse_string: 0.55 (缺口大)
    上轮绩效: BoundaryAgent 效率最高 (0.12)
    分配结果: StructureAgent=25, BoundaryAgent=55, MutationAgent=20

Step 2: 白盒引擎组工作
    StructureAgent 生成 25 个嵌套JSON
    BoundaryAgent 生成 55 个边界值JSON
        - 其中包含: '{"a":"\\uD800"}' (Unicode代理对，非法但有趣)
    → 80个种子通过Round-trip验证
    → 全部进入 whitebox_seeds

Step 3: 灰盒引擎工作
    MutationAgent 从 whitebox_seeds 选取20个种子
    → 做结构化变异
    → 产出20个变体

Step 4: 执行全部100个用例 (Docker)
    用例 #{"a":"\\uD800"}:
        - 编译: gcc harness.c cJSON.c -o test
        - 执行: ./test --execute input.txt
        - 结果: SIGSEGV (崩溃!)
        - Valgrind: heap-buffer-overflow 8 bytes
        - 覆盖率: parse_string 新增行 145, 146

Step 5: 分析结果
    崩溃去重:
        - 栈回溯: parse_string → buffer_alloc → strcpy
        - 栈哈希: a3f7c2d8
        - 新崩溃? YES (之前未见过)
        → 存入 crashes[a3f7c2d8]
    
    Agent绩效更新:
        - BoundaryAgent: budget_used += 55, new_paths += 30, crashes += 1
        - 新效率分: 30/55 = 0.545

Step 6: CoordinatorAgent 判断是否继续
    - 本轮发现新覆盖率: YES
    - 本轮发现新崩溃: YES
    → 继续迭代 (Round 13)

Step 7: Round 13 预算分配
    BoundaryAgent 效率最高 + 专攻parse_string(缺口大)
    → 分配: StructureAgent=20, BoundaryAgent=65, MutationAgent=15
    (BoundaryAgent获得更多配额，形成正反馈)
```

---

## 14. 与实验要求的对应

| 实验要求 | 本系统如何满足 |
|---------|--------------|
| 自动生成测试用例 | Multi-Agent自主生成JSON输入（核心自行实现） |
| 自动执行被测程序 | Docker批量编译执行 + subprocess管理 |
| 自动记录测试结果 | JSON结构化存储 + HTML可视化报告 |
| 被测程序有规模 | cJSON ~1000行C代码，提供JSON解析、生成、修改、遍历等完整功能，有真实CVE |
| 核心功能自行实现 | Agent生成策略、预算竞争算法、种子池管理、覆盖率反馈全部由学生代码实现 |
| 使用LLM需声明 | **已声明**：LLM作为协作者，产出数据和参数；核心算法（预算竞争、变异逻辑、调度代码）由学生自行实现 |
| 创新性 | Multi-Agent双引擎竞争协作 + 覆盖率反馈调度 + LLM增强突破规则引擎上限 |
| 程序结构良好 | 模块化设计：agents/llm/graph/executor/reporter分离 |

---

## 15. 风险与缓解

| 风险 | 影响 | 缓解措施 |
|-----|------|---------|
| cJSON已过于成熟，找不到新bug | 实验报告"发现的缺陷"部分难写 | 如实反映测试覆盖率和种子池演化效果，分析测试有效性；如使用已知PoC验证系统能力，需在报告中明确标注 |
| 预算竞争算法收敛过快 | 过早停止，遗漏深层bug | 设置最小轮次数（如20轮），或降低收敛阈值 |
| Docker环境配置复杂 | 延误开发时间 | Day 1就验证Docker可用，提供预构建镜像 |
| 覆盖率收集不准确 | 误导调度决策 | 验证gcov输出与实际代码行对应关系 |
| 种子池过大导致内存问题 | 系统变慢 | 设置max_size，按覆盖率优先级淘汰低质量种子 |
| **LLM调用失败** | LLM轨道无法产出 | 规则引擎兜底：LLM失败时100%配额走规则轨道 |
| **LLM输出无效参数** | Coordinator应用错误参数 | apply_llm_strategy_params()方法严格校验：范围检查、未知参数过滤、归一化 |
| **LLM成本过高** | API费用超预算 | 限制LLM轨道仅20%配额；使用gpt-4o-mini降低成本 |
| **LLM幻觉生成非法JSON** | 种子验证失败 | Round-trip验证过滤；仅通过验证的种子进入种子池 |

---

*本文档记录所有已确认的设计决策，是后续代码实现的唯一真实来源。*
