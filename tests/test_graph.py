"""
Unit tests for the supervisor graph routing logic.

The LLM is mocked so these tests run without Ollama.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from agents.schemas.state import AgentState


# ── classify_intent_node ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_classify_direct_intent():
    """When the LLM returns 'direct', intent and tool_name are set correctly."""
    mock_response = MagicMock()
    mock_response.content = "direct"

    with patch("agents.graph.nodes._llm") as mock_llm:
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)

        from agents.graph.nodes import classify_intent_node

        state: AgentState = {
            "messages": [],
            "user_message": "Hello, how are you?",
            "intent": "",
            "tool_name": None,
            "tool_argument": None,
            "tool_result": None,
            "final_response": None,
        }

        result = await classify_intent_node(state)

    assert result["intent"] == "direct"
    assert result["tool_name"] is None
    assert result["tool_argument"] is None


@pytest.mark.asyncio
async def test_classify_get_datetime_intent():
    mock_response = MagicMock()
    mock_response.content = "use_tool:get_datetime"

    with patch("agents.graph.nodes._llm") as mock_llm:
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)

        from agents.graph.nodes import classify_intent_node

        state: AgentState = {
            "messages": [],
            "user_message": "What time is it?",
            "intent": "",
            "tool_name": None,
            "tool_argument": None,
            "tool_result": None,
            "final_response": None,
        }

        result = await classify_intent_node(state)

    assert result["intent"] == "use_tool:get_datetime"
    assert result["tool_name"] == "get_datetime"
    assert result["tool_argument"] is None


@pytest.mark.asyncio
async def test_classify_read_file_intent():
    mock_response = MagicMock()
    mock_response.content = "use_tool:read_file:notes.txt"

    with patch("agents.graph.nodes._llm") as mock_llm:
        mock_llm.ainvoke = AsyncMock(return_value=mock_response)

        from agents.graph.nodes import classify_intent_node

        state: AgentState = {
            "messages": [],
            "user_message": "Show me notes.txt",
            "intent": "",
            "tool_name": None,
            "tool_argument": None,
            "tool_result": None,
            "final_response": None,
        }

        result = await classify_intent_node(state)

    assert result["tool_name"] == "read_file"
    assert result["tool_argument"] == "notes.txt"


# ── _route_after_classify ─────────────────────────────────────────────────────

def test_route_direct_goes_to_synthesize():
    from agents.graph.supervisor import _route_after_classify

    state: AgentState = {"intent": "direct"}  # type: ignore[typeddict-item]
    assert _route_after_classify(state) == "synthesize"


def test_route_tool_goes_to_execute_tool():
    from agents.graph.supervisor import _route_after_classify

    state: AgentState = {"intent": "use_tool:get_datetime"}  # type: ignore[typeddict-item]
    assert _route_after_classify(state) == "execute_tool"


def test_route_unknown_intent_defaults_to_synthesize():
    from agents.graph.supervisor import _route_after_classify

    state: AgentState = {"intent": ""}  # type: ignore[typeddict-item]
    assert _route_after_classify(state) == "synthesize"


# ── execute_tool_node ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_tool_get_datetime():
    """execute_tool_node should call the datetime tool and return a result."""
    with patch("agents.graph.nodes.dispatch_tool", return_value="2026-03-28T10:00:00+00:00") as mock_dispatch:
        from agents.graph.nodes import execute_tool_node

        state: AgentState = {
            "messages": [],
            "user_message": "What time is it?",
            "intent": "use_tool:get_datetime",
            "tool_name": "get_datetime",
            "tool_argument": None,
            "tool_result": None,
            "final_response": None,
        }

        result = await execute_tool_node(state)

    assert "tool_result" in result
    assert result["tool_result"] == "2026-03-28T10:00:00+00:00"


@pytest.mark.asyncio
async def test_execute_tool_handles_error_gracefully():
    """Tool errors should be caught and surfaced as a string, not re-raised."""
    with patch("agents.graph.nodes.dispatch_tool", side_effect=ValueError("bad tool")):
        from agents.graph.nodes import execute_tool_node

        state: AgentState = {
            "messages": [],
            "user_message": "test",
            "intent": "use_tool:bad_tool",
            "tool_name": "bad_tool",
            "tool_argument": None,
            "tool_result": None,
            "final_response": None,
        }

        result = await execute_tool_node(state)

    assert "Tool error" in result["tool_result"]
