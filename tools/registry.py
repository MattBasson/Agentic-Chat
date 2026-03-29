"""
Tool registry.

Two layers:
  1. Raw functions (read_file, search_docs, get_current_datetime) — used directly
     in unit tests and anywhere that needs plain Python callables.
  2. LangChain @tool wrappers (LANGCHAIN_TOOLS) — bound to the LLM via
     llm.bind_tools(LANGCHAIN_TOOLS), enabling native function calling.

The wrappers capture settings (data_dir) at call time so the LLM only needs
to supply the user-facing argument.

To add a new tool:
  1. Implement the raw function in tools/<name>.py.
  2. Add a @tool wrapper below with a clear docstring (it becomes the tool
     description the LLM reads when deciding whether to call the tool).
  3. Append the wrapper to LANGCHAIN_TOOLS.
  4. Update agents/prompts/system.txt if the description needs reinforcement.
"""

from langchain_core.tools import tool

from apps.api.config import get_settings
from tools.datetime_tool import get_current_datetime
from tools.doc_search import search_docs
from tools.file_reader import read_file


# ── LangChain tool wrappers ──────────────────────────────────────────────────
# Docstrings are used by the LLM as tool descriptions — keep them precise.

@tool
def get_datetime_tool() -> str:
    """Return the current UTC date and time in ISO 8601 format."""
    return get_current_datetime()


@tool
def read_file_tool(filename: str) -> str:
    """Read a specific text file by name from the local data directory.

    Use this when the user asks to read, show, open, or display a file.
    The filename should be a plain name like 'notes.txt', not a path.
    """
    settings = get_settings()
    try:
        return read_file(filename=filename, data_dir=settings.data_path)
    except (FileNotFoundError, ValueError) as exc:
        return f"Error reading file: {exc}"


@tool
def search_docs_tool(query: str) -> str:
    """Search local documents for information matching a query string.

    Use this when the user asks to search documents, find information in files,
    or look something up in local notes or docs.
    """
    settings = get_settings()
    return search_docs(query=query, data_dir=settings.data_path)


# Ordered list passed to llm.bind_tools()
LANGCHAIN_TOOLS = [get_datetime_tool, read_file_tool, search_docs_tool]
