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
| `status` | `"using tool: <name>"`             | When a tool node starts               |
| `token`  | `"<text fragment>"`                | For each streamed LLM output token    |
| `error`  | `"<error message>"`                | On unrecoverable error (stream ends)  |
| `trace`  | `"<run-id>"`                       | After streaming; only when LangSmith tracing is enabled |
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

Conversation history is persisted in a local SQLite database (`chat.db` by
default, configurable via `DATABASE_PATH`).

### Schema

```sql
-- One row per conversation thread
CREATE TABLE conversations (
    id         TEXT PRIMARY KEY,   -- UUID generated client-side
    created_at TEXT NOT NULL       -- ISO-8601 UTC timestamp
);

-- One row per message (human or AI)
CREATE TABLE messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL,   -- "human", "ai", "tool", …
    content         TEXT NOT NULL,   -- full LangChain message dict as JSON
    created_at      TEXT NOT NULL
);
```

Messages are serialised with LangChain's `messages_to_dict` /
`messages_from_dict` helpers so `HumanMessage`, `AIMessage`, `ToolMessage`, and
`SystemMessage` all round-trip correctly. The `role` column stores a plain
string for easy querying; the `content` column holds the full serialised dict
for lossless deserialisation back into typed `BaseMessage` objects.

### Persistence layer (`apps/api/db.py`)

| Function | Purpose |
|---|---|
| `init_db(path)` | Create tables if absent — call once at startup |
| `load_conversation(id)` | Return all messages oldest-first |
| `save_message(id, message)` | Upsert conversation row + append message |
| `list_conversations()` | Return `[{id, created_at, message_count}]` desc |
| `delete_conversation(id)` | Cascade-delete conversation + messages |

### Conversation management API

```
GET    /conversations          List all conversations
GET    /conversations/{id}     Full message history for one conversation
DELETE /conversations/{id}     Delete conversation and all its messages
```

The `conversation_id` is generated client-side on page load and sent with
every `/chat` request. History is loaded from SQLite at the start of each
turn and persisted immediately after.

---

## LangSmith Tracing

LangSmith provides a hosted trace viewer for LangChain / LangGraph runs.
Tracing is **opt-in** and requires no code changes — it is enabled entirely
through environment variables.

### Enabling tracing

```dotenv
LANGSMITH_API_KEY=lsv2_...   # from smith.langchain.com → Settings → API Keys
LANGSMITH_TRACING=true
LANGSMITH_PROJECT=agentic-chat   # logical project name in LangSmith
```

At startup, `apps/api/main.py` calls `_configure_langsmith(settings)` which
sets the `LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, and `LANGCHAIN_PROJECT`
environment variables that the LangChain SDK reads automatically. When
`LANGSMITH_API_KEY` is empty or `LANGSMITH_TRACING` is `false`, the function
is a no-op and no network calls are made.

### Run ID and trace SSE event

Each call to `run_graph()` generates a `uuid4` run ID that is passed to
`astream_events(..., run_id=run_id)`. This ties all spans in a single
agent turn to one LangSmith trace. After streaming completes, a final SSE
event is emitted:

```json
{"type": "trace", "content": "<run-id>"}
```

Clients can use this to construct a deep-link into the LangSmith UI:
`https://smith.langchain.com/o/<org>/projects/p/<project>/r/<run-id>`.

When tracing is disabled the `trace` event is never emitted.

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
| Add conversation persistence | Implemented — `apps/api/db.py` + `routes/conversations.py` |
| Add structured output        | Replace prompt-based classification with function calling in `nodes.py` |
| Add tracing                  | Implemented — set `LANGSMITH_API_KEY` + `LANGSMITH_TRACING=true` |
| Add auth                     | FastAPI dependency injection on `/chat`               |
| Add more agent nodes         | `agents/graph/nodes.py` + `supervisor.py`            |
| Semantic doc search          | Replace `tools/doc_search.py` internals with embeddings |

---

## Known Limitations

- No authentication or rate limiting.
- Single-node graph; no parallel tool execution.
- `search_docs` uses substring matching (case-insensitive) only.
- No evaluation harness yet (the `evals/` directory is a placeholder).
- SQLite is single-writer; for high-concurrency deployments consider PostgreSQL.
