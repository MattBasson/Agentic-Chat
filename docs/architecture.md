# Architecture — Agentic Chat POC

## Problem Statement

A plain LLM call is stateless and unaware of the world beyond its training data.
It cannot tell you the current time, read a file, or search a document store.
Wrapping the LLM in an **agentic workflow** solves this: before generating a
response, the system _classifies intent_ and can optionally _invoke tools_ to
gather real information before synthesising an answer.

The goal of this POC is to demonstrate this pattern with a minimal but fully
functional vertical slice:

- Chat UI that feels like any other chat app.
- Backend that silently decides whether to answer directly or use a tool.
- Local LLM via Ollama (no cloud services required).

---

## Component Overview

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser (Next.js)                                              │
│                                                                 │
│  ┌──────────────┐  ┌───────────────┐  ┌──────────────────────┐ │
│  │  ChatWindow  │  │   ChatInput   │  │    StatusBadge       │ │
│  │  (messages)  │  │  (text entry) │  │ "thinking" / "tool"  │ │
│  └──────────────┘  └───────────────┘  └──────────────────────┘ │
│          ▲                  │                     ▲             │
│          │ tokens           │ POST /api/chat       │ status     │
│          └──────────────────┴──────────────────────┘           │
└───────────────────────────────┬─────────────────────────────────┘
                                │ SSE stream
┌───────────────────────────────▼─────────────────────────────────┐
│  FastAPI  (apps/api)                                            │
│                                                                 │
│  POST /chat  →  StreamingResponse (text/event-stream)           │
│  In-memory conversation store (dict keyed by conversation_id)  │
└───────────────────────────────┬─────────────────────────────────┘
                                │ run_graph()
