import os
import re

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


def collect_function_coverage(gcda_dir: str, source_file: str,
                              function_ranges: dict) -> dict:
    """
    按函数拆分覆盖率数据。

    返回 {函数名: {covered_lines, total_lines, coverage_rate}}
    """
    from ...llm.coverage_parser import split_coverage_by_function

    gcov_file = os.path.join(gcda_dir, f"{os.path.basename(source_file)}.gcov")
    if not os.path.exists(gcov_file):
        return {}

    covered_lines, total_lines = parse_gcov_file(gcov_file)
    return split_coverage_by_function(covered_lines, total_lines, function_ranges)
