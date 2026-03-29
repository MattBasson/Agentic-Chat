"""
Unit tests for the supervisor graph nodes and routing logic.

The LLM and tool execution are mocked — these tests run without Ollama.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


# ── agent_node ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_agent_node_direct_response():
    """When the LLM returns plain content, no tool calls are set."""
    mock_response = AIMessage(content="Paris is the capital of France.")

    with patch("agents.graph.nodes._llm") as mock_llm:
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)

        from agents.graph.nodes import agent_node
        from agents.schemas.state import AgentState

        state: AgentState = {
            "messages": [HumanMessage(content="What is the capital of France?")],
            "last_tool_name": None,
        }

        result = await agent_node(state)

    assert result["last_tool_name"] is None
    assert len(result["messages"]) == 1
    assert result["messages"][0].content == "Paris is the capital of France."


@pytest.mark.asyncio
async def test_agent_node_tool_call():
    """When the LLM returns tool_calls, last_tool_name is populated."""
    mock_response = AIMessage(
        content="",
        tool_calls=[{"name": "get_datetime_tool", "args": {}, "id": "call_1"}],
    )

    with patch("agents.graph.nodes._llm") as mock_llm:
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)

        from agents.graph.nodes import agent_node
        from agents.schemas.state import AgentState

        state: AgentState = {
            "messages": [HumanMessage(content="What time is it?")],
            "last_tool_name": None,
        }

        result = await agent_node(state)

    assert result["last_tool_name"] == "get_datetime_tool"
    assert result["messages"][0].tool_calls[0]["name"] == "get_datetime_tool"


@pytest.mark.asyncio
async def test_agent_node_prepends_system_message():
    """System message is prepended when messages list starts with a HumanMessage."""
    mock_response = AIMessage(content="Hello!")

    with patch("agents.graph.nodes._llm") as mock_llm:
        captured_messages = []

        async def capture_invoke(messages):
            captured_messages.extend(messages)
            return mock_response

        mock_llm.ainvoke = capture_invoke

        from langchain_core.messages import SystemMessage

        from agents.graph.nodes import agent_node
        from agents.schemas.state import AgentState

        state: AgentState = {
            "messages": [HumanMessage(content="Hi")],
            "last_tool_name": None,
        }

        await agent_node(state)

    assert isinstance(captured_messages[0], SystemMessage)


# ── should_continue ───────────────────────────────────────────────────────────

def test_should_continue_no_tool_calls_returns_end():
    from agents.graph.nodes import should_continue
    from agents.schemas.state import AgentState

    state: AgentState = {
        "messages": [AIMessage(content="Hello!")],
        "last_tool_name": None,
    }
    assert should_continue(state) == "end"


def test_should_continue_with_tool_calls_returns_tools():
    from agents.graph.nodes import should_continue
    from agents.schemas.state import AgentState

    ai_msg = AIMessage(
        content="",
        tool_calls=[{"name": "get_datetime_tool", "args": {}, "id": "call_1"}],
    )
    state: AgentState = {
        "messages": [ai_msg],
        "last_tool_name": "get_datetime_tool",
    }
    assert should_continue(state) == "tools"


# ── History threading ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_agent_node_includes_conversation_history():
    """History messages are all passed to the LLM, giving it full context."""
    mock_response = AIMessage(content="You asked about cats.")

    with patch("agents.graph.nodes._llm") as mock_llm:
        captured_messages = []

        async def capture_invoke(messages):
            captured_messages.extend(messages)
            return mock_response

        mock_llm.ainvoke = capture_invoke

        from agents.graph.nodes import agent_node
        from agents.schemas.state import AgentState

        history = [
            HumanMessage(content="Tell me about cats"),
            AIMessage(content="Cats are independent animals."),
        ]
        state: AgentState = {
            "messages": history + [HumanMessage(content="What did I just ask about?")],
            "last_tool_name": None,
        }

        await agent_node(state)

    # System message + 2 history messages + 1 current message = 4
    assert len(captured_messages) == 4
    contents = [m.content for m in captured_messages]
    assert "Tell me about cats" in contents
    assert "Cats are independent animals." in contents
