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


def extract_json_objects(text: str) -> list:
    """从LLM响应中通过括号匹配提取JSON对象和数组"""
    results = []
    i = 0
    while i < len(text):
        if text[i] in ('{', '['):
            opener = text[i]
            closer = '}' if opener == '{' else ']'
            depth = 0
            start = i
            in_string = False
            escape = False
            while i < len(text):
                ch = text[i]
                if escape:
                    escape = False
                elif ch == '\\' and in_string:
                    escape = True
                elif ch == '"':
                    in_string = not in_string
                elif not in_string:
                    if ch in ('{', '['):
                        depth += 1
                    elif ch in ('}', ']'):
                        depth -= 1
                        if depth == 0:
                            results.append(text[start:i + 1])
                            break
                i += 1
        i += 1
    return results
