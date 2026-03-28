"""
Pydantic schemas for the /chat API boundary.
These define the wire format between the frontend and the FastAPI backend.
"""

from pydantic import BaseModel, Field
import uuid


class ChatMessage(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    conversation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    history: list[ChatMessage] = Field(default_factory=list)


class StreamEvent(BaseModel):
    """
    SSE event payload sent from the backend to the browser.

    type values:
      - "status"  : informational state update (e.g. "thinking", "using tool: read_file")
      - "token"   : a single streamed text token from the LLM
      - "error"   : an error message; the stream will close after this
      - "done"    : signals end of stream
    """

    type: str = Field(..., pattern="^(status|token|error|done)$")
    content: str = ""
