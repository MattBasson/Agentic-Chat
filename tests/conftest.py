"""
Shared pytest fixtures.
"""

from pathlib import Path
from typing import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest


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
