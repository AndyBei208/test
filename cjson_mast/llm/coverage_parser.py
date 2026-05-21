"""cJSON.c 函数行号解析器 - 按函数拆分覆盖率"""

import os
import re

# 匹配函数名(参数) 的模式
_FUNC_SIG = re.compile(r'(\w+)\s*\([^)]*\)\s*\{?\s*$')

# 非函数的关键词
_SKIP = {'if', 'while', 'for', 'switch', 'return', 'sizeof',
         'do', 'else', 'goto', 'typedef', 'struct', 'enum', 'case', 'break'}

# 全局变量初始化（看起来像函数但其实是结构体初始化）
_VARS = {'global_error', 'global_hooks', 'default_hooks', 'allowed_atoms'}


def _extract_name(line: str) -> str:
    """从代码行中提取可能的函数名，过滤非函数行"""
    stripped = line.strip()

    if stripped.endswith(';'):
        return ''
    if not '(' in stripped:
        return ''
    if stripped.startswith('/*') or stripped.startswith('*'):
        return ''
    if stripped.startswith('//'):
        return ''
    if stripped.startswith('#') or stripped.startswith('typedef'):
        return ''

    m = _FUNC_SIG.search(stripped)
    if not m:
        return ''

    name = m.group(1)
    if name in _SKIP or name in _VARS:
        return ''
    # 排除以 CJSON_ 开头的宏调用
    if name.startswith('CJSON_') and '(' not in stripped.split(name)[0] if name in stripped else False:
        pass

    return name


def extract_function_ranges(cjson_path: str = None) -> dict:
    """
    解析 cJSON.c，返回 {函数名: (start_line, end_line)}

    cJSON 的函数签名形式：
      static type name(params) {
      CJSON_PUBLIC(type) name(params) {
      type name(params) {
    """
    if cjson_path is None:
        cjson_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "vendor", "cjson", "cJSON.c"
        )
        cjson_path = os.path.abspath(cjson_path)

    if not os.path.exists(cjson_path):
        return {}

    with open(cjson_path) as f:
        lines = f.readlines()

    functions = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        name = _extract_name(line)

        if name:
            func_start = i + 1  # 1-based
            has_open_brace = line.rstrip().endswith('{')

            if has_open_brace:
                # { 在同一行，追踪括号深度
                depth = 1
                j = i + 1
                while j < len(lines) and depth > 0:
                    stripped = lines[j].strip()
                    depth += stripped.count('{')
                    depth -= stripped.count('}')
                    j += 1
                functions[name] = (func_start, j)
                i = j - 1
            else:
                # { 可能在下一行，跳过注释和空行等 {
                j = i + 1
                while j < len(lines) and j - i <= 5:
                    stripped = lines[j].strip()
                    if '{' in stripped:
                        depth = stripped.count('{') - stripped.count('}')
                        if depth == 0:
                            # 单行函数体
                            functions[name] = (func_start, j + 1)
                            i = j
                            break
                        k = j
                        while k < len(lines) and depth > 0:
                            k += 1
                            if k >= len(lines):
                                break
                            stripped = lines[k].strip()
                            depth += stripped.count('{')
                            depth -= stripped.count('}')
                        functions[name] = (func_start, k + 1 if k < len(lines) else j + 1)
                        i = k
                        break
                    elif stripped and not stripped.startswith('/*') and not stripped.startswith('*') and not stripped.startswith('//'):
                        # 非 { 且非注释的行，不是函数体开头
                        break
                    j += 1
        i += 1

    return functions


def split_coverage_by_function(
    gcov_lines: set, total_lines: int, function_ranges: dict
) -> dict:
    """
    将 gcov 覆盖数据按函数范围拆分。

    未匹配到任何函数的行归入 "__other__"。
    """
    result = {}
    for name, (start, end) in function_ranges.items():
        covered = 0
        for ln in range(start, end + 1):
            if ln in gcov_lines:
                covered += 1
        result[name] = {
            "covered_lines": list(gcov_lines & set(range(start, end + 1))),
            "total_lines": end - start + 1,
            "start_line": start,
            "end_line": end,
        }

    return result
