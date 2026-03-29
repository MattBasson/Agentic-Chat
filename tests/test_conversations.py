"""
Integration tests for the conversations management API.

  GET    /conversations
  GET    /conversations/{id}
  DELETE /conversations/{id}

The isolated_db autouse fixture (conftest.py) gives every test a fresh
SQLite database so tests are fully independent.
"""

import json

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


# ── GET /conversations ────────────────────────────────────────────────────────

def test_list_conversations_returns_200():
    response = client.get("/conversations")
    assert response.status_code == 200


def test_list_conversations_empty_at_start():
    response = client.get("/conversations")
    assert response.json() == []


def test_list_conversations_returns_entry_after_chat(mock_run_graph):
    conv_id = "list-test-001"
    client.post("/chat", json={"message": "hello", "conversation_id": conv_id})

    response = client.get("/conversations")
    assert response.status_code == 200

    ids = [c["id"] for c in response.json()]
    assert conv_id in ids


def test_list_conversations_includes_message_count(mock_run_graph):
    conv_id = "count-test-002"
    client.post("/chat", json={"message": "hello", "conversation_id": conv_id})

    data = client.get("/conversations").json()
    entry = next(c for c in data if c["id"] == conv_id)

    # One HumanMessage + one AIMessage ("Hello world") = 2
    assert entry["message_count"] == 2


# ── GET /conversations/{id} ───────────────────────────────────────────────────

def test_get_conversation_returns_404_when_missing():
    response = client.get("/conversations/does-not-exist")
    assert response.status_code == 404


def test_get_conversation_returns_messages_after_chat(mock_run_graph):
    conv_id = "get-test-003"
    client.post("/chat", json={"message": "What is AI?", "conversation_id": conv_id})

    response = client.get(f"/conversations/{conv_id}")
    assert response.status_code == 200

    body = response.json()
    assert body["id"] == conv_id
    assert len(body["messages"]) >= 1

    roles = [m["role"] for m in body["messages"]]
    assert "user" in roles


def test_get_conversation_contains_user_message(mock_run_graph):
    conv_id = "get-test-004"
    client.post("/chat", json={"message": "Tell me a joke", "conversation_id": conv_id})

    body = client.get(f"/conversations/{conv_id}").json()
    user_msgs = [m for m in body["messages"] if m["role"] == "user"]
    assert any("Tell me a joke" in m["content"] for m in user_msgs)


def test_get_conversation_contains_assistant_message(mock_run_graph):
    conv_id = "get-test-005"
    client.post("/chat", json={"message": "hello", "conversation_id": conv_id})

    body = client.get(f"/conversations/{conv_id}").json()
    assistant_msgs = [m for m in body["messages"] if m["role"] == "assistant"]
    # mock emits "Hello" + " world"
    assert any("Hello" in m["content"] for m in assistant_msgs)


# ── DELETE /conversations/{id} ────────────────────────────────────────────────

def test_delete_conversation_returns_204(mock_run_graph):
    conv_id = "delete-test-006"
    client.post("/chat", json={"message": "hi", "conversation_id": conv_id})

    response = client.delete(f"/conversations/{conv_id}")
    assert response.status_code == 204


def test_delete_nonexistent_conversation_returns_404():
    response = client.delete("/conversations/ghost-id-999")
    assert response.status_code == 404


def test_delete_removes_conversation_from_list(mock_run_graph):
    conv_id = "delete-test-007"
    client.post("/chat", json={"message": "hi", "conversation_id": conv_id})
    client.delete(f"/conversations/{conv_id}")

    ids = [c["id"] for c in client.get("/conversations").json()]
    assert conv_id not in ids


def test_deleted_conversation_returns_404_on_get(mock_run_graph):
    conv_id = "delete-test-008"
    client.post("/chat", json={"message": "hi", "conversation_id": conv_id})
    client.delete(f"/conversations/{conv_id}")

    response = client.get(f"/conversations/{conv_id}")
    assert response.status_code == 404
