"""
LangGraph supervisor graph — ReAct tool-calling loop.

Graph topology:

  [START]
     │
     ▼
   agent  ──── has tool calls? ──► tools ──┐
     ▲                                      │
     └──────────────────────────────────────┘
     │
     │  no tool calls (direct response)
     ▼
   [END]

The agent node calls the LLM with tools bound. If the LLM decides to use a
tool, the ToolNode executes it and the result is appended to messages, then
the agent node is called again to synthesise a final response.

Benefits over the previous 3-node design:
  - Direct questions: 1 LLM call (no separate classify call)
  - Tool questions:   2 LLM calls (decide + synthesise with result)
  - Conversation history is threaded through all calls automatically
  - Routing is handled by the model, not prompt parsing

run_graph() is the public interface used by the /chat SSE endpoint.
"""

import logging
import os
import uuid
from typing import AsyncGenerator

from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from agents.graph.nodes import agent_node, should_continue
from agents.schemas.state import AgentState
from tools.registry import LANGCHAIN_TOOLS

logger = logging.getLogger(__name__)


# ── Graph definition ─────────────────────────────────────────────────────────

def _build_graph():
    g = StateGraph(AgentState)

    g.add_node("agent", agent_node)
    g.add_node("tools", ToolNode(LANGCHAIN_TOOLS))

    g.set_entry_point("agent")

    g.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "end": END},
    )

    # After tool execution, always return to agent for synthesis
    g.add_edge("tools", "agent")

    return g.compile()


_graph = _build_graph()


# ── Public interface ──────────────────────────────────────────────────────────

async def run_graph(
    user_message: str,
    history: list,
) -> AsyncGenerator[dict, None]:
    """
    Run the supervisor graph for one user turn, yielding SSE-compatible
    event dicts as the graph executes.

    Args:
        user_message: The current user input.
        history:      Prior conversation as a list of BaseMessage objects.

    Yields:
        {"type": "status", "content": str}  — state updates / tool use
        {"type": "token",  "content": str}  — streamed LLM tokens
        {"type": "trace",  "content": str}  — LangSmith run ID (when tracing enabled)
    """
    from langchain_core.messages import HumanMessage

    run_id = str(uuid.uuid4())

    initial_state: AgentState = {
        "messages": list(history) + [HumanMessage(content=user_message)],
        "last_tool_name": None,
    }

    # Track whether we're in a tool-execution phase so we suppress the
    # tool-call JSON tokens and only stream the final synthesis tokens.
    in_tool_phase = False

    async for event in _graph.astream_events(initial_state, version="v2", run_id=run_id):
        event_type = event.get("event", "")
        node = event.get("metadata", {}).get("langgraph_node", "")

        # ── Tool execution starting ────────────────────────────────────────
        if event_type == "on_tool_start":
            in_tool_phase = True
            tool_name = event.get("name", "tool")
            logger.info("tool start: %s", tool_name)
            yield {"type": "status", "content": f"using tool: {tool_name}"}

        # ── Tool execution finished ────────────────────────────────────────
        elif event_type == "on_tool_end":
            in_tool_phase = False

        # ── Streamed LLM tokens from the agent node ────────────────────────
        elif event_type == "on_chat_model_stream" and node == "agent":
            if not in_tool_phase:
                chunk = event.get("data", {}).get("chunk")
                if chunk and hasattr(chunk, "content") and chunk.content:
                    yield {"type": "token", "content": chunk.content}

        # ── Log notable graph transitions ──────────────────────────────────
        elif event_type == "on_chain_start" and node == "agent":
            logger.debug("agent node starting")

    # Emit a trace event so clients can link to LangSmith if tracing is active.
    if os.getenv("LANGCHAIN_TRACING_V2") == "true":
        yield {"type": "trace", "content": run_id}
