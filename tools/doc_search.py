"""
Tool: search_docs

Performs simple keyword-based search over text files in the data directory.

This is an intentionally lightweight implementation — no vector embeddings,
no index, just case-insensitive substring matching with snippet extraction.
It is suitable for the POC and easy to upgrade to a proper retrieval pipeline
(e.g. ChromaDB, FAISS) without changing the tool's interface.
"""

from pathlib import Path

MAX_RESULTS = 5
SNIPPET_CHARS = 300  # characters around the first match to return


def search_docs(query: str, data_dir: Path) -> str:
    """
    Search for query terms across all .txt files in data_dir.

    Args:
        query: Search string (case-insensitive).
        data_dir: Resolved absolute path to the data directory.

    Returns:
        A formatted string with up to MAX_RESULTS matching snippets,
        or a message indicating no results were found.
    """
    if not query.strip():
        return "No query provided."

    query_lower = query.strip().lower()
    results: list[str] = []

    for txt_file in sorted(data_dir.glob("**/*.txt")):
        try:
            text = txt_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        if query_lower in text.lower():
            idx = text.lower().find(query_lower)
            start = max(0, idx - 100)
            end = min(len(text), idx + SNIPPET_CHARS)
            snippet = text[start:end].strip()
            relative = txt_file.relative_to(data_dir)
            results.append(f"[{relative}]\n...{snippet}...")

        if len(results) >= MAX_RESULTS:
            break

    if not results:
        return f"No documents found matching '{query}'."

    return "\n\n---\n\n".join(results)
