"""
Tool registry.

Centralises tool registration and dispatch. The orchestration layer (graph
nodes) calls dispatch_tool() without knowing the implementation details of
any individual tool.

To add a new tool:
  1. Implement it in tools/<tool_name>.py
  2. Import it here and add an entry to TOOL_REGISTRY.
  3. Update agents/prompts/classifier.txt to include the new tool option.

The registry is intentionally simple: a plain dict from tool name → callable.
This design provides a clear path to MCP-compatible tool manifests later —
each entry here maps directly to an MCP tool definition.
"""

from pathlib import Path
from typing import Any

from apps.api.config import Settings
from tools.datetime_tool import get_current_datetime
from tools.doc_search import search_docs
from tools.file_reader import read_file

# Registry maps tool name → (callable, required_kwargs)
# The callable signature is: fn(argument: str | None, **kwargs) -> str
TOOL_REGISTRY: dict[str, Any] = {
    "get_datetime": get_current_datetime,
    "read_file": read_file,
    "search_docs": search_docs,
}


def dispatch_tool(tool_name: str | None, argument: str | None, settings: Settings) -> str:
    """
    Look up and invoke a tool by name.

    Args:
        tool_name:  Name of the tool (must match a key in TOOL_REGISTRY).
        argument:   Optional string argument (filename, query, etc.).
        settings:   App settings (provides data_dir path).

    Returns:
        Tool output as a string.

    Raises:
        ValueError: If the tool name is not found in the registry.
    """
    if not tool_name or tool_name not in TOOL_REGISTRY:
        available = ", ".join(TOOL_REGISTRY.keys())
        raise ValueError(f"Unknown tool: '{tool_name}'. Available: {available}")

    data_dir: Path = settings.data_path

    if tool_name == "get_datetime":
        return get_current_datetime()

    if tool_name == "read_file":
        filename = argument or ""
        if not filename:
            return "Error: no filename provided to read_file."
        return read_file(filename=filename, data_dir=data_dir)

    if tool_name == "search_docs":
        query = argument or ""
        return search_docs(query=query, data_dir=data_dir)

    # Unreachable given the check above, but keeps type checkers happy
    raise ValueError(f"Unhandled tool: '{tool_name}'")
