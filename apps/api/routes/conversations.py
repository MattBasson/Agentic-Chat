"""
Conversation management endpoints.

GET    /conversations          List all conversations (id, created_at, message_count)
GET    /conversations/{id}     Retrieve a single conversation with its messages
DELETE /conversations/{id}     Delete a conversation and all its messages
"""

from fastapi import APIRouter, HTTPException
from langchain_core.messages import AIMessage, HumanMessage

from apps.api.db import delete_conversation, list_conversations, load_conversation

router = APIRouter(prefix="/conversations")


@router.get("")
async def get_conversations() -> list[dict]:
    """Return all conversations ordered by most recent first."""
    return await list_conversations()


@router.get("/{conversation_id}")
async def get_conversation(conversation_id: str) -> dict:
    """
    Return a single conversation with its full message history.

    Each message is ``{"role": "user"|"assistant"|..., "content": str}``.
    """
    messages = await load_conversation(conversation_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found")

    def _role(msg) -> str:
        if isinstance(msg, HumanMessage):
            return "user"
        if isinstance(msg, AIMessage):
            return "assistant"
        return msg.__class__.__name__.replace("Message", "").lower()

    return {
        "id": conversation_id,
        "messages": [{"role": _role(m), "content": m.content} for m in messages],
    }


@router.delete("/{conversation_id}", status_code=204)
async def remove_conversation(conversation_id: str) -> None:
    """Delete a conversation and all its messages. Returns 404 if not found."""
    deleted = await delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found")
