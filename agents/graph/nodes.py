"""
LangGraph node implementations for the supervisor graph.

Each node is a plain async function that receives the current AgentState,
performs its work, and returns a dict of state updates.

Nodes:
  classify_intent_node  — asks the LLM to classify the user's intent
  execute_tool_node     — dispatches to the appropriate tool
  synthesize_node       — generates the final streaming response
"""

import logging
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage

from agents.schemas.state import AgentState
from apps.api.config import get_settings
from providers.llm.adapter import build_llm
from tools.registry import dispatch_tool

logger = logging.getLogger(__name__)

_settings = get_settings()
_llm = build_llm(_settings)

# ── Prompt loading ──────────────────────────────────────────────────────────

_PROMPT_DIR = Path(__file__).parent.parent / "prompts"


def _load_prompt(name: str) -> str:
    return (_PROMPT_DIR / name).read_text(encoding="utf-8").strip()


_SYSTEM_PROMPT = _load_prompt("system.txt")
_CLASSIFIER_PROMPT = _load_prompt("classifier.txt")
_SYNTHESIZER_PROMPT = _load_prompt("synthesizer.txt")


# ── Helpers ─────────────────────────────────────────────────────────────────

def _history_to_messages(history: list[dict]) -> list:
    """Convert plain-dict history to LangChain message objects."""
    mapping = {"user": HumanMessage, "assistant": lambda c: SystemMessage(content=c)}
    result = []
    for msg in history:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "user":
            result.append(HumanMessage(content=content))
        # assistant turns are injected into the system prompt context, not as
        # AIMessage, to keep compatibility with models that don't support
        # multi-turn chat natively
    return result


# ── Node: classify intent ────────────────────────────────────────────────────

async def classify_intent_node(state: AgentState) -> dict:
    """
    Classifies the user's intent. Returns one of:
      - "direct"
      - "use_tool:read_file:<filename>"
      - "use_tool:search_docs:<query>"
      - "use_tool:get_datetime"
    """
    user_message = state["user_message"]

    # Build a compact history summary for context (last 6 turns max)
    recent = state.get("messages", [])[-6:]
    history_text = "\n".join(f"{m['role']}: {m['content']}" for m in recent)

    prompt = (
        f"{_CLASSIFIER_PROMPT}\n\n"
        f"Recent conversation:\n{history_text}\n\n"
        f"Current user message: {user_message}"
    )

    response = await _llm.ainvoke([SystemMessage(content=prompt)])
    intent_raw = response.content.strip().lower()

    logger.info("classify_intent → %r", intent_raw)

    # Parse tool name and argument from "use_tool:X:Y" format
    tool_name = None
    tool_argument = None

    if intent_raw.startswith("use_tool:"):
        parts = intent_raw.split(":", 2)
        # parts: ["use_tool", "<tool>", "<arg>"]  or  ["use_tool", "<tool>"]
        if len(parts) >= 2:
            tool_name = parts[1].strip()
        if len(parts) == 3:
            tool_argument = parts[2].strip()

    return {
        "intent": intent_raw,
        "tool_name": tool_name,
        "tool_argument": tool_argument,
    }


# ── Node: execute tool ───────────────────────────────────────────────────────

async def execute_tool_node(state: AgentState) -> dict:
    """
    Dispatches to the tool named in state["tool_name"] with
    state["tool_argument"] and stores the result in state["tool_result"].
    """
    tool_name = state.get("tool_name")
    tool_argument = state.get("tool_argument")

    logger.info("execute_tool → %r (arg=%r)", tool_name, tool_argument)

    try:
        result = dispatch_tool(tool_name, argument=tool_argument, settings=_settings)
    except Exception as exc:
        logger.warning("Tool %r raised: %s", tool_name, exc)
        result = f"Tool error: {exc}"

    return {"tool_result": result}


# ── Node: synthesize response ─────────────────────────────────────────────────

async def synthesize_node(state: AgentState) -> dict:
    """
    Generates the final response, incorporating tool results if present.
    This node does NOT stream — streaming is handled at the graph runner
    level via astream_events. The node just returns the full response text
    so it is captured in state for history persistence.
    """
    user_message = state["user_message"]
    tool_result = state.get("tool_result")

    context_parts = [_SYNTHESIZER_PROMPT]

    if tool_result:
        context_parts.append(f"\nTool result:\n{tool_result}")

    context_parts.append(f"\nUser question: {user_message}")
    system_content = "\n".join(context_parts)

    messages = [SystemMessage(content=system_content), HumanMessage(content=user_message)]

    response = await _llm.ainvoke(messages)
    return {"final_response": response.content}
