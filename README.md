# Reiseregning Agent v0.1

Travel expense report agent with Human-in-Loop capability.

## Setup

```bash
# Install uv if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync

# Copy environment file and add your Anthropic API key
cp .env.example .env
# Edit .env and add ANTHROPIC_API_KEY=sk-ant-...
```

## Running

```bash
# Terminal 1: Start API server
uv run uvicorn api.main:app --reload

# Terminal 2: Run CLI client
uv run python cli/run.py --file sample.txt --navn "Your Name" --sted Oslo
```

## Testing

```bash
uv run pytest
```

## Architecture

- **API**: FastAPI REST endpoints for agent interaction
- **Agent**: LangChain create_agent with tools for parsing, HIL, reporting
- **Tools**: parse_receipt, ask_user (HIL), generate_report
- **Storage**: SQLite checkpointer for persistent state
- **Client**: CLI for v0.1 (web UI in v0.2)

See `docs/plans/2025-01-04-reiseregning-agent-v0.1-design.md` for full design.
