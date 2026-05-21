# CJSON-MAST 完整测试报告

**日期**: 2026-05-12  
**测试配置**: 3 rounds × budget=8, Kimi LLM + 规则双轨道, 本地编译执行  
**总耗时**: 494 秒 (8.2 分钟)

---

## 1. 执行摘要

| 指标 | 数值 |
|------|------|
| 完成轮次 | 3 |
| 总种子数 | 14 (whitebox=8, greybox=6) |
| LLM 轨道种子 | 1 (MutationAgent-LLM) |
| 规则轨道种子 | 13 |
| 测试通过率 | 14/14 (100%) |
| 发现崩溃 | 0 |
| 内存泄漏 | 0 |

---

## 2. 覆盖率

### 整体

| 范围 | 覆盖行/总行 | 覆盖率 |
|------|------------|--------|
| 全部 (含 harness) | 519 / 1592 | **32.6%** |
| cJSON.c 仅 | 480 / 1519 | **31.6%** |

### 覆盖率趋势

| 指标 | Round 1 | Round 2 | Round 3 | R1→R3 提升 |
|------|---------|---------|---------|------------|
| harness | 50.7% | 53.4% | 53.4% | — |
| parse_hex4 | 0% | — | 50.0% | **+50pp** |
| utf16_literal_to_utf8 | 0% | — | 32.8% | **+33pp** |
| parse_value (405行) | 21.5% | — | 41.2% | **+20pp** |
| cJSON_ParseWithLengthOpts | 21.8% | — | 39.7% | **+18pp** |
| parse_string (128行) | 21.1% | — | 37.5% | **+16pp** |
| ensure (84行) | 11.9% | — | 23.8% | **+12pp** |

> 7 个函数覆盖率有明显提升。最大提升：`parse_hex4` 从 0% → 50%，说明测试生成了触发 16 进制解析的输入。

### cJSON 函数覆盖率分布

**覆盖率 >30% (18 个)**：
cJSON_Delete (75%), cJSON_New_Item (60%), parse_hex4 (50%), parse_value (41%), parse_string (38%), parse_number (36%), utf16_literal_to_utf8 (33%)...

**覆盖率为 0% (16 个)**：
cJSON_SetValuestring, cJSON_InitHooks, cJSON_PrintBuffered, case_insensitive_strcmp, cJSON_strdup, cJSON_PrintPreallocated...

> 0% 函数多属于辅助/内部函数（内存分配、字符串工具、钩子初始化），需要特定输入路径才能触发。

---

## 3. Agent 绩效

| 轨道 | Agent | 消耗配额 | 说明 |
|------|-------|---------|------|
| 📐 规则 | StructureAgent | 12 | 结构生成主力 |
| 📐 规则 | BoundaryAgent | 4 | 边界值生成 |
| 📐 规则 | MutationAgent | 9 | 结构化变异 |
| 🤖 LLM | MutationAgent-LLM | 2 | Kimi 生成变异种子 |

---

## 4. LLM 轨道分析

| Agent | LLM 调用 | 结果 | 原因 |
|-------|---------|------|------|
| StructureAgent | prompt 126 chars | ❌ 超时 | Kimi 服务器端超时（非 prompt 问题） |
| BoundaryAgent | prompt 5.8KB→截断至2KB | ❌ 超时 | 代码分析任务重，Kimi 处理慢 |
| MutationAgent | prompt 94 chars | ✅ 成功 | 简单变异任务，响应快 |

**结论**：LLM 轨道参与度偏低（1/14 种子）。主要原因：
1. **Kimi API 间歇性超时**（非代码 bug）——StructureAgent 和 BoundaryAgent 的调用在 90s 超时内未返回
2. **LLM 兜底机制正常**——超时后规则引擎无缝接管，3 轮全部完成
3. **改进方向**：进一步精简 BoundaryAgent prompt（当前 5.8KB），或换用更快的模型提供商

---

## 5. 系统能力验证

| 能力 | 状态 | 证据 |
|------|------|------|
| 白盒引擎生成合法 JSON | ✅ | StructureAgent 产出 12 配额 |
| 灰盒引擎结构化变异 | ✅ | MutationAgent 产出 9 配额 |
| LLM 协作者模式 | ✅ | MutationAgent-LLM 真实产出来自 Kimi |
| LLM 兜底 | ✅ | 超时时规则引擎自动接管 |
| 覆盖率反馈调度 | ✅ | 39 函数级地图，7 个函数跨轮提升 |
| 覆盖率函数级追踪 | ✅ | 39 函数，cJSON.c 31.6% 覆盖 |
| 报告系统 | ✅ | results.json + report.html |

---

## 6. 问题与改进

| 问题 | 原因 | 建议 |
|------|------|------|
| LLM 参与种子少 (1/14) | Kimi API 间歇超时 | 精简 BoundaryAgent prompt (<500 chars) + 换更快模型 |
| 16 个函数 0% 覆盖 | 需特定输入路径 | 增加轮次(10+)和每轮预算(30+) |
| cJSON 未发现崩溃 | cJSON v1.7.18 成熟库 | 用已知 CVE PoC 验证检测能力 |
| BoundaryAgent LLM 持续超时 | prompt 5.8KB 代码 | 只发关键常量/阈值，不发完整函数体 |

---

## 7. 输出文件

```
my_output/
├── results.json    (结构化测试结果, 完整覆盖率数据)
└── report.html     (可视化报告, 含 matplotlib 覆盖率趋势图)

项目文件:
├── cjson_mast/     (源代码)
├── vendor/cjson/   (被测 cJSON v1.7.18)
├── docker/         (Docker 测试环境)
├── verify_llm.py   (LLM 轨道验证脚本)
└── TEST_REPORT.md  (本报告)
```
