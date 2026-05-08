# CJSON-MAST 项目进度报告

**最后更新**: 2026-05-08

---

## Phase 1: 基础骨架（已完成）

### 实现内容

| 文件 | 状态 | 说明 |
|------|------|------|
| `cjson_mast/config.py` | 已创建 | `MASTConfig`, `StructureConfig`, `BoundaryConfig`, `MutationConfig`, `LLMConfig` |
| `cjson_mast/models/seed.py` | 已创建 | `Seed` 数据类（含 UUID、source、agent_type、metadata） |
| `cjson_mast/models/coverage.py` | 已创建 | `CoverageMap` + `FunctionCoverage`（含 `find_low_coverage()` 和 `update()`） |
| `cjson_mast/models/performance.py` | 已创建 | `AgentPerformance`（含 `efficiency_score` 属性） |
| `cjson_mast/templates/harness.c` | 已创建 | C 测试 harness（Round-trip + Execute 双模式） |
| `docker/Dockerfile` | 已创建 | Debian bookworm-slim 基础镜像，使用 DaoCloud + 阿里云 apt 源 |
| `vendor/cjson/` | 已创建 | cJSON v1.7.18 源码（cJSON.c + cJSON.h） |
| 目录结构 | 已创建 | `graph/`, `agents/`, `llm/`, `models/`, `executor/`, `reporter/`, `templates/`, `tests/` |

### 验收结果

| 验收项 | 状态 |
|--------|------|
| 项目目录结构完整 | 通过 |
| `config.py` 可导入无报错 | 通过 |
| `Seed`, `CoverageMap`, `AgentPerformance` 可实例化 | 通过 |
| `harness.c` 可在 Docker 中编译通过 | 通过 |
| Docker 镜像构建成功 | 通过 |

### 解决的问题

- GitHub 下载超时 → 使用 Python urllib 从 `raw.githubusercontent.com` 直接下载
- Docker daemon 未运行 → 用户启动 Docker Desktop
- Docker Hub 拉取超时 → 使用 DaoCloud 镜像代理
- Debian apt 源 502 → 替换为阿里云 apt 源
- Docker 内编译找不到头文件 → 修正 `-I` 参数路径

---

## Phase 2: Agent 核心（已完成）

### 实现内容

| 文件 | 状态 | 说明 |
|------|------|------|
| `agents/base.py` | 已创建 | `BaseAgent` 抽象类（`generate` + `get_specialty`） |
| `agents/seed_pool.py` | 已创建 | `SeedPool`（whitebox/greybox/crashes 分区，按覆盖率加权选取，栈哈希去重） |
| `agents/coordinator.py` | 已创建 | `CoordinatorAgent`（Softmax 预算竞争 + 覆盖率缺口加权 + LLM 参数校验） |
| `agents/structure.py` | 已创建 | `StructureAgent`（递归嵌套 JSON 生成 + LLM 轨道定向生成） |
| `agents/boundary.py` | 已创建 | `BoundaryAgent`（硬编码边界值池 + 源码片段分析 LLM 轨道） |
| `agents/mutation.py` | 已创建 | `MutationAgent`（7 种变异算子 + 崩溃历史驱动 LLM 轨道） |
| `llm/generator.py` | 已创建 | `LLMGenerator`（`openai` 可选导入，缺失时自动降级为规则引擎） |
| `llm/validators.py` | 已创建 | 预算比例归一化 + 深度范围裁剪 |
| `tests/test_seed_pool.py` | 已创建 | 4 项种子池测试 |
| `tests/test_coordinator.py` | 已创建 | 5 项 Coordinator 测试 |

### 验收结果

| 验收项 | 状态 |
|--------|------|
| 4 个 Agent 均可独立实例化 | 通过 |
| StructureAgent 能生成深度 1-100 的嵌套 JSON（规则轨道） | 通过 |
| StructureAgent LLM 轨道 | 代码已实现（需 openai 包 + API key） |
| BoundaryAgent 能生成字符串和数字边界值（规则轨道） | 通过 |
| BoundaryAgent LLM 轨道 | 代码已实现（需 openai 包 + API key） |
| MutationAgent 能从种子池选取并变异（规则轨道） | 通过 |
| MutationAgent LLM 轨道 | 代码已实现（需 openai 包 + API key） |
| CoordinatorAgent 预算分配总和严格等于 total_budget | 通过 |
| CoordinatorAgent 能校验并应用 LLM 策略参数 | 通过 |
| LLMGenerator 调用失败时返回空字符串（规则引擎兜底） | 通过 |
| 种子池单元测试全部通过 | **9/9 通过** |

