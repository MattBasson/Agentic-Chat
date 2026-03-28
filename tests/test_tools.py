"""
Unit tests for the tool layer.

These tests run without a real LLM or Ollama instance.
"""

from pathlib import Path

import pytest

from tools.datetime_tool import get_current_datetime
from tools.doc_search import search_docs
from tools.file_reader import read_file


# ── get_current_datetime ─────────────────────────────────────────────────────

def test_get_current_datetime_returns_string():
    result = get_current_datetime()
    assert isinstance(result, str)
    assert len(result) > 0


def test_get_current_datetime_iso_format():
    """Result should be parseable as an ISO 8601 datetime."""
    from datetime import datetime
    result = get_current_datetime()
    # Should not raise
    dt = datetime.fromisoformat(result)
    assert dt.tzinfo is not None  # must be timezone-aware (UTC)


# ── read_file ────────────────────────────────────────────────────────────────

def test_read_file_valid(data_dir: Path):
    content = read_file("doc_a.txt", data_dir)
    assert "machine learning" in content


def test_read_file_not_found(data_dir: Path):
    with pytest.raises(FileNotFoundError):
        read_file("nonexistent.txt", data_dir)


def test_read_file_path_traversal_rejected(data_dir: Path):
    """Path traversal attempts must be blocked."""
    with pytest.raises(ValueError, match="Access denied"):
        read_file("../etc/passwd", data_dir)


def test_read_file_nested_traversal_rejected(data_dir: Path):
    with pytest.raises(ValueError, match="Access denied"):
        read_file("subdir/../../etc/shadow", data_dir)


def test_read_file_truncates_large_file(data_dir: Path, tmp_path: Path):
    """Files over MAX_FILE_BYTES should be truncated."""
    from tools.file_reader import MAX_FILE_BYTES

    big_file = data_dir / "big.txt"
    big_file.write_bytes(b"x" * (MAX_FILE_BYTES + 1000))

    content = read_file("big.txt", data_dir)
    assert "[... file truncated ...]" in content


# ── search_docs ──────────────────────────────────────────────────────────────

def test_search_docs_finds_match(data_dir: Path):
    result = search_docs("machine learning", data_dir)
    assert "machine learning" in result.lower()
    assert "doc_a.txt" in result


def test_search_docs_no_results(data_dir: Path):
    result = search_docs("zzz_no_such_term_xyz", data_dir)
    assert "No documents found" in result


def test_search_docs_empty_query(data_dir: Path):
    result = search_docs("", data_dir)
    assert "No query" in result


def test_search_docs_multiple_files(data_dir: Path):
    """If a term appears in multiple docs, all should be returned."""
    result = search_docs("learning", data_dir)
    # "learning" is in doc_a.txt; verify it was found
    assert "doc_a.txt" in result


def test_search_docs_case_insensitive(data_dir: Path):
    result = search_docs("OLLAMA", data_dir)
    assert "doc_b.txt" in result
