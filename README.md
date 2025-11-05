# Reiseregning Agent v0.1

Travel expense report agent with Human-in-Loop capability.

## Setup

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync

# Copy environment file and add your OpenAI API key
cp .env.example .env
# Edit .env and add OPENAI_API_KEY=sk-...
```

## Running

```bash
# Terminal 1: Start API server
uv run uvicorn api.main:app --reload --port 8000

# Terminal 2: Run CLI client
uv run python cli/run.py --file sample.txt --navn "Your Name" --sted Oslo

# OR: Test streaming in browser
# Open test_streaming.html in browser
```

## 🌊 NEW: Streaming Support

Denne appen støtter nå **real-time streaming** for en førsteklasses brukeropplevelse!

**Quick start:**

1. Start server: `uv run uvicorn api.main:app --reload --port 8000`
2. Åpne browser: **http://localhost:8000/demo** 🎯
3. Se LLM tokens og agent progress i sanntid!

**Features:**

- ✅ Stream LLM tokens mens de genereres
- ✅ Vis node execution progress
- ✅ Real-time status updates
- ✅ Server-Sent Events (SSE) protocol
- ✅ Ferdig HTML demo interface

Se [STREAMING_GUIDE.md](STREAMING_GUIDE.md) for komplett dokumentasjon.

## Testing

```bash
# Run all tests
uv run pytest -v

# Run specific test file
uv run pytest tests/test_integration.py -v

# Run with output
uv run pytest -v -s
```

## Example Usage

```bash
# 1. Start API server
uv run uvicorn api.main:app --reload

# 2. In another terminal, run CLI
uv run python cli/run.py --file sample.txt --navn "Arild" --sted Oslo
# With all business fixtures
uv run python cli/run.py --test-fixtures --navn "Arild"
# Fixtures + a clearly private souvenir (for guardrail testing)
uv run python cli/run.py --test-fixtures-with-private --navn "Arild"

# Example interaction:
# 📄 Laster opp kvittering fra sample.txt...
# ✅ Opprettet run: uuid-123
#
# 🤖 Agent: Jeg ser en kvittering fra Milano på 23.50 EUR...
#
# ❓ Hvilken dato var denne utgiften? (YYYY-MM-DD) 2025-10-18
#
# ⏳ Sender svar...
#
# ✅ Ferdig!
#
# 📋 Rapport:
# # Reiseregning
# ...
```

## Project Structure

```
reiseregning/
├── api/              # FastAPI application
│   ├── main.py       # REST endpoints
│   └── models.py     # Request/response models
├── agent/            # Agent graph and tools
│   ├── graph.py      # LangChain agent setup
│   ├── state.py      # State models
│   └── tools.py      # parse_receipt, ask_user, generate_report
├── cli/              # CLI client
│   └── run.py        # Interactive CLI
├── tests/            # Tests
│   ├── test_integration.py  # End-to-end tests
│   └── ...
├── docs/plans/       # Design documents
├── checkpoints.db    # SQLite state (gitignored)
└── sample.txt        # Example receipt
```

## Architecture

- **API**: FastAPI REST endpoints for agent interaction
- **Agent**: LangChain create_agent with OpenAI GPT-4o
- **Tools**: parse_receipt, ask_user (HIL), generate_report
- **Storage**: SQLite checkpointer for persistent state
- **Client**: CLI for v0.1 (web UI in v0.2)

## Troubleshooting

**"ModuleNotFoundError"**

- Run `uv sync` to install dependencies

**"OPENAI_API_KEY not set"**

- Copy `.env.example` to `.env`
- Add your API key to `.env`

**"Connection refused"**

- Make sure API server is running (`uv run uvicorn api.main:app`)

**Tests failing**

- Check that `.env` has valid OPENAI_API_KEY
- LLM tests may be flaky - retry once
