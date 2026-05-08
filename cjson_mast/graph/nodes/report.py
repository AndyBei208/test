from ...reporter.json_reporter import generate_json_report
from ...reporter.html_reporter import generate_html_report
from ..state import MASTState


def generate_report(state: MASTState) -> MASTState:
    """生成 JSON + HTML 报告"""
    state["results_json"] = generate_json_report(state)
    state["report_html"] = generate_html_report(state)
    return state
