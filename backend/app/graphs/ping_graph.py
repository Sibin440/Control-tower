from __future__ import annotations

from typing import TypedDict
from langgraph.graph import END, START, StateGraph

from app.checkpoint.langgraph_checkpointer import create_checkpointer


class PingGraphState(TypedDict):
    """Minimal state schema for Phase 0 LangGraph execution and checkpoint verification."""

    message: str
    steps: list[str]
    status: str


def validate_node(state: PingGraphState) -> PingGraphState:
    """First node: record validation step."""
    steps = list(state.get("steps", []))
    steps.append("validated")
    return {
        "message": state["message"],
        "steps": steps,
        "status": "validated",
    }


def complete_node(state: PingGraphState) -> PingGraphState:
    """Second node: finalize ping execution."""
    steps = list(state.get("steps", []))
    steps.append("completed")
    return {
        "message": f"ack:{state['message']}",
        "steps": steps,
        "status": "completed",
    }


def build_ping_graph(checkpointer=None):
    """Build and compile the Phase 0 verification StateGraph."""
    workflow = StateGraph(PingGraphState)
    workflow.add_node("validate", validate_node)
    workflow.add_node("complete", complete_node)

    workflow.add_edge(START, "validate")
    workflow.add_edge("validate", "complete")
    workflow.add_edge("complete", END)

    return workflow.compile(checkpointer=checkpointer)


def run_ping_graph(thread_id: str, message: str, db_path: str | None = None) -> PingGraphState:
    """Execute the verification graph and persist state to the SQLite checkpointer."""
    saver, conn = create_checkpointer(db_path)
    try:
        graph = build_ping_graph(checkpointer=saver)
        config = {"configurable": {"thread_id": thread_id}}
        result = graph.invoke(
            {"message": message, "steps": [], "status": "started"},
            config=config,
        )
        return result
    finally:
        conn.close()


def get_ping_state(thread_id: str, db_path: str | None = None) -> dict | None:
    """Retrieve persisted checkpoint state for a given thread ID."""
    saver, conn = create_checkpointer(db_path)
    try:
        graph = build_ping_graph(checkpointer=saver)
        config = {"configurable": {"thread_id": thread_id}}
        snapshot = graph.get_state(config)
        if not snapshot or not snapshot.values:
            return None
        return dict(snapshot.values)
    finally:
        conn.close()
