# CJSON-MAST 项目问题与解决记录

## 1. 网络下载问题（GitHub 访问超时）

**现象**：
- `wget` 命令不存在
- `curl` 从 GitHub 下载 tar.gz 超时（60s 仅完成 51%）
- `git clone` 返回 RPC 失败

**解决**：
使用 Python `urllib` 直接从 `raw.githubusercontent.com` 下载单个文件，设置 300s 超时：

```python
import urllib.request, socket
socket.setdefaulttimeout(300)

def download(url, path):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=300) as resp:
        with open(path, 'wb') as f:
            f.write(resp.read())

download('https://raw.githubusercontent.com/DaveGamble/cJSON/v1.7.18/cJSON.c', './cJSON.c')
download('https://raw.githubusercontent.com/DaveGamble/cJSON/v1.7.18/cJSON.h', './cJSON.h')
```

---

## 2. Docker Daemon 未启动

**现象**：
```
Cannot connect to the Docker daemon at unix:///var/run/docker.sock.
```

**解决**：
在 macOS 上手动启动 Docker Desktop 应用，等待守护进程就绪后验证：
```bash
docker info > /dev/null 2>&1 && echo "Docker daemon is running"
```

---

## 3. Docker Hub 镜像拉取超时

**现象**：
```
dial tcp [2a03:2880:f117:83:face:b00c:0:25de]:443: i/o timeout
```

**解决**：
修改 Dockerfile 使用 DaoCloud 镜像代理：
```dockerfile
FROM m.daocloud.io/docker.io/library/debian:bookworm-slim
```

其他可选镜像源：
- `registry.cn-hangzhou.aliyuncs.com/library/debian:bookworm-slim`（需确认权限）
- `docker.mirrors.ustc.edu.cn/library/debian:bookworm-slim`
- `hub-mirror.c.163.com/library/debian:bookworm-slim`

---

## 4. Debian APT 源 502 Bad Gateway

**现象**：
Docker 构建时 `apt-get install` 阶段报错：
```
E: Failed to fetch http://deb.debian.org/debian/pool/main/g/gcc-defaults/...
502 Bad Gateway
```

**解决**：
在 Dockerfile 的 `apt-get update` 之前替换为国内 apt 源：
```dockerfile
RUN sed -i 's|http://deb.debian.org|http://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y \
    gcc libc-dev valgrind python3 \
    && rm -rf /var/lib/apt/lists/*
```

---

## 5. Docker 内编译找不到头文件

**现象**：
```
harness.c:4:10: fatal error: cJSON.h: No such file or directory
```

**解决**：
确保 `-I` 参数路径与 volume 挂载路径一致：
```bash
# 错误：-I/cjson （漏了 /workspace 前缀）
# 正确：
gcc -I/workspace/cjson templates/harness.c cjson/cJSON.c -o test
```

对应 Docker 命令：
```bash
docker run --rm \
  -v /Users/.../vendor/cjson:/workspace/cjson \
  -v /Users/.../templates:/workspace/templates \
  -w /workspace cjson-test-env \
  gcc -I/workspace/cjson templates/harness.c cjson/cJSON.c -o test
```

---

---

## 6. openai 包未安装导致 Agent 导入失败

**现象**：
```python
from cjson_mast.agents.structure import StructureAgent
# ModuleNotFoundError: No module named 'openai'
```

**解决**：
将 `import openai` 改为可选导入，缺失时自动降级：

```python
try:
    import openai
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False

class LLMGenerator:
    def __init__(self, config: LLMConfig):
        self.config = config
        self._client = None

    @property
    def client(self):
        if self._client is None and _OPENAI_AVAILABLE and self.config.enabled:
            self._client = openai.OpenAI(api_key=self.config.api_key, ...)
        return self._client
```

---

## 7. pytest 安装超时（pip proxy error）

**现象**：
```
ProxyError('Cannot connect to proxy.', TimeoutError('_ssl.c:990: The handshake operation timed out'))
```

**解决**：
使用阿里云 PyPI 镜像：
```bash
pip install pytest --index-url https://mirrors.aliyun.com/pypi/simple/
```

---

## 8. 单元测试：超出范围的 depth 被忽略而非裁剪

**现象**：
`test_llm_params_validation` 失败，`structure_max_depth: 300` 被直接忽略，导致 KeyError。

**解决**：
将范围校验从"条件过滤"改为"强制裁剪（clamp）"：

```python
# 修改前：超出范围直接忽略
if 1 <= depth <= 200:
    validated["structure_max_depth"] = depth

# 修改后：超出范围强制裁剪到边界
validated["structure_max_depth"] = max(1, min(200, depth))
```

---

## 9. 边界值池中的非法 JSON 字符串

**现象**：
`boundary_patterns` 中 `('"a" * 1000', "long_string")` 不是有效的 JSON 字符串字面量。

**解决**：
在 Python 层面执行字符串乘法，生成实际的超长字符串：
```python
('"' + 'a' * 1000 + '"', "long_string")
```

