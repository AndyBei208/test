import docker
import json
import os
import re
import subprocess
import tempfile
import time
from typing import Dict, Optional


class DockerRunner:
    """Docker执行器"""

    def __init__(self, image: str = "cjson-test-env"):
        self.image = image
        try:
            self.client = docker.from_env()
        except Exception:
            self.client = None

    def compile_and_run(
        self,
        harness_code: str,
        input_data: str,
        mode: str = "--execute",
        cjson_dir: str = "/Users/andrewli/Desktop/test/vendor/cjson"
    ) -> dict:
        """
        在 Docker 中编译并执行测试。

        Returns:
            dict: {
                "compile_ok": bool,
                "compile_stderr": str,
                "returncode": int,
                "stdout": str,
                "stderr": str,
                "crashed": bool,
                "timeout": bool,
                "valgrind_ok": bool,
                "valgrind_result": dict,
                "gcov_data": dict
            }
        """
        if self.client is None:
            return self._local_fallback(harness_code, input_data, mode, cjson_dir)

        with tempfile.TemporaryDirectory() as tmpdir:
            # 写入文件
            harness_path = os.path.join(tmpdir, "harness.c")
            with open(harness_path, "w") as f:
                f.write(harness_code)

            input_path = os.path.join(tmpdir, "input.txt")
            with open(input_path, "w") as f:
                f.write(input_data)

            # 复制 cJSON 源码到临时目录
            import shutil
            cjson_src = os.path.join(tmpdir, "cJSON.c")
            cjson_hdr = os.path.join(tmpdir, "cJSON.h")
            shutil.copy(os.path.join(cjson_dir, "cJSON.c"), cjson_src)
            shutil.copy(os.path.join(cjson_dir, "cJSON.h"), cjson_hdr)

            # 编译
            compile_result = self._docker_run(
                ["gcc", "-fprofile-arcs", "-ftest-coverage", "-g", "-O0",
                 "harness.c", "cJSON.c", "-o", "test", "-I."],
                tmpdir,
                timeout=30
            )

            if compile_result["returncode"] != 0:
                return {
                    "compile_ok": False,
                    "compile_stderr": compile_result.get("stderr", ""),
                    "returncode": -1,
                    "stdout": "",
                    "stderr": compile_result.get("stderr", ""),
                    "crashed": False,
                    "timeout": False,
                    "valgrind_ok": True,
                    "valgrind_result": {},
                    "gcov_data": {}
                }

            # 执行
            exec_result = self._docker_run(["./test", mode, "input.txt"], tmpdir, timeout=5)

            # Valgrind
            valgrind_result = self._docker_run(
                ["valgrind", "--xml=yes", "--xml-file=valgrind.xml",
                 "./test", mode, "input.txt"],
                tmpdir, timeout=10
            )

            # gcov - 同时收集 harness.c 和 cJSON.c
            self._docker_run(["gcov", "harness.c"], tmpdir, timeout=10)
            self._docker_run(["gcov", "cJSON.c"], tmpdir, timeout=10)

            # 收集结果
            return self._collect_results(tmpdir, exec_result, valgrind_result)

    def _docker_run(self, cmd, workdir, timeout=30) -> dict:
        try:
            output = self.client.containers.run(
                self.image,
                command=cmd,
                volumes={workdir: {"bind": "/workspace", "mode": "rw"}},
                working_dir="/workspace",
                remove=True,
                timeout=timeout,
                stdout=True,
                stderr=True
            )
            return {
                "returncode": 0,
                "stdout": output.decode("utf-8", errors="replace"),
                "stderr": "",
                "timeout": False
            }
        except Exception as e:
            stderr_str = str(e)
            return {
                "returncode": -1,
                "stdout": "",
                "stderr": stderr_str,
                "timeout": "timeout" in stderr_str.lower() or "Read timed out" in stderr_str
            }

    def _collect_results(self, tmpdir: str, exec_result: dict, valgrind_result: dict) -> dict:
        """收集执行结果"""
        # 解析 Valgrind XML
        valgrind_xml_path = os.path.join(tmpdir, "valgrind.xml")
        valgrind_data = {}
        if os.path.exists(valgrind_xml_path):
            from ..graph.nodes.valgrind import parse_valgrind_xml
            valgrind_data = parse_valgrind_xml(valgrind_xml_path)

        # 解析 gcov - harness.c 全文件，cJSON.c 按函数拆分
        from ..graph.nodes.coverage import parse_gcov_file, collect_function_coverage
        from ..llm.coverage_parser import extract_function_ranges

        gcov_data = {}
        # harness.c: 全文件统计
        gcov_path = os.path.join(tmpdir, "harness.c.gcov")
        if os.path.exists(gcov_path):
            covered_lines, total_lines = parse_gcov_file(gcov_path)
            gcov_data["harness"] = {
                "covered_lines": list(covered_lines),
                "total_lines": total_lines,
                "coverage_rate": len(covered_lines) / max(total_lines, 1)
            }

        # cJSON.c: 按函数拆分
        func_ranges = extract_function_ranges()
        if func_ranges:
            func_cov = collect_function_coverage(tmpdir, "cJSON.c", func_ranges)
            for func_name, data in func_cov.items():
                gcov_data[f"cJSON_{func_name}"] = {
                    "covered_lines": data["covered_lines"],
                    "total_lines": data["total_lines"],
                    "coverage_rate": len(data["covered_lines"]) / max(data["total_lines"], 1),
                    "start_line": data.get("start_line", 0),
                    "end_line": data.get("end_line", 0),
                }

        # 崩溃检测
        crashed = exec_result["returncode"] < 0 or (
            exec_result["returncode"] != 0 and
            "Assertion" in exec_result.get("stderr", "")
        )

        return {
            "compile_ok": True,
            "compile_stderr": "",
            "returncode": exec_result["returncode"],
            "stdout": exec_result.get("stdout", ""),
            "stderr": exec_result.get("stderr", ""),
            "crashed": crashed,
            "timeout": exec_result.get("timeout", False),
            "valgrind_ok": valgrind_data.get("ok", True),
            "valgrind_result": valgrind_data,
            "gcov_data": gcov_data
        }

    def _local_fallback(self, harness_code, input_data, mode, cjson_dir):
        """本地执行 fallback（Docker 不可用时）"""
        with tempfile.TemporaryDirectory() as tmpdir:
            harness_path = os.path.join(tmpdir, "harness.c")
            with open(harness_path, "w") as f:
                f.write(harness_code)

            input_path = os.path.join(tmpdir, "input.txt")
            with open(input_path, "w") as f:
                f.write(input_data)

            # 复制 cJSON 源码
            import shutil
            shutil.copy(os.path.join(cjson_dir, "cJSON.c"), tmpdir)
            shutil.copy(os.path.join(cjson_dir, "cJSON.h"), tmpdir)

            # 本地编译
            compile_cmd = [
                "gcc", "-fprofile-arcs", "-ftest-coverage", "-g", "-O0",
                "harness.c", "cJSON.c", "-o", "test", "-I."
            ]
            compile_proc = subprocess.run(
                compile_cmd, cwd=tmpdir,
                capture_output=True, text=True, timeout=30
            )

            if compile_proc.returncode != 0:
                return {
                    "compile_ok": False,
                    "compile_stderr": compile_proc.stderr,
                    "returncode": -1, "stdout": "", "stderr": compile_proc.stderr,
                    "crashed": False, "timeout": False,
                    "valgrind_ok": True, "valgrind_result": {}, "gcov_data": {}
                }

            # 本地执行
            exec_proc = subprocess.run(
                ["./test", mode, "input.txt"], cwd=tmpdir,
                capture_output=True, text=True, timeout=5
            )

            # 本地 gcov - 同时收集 harness.c 和 cJSON.c
            subprocess.run(["gcov", "harness.c"], cwd=tmpdir, capture_output=True, timeout=10)
            subprocess.run(["gcov", "cJSON.c"], cwd=tmpdir, capture_output=True, timeout=10)

            # 解析 gcov - harness.c 全文件，cJSON.c 按函数拆分
            from ..graph.nodes.coverage import parse_gcov_file, collect_function_coverage
            from ..llm.coverage_parser import extract_function_ranges

            gcov_data = {}
            gcov_path = os.path.join(tmpdir, "harness.c.gcov")
            if os.path.exists(gcov_path):
                covered_lines, total_lines = parse_gcov_file(gcov_path)
                gcov_data["harness"] = {
                    "covered_lines": list(covered_lines),
                    "total_lines": total_lines,
                    "coverage_rate": len(covered_lines) / max(total_lines, 1)
                }

            func_ranges = extract_function_ranges()
            if func_ranges:
                func_cov = collect_function_coverage(tmpdir, "cJSON.c", func_ranges)
                for func_name, data in func_cov.items():
                    gcov_data[f"cJSON_{func_name}"] = {
                        "covered_lines": data["covered_lines"],
                        "total_lines": data["total_lines"],
                        "coverage_rate": len(data["covered_lines"]) / max(data["total_lines"], 1),
                    }

            crashed = exec_proc.returncode < 0 or (
                exec_proc.returncode != 0 and "Assertion" in exec_proc.stderr
            )

            return {
                "compile_ok": True,
                "compile_stderr": "",
                "returncode": exec_proc.returncode,
                "stdout": exec_proc.stdout,
                "stderr": exec_proc.stderr,
                "crashed": crashed,
                "timeout": False,
                "valgrind_ok": True,
                "valgrind_result": {},
                "gcov_data": gcov_data
            }
