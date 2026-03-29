"""
LangGraph node implementations for the supervisor graph.

Two nodes replace the previous three (classify + execute_tool + synthesize):

  agent_node    Calls the LLM with tools bound. The model decides whether to
                respond directly or invoke one of the available tools. Either
                way, the result is appended to state["messages"].

  should_continue  Routing function (not a node): inspects the last message
                   and returns "tools" if it contains tool calls, "end" otherwise.

Tool execution is handled by LangGraph's built-in ToolNode, which is wired
up in supervisor.py.
"""

import logging
from pathlib import Path

from langchain_core.messages import SystemMessage

from agents.schemas.state import AgentState
from apps.api.config import get_settings
from providers.llm.adapter import build_llm_with_tools
from tools.registry import LANGCHAIN_TOOLS

logger = logging.getLogger(__name__)

_settings = get_settings()
_llm = build_llm_with_tools(_settings, LANGCHAIN_TOOLS)

# ── Prompt loading ──────────────────────────────────────────────────────────

_PROMPT_DIR = Path(__file__).parent.parent / "prompts"


def _load_prompt(name: str) -> str:
    return (_PROMPT_DIR / name).read_text(encoding="utf-8").strip()


_SYSTEM_PROMPT = _load_prompt("system.txt")


# ── Node: agent ──────────────────────────────────────────────────────────────

async def agent_node(state: AgentState) -> dict:
    """
    Core agent node. Passes the full message history to the LLM (with tools
    bound). The LLM either:
      - Returns an AIMessage with content  → direct response, graph ends
      - Returns an AIMessage with tool_calls → ToolNode executes them, then
        this node is called again to synthesise a response with the results
    """
    messages = list(state.get("messages", []))

    # Prepend system prompt if not already present
    if not messages or not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=_SYSTEM_PROMPT)] + messages

    logger.debug("agent_node: %d messages in context", len(messages))

    response = await _llm.ainvoke(messages)

    # Track which tool is being called (for SSE status events in supervisor.py)
    last_tool_name: str | None = None
    if hasattr(response, "tool_calls") and response.tool_calls:
        last_tool_name = response.tool_calls[0].get("name")
        logger.info("agent_node: tool call → %s", last_tool_name)

    return {
        "messages": [response],
        "last_tool_name": last_tool_name,
    }


# ── Routing function ──────────────────────────────────────────────────────────

def should_continue(state: AgentState) -> str:
    """
    Inspect the last message. If it contains tool calls, route to the tools
    node. Otherwise the graph ends.
    """
    last = state["messages"][-1]
    if hasattr(last, "tool_calls") and last.tool_calls:
        return "tools"
    return "end"
