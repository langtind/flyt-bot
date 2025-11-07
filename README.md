# Reiseregning - Travel Expense Report Agent

Monorepo for travel expense report agent with LangGraph backend and React frontend.

## Project Structure

```
reiseregning/
├── backend/           # FastAPI + LangGraph backend
│   ├── agent/         # LangGraph agent (graph, tools, state)
│   ├── api/           # FastAPI endpoints (REST + SSE)
│   ├── tests/         # Test suite
│   ├── assets/        # Logo for PDF generation
│   ├── fixtures/      # Test data (receipts)
│   ├── docs/          # Backend documentation
│   ├── pyproject.toml # Python dependencies
│   └── README.md      # Backend documentation
├── frontend/          # React + Vite + TypeScript
│   ├── src/           # React source code
│   ├── public/        # Static assets
│   ├── reference/     # Reference implementations
│   ├── package.json   # Node dependencies
│   └── README.md      # Frontend documentation
├── tools/             # Development tools
│   └── cli/           # CLI client for testing
├── files/             # Runtime data (uploads, outputs, logs)
├── checkpoints.db     # SQLite conversation state
├── .env               # Environment variables (shared)
└── README.md          # This file
```

## Quick Start

### Prerequisites

- Python 3.11+ with [uv](https://github.com/astral-sh/uv) package manager
- [Bun](https://bun.sh) 1.0+ (fast JavaScript runtime & package manager)
- OpenAI API key

### Environment Setup

```bash
# Copy environment template
cp .env.example .env

# Add your OpenAI API key to .env
echo "OPENAI_API_KEY=sk-..." >> .env
```

### Backend Setup

```bash
cd backend

# Install Python dependencies
uv sync

# Run backend server
uv run uvicorn api.main:app --reload --port 8000

# In another terminal: Run tests
uv run pytest -v
```

Backend runs on **http://localhost:8000**

### Frontend Setup

```bash
cd frontend

# Install dependencies with Bun
bun install

# Run frontend dev server
bun run dev
```

Frontend runs on **http://localhost:3000**

## Features

- **LangGraph Agent**: AI-powered expense report generation with GPT-4o
- **Human-in-the-Loop (HIL)**: Interactive Q&A for missing information
- **Receipt Processing**: OCR support for PDFs and images
- **Currency Conversion**: Historical exchange rates via Frankfurter API
- **Norwegian Tax Compliance**: Skatteetaten requirements (§ 5-1-3)
- **Real-time Streaming**: Server-Sent Events (SSE) for live updates
- **Structured Logging**: JSON logs for debugging and audit trails
- **PDF & JSON Export**: Generate formatted reports with logo

## Architecture

### Backend (FastAPI + LangGraph)

- **Agent**: LangGraph StateGraph with discrete nodes (agent_node, tool_node)
- **Tools**: `parse_receipt`, `ask_user`, `convert_currency`, `validate_expense_data`, `generate_report_preview`, `finalize_pdf_and_json`
- **API**: REST + SSE streaming endpoints
- **Storage**: AsyncSqliteSaver for conversation persistence

### Frontend (React + Vite)

- **Chat Interface**: Real-time streaming with SSE
- **File Upload**: Drag & drop receipt upload
- **Interrupt Handling**: Structured questions (yes/no, select, freetext)
- **Report Preview**: Markdown rendering with download links

## Documentation

- [Makefile Reference](MAKEFILE_REFERENCE.md) - Complete guide to Makefile commands
- [Backend README](backend/README.md) - Backend setup and API documentation
- [Frontend README](frontend/README.md) - Frontend development guide
- [Backend CLAUDE.md](backend/CLAUDE.md) - Comprehensive project guide
- [Streaming Guide](backend/docs/STREAMING_GUIDE.md) - Real-time streaming API
- [Frontend Integration](frontend/docs/FRONTEND_INTEGRATION.md) - Frontend integration guide

## Development Workflow

### Quick Start with Makefile

The easiest way to work with the monorepo is using the root-level Makefile:

```bash
# Install all dependencies (backend + frontend)
make install

# Start both backend and frontend in parallel
make dev

# See all available commands
make help
```

### Manual Commands (Alternative)

**Backend:**
```bash
cd backend
make install      # Install dependencies
make backend      # Start server
make tests        # Run tests
```

**Frontend:**
```bash
cd frontend
bun run dev       # Start dev server
bun run build     # Build for production
bun run lint      # Run ESLint
```

**Monorepo (root level):**
```bash
make install      # Install all dependencies
make dev          # Start backend + frontend
make tests        # Run all tests
make lint         # Lint all code
make clean        # Clean all artifacts
make help         # Show all available commands
```

**CLI Tool:**
```bash
cd tools/cli
python run.py --file receipt.pdf --navn "Name" --sted "Oslo"
```

## Environment Variables

Required in `.env` (in root):

- `OPENAI_API_KEY` - OpenAI API key for GPT-4o

Optional:
- `LANGSMITH_API_KEY` - LangSmith tracing
- `LANGSMITH_TRACING_V2=true` - Enable tracing
- `LANGSMITH_PROJECT=reiseregning-agent` - Project name

## Testing

Backend tests:
```bash
cd backend
uv run pytest -v                           # All tests
uv run pytest tests/test_tools.py  # Specific file
uv run pytest -v -s                        # With print output
```

## Troubleshooting

**Backend: "ModuleNotFoundError"**
- Run `uv sync` from backend/ directory
- Make sure you're running commands from backend/ directory
- Verify that agent/ and api/ packages exist in backend/

**Backend: "OPENAI_API_KEY not set"**
- Check that `.env` exists in root directory
- Verify API key is valid

**Frontend: "Cannot connect to backend"**
- Make sure backend is running on http://localhost:8000
- Check vite.config.ts proxy configuration

**Database locked errors**
- Stop all running backend instances
- Delete `checkpoints.db-wal` and `checkpoints.db-shm` files

## Makefile Commands

The root-level Makefile provides convenient commands for managing the entire monorepo:

### Setup & Installation
- `make install` - Install all dependencies (backend + frontend)
- `make install-backend` - Install only backend dependencies
- `make install-frontend` - Install only frontend dependencies

### Development
- `make dev` - Start both backend and frontend in parallel
- `make backend` - Start backend server only
- `make frontend` - Start frontend dev server only

### Testing
- `make tests` - Run all tests (backend)
- `make test-backend` - Run backend tests
- `make test-watch` - Run backend tests in watch mode

### Code Quality
- `make lint` - Lint all code (backend + frontend)
- `make lint-backend` - Lint backend Python code
- `make lint-frontend` - Lint frontend TypeScript code
- `make format` - Format all code
- `make format-backend` - Format backend Python code

### Maintenance
- `make clean` - Clean all build artifacts and caches
- `make clean-backend` - Clean backend artifacts only
- `make clean-frontend` - Clean frontend artifacts only
- `make status` - Show git status and project info

### Database
- `make db-reset` - Reset conversation database
- `make db-backup` - Backup conversation database

### Other
- `make build-frontend` - Build frontend for production
- `make cli ARGS="--file receipt.pdf"` - Run CLI tool with arguments
- `make help` - Show all available commands

## Contributing

This is a monorepo with clear separation:
- Backend changes go in `backend/`
- Frontend changes go in `frontend/`
- Shared runtime data in `files/` and `checkpoints.db`

## License

Private project.
