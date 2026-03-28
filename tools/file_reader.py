"""
Tool: read_file

Reads a text file from the configured data directory.

Security:
- Only files within DATA_DIR are accessible.
- Path traversal attempts (e.g. "../etc/passwd") are rejected.
- File size is capped at MAX_FILE_BYTES to prevent runaway responses.
"""

from pathlib import Path

MAX_FILE_BYTES = 50_000  # 50 KB ceiling


def read_file(filename: str, data_dir: Path) -> str:
    """
    Read a text file from data_dir and return its contents.

    Args:
        filename: Relative filename (e.g. "notes.txt"). Must not contain
                  path traversal sequences.
        data_dir: Resolved absolute path to the allowed data directory.

    Returns:
        File contents as a string, truncated if very large.

    Raises:
        ValueError: If the resolved path escapes data_dir.
        FileNotFoundError: If the file does not exist.
    """
    # Resolve without following the base (so we can check the prefix)
    target = (data_dir / filename).resolve()

    # Reject path traversal
    if not str(target).startswith(str(data_dir)):
        raise ValueError(f"Access denied: '{filename}' is outside the data directory.")

    if not target.exists():
        raise FileNotFoundError(f"File not found: '{filename}'")

    if not target.is_file():
        raise ValueError(f"'{filename}' is not a regular file.")

    content = target.read_text(encoding="utf-8", errors="replace")

    if len(content.encode("utf-8")) > MAX_FILE_BYTES:
        content = content[:MAX_FILE_BYTES] + "\n\n[... file truncated ...]"

    return content
