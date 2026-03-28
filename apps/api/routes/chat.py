"""
/chat streaming endpoint.

Accepts a ChatRequest and returns a text/event-stream (SSE) response.
Each SSE event is a JSON-encoded StreamEvent object:

  data: {"type": "status", "content": "thinking"}
  data: {"type": "status", "content": "using tool: get_datetime"}
  data: {"type": "token",  "content": "The current time is..."}
  data: {"type": "done",   "content": ""}

The frontend reads these events and updates the UI accordingly.
"""

import json
import logging
from collections import defaultdict

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from agents.graph.supervisor import run_graph
from agents.schemas.chat import ChatRequest, StreamEvent

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory conversation store: {conversation_id: [{"role": ..., "content": ...}]}
# Suitable for a single-process POC. Replace with a DB-backed store for production.
_conversation_store: dict[str, list[dict]] = defaultdict(list)


def _sse(event: StreamEvent) -> str:
    """Format a StreamEvent as a Server-Sent Events data line."""
    return f"data: {event.model_dump_json()}\n\n"


@router.post("/chat")
async def chat_endpoint(req: ChatRequest) -> StreamingResponse:
    """
    Main chat endpoint. Runs the LangGraph supervisor graph and streams
    SSE events back to the client.
    """
    history = _conversation_store[req.conversation_id]

    # Seed history from the request if the client provides it (e.g. on first load)
    if not history and req.history:
        history.extend([m.model_dump() for m in req.history])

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

        except Exception as exc:
            logger.exception("Error during graph execution: %s", exc)
            yield _sse(StreamEvent(type="error", content=str(exc)))
        finally:
            # Persist the exchange regardless of success/error
            history.append({"role": "user", "content": req.message})
            if assistant_tokens:
                history.append({"role": "assistant", "content": "".join(assistant_tokens)})
            yield _sse(StreamEvent(type="done", content=""))

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # disable nginx buffering if deployed behind nginx
        },
    )