---

## 10. macOS 本地缺少 Valgrind

**现象**：
```
FileNotFoundError: [Errno 2] No such file or directory: 'valgrind'
```

**解决**：
Valgrind 仅用于 Docker 环境。本地 fallback 路径跳过 Valgrind，仅执行编译 + 运行 + gcov。Docker 镜像中已安装 Valgrind。

---

## 11. Valgrind XML kind 值格式不匹配

**现象**：
`kind="DefinitelyLost"` 的泄漏未被识别，因为 `"Leak" in "DefinitelyLost"` 为 False。

**解决**：
将条件从 `"Leak" in kind_text` 改为 `"Lost" in kind_text`，兼容 `Leak_DefinitelyLost` 和 `DefinitelyLost` 两种格式：

```python
# 修改前
if "Leak" in kind_text:

# 修改后
if "Lost" in kind_text:
```

---

## 12. jinja2 / matplotlib 未安装

**现象**：
```python
ModuleNotFoundError: No module named 'jinja2'
```

**解决**：
```bash
pip install jinja2 matplotlib --index-url https://mirrors.aliyun.com/pypi/simple/
```

---

## 13. LangGraph state 中 Seed 对象序列化后变为 dict

**现象**：
```python
TypeError: 'Seed' object is not subscriptable
```

**解决**：
在 execute_tests 中兼容两种格式：
```python
if hasattr(seed, "raw_input"):
    raw_input = seed.raw_input
else:
    raw_input = seed["raw_input"]
```

---

## 14. StructureAgent max_depth=100 导致指数级 JSON 膨胀

**现象**：
生成节点运行 30s+ 超时，递归深度 100 时 JSON 树呈指数级增长。

**解决**：
修改深度选择权重，让较小深度更可能被选中：
```python
weights = [self.depth_success_rate.get(d, 1.0) / max(d, 1)
           for d in available_depths]
```

---

## 15. analyze_results 未计算 new_paths_found 导致路由器误判收敛

**现象**：
端到端测试只运行 1 轮就停止，`should_continue_router` 判断为 "report"，因为 `test_results` 中缺少 `new_paths_found` 字段。

**解决**：
在 `analyze_results` 中添加覆盖率对比逻辑：

```python
# 计算新增覆盖率
existing = _dict_to_coverage_map(state.get("coverage_map", {}))
prev_total_covered = sum(len(fc.covered_lines) for fc in existing.function_coverage.values())
for name, fc in existing.function_coverage.items():
    coverage_map.update(name, fc.covered_lines, fc.total_lines)

curr_total_covered = sum(len(fc.covered_lines) for fc in coverage_map.function_coverage.values())
new_paths = max(0, curr_total_covered - prev_total_covered)

# 标记 test_results（供路由器使用）
for result in results:
    result["new_paths_found"] = new_paths
    result["new_crash_found"] = new_crash > 0
```

---

## 16. LLM 环境变量名不匹配

**现象**：
用户已配置 `BAILIAN_API_KEY` 但代码读取 `DASHSCOPE_API_KEY`，导致 API key 为空。

**解决**：
在 `LLMConfig` 中按优先级读取多个变量名：
```python
api_key: str = field(default_factory=lambda: os.environ.get(
    "DASHSCOPE_API_KEY",
    os.environ.get("BAILIAN_API_KEY",
    os.environ.get("OPENAI_API_KEY", ""))
))
```

---

## 17. qwen 返回复杂 JSON 无法被 `split("\n")` 正确提取

**现象**：
qwen 返回的嵌套 JSON 对象包含特殊字符，`response.split("\n")` 后 `json.loads` 报 `Extra data`。

**解决**：
新增 `extract_json_objects()` 函数，通过括号匹配（跟踪字符串状态和转义字符）提取 JSON：
```python
def extract_json_objects(text: str) -> list:
    results = []
    i = 0
    while i < len(text):
        if text[i] in ('{', '['):
            depth = 1
            start = i
            i += 1
            in_string, escape = False, False
            while i < len(text) and depth > 0:
                ch = text[i]
                if escape: escape = False
                elif ch == '\\' and in_string: escape = True
                elif ch == '"': in_string = not in_string
                elif not in_string:
                    if ch in ('{', '['): depth += 1
                    elif ch in ('}', ']'):
                        depth -= 1
                        if depth == 0: results.append(text[start:i+1])
                i += 1
        i += 1
    return results
```

---

## 快速参考：当前 Dockerfile

```dockerfile
FROM m.daocloud.io/docker.io/library/debian:bookworm-slim

RUN sed -i 's|http://deb.debian.org|http://mirrors.aliyun.com|g' /etc/apt/sources.list.d/debian.sources \
    && apt-get update && apt-get install -y \
    gcc libc-dev valgrind python3 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
ENV CFLAGS="-fprofile-arcs -ftest-coverage -g -O0"
```
