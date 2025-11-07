# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Travel expense report agent (reiseregning) built with LangGraph, FastAPI, and OpenAI GPT-4o. Supports Norwegian tax requirements (Skatteetaten), multi-currency conversion, and human-in-the-loop (HIL) interactions for missing information.

## MCP Server Usage

**LangChain/LangGraph Documentation Access:**

For ANY question about LangChain or LangGraph, use the `langgraph-docs` MCP server:
1. Call `list_doc_sources` to see available documentation sources
2. Call `fetch_docs` with your query to search the documentation
3. Reflect on the URLs returned in the llms.txt files
4. Call `fetch_docs` on specific relevant URLs for detailed information

This ensures you have access to the latest LangChain and LangGraph documentation when working with the agent code.

## Common Commands

### Development Setup
```bash
# Install dependencies
uv sync

# Setup environment
cp .env.example .env
# Edit .env and add OPENAI_API_KEY=sk-...
```

### Running the Application
```bash
# Start API server (with hot reload)
uv run uvicorn api.main:app --reload --port 8000

# Run CLI client
uv run python cli/run.py --file sample.txt --navn "Name" --sted Oslo

# Access streaming demo in browser
# http://localhost:8000/demo
```

### Testing
```bash
# Run all tests
uv run pytest -v

# Run specific test file
uv run pytest tests/test_integration.py -v

# Run with output (see print statements)
uv run pytest -v -s

# Run single test
uv run pytest tests/test_tools.py::test_parse_receipt -v
```

### Code Quality
```bash
# Format code
uv run ruff format .

# Lint code
uv run ruff check .

# Auto-fix linting issues
uv run ruff check --fix .
```

## Architecture

### LangGraph Agent Pattern (agent/graph.py)

The agent uses explicit LangGraph StateGraph with discrete nodes:

1. **State Management**: Uses `MessagesState` for conversation history
2. **Nodes**:
   - `agent_node`: LLM reasoning (decides to call tools or respond)
   - `tool_node_wrapper`: Executes tools via LangGraph's ToolNode
3. **Routing**: Conditional edge `should_continue` routes between tools and END
4. **Persistence**: AsyncSqliteSaver stores state in `checkpoints.db` for HIL support
5. **Loop**: After tool execution, always loops back to agent_node

**Critical**: The graph uses a global checkpointer set via `set_checkpointer()` during FastAPI startup. The checkpointer MUST be initialized in the lifespan context manager before any agent operations.

### Tool Architecture (agent/tools.py)

Tools follow LangGraph `@tool` decorator pattern:

**Receipt Processing**:
- `parse_receipt`: Extracts structured data from text/PDF/images using GPT-4o Vision
  - Handles base64-encoded data
  - Compresses images to 80KB to reduce token usage
  - Extracts merchant, date, payment_date, end_date, total, currency
- `extract_travel_info_from_receipts`: AI reflection to infer destination, dates, purpose from receipts

**User Interaction**:
- `ask_user`: Triggers HIL interrupt with `interrupt()` from langgraph.types
  - Supports structured clarifications (yes_no, single_select, multi_select, freetext)
  - Pauses graph execution until user responds via API

**Currency & Validation**:
- `convert_currency`: Historical exchange rates via Frankfurter API (ECB data)
  - Caches rates to avoid redundant API calls
- `validate_expense_data`: Checks for missing info and Skatteetaten compliance

**Report Generation**:
- `generate_report_preview`: Creates markdown preview for user approval
  - Includes automatic review via `review_report` tool
- `finalize_pdf_and_json`: Generates final PDF and JSON exports
  - Uses reportlab for PDF generation with custom PageTemplate for logo placement
  - **Critical**: Use PNG images, not SVG - SVG coordinate systems are unreliable in reportlab
  - Uses strict Pydantic models (ExpenseReportExport) for type-safe JSON
  - Saves outputs to `files/{thread_id}/outputs/`
- `parse_receipt`: Handles both digital and scanned PDFs
  - If text extraction fails (scanned PDF), converts to image with pdf2image
  - Requires poppler system dependency (`brew install poppler`)
  - Uses GPT-4o Vision API for OCR on scanned receipts

### API Architecture (api/main.py)

FastAPI application with two endpoint styles:

**Traditional REST**:
- `POST /upload`: Upload receipts (multipart), returns run_id
  - Processes files in parallel (max 5 workers)
  - Extracts travel info from receipts before starting agent
