# Agentic Chat

A proof-of-concept chat application that looks like a normal chat interface but uses an **agentic workflow** behind the scenes.

When you send a message, the system doesn't just call an LLM and return the result. Instead, a [LangGraph](https://github.com/langchain-ai/langgraph) supervisor graph:

1. **Classifies your intent** — should it answer directly, or invoke a tool?
2. **Executes a tool** if needed (read a file, search documents, get the current time).
3. **Synthesises a response** using any tool results, then streams it back to you.

All of this runs against a **locally-running LLM** via [Ollama](https://ollama.com). No cloud API keys required.

---

## What makes it "agentic"?

| Plain chatbot | Agentic Chat |
|---------------|--------------|
| One LLM call → response | Intent classification → optional tool use → synthesis |
| No tool access | Can read files, search documents, check the time |
| Static knowledge | Grounded in real local data and system state |
| Opaque execution | UI shows status: _"thinking"_, _"using tool: read_file"_ |

---

## Architecture

```
Browser (Next.js)
  └─ POST /api/chat (SSE stream)
       └─ FastAPI
            └─ LangGraph Supervisor Graph
                 ├─ classify_intent node
                 ├─ execute_tool node  (conditional)
                 └─ synthesize node
                      └─ ChatOpenAI adapter → Ollama
```

See [docs/architecture.md](docs/architecture.md) for the full design, data flow diagrams, SSE event protocol, and extension guide.

---

## Prerequisites

| Dependency | Version | Install |
|------------|---------|---------|
| Python | 3.11+ | [python.org](https://www.python.org/downloads/) |
| Node.js | 18+ | [nodejs.org](https://nodejs.org/) |
| Ollama | latest | [ollama.com](https://ollama.com) |

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/mattbasson/agentic-chat.git
cd agentic-chat
bash scripts/setup.sh
```

Or manually:

```bash
pip install -e ".[dev]"
cd apps/web && npm install && cd ../..
cp .env.example .env
```

### 2. Configure environment

Edit `.env`:

```env
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=qwen3:latest
API_PORT=8000
CORS_ORIGIN=http://localhost:3000
DATA_DIR=./data
```

### 3. Start Ollama and pull a model

```bash
ollama serve           # if not already running as a service
ollama pull qwen3:latest
```

Verify everything is ready:

```bash
make check-ollama
```

### 4. Run the application

**Terminal 1 — API server:**

```bash
make dev-api
# Starts FastAPI on http://localhost:8000
```

**Terminal 2 — Frontend:**

```bash
make dev-web
# Starts Next.js on http://localhost:3000
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

---

## Usage

### Example prompts

| Prompt | What happens |
|--------|-------------|
| `Hello, how are you?` | Direct LLM response — no tools |
| `What time is it?` | Routes to `get_datetime` tool → streams answer |
| `Show me sample_doc_1.txt` | Routes to `read_file` tool → streams file content |
| `Search my docs for Ollama` | Routes to `search_docs` tool → finds matching snippets |
| `Explain what LangGraph is` | Direct LLM response from training knowledge |

The status indicator in the top-right shows:
- **`thinking`** — request received, classification in progress
- **`using tool: <name>`** — a tool is being invoked
- *(empty)* — idle

### Adding your own documents

Drop any `.txt` files into the `data/` directory. They will be immediately
available to the `search_docs` and `read_file` tools without restarting.

---

## Project Structure

```
Agentic-Chat/
├── apps/
│   ├── api/                    FastAPI backend
│   │   ├── config.py           Settings (pydantic-settings + .env)
│   │   ├── main.py             App entrypoint, CORS, route mounts
│   │   └── routes/chat.py      /chat SSE streaming endpoint
│   └── web/                    Next.js frontend
│       ├── app/                Next.js App Router pages
│       ├── components/         React UI components
│       └── lib/stream.ts       SSE streaming client helper
│
├── agents/
│   ├── graph/
│   │   ├── nodes.py            LangGraph node functions
│   │   └── supervisor.py       Graph definition + run_graph()
│   ├── prompts/                Versioned prompt files (not embedded in code)
│   │   ├── classifier.txt      Intent classification instructions
│   │   ├── synthesizer.txt     Response synthesis instructions
│   │   └── system.txt          General assistant persona
│   └── schemas/
│       ├── chat.py             ChatRequest / StreamEvent Pydantic models
│       └── state.py            AgentState TypedDict
│
├── providers/
│   └── llm/adapter.py          OllamaAdapter (ChatOpenAI wrapper)
│
├── tools/
│   ├── datetime_tool.py        get_current_datetime()
│   ├── file_reader.py          read_file() — safe file access
│   ├── doc_search.py           search_docs() — keyword search
│   └── registry.py             Tool registry + dispatch
│
├── data/                       Local documents (readable by tools)
│   ├── sample_doc_1.txt
│   └── sample_doc_2.txt
│
├── tests/
│   ├── conftest.py
│   ├── test_tools.py
│   └── test_graph.py
│
├── docs/
│   └── architecture.md         Full architecture documentation
│
├── scripts/
│   ├── setup.sh                First-time setup
│   └── check_ollama.sh         Verify Ollama health
│
├── .env.example                Environment variable template
├── Makefile                    Common development tasks
└── pyproject.toml              Python project + dependencies
```

---

## Development

### Running tests

```bash
make test
# or
pytest tests/ -v
```

Tests run without Ollama — the LLM is mocked. All tool logic and graph routing
is exercised with unit tests.

### Available make targets

```
make install       Install all dependencies (Python + Node)
make install-api   Install Python dependencies only
make install-web   Install Node dependencies only
make dev-api       Run FastAPI with hot reload
make dev-web       Run Next.js dev server
make test          Run pytest
make lint          Run ruff linter
make check-ollama  Verify Ollama is running and model is available
make help          Show all targets
```

### API reference

The API is self-documented at [http://localhost:8000/docs](http://localhost:8000/docs) (Swagger UI) when running.

**`POST /chat`** — Main chat endpoint

Request body:
```json
{
  "message": "What time is it?",
  "conversation_id": "optional-uuid-for-history",
  "history": []
}
```

Response: `text/event-stream` with JSON events (see [docs/architecture.md](docs/architecture.md#sse-event-protocol)).

**`GET /health`** — Health check

```json
{"status": "ok", "model": "qwen3:latest"}
```

---

## Configuration Reference

All settings are read from `.env` (or environment variables):

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | OpenAI-compatible API endpoint |
| `OLLAMA_MODEL` | `qwen3:latest` | Model name to use |
| `OLLAMA_TEMPERATURE` | `0.7` | Sampling temperature |
| `API_PORT` | `8000` | FastAPI listen port |
| `CORS_ORIGIN` | `http://localhost:3000` | Allowed frontend origin |
| `DATA_DIR` | `./data` | Directory for tool file access |

### Swapping the LLM provider

To use a different OpenAI-compatible endpoint (e.g. LM Studio, vLLM, a hosted provider):

```env
OLLAMA_BASE_URL=http://localhost:1234/v1   # LM Studio default
OLLAMA_MODEL=lmstudio-community/Phi-4
```

For a real OpenAI API key, update `providers/llm/adapter.py` to pass `api_key` from settings instead of the placeholder string `"ollama"`.

---

## Adding a New Tool

1. **Implement** the tool in `tools/<name>.py`:
   ```python
   def my_tool(query: str, data_dir: Path) -> str:
       ...
       return result_as_string
   ```

2. **Register** it in `tools/registry.py`:
   ```python
   from tools.my_tool import my_tool
   # Add to dispatch_tool():
   if tool_name == "my_tool":
       return my_tool(query=argument, data_dir=data_dir)
   ```

3. **Update the classifier prompt** in `agents/prompts/classifier.txt` to describe when the new tool should be invoked.

4. **Write a test** in `tests/test_tools.py`.

---

## Known Limitations

- **In-memory state**: conversation history is lost on API restart. Upgrade path: replace `_conversation_store` in `apps/api/routes/chat.py` with a SQLite-backed store.
- **Prompt-based classification**: intent classification may misfire on unusual phrasing. Upgrade path: use structured output / function calling in `agents/graph/nodes.py`.
- **Keyword-only search**: `search_docs` uses substring matching. Upgrade path: swap the internals of `tools/doc_search.py` with embeddings + a vector store.
- **Single process**: no support for multiple workers sharing conversation state. Upgrade path: move state to Redis or a database.
- **No auth**: the `/chat` endpoint is open. Add FastAPI dependency injection for token/session auth when needed.

---

## Next Steps

- [ ] Replace prompt-based classification with LLM function calling
- [ ] Add SQLite persistence for conversation history
- [ ] Add semantic document search (ChromaDB or FAISS)
- [ ] Wrap tools in an MCP server for external tool interoperability
- [ ] Add LangSmith tracing for observability
- [ ] Add evaluation harness in `evals/`
- [ ] Add authentication (JWT or session-based)

---

## License

GNU General Public License v3.0 — see [LICENSE](LICENSE).
