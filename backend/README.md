# Reiseregning Backend

FastAPI + LangGraph backend for travel expense report agent with Human-in-Loop capability.

> **💡 Tip**: For easier monorepo management, use the root-level Makefile:
> - `make backend` - Start backend server
> - `make test-backend` - Run tests
> - `make dev` - Start both backend + frontend
> - See [root README](../README.md) for all commands

## Setup

From the backend directory:

```bash
# Install dependencies
uv sync

# Copy environment file and add your OpenAI API key (in root directory)
cp ../.env.example ../.env
# Edit ../.env and add OPENAI_API_KEY=sk-...
```

## Running

```bash
# Start API server (from backend/)
uv run uvicorn api.main:app --reload --port 8000

# Test streaming in browser
# Open http://localhost:8000/demo
```

## Testing

```bash
# Run all tests (from backend/)
uv run pytest -v

# Run specific test file
uv run pytest tests/test_integration.py -v

# Run with output
uv run pytest -v -s
```

## Backend Structure

```
backend/
├── api/              # FastAPI application
│   ├── main.py       # REST + SSE streaming endpoints
│   └── models.py     # Request/response models
├── agent/            # LangGraph agent
│   ├── graph.py      # StateGraph definition
│   ├── state.py      # State models
│   ├── tools.py      # Agent tools
│   ├── prompts.py    # System prompts
│   └── logger.py     # Structured logging
├── tests/            # Test suite
├── assets/           # Logo for PDF generation
├── fixtures/         # Test data (receipts)
├── docs/             # Backend documentation
├── pyproject.toml    # Dependencies
├── uv.lock           # Lockfile
├── langgraph.json    # LangGraph config
└── Makefile          # Build commands
```

## Architecture

- **API**: FastAPI REST + SSE endpoints for real-time agent interaction
- **Agent**: LangGraph StateGraph with OpenAI GPT-4o
- **Tools**: parse_receipt, ask_user (HIL), convert_currency, generate_report, etc.
- **Storage**: SQLite checkpointer for persistent conversation state (in root `../checkpoints.db`)
- **Streaming**: Server-Sent Events (SSE) for real-time token streaming

## API Endpoints

### Traditional REST
- `POST /upload` - Upload receipts, returns run_id
- `GET /runs/{run_id}/status` - Check run status
- `POST /runs/{run_id}/answer` - Submit answer to interrupt

### Streaming (SSE)
- `POST /runs/stream` - Start new conversation with streaming
- `POST /runs/{thread_id}/stream` - Continue existing conversation
- Add `?debug=true` to see tool outputs

### Other
- `GET /demo` - HTML streaming demo
- `GET /files/{thread_id}/outputs/{filename}` - Download generated reports

## Documentation

- [CLAUDE.md](CLAUDE.md) - Comprehensive project guide for Claude Code
- [docs/STREAMING_GUIDE.md](docs/STREAMING_GUIDE.md) - Streaming API documentation
- [docs/agent-architecture.md](docs/agent-architecture.md) - Agent design

## Troubleshooting

**"ModuleNotFoundError"**
- Run `uv sync` to install dependencies

**"OPENAI_API_KEY not set"**
- Add your API key to `../.env` in root directory

**"Connection refused"**
- Make sure API server is running (`uv run uvicorn api.main:app`)

**Tests failing**
- Check that `../.env` has valid OPENAI_API_KEY
- LLM tests may be flaky - retry once