- `GET /runs/{run_id}/status`: Check run status, get interrupts
- `POST /runs/{run_id}/answer`: Submit answer to interrupt

**Streaming (SSE)**:
- `POST /runs/stream`: Start/continue run with real-time events
  - Supports both JSON and multipart/form-data (with files)
  - Streams tokens, interrupts, and completion in Server-Sent Events format
  - Use `?debug=true` to include tool outputs in stream
  - Handles continuation vs new conversation via thread_id

**Critical State Handling**:
- Continuation logic checks for:
  1. Existing interrupt (resume with `Command(resume=...)`)
  2. Mid-execution (resume with `None` to continue)
  3. Unanswered tool calls (AUTO-REPAIR with `Command(resume=...)`)
  4. New conversation (regular message input)

**Auto-Repair for Thread Corruption**:
- Detects when interrupt answer was sent to wrong endpoint (frontend routing bug)
- Instead of terminating, uses `Command(resume=...)` to treat message as interrupt answer
- Logs auto-repair action for debugging
- **Frontend fix**: Must keep `hasActiveInterrupt = true` during `sendMessage()` to route correctly
  - Clear flag AFTER message is sent, not before
  - Bug: Setting to `false` before sending causes routing to `/runs/stream` instead of `/runs/{threadId}/stream`

**File Storage Structure**:
- Each thread gets isolated directory: `files/{thread_id}/`
  - `uploads/`: Uploaded receipt files (saved on upload)
  - `outputs/`: Generated PDF and JSON reports
  - `thread.jsonl`: Structured event log (see Logging section below)

### State Models (agent/state.py)

Simple Pydantic models for agent state - NOT used by MessagesState but useful for type hints:
- `Receipt`: Parsed receipt data
- `TravelData`: Travel information (car, km, locations)
- `AgentState`: Conversation state (run_id, messages, receipts, travel, metadata, report_md)

### Prompts (agent/prompts.py)

System prompt defines agent behavior - imported by graph.py and injected into conversation.

### Logging System (agent/logger.py)

**ThreadLogger** provides structured logging for debugging and audit trails:

**Format**: JSON Lines (.jsonl) - one JSON event per line
- File location: `files/{thread_id}/thread.jsonl`
- Each event has: `timestamp`, `event_type`, `data`

**Event Types**:
1. `message_sent` - User and assistant messages
   - Logs: role, content (truncated to 500 chars), content_length, metadata
   - Assistant messages logged after streaming completes
2. `tool_call` - Tool executions
   - Logs: tool_name, args, result (truncated to 1000 chars), duration_ms
3. `interrupt` - Agent requests user input
   - Logs: question, clarifications_count, clarification_ids, context
4. `resume` - User answers interrupt
   - Logs: answer (truncated to 200 chars), answer_length
5. `file_upload` - File uploads with parse results
   - Logs: filename, size_bytes, size_kb, parse_result, saved_path
6. `error` - Errors with stack traces
   - Logs: error message, context, stack_trace (truncated to 500 chars)
7. `state_change` - Thread state transitions
   - Logs: from_state, to_state, reason
8. `auto_repair` - Backend automatic fixes
   - Logs: issue detected, action taken
9. `report_generated` - Final expense report created
   - Logs: pdf_url, json_url, total_amount

**Usage in Code**:
```python
from agent.logger import ThreadLogger

# Log user message
ThreadLogger.log_message(thread_id, "user", content, metadata={...})

# Log file upload
ThreadLogger.log_file_upload(thread_id, filename, size, parse_result, saved_path)

# Log error
ThreadLogger.log_error(thread_id, error_msg, context={...}, stack_trace=...)
```

**Debugging with Logs**:
1. Click 🐛 button in web UI to copy thread ID
2. Check `files/{thread_id}/thread.jsonl` for complete event history
3. Each line is valid JSON - parse with `jq` or Python for analysis

## Key Implementation Details

### Human-in-the-Loop (HIL) Flow

1. Tool calls `interrupt(payload)` - graph pauses, state saved
2. API returns interrupt data to client (`waiting_user` status)
3. User submits answer via API
4. Graph resumes with `Command(resume=answer)`
5. `interrupt()` returns the answer, tool continues execution

### Currency Conversion Strategy

