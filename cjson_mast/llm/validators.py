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
