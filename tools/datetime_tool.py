"""
Tool: get_current_datetime

Returns the current UTC date and time as an ISO 8601 string.
Simple structured utility tool — no external dependencies.
"""

from datetime import datetime, timezone


def get_current_datetime() -> str:
    """Return the current UTC datetime in ISO 8601 format."""
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