When foreign currency detected:
1. Extract date from receipt (critical for accurate historical rates)
2. Call `convert_currency` with amount, from_currency, to_currency, date
3. Cache rate to avoid redundant API calls for same currency/date
4. Store both original and converted amounts in receipt

### Streaming Architecture

Uses LangGraph's `astream()` with `stream_mode=["messages"]`:
- Filters out tool messages in normal mode (only shows user-facing content)
- Skips JSON blobs that are tool arguments
- Checks final state for interrupts or report completion
- Returns SSE (Server-Sent Events) for real-time browser updates

### Report Generation Workflow

1. Collect all receipts and travel data
2. Call `validate_expense_data` - check for issues
3. Call `generate_report_preview` - creates markdown + auto-review
4. Show preview to user for approval
5. If approved, call `finalize_pdf_and_json` - generates PDF + JSON files

## Norwegian Tax Compliance (Skatteetaten)

Reports must include:
- Employee name (navn)
- Travel purpose (formål) - must be work-related
- Destination (destinasjon)
- Dates (reisedato)
- Receipts with merchant, date, amount for all refund claims
- Currency conversion to NOK for foreign expenses
- Mileage allowance (kjøregodtgjørelse): 4.70 NOK/km (2025 rate)
- Daily allowance (diettsatser): 356 NOK/day domestic, 532 NOK/day international (2025 rates)

**Critical**: If user claims refund for expenses (has_expenses=True), receipts are REQUIRED per § 5-1-3 documentation requirements. Only exception is mileage-only claims.

## Environment Variables

Required:
- `OPENAI_API_KEY`: OpenAI API key for GPT-4o

Optional:
- `LANGSMITH_API_KEY`: LangSmith tracing for agent monitoring
- `LANGSMITH_TRACING_V2=true`: Enable LangSmith
- `LANGSMITH_PROJECT=reiseregning-agent`: Project name

## Database

SQLite database (`checkpoints.db`) stores conversation state for persistence:
- Managed by AsyncSqliteSaver
- Initialized in FastAPI lifespan context manager
- Enables conversation resumption across server restarts
- Required for HIL (human-in-the-loop) support

## Testing Strategy

- Integration tests (`test_integration.py`): End-to-end agent flows
- Unit tests: Individual tools (`test_tools.py`, `test_convert_currency.py`, etc.)
- LLM tests may be flaky - retry once if they fail
- Mock expensive LLM calls when testing pure logic

## Common Development Tasks

**Adding a new tool**:
1. Define in `agent/tools.py` with `@tool` decorator
2. Add to `tools` list in `agent/graph.py`
3. Add tests in `tests/test_tools.py`

**Modifying system prompt**:
1. Edit `agent/prompts.py`
2. Restart server (hot reload doesn't reload prompts)

**Changing report format**:
1. Modify `generate_report()` in `agent/tools.py` for markdown
2. Modify `generate_pdf()` for PDF layout
3. Test with `uv run pytest tests/test_generate_report.py -v`

**Adding logging to new features**:
1. Import: `from agent.logger import ThreadLogger`
2. Get thread_id from context (available in API endpoints and tools)
3. Call appropriate log method at key points:
   - `log_message()` for user/assistant messages
   - `log_tool_call()` for tool executions
   - `log_error()` for error handling
   - `log_state_change()` for state transitions
4. Logs automatically saved to `files/{thread_id}/thread.jsonl`

**Debugging agent behavior**:
1. **Thread Logs** (fastest, most detailed):
   - Click 🐛 button in web UI to copy thread ID
   - Check `files/{thread_id}/thread.jsonl` for complete conversation log
   - Check `files/{thread_id}/uploads/` for uploaded files
   - Each event has timestamp, type, and relevant data
2. **LangSmith Tracing** (visual, good for agent reasoning):
   - Enable in `.env`: `LANGSMITH_TRACING_V2=true`
   - View traces at https://smith.langchain.com
3. **Streaming Debug Mode** (live tool outputs):
   - Add `?debug=true` to streaming endpoint
   - Shows tool calls and outputs in real-time

**Analyzing thread logs**:
```bash
# Pretty-print entire log
cat files/{thread_id}/thread.jsonl | jq

# Filter by event type
cat files/{thread_id}/thread.jsonl | jq 'select(.event_type == "error")'

# Extract all messages
cat files/{thread_id}/thread.jsonl | jq 'select(.event_type == "message_sent") | .data'
```
