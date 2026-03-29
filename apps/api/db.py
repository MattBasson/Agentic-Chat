"""
Async SQLite persistence for conversation history.

Schema
------
  conversations(id TEXT PRIMARY KEY, created_at TEXT)
  messages(
      id          INTEGER PRIMARY KEY AUTOINCREMENT,
      conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
      role        TEXT NOT NULL,
      content     TEXT NOT NULL,   -- full LangChain message dict serialised as JSON
      created_at  TEXT NOT NULL
  )

Messages are serialised with LangChain's messages_to_dict / messages_from_dict so
HumanMessage, AIMessage, ToolMessage, and SystemMessage all round-trip correctly.

All public functions require init_db() to have been called at startup.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite
from langchain_core.messages import BaseMessage, messages_from_dict, messages_to_dict

logger = logging.getLogger(__name__)

# Set by init_db(); all helpers read from this module-level reference.
_DB_PATH: Path | None = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def init_db(path: Path) -> None:
    """Create tables if they don't exist. Must be called once at application startup."""
    global _DB_PATH
    _DB_PATH = path
    path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(path) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA foreign_keys=ON")
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id         TEXT PRIMARY KEY,
                created_at TEXT NOT NULL
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT    NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role            TEXT    NOT NULL,
                content         TEXT    NOT NULL,
                created_at      TEXT    NOT NULL
            )
            """
        )
        await db.commit()
    logger.info("Database initialised at %s", path)


async def load_conversation(conversation_id: str) -> list[BaseMessage]:
    """Return all messages for *conversation_id*, oldest first."""
    assert _DB_PATH is not None, "init_db() must be called before load_conversation()"

    async with aiosqlite.connect(_DB_PATH) as db:
        async with db.execute(
            "SELECT content FROM messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ) as cursor:
            rows = await cursor.fetchall()

    if not rows:
        return []

    dicts = [json.loads(row[0]) for row in rows]
    return messages_from_dict(dicts)


async def save_message(conversation_id: str, message: BaseMessage) -> None:
    """
    Append *message* to *conversation_id*.

    Creates the conversation row if it does not already exist.
    """
    assert _DB_PATH is not None, "init_db() must be called before save_message()"

    serialised = json.dumps(messages_to_dict([message])[0])
    role = message.__class__.__name__.replace("Message", "").lower()
    now = _now_iso()

    async with aiosqlite.connect(_DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys=ON")
        # Upsert conversation row (no-op if it already exists)
        await db.execute(
            "INSERT OR IGNORE INTO conversations (id, created_at) VALUES (?, ?)",
            (conversation_id, now),
        )
        await db.execute(
            "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (conversation_id, role, serialised, now),
        )
        await db.commit()


async def list_conversations() -> list[dict]:
    """
    Return all conversations ordered by created_at descending.

    Each entry: ``{"id": str, "created_at": str, "message_count": int}``
    """
    assert _DB_PATH is not None, "init_db() must be called before list_conversations()"

    async with aiosqlite.connect(_DB_PATH) as db:
        async with db.execute(
            """
            SELECT c.id, c.created_at, COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            GROUP BY c.id, c.created_at
            ORDER BY c.created_at DESC
            """
        ) as cursor:
            rows = await cursor.fetchall()

    return [{"id": r[0], "created_at": r[1], "message_count": r[2]} for r in rows]


async def delete_conversation(conversation_id: str) -> bool:
    """
    Delete *conversation_id* and all its messages (CASCADE).

    Returns ``True`` if the conversation existed, ``False`` otherwise.
    """
    assert _DB_PATH is not None, "init_db() must be called before delete_conversation()"

    async with aiosqlite.connect(_DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys=ON")
        cursor = await db.execute(
            "DELETE FROM conversations WHERE id = ?", (conversation_id,)
        )
        await db.commit()
        return cursor.rowcount > 0