### 解决的问题

- `openai` 包未安装导致 Agent 导入失败 → 改为可选导入，缺失时自动降级
- pytest 安装代理超时 → 使用阿里云 PyPI 镜像
- `test_llm_params_validation` 失败 → 将范围校验从"条件过滤"改为"强制裁剪"
- 边界值池中的非法 JSON 字符串 `('"a" * 1000', ...)` → 改为 Python 字符串乘法生成实际值

---

## Phase 3: 执行环境（已完成）

### 实现内容

| 文件 | 状态 | 说明 |
|------|------|------|
| `executor/docker_runner.py` | 已创建 | `DockerRunner`（Docker 编译 + 执行 + Valgrind + gcov，含本地 fallback） |
| `graph/nodes/coverage.py` | 已创建 | `parse_gcov_file()` + `collect_coverage()`（解析 .gcov 生成 CoverageMap） |
| `graph/nodes/valgrind.py` | 已创建 | `parse_valgrind_xml()`（解析 Valgrind XML，检测泄漏/非法读写） |
| `tests/test_coverage.py` | 已创建 | 2 项覆盖率解析测试 |
| `tests/test_valgrind.py` | 已创建 | 3 项 Valgrind XML 解析测试 |

### 验收结果

| 验收项 | 状态 |
|--------|------|
| DockerRunner 能编译 harness.c + cJSON.c | 通过 |
| 能执行测试并捕获 stdout/stderr | 通过 |
| 能运行 Valgrind 并输出 XML | 通过（Docker 内） |
| 能解析 gcov 输出并生成 CoverageMap | 通过 |
| 能解析 Valgrind XML 并检测泄漏 | 通过 |
| 本地 fallback 可用（当 Docker 不可用时） | 通过 |
| 全量单元测试 | **14/14 通过** |

### 解决的问题

- macOS 本地缺少 Valgrind → Docker 环境提供 Valgrind，本地 fallback 跳过 Valgrind
- Valgrind XML `kind="DefinitelyLost"` 不包含 `"Leak"` → 条件改为 `"Lost" in kind_text`
- 边界值池中的非法 JSON 字符串 → 改为 Python 字符串乘法生成实际值

---

## Phase 4: LangGraph 编排（已完成）

### 实现内容

| 文件 | 状态 | 说明 |
|------|------|------|
| `graph/state.py` | 已创建 | `MASTState` TypedDict（调度层/种子层/执行层/覆盖率层/输出层） |
| `graph/nodes/dispatch.py` | 已创建 | `coordinator_dispatch`（Softmax 预算分配，覆盖率缺口加权） |
| `graph/nodes/generate.py` | 已创建 | `generate_node`（StructureAgent + BoundaryAgent + MutationAgent 并行生成） |
| `graph/nodes/execute.py` | 已创建 | `execute_tests`（Docker 批量编译执行所有种子） |
| `graph/nodes/analyze.py` | 已创建 | `analyze_results`（崩溃去重、覆盖率更新、Agent 绩效统计） |
| `graph/nodes/report.py` | 已创建 | `generate_report`（调用 reporter 生成 JSON + HTML） |
| `graph/edges/routers.py` | 已创建 | `should_continue_router`（收敛判断：max_rounds 或 coverage_stall） |
| `graph/builder.py` | 已创建 | `build_test_graph()`（StateGraph 组装：5 节点 + 条件边） |
| `cli.py` | 已创建 | CLI 入口（`--rounds`, `--budget`, `--output`） |
| `reporter/json_reporter.py` | 已创建 | `generate_json_report()`（结构化 JSON 输出） |
| `reporter/html_reporter.py` | 已创建 | `generate_html_report()`（matplotlib 覆盖率趋势图 + jinja2 模板） |

### 验收结果

