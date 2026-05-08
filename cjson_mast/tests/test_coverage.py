import os
import tempfile

from cjson_mast.graph.nodes.coverage import parse_gcov_file, collect_coverage
from cjson_mast.models.coverage import CoverageMap


def test_parse_gcov_file():
    gcov_content = """        -:    0:Source:harness.c
        -:    1:#include <stdio.h>
        1:    2:int main() {
        1:    3:    printf("hello");
    #####:    4:    return 1;
        1:    5:}
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.gcov', delete=False) as f:
        f.write(gcov_content)
        path = f.name

    covered, total = parse_gcov_file(path)
    os.unlink(path)

    assert total == 4  # lines 2-5
    assert covered == {2, 3, 5}
    assert 4 not in covered  # ##### means uncovered


def test_collect_coverage():
    with tempfile.TemporaryDirectory() as tmpdir:
        gcov_path = os.path.join(tmpdir, "harness.c.gcov")
        with open(gcov_path, 'w') as f:
            f.write("""        -:    0:Source:harness.c
        1:    1:int foo() { return 1; }
    #####:    2:int bar() { return 0; }
""")

        cmap = collect_coverage(tmpdir, ["harness.c"])
        assert "harness" in cmap.function_coverage
        fc = cmap.function_coverage["harness"]
        assert fc.total_lines == 2
        assert fc.covered_lines == {1}
        assert fc.coverage_rate == 0.5
