"""
Integration tests for the /chat API endpoint.

These tests run without Ollama. The graph execution (run_graph) is patched
via the mock_run_graph fixture defined in conftest.py.
"""

import json
from typing import AsyncGenerator

import pytest
from fastapi.testclient import TestClient

from apps.api.main import app

client = TestClient(app)


# ── Helpers ───────────────────────────────────────────────────────────────────

def parse_sse_events(raw: str) -> list[dict]:
    """Parse raw SSE response body into a list of event dicts."""
    events = []
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload:
                events.append(json.loads(payload))
    return events


# ── /health ───────────────────────────────────────────────────────────────────

def test_health_returns_200():
    response = client.get("/health")
    assert response.status_code == 200


def test_health_returns_ok_status():
    response = client.get("/health")
    assert response.json()["status"] == "ok"


def test_health_includes_model_name():
    response = client.get("/health")
    assert "model" in response.json()


# ── /chat — content-type and shape ───────────────────────────────────────────

def test_chat_returns_event_stream_content_type(mock_run_graph):
    response = client.post("/chat", json={"message": "hello"})
    assert "text/event-stream" in response.headers["content-type"]


def test_chat_returns_200(mock_run_graph):
    response = client.post("/chat", json={"message": "hello"})
    assert response.status_code == 200


def test_chat_first_event_is_thinking(mock_run_graph):
    response = client.post("/chat", json={"message": "hello"})
    events = parse_sse_events(response.text)
    assert events[0] == {"type": "status", "content": "thinking"}


def test_chat_last_event_is_done(mock_run_graph):
    response = client.post("/chat", json={"message": "hello"})
    events = parse_sse_events(response.text)
    assert events[-1] == {"type": "done", "content": ""}


def test_chat_emits_token_events(mock_run_graph):
    response = client.post("/chat", json={"message": "hello"})
    events = parse_sse_events(response.text)
    token_events = [e for e in events if e["type"] == "token"]
    assert len(token_events) > 0
    assert token_events[0]["content"] == "Hello"


# ── /chat — status events ─────────────────────────────────────────────────────

def test_chat_emits_status_event_for_tool_use(mock_run_graph):
    """When the graph emits a tool-use status, it should appear in the stream."""

    async def tool_events(user_message, history):
        yield {"type": "status", "content": "using tool: get_datetime_tool"}
        yield {"type": "token", "content": "It is noon."}

    mock_run_graph.side_effect = tool_events

    response = client.post("/chat", json={"message": "what time is it?"})
    events = parse_sse_events(response.text)
    status_events = [e for e in events if e["type"] == "status"]

    assert any(e["content"] == "using tool: get_datetime_tool" for e in status_events)


# ── /chat — error handling ────────────────────────────────────────────────────

def test_chat_emits_error_event_on_graph_failure(mock_run_graph):
    """If the graph raises, the stream should contain an error event."""

    async def failing_graph(user_message, history):
        raise RuntimeError("LLM unavailable")
        yield  # make it a generator

    mock_run_graph.side_effect = failing_graph

    response = client.post("/chat", json={"message": "hello"})
    events = parse_sse_events(response.text)

    error_events = [e for e in events if e["type"] == "error"]
    assert len(error_events) > 0
    assert "LLM unavailable" in error_events[0]["content"]


def test_chat_stream_always_ends_with_done_even_on_error(mock_run_graph):
    """The done event must always be emitted, even when the graph fails."""

    async def failing_graph(user_message, history):
        raise RuntimeError("boom")
        yield

    mock_run_graph.side_effect = failing_graph

    response = client.post("/chat", json={"message": "hi"})
    events = parse_sse_events(response.text)
    assert events[-1]["type"] == "done"


# ── /chat — request validation ────────────────────────────────────────────────

def test_chat_rejects_empty_message():
    response = client.post("/chat", json={"message": ""})
    assert response.status_code == 422


def test_chat_rejects_missing_message():
    response = client.post("/chat", json={})
    assert response.status_code == 422


def test_chat_accepts_conversation_id(mock_run_graph):
    response = client.post(
        "/chat",
        json={"message": "hello", "conversation_id": "test-conv-123"},
    )
    assert response.status_code == 200


# ── /chat — conversation continuity ──────────────────────────────────────────

def test_chat_preserves_conversation_history(mock_run_graph):
    """Two requests with the same conversation_id share history."""
    conv_id = "continuity-test-456"

    client.post("/chat", json={"message": "My name is Alice", "conversation_id": conv_id})

    captured_history = []

    async def capture_history(user_message, history):
        captured_history.extend(history)
        yield {"type": "token", "content": "Hi Alice"}

    mock_run_graph.side_effect = capture_history

    client.post("/chat", json={"message": "What is my name?", "conversation_id": conv_id})

    assert len(captured_history) >= 2
    contents = [m.content for m in captured_history]
    assert "My name is Alice" in contents
