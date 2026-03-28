"""
LangGraph supervisor graph.

Graph topology:

  [START]
     │
     ▼
  classify_intent
     │
     ├─ intent == "direct"  ──────────────────────► synthesize ─► [END]
     │
     └─ intent == "use_tool:*"  ─► execute_tool ──► synthesize ─► [END]

The graph is compiled once at module load time and reused for all requests.

run_graph() is the public interface used by the /chat route. It wraps
astream_events to yield typed dicts understood by the SSE layer:

  {"type": "status",  "content": "using tool: get_datetime"}
  {"type": "token",   "content": "<streamed token>"}
"""

import logging
from typing import AsyncGenerator

from langgraph.graph import END, StateGraph

from agents.graph.nodes import classify_intent_node, execute_tool_node, synthesize_node
from agents.schemas.state import AgentState

logger = logging.getLogger(__name__)


# ── Graph definition ─────────────────────────────────────────────────────────

def _build_graph():
    g = StateGraph(AgentState)

    g.add_node("classify", classify_intent_node)
    g.add_node("execute_tool", execute_tool_node)
    g.add_node("synthesize", synthesize_node)

    g.set_entry_point("classify")

    g.add_conditional_edges(
        "classify",
        _route_after_classify,
        {
            "execute_tool": "execute_tool",
            "synthesize": "synthesize",
        },
    )

    g.add_edge("execute_tool", "synthesize")
    g.add_edge("synthesize", END)

    return g.compile()


def _route_after_classify(state: AgentState) -> str:
    intent = state.get("intent", "direct")
    if intent.startswith("use_tool:"):
        return "execute_tool"
    return "synthesize"


_graph = _build_graph()


# ── Public interface ──────────────────────────────────────────────────────────

async def run_graph(
    user_message: str,
    history: list[dict],
) -> AsyncGenerator[dict, None]:
    """
    Run the supervisor graph for one user turn, yielding SSE-compatible
    event dicts as the graph executes.

    Yields:
      {"type": "status", "content": str}   — state transitions / tool use
      {"type": "token",  "content": str}   — streamed LLM tokens
    """
    initial_state: AgentState = {
        "messages": history,
        "user_message": user_message,
        "intent": "",
        "tool_name": None,
        "tool_argument": None,
        "tool_result": None,
        "final_response": None,
    }

    async for event in _graph.astream_events(initial_state, version="v2"):
        event_name = event.get("name", "")
        event_type = event.get("event", "")
        metadata = event.get("metadata", {})
        node = metadata.get("langgraph_node", "")

        # ── Tool execution started ──────────────────────────────────────────
        if event_type == "on_chain_start" and node == "execute_tool":
            # Extract the tool name from state if available
            data = event.get("data", {})
            input_state = data.get("input", {})
            tool_name = input_state.get("tool_name") or "tool"
            yield {"type": "status", "content": f"using tool: {tool_name}"}

        # ── Streamed LLM tokens from the synthesize node ────────────────────
        elif event_type == "on_chat_model_stream" and node == "synthesize":
            chunk = event.get("data", {}).get("chunk")
            if chunk and hasattr(chunk, "content") and chunk.content:
                yield {"type": "token", "content": chunk.content}

        # ── Log other notable transitions at DEBUG level ─────────────────────
        elif event_type == "on_chain_start" and node in ("classify", "synthesize"):
            logger.debug("Graph node starting: %s", node)
