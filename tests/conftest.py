"""
Shared pytest fixtures.
"""

import tempfile
from pathlib import Path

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
