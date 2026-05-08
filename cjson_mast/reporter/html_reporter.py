import base64
import io
from typing import Any

import jinja2


def generate_html_report(state: dict) -> str:
    """生成 report.html"""
    # 1. 生成覆盖率趋势图
    coverage_trend = state.get("coverage_trend", [])
    coverage_img = ""

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        if coverage_trend:
            fig, ax = plt.subplots(figsize=(10, 6))
            first = coverage_trend[0]
            for func_name in first.keys():
                if func_name == "round":
                    continue
                rounds = [t["round"] for t in coverage_trend if func_name in t]
                rates = [t.get(func_name, 0) for t in coverage_trend if func_name in t]
                if rounds:
                    ax.plot(rounds, rates, label=func_name, marker="o")
            ax.set_xlabel("Round")
            ax.set_ylabel("Coverage Rate")
            ax.set_title("Coverage Trend")
            ax.legend()
            ax.grid(True)

            buf = io.BytesIO()
            plt.savefig(buf, format="png")
            buf.seek(0)
            coverage_img = base64.b64encode(buf.read()).decode()
            plt.close()
    except ImportError:
        coverage_img = ""

    # 2. 渲染模板
    template_str = """
<!DOCTYPE html>
<html>
<head><title>CJSON-MAST Report</title>
<style>
body { font-family: Arial, sans-serif; margin: 40px; }
.summary { background: #f0f0f0; padding: 20px; border-radius: 8px; }
.metric { display: inline-block; margin: 10px 20px; }
.metric .value { font-size: 2em; font-weight: bold; color: #333; }
.metric .label { font-size: 0.9em; color: #666; }
.crash { background: #ffe0e0; padding: 10px; margin: 10px 0; border-left: 4px solid #ff4444; }
table { border-collapse: collapse; width: 100%; margin: 20px 0; }
th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
th { background: #4CAF50; color: white; }
</style>
</head>
<body>
    <h1>CJSON-MAST Test Report</h1>

    <div class="summary">
        <h2>执行摘要</h2>
        <div class="metric">
            <div class="value">{{ meta.total_rounds }}</div>
            <div class="label">总轮次</div>
        </div>
        <div class="metric">
            <div class="value">{{ summary.crashes }}</div>
            <div class="label">崩溃数</div>
        </div>
        <div class="metric">
            <div class="value">{{ meta.total_duration_seconds }}s</div>
            <div class="label">执行时间</div>
        </div>
    </div>

    <h2>Coverage Trend</h2>
    {% if coverage_img %}
    <img src="data:image/png;base64,{{ coverage_img }}" />
    {% else %}
    <p>No coverage data available.</p>
    {% endif %}

    <h2>Agent Performance</h2>
    <table>
        <tr><th>Agent</th><th>Budget Used</th><th>New Paths</th><th>Crashes</th></tr>
        {% for name, perf in agent_performance.items() %}
        <tr>
            <td>{{ name }}</td>
            <td>{{ perf.budget_used }}</td>
            <td>{{ perf.new_paths_found }}</td>
            <td>{{ perf.crashes_found }}</td>
        </tr>
        {% endfor %}
    </table>

    <h2>Crashes</h2>
    {% for crash in crashes %}
    <div class="crash">
        <strong>{{ crash.crash_id }}</strong> - {{ crash.crash_type }}<br>
        Found by: {{ crash.found_by }}<br>
        Input: <code>{{ crash.input[:100] }}{% if crash.input|length > 100 %}...{% endif %}</code>
    </div>
    {% endfor %}
</body>
</html>
"""

    template = jinja2.Template(template_str)
    return template.render(
        meta=report_meta(state),
        summary=report_summary(state),
        agent_performance=state.get("agent_scores", {}),
        crashes=state.get("crash_reports", []),
        coverage_img=coverage_img
    )


def report_meta(state: dict) -> dict:
    return {
        "start_time": state.get("start_time", ""),
        "total_rounds": state.get("current_round", 0),
        "total_duration_seconds": round(state.get("execution_time_total", 0), 1),
    }


def report_summary(state: dict) -> dict:
    return {
        "passed": len([r for r in state.get("test_results", []) if not r.get("crashed")]),
        "crashes": len(state.get("crash_reports", [])),
    }
