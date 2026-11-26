import logging
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from app.config import settings
from app.agent.state import AgentState
from app.agent.nodes import (
    router_node,
    sql_generator_node,
    sql_executor_node,
    rag_retriever_node,
    analytics_node,
    synthesizer_node
)

logger = logging.getLogger(__name__)


# ==================== ROUTING CONDITIONS ====================

def route_after_router(state: AgentState) -> str:
    decision = state.get("decision") or {}
    if decision.get("needs_sql"):
        return "sql_generator_node"
    elif decision.get("needs_rag"):
        return "rag_retriever_node"
    else:
        return "synthesizer_node"


def route_after_sql(state: AgentState) -> str:
    decision = state.get("decision") or {}
    sql_error = state.get("sql_error")
    retry_count = state.get("sql_retry_count", 0)

    # Retry loop if SQL failed and under max retries
    if sql_error and retry_count < settings.MAX_SQL_RETRIES:
        logger.info(f"Retrying SQL generation (retry count {retry_count}/{settings.MAX_SQL_RETRIES}) due to error: {sql_error}")
        return "sql_generator_node"

    if decision.get("needs_rag"):
        return "rag_retriever_node"
    elif decision.get("needs_analytics") and state.get("sql_results"):
        return "analytics_node"
    else:
        return "synthesizer_node"


def route_after_rag(state: AgentState) -> str:
    decision = state.get("decision") or {}
    if decision.get("needs_analytics") and state.get("sql_results"):
        return "analytics_node"
    else:
        return "synthesizer_node"


# ==================== GRAPH BUILDER ====================

def create_workflow_graph(checkpointer=None):
    workflow = StateGraph(AgentState)

    # 1. Add all nodes
    workflow.add_node("router_node", router_node)
    workflow.add_node("sql_generator_node", sql_generator_node)
    workflow.add_node("sql_executor_node", sql_executor_node)
    workflow.add_node("rag_retriever_node", rag_retriever_node)
    workflow.add_node("analytics_node", analytics_node)
    workflow.add_node("synthesizer_node", synthesizer_node)

    # 2. Add entry point
    workflow.set_entry_point("router_node")

    # 3. Add edges and conditional branches
    workflow.add_conditional_edges(
        "router_node",
        route_after_router,
        {
            "sql_generator_node": "sql_generator_node",
            "rag_retriever_node": "rag_retriever_node",
            "synthesizer_node": "synthesizer_node"
        }
    )

    workflow.add_edge("sql_generator_node", "sql_executor_node")

    workflow.add_conditional_edges(
        "sql_executor_node",
        route_after_sql,
        {
            "sql_generator_node": "sql_generator_node",
            "rag_retriever_node": "rag_retriever_node",
            "analytics_node": "analytics_node",
            "synthesizer_node": "synthesizer_node"
        }
    )

    workflow.add_conditional_edges(
        "rag_retriever_node",
        route_after_rag,
        {
            "analytics_node": "analytics_node",
            "synthesizer_node": "synthesizer_node"
        }
    )

    workflow.add_edge("analytics_node", "synthesizer_node")
    workflow.add_edge("synthesizer_node", END)

    # Compile with memory checkpointer by default
    cp = checkpointer or MemorySaver()
    app = workflow.compile(checkpointer=cp)
    return app


# Default singleton compiled graph
agent_app = create_workflow_graph()
