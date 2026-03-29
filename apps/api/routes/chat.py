"""
/chat streaming endpoint.

Accepts a ChatRequest and returns a text/event-stream (SSE) response.
Each SSE event is a JSON-encoded StreamEvent object:

  data: {"type": "status", "content": "thinking"}
  data: {"type": "status", "content": "using tool: get_datetime_tool"}
  data: {"type": "token",  "content": "The current time is..."}
  data: {"type": "error",  "content": "Something went wrong"}
  data: {"type": "done",   "content": ""}

Conversation history is stored as LangChain BaseMessage objects so it can be
passed directly to the LLM on every turn, giving the model full context.
"""

import logging
from collections import defaultdict

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from agents.graph.supervisor import run_graph
from agents.schemas.chat import ChatMessage, ChatRequest, StreamEvent

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory conversation store: {conversation_id: [BaseMessage, ...]}
# Replace with a DB-backed store for production.
_conversation_store: dict[str, list[BaseMessage]] = defaultdict(list)


def _chat_messages_to_base(messages: list[ChatMessage]) -> list[BaseMessage]:
    """Convert wire-format ChatMessage objects to LangChain BaseMessage objects."""
    result: list[BaseMessage] = []
    for m in messages:
        if m.role == "user":
            result.append(HumanMessage(content=m.content))
        else:
            result.append(AIMessage(content=m.content))
    return result


def _sse(event: StreamEvent) -> str:
    """Format a StreamEvent as a Server-Sent Events data line."""
    return f"data: {event.model_dump_json()}\n\n"


@router.post("/chat")
async def chat_endpoint(req: ChatRequest) -> StreamingResponse:
    """
    Main chat endpoint. Runs the LangGraph supervisor graph and streams
    SSE events back to the client.
    """
    history: list[BaseMessage] = _conversation_store[req.conversation_id]

    # Seed history from the request if the client provides it on first load
    if not history and req.history:
        history.extend(_chat_messages_to_base(req.history))

    async def event_stream():
        assistant_tokens: list[str] = []
        try:
            yield _sse(StreamEvent(type="status", content="thinking"))

            async for event in run_graph(
                user_message=req.message,
                history=history,
            ):
                if event["type"] == "status":
                    yield _sse(StreamEvent(type="status", content=event["content"]))
                elif event["type"] == "token":
                    assistant_tokens.append(event["content"])
                    yield _sse(StreamEvent(type="token", content=event["content"]))
                elif event["type"] == "error":
                    yield _sse(StreamEvent(type="error", content=event["content"]))

        except Exception as exc:
            logger.exception("Unhandled error during graph execution: %s", exc)
            yield _sse(StreamEvent(type="error", content=str(exc)))
        finally:
            # Persist the exchange as BaseMessage objects so history is threaded
            # directly into the next LLM call without reformatting.
            history.append(HumanMessage(content=req.message))
            if assistant_tokens:
                history.append(AIMessage(content="".join(assistant_tokens)))
            yield _sse(StreamEvent(type="done", content=""))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
