from langgraph.graph import END, StateGraph

from .nodes.analyze import analyze_results
from .nodes.dispatch import coordinator_dispatch
from .nodes.execute import execute_tests
from .nodes.generate import generate_node
from .nodes.report import generate_report
from .edges.routers import should_continue_router
from .state import MASTState


def build_test_graph() -> StateGraph:
    """构建测试状态机"""
    builder = StateGraph(MASTState)

    # 添加节点
    builder.add_node("dispatch", coordinator_dispatch)
    builder.add_node("generate", generate_node)
    builder.add_node("execute", execute_tests)
    builder.add_node("analyze", analyze_results)
    builder.add_node("report", generate_report)

    # 设置入口
    builder.set_entry_point("dispatch")

    # 添加边
    builder.add_edge("dispatch", "generate")
    builder.add_edge("generate", "execute")
    builder.add_edge("execute", "analyze")

    # 条件边
    builder.add_conditional_edges(
        "analyze",
        should_continue_router,
        {
            "dispatch": "dispatch",
            "report": "report"
        }
    )

    builder.add_edge("report", END)

    return builder.compile()
