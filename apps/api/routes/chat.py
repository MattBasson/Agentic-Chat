"""
/chat streaming endpoint.

Accepts a ChatRequest and returns a text/event-stream (SSE) response.
Each SSE event is a JSON-encoded StreamEvent object:

  data: {"type": "status", "content": "thinking"}
  data: {"type": "status", "content": "using tool: get_datetime_tool"}
  data: {"type": "token",  "content": "The current time is..."}
  data: {"type": "error",  "content": "Something went wrong"}
  data: {"type": "trace",  "content": "<run-id>"}
  data: {"type": "done",   "content": ""}

Conversation history is stored in SQLite as serialised LangChain BaseMessage
objects so it survives server restarts and is passed directly to the LLM on
every turn, giving the model full context.
"""

import logging

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from agents.graph.supervisor import run_graph
from agents.schemas.chat import ChatMessage, ChatRequest, StreamEvent
from apps.api.db import load_conversation, save_message

logger = logging.getLogger(__name__)

router = APIRouter()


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
    history: list[BaseMessage] = await load_conversation(req.conversation_id)

    # Seed history from the request if the client provides it on first load
    if not history and req.history:
        seed = _chat_messages_to_base(req.history)
        for msg in seed:
            await save_message(req.conversation_id, msg)
        history.extend(seed)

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
                elif event["type"] == "trace":
                    yield _sse(StreamEvent(type="trace", content=event["content"]))

        except Exception as exc:
            logger.exception("Unhandled error during graph execution: %s", exc)
            yield _sse(StreamEvent(type="error", content=str(exc)))
        finally:
            # Persist the exchange to SQLite so history survives server restarts.
            await save_message(req.conversation_id, HumanMessage(content=req.message))
            if assistant_tokens:
                await save_message(
                    req.conversation_id,
                    AIMessage(content="".join(assistant_tokens)),
                )
            yield _sse(StreamEvent(type="done", content=""))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
