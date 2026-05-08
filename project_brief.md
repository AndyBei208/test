# CJSON-MAST 项目概要

## 项目简介
针对 cJSON 库（~1000 行 C 代码，提供 JSON 解析、生成、修改、遍历等完整功能）的自动化测试智能体系统，采用 **Multi-Agent 双引擎协作架构**。

## 核心架构
- **白盒引擎组**：StructureAgent + BoundaryAgent，生成**合法 JSON 种子**（必须通过 Round-trip 验证）
- **灰盒引擎**：MutationAgent，消费合法种子做**结构化变异**（产出可能不合法，不保证 Round-trip 通过）
- **CoordinatorAgent**：预算竞争调度，Softmax 分配 + 覆盖率缺口加权
- **双轨制**：每个 Agent 内部 80% 规则轨道 + 20% LLM 轨道

## 双轨制设计（关键约束）

| Agent | 规则轨道（80%） | LLM 轨道（20%） |
|-------|----------------|----------------|
| StructureAgent | `random.choice` + `json.dumps` 递归生成基础结构 | 基于**覆盖率最低函数**定向生成高难度 JSON 字符串 |
| BoundaryAgent | 硬编码边界值池（字符串/数字边界） | 分析 cJSON **源码片段**发现隐藏阈值，输出结构化阈值列表 |
| MutationAgent | 7 种预定义结构化变异算子 | 基于**崩溃历史**直接生成针对性变异后的 JSON 字符串 |
| CoordinatorAgent | Softmax 预算竞争算法（每轮执行） | 覆盖率**停滞 N 轮时触发**：LLM 出策略参数，代码验证并应用 |

> **关键边界**：CoordinatorAgent 的 LLM **只出策略参数**（预算比例、深度范围等），**不出调度算法本身**。Softmax 预算竞争算法始终由学生代码实现。

## LLM 角色（协作者模式）
- LLM 直接产出**数据**（JSON 字符串、阈值列表、预算比例），不出"怎么做"的代码（生成算法、变异逻辑、调度代码由学生自行实现）
- 规则引擎兜底：LLM 调用失败或超时时，系统 100% 走规则轨道，不依赖 LLM
- LLM 产出需经验证：JSON 必须 Round-trip 通过方可进入种子池；策略参数必须范围检查、归一化

## Test Oracle（4 层测试预言机）
1. **L1 崩溃检测**：SIGSEGV / SIGABRT / SIGFPE / Assertion 失败
2. **L2 Round-trip 验证**：`parse → print → re-parse`，对比两次结构语义等价
3. **L3 Valgrind 内存检测**：`definitely_lost`、`invalid_read`、`invalid_write`
4. **L4 gcov 覆盖率收集**：函数级行覆盖率，驱动下一轮预算分配

## 种子池与流动规则

```
白盒引擎组 (StructureAgent + BoundaryAgent)
    │ 产出: 合法 JSON（通过 Round-trip）
    ▼
┌─────────────────┐
│ whitebox_seeds  │ ← 只有合法种子能进入
└────────┬────────┘
         │ MutationAgent 选取做变异（只能从 whitebox 选取）
         ▼
┌─────────────────┐
│ greybox_seeds   │ ← 变异产出，可能不合法
└─────────────────┘
         │ 执行测试
         ▼
┌─────────────────┐
│ crashes         │ ← 按栈哈希去重存储
└─────────────────┘
```

## 技术栈
- **运行时**：Python 3.10+, LangGraph（状态机编排）, Docker（隔离执行）
- **被测程序**：cJSON (DaveGamble/cJSON)
- **测试工具**：Valgrind（内存检测）, gcov（覆盖率收集）
- **LLM**：OpenAI API (gpt-4o-mini)，仅作为 Agent 的生成后端之一
- **报告**：JSON 结构化数据 + HTML 可视化（matplotlib 趋势图）

## 文件结构

```
cjson_mast/
├── cli.py                    # CLI 入口
├── config.py                 # 全局配置 + LLMConfig
├── agents/                   # 4 个 Agent 实现
│   ├── base.py               # BaseAgent 抽象类
│   ├── coordinator.py        # 预算分配 + LLM 参数应用
│   ├── structure.py          # 结构生成（双轨制）
│   ├── boundary.py           # 边界值生成（双轨制）
│   └── mutation.py           # 结构化变异（双轨制）
├── llm/                      # LLM 增强模块
│   ├── generator.py          # OpenAI API 封装
│   ├── prompts/              # 各 Agent 的 Prompt 模板
│   └── validators.py         # LLM 输出校验（预算比例归一化、范围检查）
├── graph/                    # LangGraph 编排层
│   ├── state.py              # MASTState TypedDict
│   ├── builder.py            # 状态机组装
│   ├── nodes/                # 各节点实现（dispatch/generate/execute/analyze/report）
│   └── edges/                # 条件边路由
├── models/                   # 数据模型（Seed, CoverageMap, AgentPerformance）
├── executor/                 # 执行环境
│   └── docker_runner.py      # Docker 编译 + 执行 + Valgrind + gcov
├── templates/                # C 测试 harness + HTML 报告模板
├── reporter/                 # JSON + HTML 报告生成
└── tests/                    # 单元测试
```

## 关键设计原则
1. **LLM 只出数据，不出算法**：LLM 是 Agent 的"生成后端"之一，调度、验证、反馈逻辑全部由学生代码实现
2. **规则引擎兜底**：LLM 失效时系统可独立运行，不崩溃
3. **验证不可绕过**：所有进入 `whitebox_seeds` 的种子必须 Round-trip 通过
4. **成本可控**：LLM 仅处理 20% 配额；使用 gpt-4o-mini 降低成本
5. **可解释**：LLM 产出记录在 `metadata` 中，实验报告可追溯

## 实施顺序
1. **基础骨架**：项目结构、Docker 环境、C 测试 harness
2. **Agent 核心**：4 个 Agent + LLM 模块（generator + validators）+ 种子池
3. **执行环境**：DockerRunner + gcov 覆盖率解析 + Valgrind XML 解析
4. **LangGraph 编排**：状态机组装、条件边、6 节点图
5. **报告系统**：JSON 报告 + HTML 可视化（含覆盖率趋势图）
6. **集成测试**：端到端验证、LLM 兜底测试、单元测试全量通过

## 关键文件
- `design.md`: 完整设计文档（架构、Agent 类签名、算法、Oracle、数据流示例）
- `plan.md`: 实施计划（6 阶段、验收标准、时间线、依赖清单）
