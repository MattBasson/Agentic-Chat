"""
Shared pytest fixtures.
"""

import asyncio
from pathlib import Path
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest

import apps.api.db as _db_module


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    """A temporary directory pre-populated with sample text files."""
    (tmp_path / "doc_a.txt").write_text(
        "This document discusses machine learning and neural networks.\n"
        "Deep learning is a subset of machine learning.",
        encoding="utf-8",
    )
    (tmp_path / "doc_b.txt").write_text(
        "Ollama is a tool for running large language models locally.\n"
        "It exposes an OpenAI-compatible API.",
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture(autouse=True)
def isolated_db(tmp_path: Path, monkeypatch):
    """
    Point the DB module at a fresh SQLite file for every test.

    This fixture:
      1. Initialises a temp DB and sets apps.api.db._DB_PATH.
      2. Patches apps.api.main.init_db to a no-op so the FastAPI lifespan
         cannot overwrite _DB_PATH with the real settings path.

    Every test therefore starts with an empty database in a throw-away
    temp directory, regardless of whether it directly uses the DB.
    """
    db_file = tmp_path / "test_chat.db"

    # Initialise the temp DB synchronously so _DB_PATH is set before
    # any test code (or TestClient requests) run.
    asyncio.run(_db_module.init_db(db_file))

    # Prevent the FastAPI lifespan from resetting _DB_PATH.
    async def _noop_init_db(path: Path) -> None:
        pass

    monkeypatch.setattr("apps.api.main.init_db", _noop_init_db)

    yield db_file

    # Reset so a stale path never leaks between test sessions.
    monkeypatch.setattr(_db_module, "_DB_PATH", None)


async def _default_graph_events() -> AsyncGenerator[dict, None]:
    """Default async generator that simulates a minimal successful graph run."""
    yield {"type": "token", "content": "Hello"}
    yield {"type": "token", "content": " world"}


@pytest.fixture
def mock_run_graph():
    """
    Patch agents.graph.supervisor.run_graph with a lightweight async generator.

    Tests that need custom events can reassign mock_run_graph.side_effect:

        async def custom_events(user_message, history):
            yield {"type": "status", "content": "using tool: get_datetime_tool"}
            yield {"type": "token", "content": "It is 12:00"}

        mock_run_graph.side_effect = custom_events
    """
    with patch("apps.api.routes.chat.run_graph") as mock:
        mock.side_effect = lambda **kwargs: _default_graph_events()
        yield mock
