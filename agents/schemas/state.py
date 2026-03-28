"""
LangGraph agent state definition.

AgentState carries the full conversation as a list of LangChain BaseMessage
objects. This makes history threading, tool call results, and multi-turn
context all work by default without any manual formatting.

Fields:
    messages        Full conversation history including HumanMessage, AIMessage,
                    and ToolMessage objects. Every node reads from and appends
                    to this list.
    last_tool_name  Name of the most recently invoked tool, used only to emit
                    status events to the SSE stream. Not part of LLM logic.
"""

from typing import TypedDict

from langchain_core.messages import BaseMessage


class AgentState(TypedDict, total=False):
    messages: list[BaseMessage]
    last_tool_name: str | None