┌───────────────────────────────▼─────────────────────────────────┐
│  LangGraph Supervisor Graph  (agents/graph)                     │
│                                                                 │
│  [classify_intent] ──► [execute_tool?] ──► [synthesize]         │
│                                                                 │
│  Prompts loaded from agents/prompts/*.txt (versioned in files)  │
└──────────┬────────────────────┬────────────────────────────────┘
           │ ChatOpenAI         │ dispatch_tool()
┌──────────▼──────────┐  ┌─────▼──────────────────────────────────┐
│  LLM Provider       │  │  Tool Layer  (tools/)                  │
│  (providers/llm)    │  │                                        │
│                     │  │  read_file      file_reader.py         │
│  ChatOpenAI wrapper │  │  search_docs    doc_search.py          │
│  base_url=Ollama    │  │  get_datetime   datetime_tool.py       │
│  configurable via   │  │                                        │
│  env vars           │  │  registry.py  (central dispatch)       │
└──────────┬──────────┘  └────────────────────────────────────────┘
           │
┌──────────▼──────────┐
│  Ollama             │
│  localhost:11434    │
│  OpenAI-compat API  │
└─────────────────────┘
```

---

## LangGraph Workflow

```
                    ┌─────────┐
                    │  START  │
                    └────┬────┘
                         │
                ┌────────▼────────┐
                │ classify_intent │
                │                 │
                │ LLM decides:    │
                │  "direct"       │
                │  "use_tool:X:Y" │
                └────────┬────────┘
                         │
           ┌─────────────┴─────────────┐
           │ intent == "direct"?        │ intent == "use_tool:*"?
           ▼                           ▼
    ┌─────────────┐           ┌──────────────────┐
    │  synthesize │           │   execute_tool   │
    │             │           │                  │
    │ Generate    │           │ dispatch_tool()  │
    │ response    │           │ → tool_result    │
    └──────┬──────┘           └────────┬─────────┘
           │                           │
           │                  ┌────────▼─────────┐
           │                  │    synthesize     │
           │                  │                  │
           │                  │ Generate response │
           │                  │ with tool context │
           │                  └────────┬──────────┘
           │                           │
           └──────────┬────────────────┘
                      ▼
                   ┌─────┐
                   │ END │
                   └─────┘
```

The graph is compiled once at module load (`supervisor.py`) and reused for every
request. State isolation is provided by passing a fresh `AgentState` dict each
time.

---

## SSE Event Protocol

All events are `text/event-stream` lines of the form:

```
data: <json>\n\n
```

Where `<json>` is a serialised `StreamEvent`:

| `type`   | `content`                          | When emitted                          |
|----------|------------------------------------|---------------------------------------|
| `status` | `"thinking"`                       | Immediately when request is received  |
| `status` | `"using tool: <name>"`             | When execute_tool node starts         |
| `token`  | `"<text fragment>"`                | For each streamed LLM output token    |
| `error`  | `"<error message>"`                | On unrecoverable error (stream ends)  |
| `done`   | `""`                               | End of stream                         |

The frontend uses `fetch()` + `ReadableStream` (not `EventSource`) to read this
stream, which allows POST requests with a body.

---

## Tool Interface Contract

Each tool is a plain Python function with a consistent signature:

```python
# No-argument tools
def get_current_datetime() -> str: ...

# Tools with a string argument + config
def read_file(filename: str, data_dir: Path) -> str: ...
def search_docs(query: str, data_dir: Path) -> str: ...
```

All tools return a `str`. The `registry.py` module maps names to functions and
handles argument routing. This flat interface is intentional: it maps directly
to the structure of an MCP tool definition, making it straightforward to wrap
these functions in an MCP server later.

**To add a new tool:**

1. Create `tools/<tool_name>.py` with a function that returns `str`.
2. Import and register it in `tools/registry.py`.
3. Add a line to `agents/prompts/classifier.txt` describing when to use it.

---

## Conversation State Model

Conversation history is held in-memory in the API process:

```python
# apps/api/routes/chat.py
_conversation_store: dict[str, list[dict]] = defaultdict(list)
# key: conversation_id (UUID from client)
# value: [{"role": "user"|"assistant", "content": str}, ...]
```

Each request appends to the history after the response is complete. The
`conversation_id` is generated client-side on page load and sent with every
request, so the server can maintain conversation context.

**Limitations:** This state is lost on server restart. For persistence, replace
`_conversation_store` with a SQLite-backed store.

---

## Design Decisions

### Why LangGraph?

LangGraph models agent workflows as explicit state machines. This makes
branching logic (direct vs. tool path) visible, testable by node, and easy to
extend without rewriting conditional chains. It also provides `astream_events`
for fine-grained streaming without manual instrumentation.

### Why the OpenAI-compatible adapter?

Ollama, vLLM, LM Studio, and many other local runtimes expose the OpenAI chat
completions API. Using `ChatOpenAI` from `langchain-openai` with a custom
`base_url` means the entire provider is swapped by changing two environment
variables. No code changes needed.

### Why keyword search (not vector search) for docs?

Simplicity for a POC. Keyword matching has no dependencies and zero setup.
The `search_docs` function's signature and return type are stable; replacing
its internals with ChromaDB or FAISS is a one-file change.

### Why in-memory conversation state?

Sufficient for a single-process POC demonstrating the architecture. Upgrading
to SQLite requires only replacing the `_conversation_store` dict with an async
SQLite client and a small schema — the rest of the code is unaffected.

### Path to MCP-compatible tools

Each entry in `tools/registry.py` maps one name to one callable. This is
isomorphic to an MCP tool manifest (`name`, `description`, `inputSchema`).
When an MCP server wrapper is added, each tool function becomes an MCP tool
handler with minimal changes.

---

## Extension Points

| What                         | Where to change                                      |
|------------------------------|------------------------------------------------------|
| Add a tool                   | `tools/`, `tools/registry.py`, `prompts/classifier.txt` |
| Swap LLM provider            | `providers/llm/adapter.py` + `.env`                  |
| Add conversation persistence | `apps/api/routes/chat.py` → replace `_conversation_store` |
| Add structured output        | Replace prompt-based classification with function calling in `nodes.py` |
| Add tracing                  | Wrap `run_graph()` with LangSmith or OTEL spans      |
| Add auth                     | FastAPI dependency injection on `/chat`               |
| Add more agent nodes         | `agents/graph/nodes.py` + `supervisor.py`            |
| Semantic doc search          | Replace `tools/doc_search.py` internals with embeddings |

---

## Known Limitations (v0.1)

- Intent classification is prompt-based; unusual phrasings may mismatch.
  Structured output / function calling would be more reliable.
- Conversation history is in-memory; lost on restart.
- No authentication or rate limiting.
- Single-node graph; no parallel tool execution.
- `search_docs` uses substring matching (case-insensitive) only.
- No evaluation harness yet (the `evals/` directory is a placeholder).