| 验收项 | 状态 |
|--------|------|
| `build_test_graph()` 返回可编译的 StateGraph | 通过 |
| Graph 能完成至少 1 轮迭代（dispatch → generate → execute → analyze） | 通过（7.6s 完成 1 轮） |
| 条件边能正确判断收敛 | 通过（max_rounds 触发 report，新覆盖率触发 dispatch） |
| CLI 能运行并输出结果 | 通过（`python -m cjson_mast.cli --rounds 1 --budget 3`） |
| 输出 results.json + report.html | 通过 |
| 全量单元测试 | **14/14 通过** |

### 解决的问题

- `jinja2`/`matplotlib` 未安装 → 使用阿里云 PyPI 镜像安装
- `TypeError: 'Seed' object is not subscriptable`（LangGraph state 序列化）→ execute_tests 兼容 Seed 对象和 dict 两种格式
- StructureAgent `max_depth=100` 时指数级 JSON 膨胀导致超时 → 深度权重改为 `1.0/d`，偏向较小深度

---

## Phase 5: 报告系统（已完成）

### 实现内容

| 文件 | 状态 | 说明 |
|------|------|------|
| `reporter/json_reporter.py` | 已验证 | `generate_json_report()`（meta/summary/coverage/agent_performance/crashes/seed_pool_stats） |
| `reporter/html_reporter.py` | 已验证 | `generate_html_report()`（jinja2 模板 + matplotlib 覆盖率趋势图 base64） |
| `tests/test_reporter.py` | 已创建 | 4 项报告测试（JSON 结构、空状态、HTML 含图、无趋势图） |

### 验收结果

| 验收项 | 状态 |
|--------|------|
| `generate_json_report()` 输出合法 JSON | 通过（`json.loads` 验证通过） |
| `generate_html_report()` 输出可浏览器打开的 HTML | 通过（含 DOCTYPE + 完整 HTML 结构） |
| HTML 包含覆盖率趋势图（matplotlib 生成） | 通过（base64 PNG 约 53KB） |
| HTML 包含 Agent 绩效对比表 | 通过（StructureAgent/BoundaryAgent/MutationAgent 均显示） |
| HTML 包含崩溃列表 | 通过（SIGSEGV 崩溃正确渲染） |
| 全量单元测试 | **18/18 通过** |

---

## Phase 6: 集成测试（已完成）

### 测试内容

| 测试项 | 状态 | 说明 |
|--------|------|------|
| 全量单元测试 | 通过 | **18/18 通过** |
| LLM 兜底测试 | 通过 | `openai` 未安装时，`LLMGenerator.complete()` 返回 `""`，规则引擎 100% 接管 |
| 端到端单轮测试 | 通过 | `python -m cjson_mast.cli --rounds 1 --budget 3` 成功 |
| 端到端多轮测试 | 通过 | 3 轮完成，覆盖率 50.68% → 53.42%，耗时 6.0s |
| HTML 报告验证 | 通过 | `report.html` 可浏览器打开，含趋势图、Agent 表、崩溃列表 |
| JSON 报告验证 | 通过 | `results.json` 合法 JSON，结构完整 |
| 崩溃发现 | 未触发 | cJSON v1.7.18 为成熟库，未发现新崩溃（plan.md 已预见此风险） |

### 关键修复

- **analyze_results 中 `new_paths_found` 未计算** → 添加覆盖率对比逻辑，正确计算新增覆盖行数
- **analyze_results 中 `new_crash_found` 未标记** → 添加崩溃计数对比，正确标记 test_results

### 运行时验证结果

```
Multi-round E2E: 6.0s
Rounds completed: 3
Coverage trend:
  Round 1: harness 50.68%
  Round 2: harness 53.42%  (+2.74%)
  Round 3: harness 53.42%  (收敛)
Seed pool: whitebox=4, greybox=1
Report: JSON=1678 bytes, HTML=42510 bytes
```

---

## 项目总结

| Phase | 状态 |
|-------|------|
| Phase 1: 基础骨架 | 完成 |
| Phase 2: Agent 核心 | 完成 |
| Phase 3: 执行环境 | 完成 |
| Phase 4: LangGraph 编排 | 完成 |
| Phase 5: 报告系统 | 完成 |
| Phase 6: 集成测试 | 完成 |
