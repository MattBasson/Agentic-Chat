"""
LangGraph agent state definition.

AgentState is the single shared dict that flows through every node in the
supervisor graph. All nodes read from and write to this structure.
"""

from typing import TypedDict


class AgentState(TypedDict, total=False):
    # Conversation history: list of {"role": "user"|"assistant", "content": str}
    messages: list[dict]

    # The current user message being processed
    user_message: str

    # Result from intent classification node.
    # Values: "direct" | "use_tool:read_file" | "use_tool:search_docs" | "use_tool:get_datetime"
    intent: str

    # Parsed tool name (e.g. "read_file"), populated by classify node when intent is a tool
    tool_name: str | None

    # Any argument extracted for the tool (e.g. a filename or query string)
    tool_argument: str | None

    # String result returned by the tool executor node
    tool_result: str | None

    # Final synthesized response (populated by synthesize node)
    final_response: str | None
