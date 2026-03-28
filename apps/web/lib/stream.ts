/**
 * SSE streaming client.
 *
 * Uses the Fetch API with a streaming body reader to consume the SSE stream
 * from the /chat endpoint. Each event is a JSON-encoded StreamEvent:
 *
 *   data: {"type":"status","content":"thinking"}
 *   data: {"type":"token","content":"Hello"}
 *   data: {"type":"done","content":""}
 */

type StreamEvent = {
  type: "status" | "token" | "error" | "done";
  content: string;
};

type StreamChatOptions = {
  message: string;
  conversationId: string;
  onStatus: (status: string) => void;
  onToken: (token: string) => void;
  onDone: () => void;
  onError: (error: string) => void;
};

export async function streamChat(opts: StreamChatOptions): Promise<void> {
  const { message, conversationId, onStatus, onToken, onDone, onError } = opts;

  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
  });

  if (!response.ok) {
    const text = await response.text();
    onError(`HTTP ${response.status}: ${text}`);
    return;
  }

  if (!response.body) {
    onError("No response body");
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    // SSE lines are separated by double newlines; split and process each line
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? ""; // keep the incomplete last line in buffer

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed.startsWith("data:")) continue;

      const json = trimmed.slice(5).trim();
      if (!json) continue;

      let event: StreamEvent;
      try {
        event = JSON.parse(json);
      } catch {
        continue;
      }

      switch (event.type) {
        case "status":
          onStatus(event.content);
          break;
        case "token":
          onToken(event.content);
          break;
        case "error":
          onError(event.content);
          return;
        case "done":
          onDone();
          return;
      }
    }
  }

  // Stream ended without a "done" event (e.g. server closed connection)
  onDone();
}
