# Reiseregning Agent v0.1 - Design Document

**Date:** 2025-01-04
**Version:** 0.1
**Status:** Design Complete, Ready for Implementation

---

## Executive Summary

v0.1 er en PoC for å bevise at **agent + Human-in-Loop (HIL)** fungerer i praksis. Kjernen er:

1. **ReAct-agent** som kan resonnere om manglende data og stille intelligente spørsmål
2. **HIL med interrupt()** - agenten kan pause, vente på bruker-svar, og fortsette
3. **API-first arkitektur** - CLI i v0.1, men designet for web/chat i v0.2
4. **LangChain 1.0 + LangGraph 1.0** - moderne, production-ready stack

**Mål:** Bevise HIL-mønsteret, bygge grunnlag for produksjonssystem.

**Scope:** En kvittering → agent parser → spør om manglende data → genererer rapport.

**Out of scope (v0.2):** OCR, PDF, flere kvitteringer, valuta, database, streaming, web UI.

---

## Architecture Overview

```
┌─────────────────┐
│   CLI Client    │  run_cli.py - thin client, kaller API
└────────┬────────┘
         │ HTTP (localhost:8000)
         ▼
┌─────────────────┐
│   FastAPI       │  api/main.py - REST endepunkter
│   Endpoints     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  create_agent   │  agent/graph.py - LangChain agent
│  (LangGraph)    │  tools: parse_receipt, ask_user, generate_report
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ SQLite          │  checkpoints.db - persistent state
│ Checkpointer    │
└─────────────────┘
```

**Key architectural decisions:**

- **Agent-as-API:** Grafen kjøres av API, ikke direkte av CLI → lett å bytte frontend
- **SQLite checkpointer:** Persistent state, overlever restart (upgrade til Postgres i v0.2)
- **Pydantic models:** Type-safe state og API contracts
- **Tool-based HIL:** `interrupt()` i `ask_user` tool, ikke custom graf-logikk

---

## Technology Stack

### Core Dependencies

```toml
[project]
name = "reiseregning-agent"
version = "0.1.0"
requires-python = ">=3.11"

dependencies = [
    "langchain>=1.0.0",           # Agent framework
    "langgraph>=1.0.0",           # Graph orchestration
    "langchain-anthropic",        # Claude integration
    "fastapi",                    # API framework
    "uvicorn",                    # ASGI server
    "pydantic>=2.0",              # Data validation
    "httpx",                      # HTTP client (for CLI)
    "python-dotenv",              # Environment variables
]

[project.optional-dependencies]
dev = [
    "pytest",
    "pytest-asyncio",
    "ruff",
]
```

### LLM

- **Model:** `claude-sonnet-4-5-20250929`
- **Provider:** Anthropic via `langchain-anthropic`
- **Usage:**
  - ReAct reasoning (tool selection)
  - Structured output for receipt parsing
  - Natural language generation for reports

---

## Project Structure

```
reiseregning/
├── api/
│   ├── __init__.py
│   ├── main.py              # FastAPI app, HTTP endpoints
│   └── models.py            # Pydantic models for API requests/responses
├── agent/
│   ├── __init__.py
│   ├── graph.py             # create_agent setup
│   ├── tools.py             # Tool definitions (@tool decorated)
│   └── state.py             # State models (Receipt, etc.)
├── cli/
│   └── run.py               # CLI client (thin, calls API)
├── tests/
│   ├── test_agent.py        # Agent unit tests
│   ├── test_api.py          # API integration tests
│   └── test_tools.py        # Tool tests
├── docs/
│   └── plans/
│       ├── 2025-01-04-reiseregning-agent-v0.1-design.md  # This file
│       └── v0.2-future-features.md                       # Future work
├── checkpoints.db           # SQLite database (gitignored)
├── .env                     # ANTHROPIC_API_KEY (gitignored)
├── pyproject.toml           # uv dependencies
├── README.md                # Setup & usage instructions
└── .gitignore
```

---

## Data Models

### State Models (agent/state.py)

```python
from pydantic import BaseModel

class Receipt(BaseModel):
    """Parsed receipt data"""
    merchant: str | None = None
    date: str | None = None        # ISO format: YYYY-MM-DD
    total: float | None = None
    currency: str | None = None    # ISO 4217: "NOK", "EUR", etc.
    confidence: float = 0.0        # 0-1, how confident is the parsing

class TravelData(BaseModel):
    """Travel-related data"""
    drove_car: bool = False
    km: float | None = None
    start_location: str | None = None
    end_location: str | None = None

class AgentState(BaseModel):
    """State maintained by the agent across turns"""
    run_id: str
    messages: list[dict]           # Conversation history
    receipts: list[Receipt] = []   # Can have multiple (v0.2)
    travel: TravelData = TravelData()
    metadata: dict = {}            # User metadata (navn, sted, etc.)
    report_md: str | None = None   # Final output
```

### API Models (api/models.py)

```python
from pydantic import BaseModel

class CreateRunRequest(BaseModel):
    raw_text: str                  # Receipt text (v0.1)
    metadata: dict = {}            # navn, sted, etc.

class CreateRunResponse(BaseModel):
    run_id: str
    status: str                    # "running" | "waiting_user" | "done"

class GetStatusResponse(BaseModel):
    run_id: str
    status: str
    messages: list[dict] = []
    interrupt: dict | None = None  # If waiting_user
    report_md: str | None = None   # If done

class SubmitAnswerRequest(BaseModel):
    answer: str

class SubmitAnswerResponse(BaseModel):
    status: str
    messages: list[dict] = []
    interrupt: dict | None = None
    report_md: str | None = None
```

---

## API Endpoints

### POST /runs

**Create new agent run**

```python
POST /runs
Content-Type: application/json

{
  "raw_text": "Kvittering: Lunsj Milano\nTotal: 23.50 EUR",
  "metadata": {
    "navn": "Arild",
    "sted": "Oslo"
  }
}

Response 200:
{
  "run_id": "uuid-123",
  "status": "running"
}
```

**Implementation:**
```python
@app.post("/runs", response_model=CreateRunResponse)
def create_run(body: CreateRunRequest):
    run_id = str(uuid.uuid4())
    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    # Start agent execution (non-blocking, may hit interrupt)
    result = agent.invoke(
        {
            "messages": [{
                "role": "user",
                "content": f"Hjelp meg med reiseregning. Her er kvittering: {body.raw_text}"
            }]
        },
        config
    )

    status = "waiting_user" if "__interrupt__" in result else "done"

    return CreateRunResponse(run_id=run_id, status=status)
```

---

### GET /runs/{run_id}/status

**Get current run status**

```python
GET /runs/uuid-123/status

Response 200 (if waiting for user):
{
  "run_id": "uuid-123",
  "status": "waiting_user",
  "messages": [
    {"role": "user", "content": "Hjelp meg..."},
    {"role": "assistant", "content": "Jeg ser kvitteringen er fra Milano..."}
  ],
  "interrupt": {
    "question": "Hvilken dato var denne utgiften? (YYYY-MM-DD)"
  },
  "report_md": null
}

Response 200 (if done):
{
  "run_id": "uuid-123",
  "status": "done",
  "messages": [...],
  "interrupt": null,
  "report_md": "# Reisepost\n\n- Navn: Arild\n..."
}
```

**Implementation:**
```python
@app.get("/runs/{run_id}/status", response_model=GetStatusResponse)
def get_status(run_id: str):
    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    # Get current state from checkpointer
    state = agent.get_state(config)

    return GetStatusResponse(
        run_id=run_id,
        status=state.values.get("status", "running"),
        messages=state.values.get("messages", []),
        interrupt=state.values.get("interrupt"),
        report_md=state.values.get("report_md")
    )
```

---

### POST /runs/{run_id}/answer

**Submit answer to interrupted agent**

```python
POST /runs/uuid-123/answer
Content-Type: application/json

{
  "answer": "2025-10-18"
}

Response 200:
{
  "status": "done",
  "messages": [...],
  "interrupt": null,
  "report_md": "# Reisepost\n\n- Dato: 2025-10-18\n..."
}
```

**Implementation:**
```python
@app.post("/runs/{run_id}/answer", response_model=SubmitAnswerResponse)
def submit_answer(run_id: str, body: SubmitAnswerRequest):
    agent = get_agent()
    config = {"configurable": {"thread_id": run_id}}

    # Resume agent with user's answer
    from langgraph.types import Command
    result = agent.invoke(
        Command(resume=body.answer),
        config
    )

    status = "waiting_user" if "__interrupt__" in result else "done"

    return SubmitAnswerResponse(
        status=status,
        messages=result.get("messages", []),
        interrupt=result.get("__interrupt__"),
        report_md=result.get("report_md")
    )
```

---

## Agent Implementation

### Core Agent (agent/graph.py)

```python
from langchain.agents import create_agent
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_anthropic import ChatAnthropic
from .tools import parse_receipt, ask_user, generate_report

def create_expense_agent():
    """Create the expense report agent"""

    # LLM
    model = ChatAnthropic(model="claude-sonnet-4-5-20250929")

    # Tools
    tools = [
        parse_receipt,
        ask_user,
        generate_report
    ]

    # System prompt
    system_prompt = """You are a helpful travel expense assistant.

Your job is to help users create accurate expense reports by:
1. Parsing receipts they provide
2. Asking clarifying questions when data is missing or unclear
3. Validating data consistency (e.g., "Flight from OSL but no parking receipt?")
4. Generating final markdown reports

Guidelines:
- Always use parse_receipt tool first to extract data from receipt text
- If critical data is missing (date, amount, merchant), use ask_user tool
- Be conversational and helpful
- Validate that data makes sense (e.g., dates are valid, amounts are positive)
- Use generate_report tool when you have all necessary information

Example reasoning:
"I see a receipt for lunch in Milano for 23.50 EUR, but no date is provided.
I should ask the user for the date before generating the report."
"""

    # Checkpointer (persistent state)
    checkpointer = SqliteSaver.from_conn_string("checkpoints.db")

    # Create agent
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        checkpointer=checkpointer
    )

    return agent

# Singleton
_agent = None

def get_agent():
    """Get or create agent singleton"""
    global _agent
    if _agent is None:
        _agent = create_expense_agent()
    return _agent
```

---

### Tools (agent/tools.py)

```python
from langchain.tools import tool
from langgraph.types import interrupt
from langchain_anthropic import ChatAnthropic
from pydantic import BaseModel
from .state import Receipt

# --- Parse Receipt Tool ---

class ParsedReceipt(BaseModel):
    """Structured receipt data"""
    merchant: str | None
    date: str | None
    total: float | None
    currency: str | None

@tool
def parse_receipt(text: str) -> ParsedReceipt:
    """
    Parse receipt text and extract structured data.

    Uses LLM with structured output to extract:
    - Merchant name
    - Date (YYYY-MM-DD format)
    - Total amount
    - Currency (ISO 4217 code)

    Args:
        text: Raw receipt text

    Returns:
        Parsed receipt data
    """
    llm = ChatAnthropic(model="claude-sonnet-4-5-20250929")

    # Structured output (LangChain 1.0 feature)
    structured_llm = llm.with_structured_output(ParsedReceipt)

    prompt = f"""Extract receipt information from the following text:

{text}

Return structured data with:
- merchant: The business name
- date: Transaction date in YYYY-MM-DD format (or null if not found)
- total: The total amount as a number (or null if not found)
- currency: ISO currency code like "NOK", "EUR", "USD" (or null if not found)
"""

    result = structured_llm.invoke(prompt)
    return result

# --- Ask User Tool (HIL) ---

@tool
def ask_user(question: str, context: str = "") -> str:
    """
    Ask the user for information. Pauses agent execution until user responds.

    This tool triggers Human-in-the-Loop (HIL) interrupt. The agent will pause
    and wait for the user to provide an answer via the API.

    Args:
        question: Clear question to ask the user
        context: Optional context about why you're asking

    Returns:
        User's answer as string
    """
    # LangGraph interrupt - pauses execution
    response = interrupt({
        "question": question,
        "context": context
    })

    # When resumed, response contains user's answer
    return response

# --- Generate Report Tool ---

@tool
def generate_report(
    receipts: list[dict],
    travel_data: dict,
    metadata: dict
) -> str:
    """
    Generate final expense report in markdown format.

    Args:
        receipts: List of parsed receipts
        travel_data: Travel information (car, km, locations)
        metadata: User metadata (name, location, etc.)

    Returns:
        Markdown formatted expense report
    """
    # Build markdown report
    md = "# Reiseregning\n\n"

    # Metadata
    md += "## Reisende\n\n"
    md += f"- **Navn:** {metadata.get('navn', 'N/A')}\n"
    md += f"- **Hjemsted:** {metadata.get('sted', 'N/A')}\n"
    md += "\n"

    # Travel info
    if travel_data.get("drove_car"):
        md += "## Reiseinformasjon\n\n"
        md += f"- **Kjørt bil:** Ja\n"
        md += f"- **Fra:** {travel_data.get('start_location', 'N/A')}\n"
        md += f"- **Til:** {travel_data.get('end_location', 'N/A')}\n"
        md += f"- **Kilometer:** {travel_data.get('km', 'N/A')} km\n"
        md += "\n"

    # Receipts
    md += "## Utlegg\n\n"
    total_nok = 0.0

    for i, receipt in enumerate(receipts, 1):
        md += f"### Utlegg {i}\n\n"
        md += f"- **Sted:** {receipt.get('merchant', 'N/A')}\n"
        md += f"- **Dato:** {receipt.get('date', 'N/A')}\n"
        md += f"- **Beløp:** {receipt.get('total', 0)} {receipt.get('currency', 'NOK')}\n"

        # Simple conversion (v0.1 - hardcoded rates)
        if receipt.get('currency') == 'EUR':
            amount_nok = receipt.get('total', 0) * 11.5  # Hardcoded rate
            md += f"- **I NOK:** {amount_nok:.2f} NOK (kurs: 11.5)\n"
            total_nok += amount_nok
        else:
            total_nok += receipt.get('total', 0)

        md += "\n"

    # Total
    md += f"## Total\n\n"
    md += f"**{total_nok:.2f} NOK**\n"

    return md
```

---

## CLI Client (cli/run.py)

```python
#!/usr/bin/env python3
"""CLI client for expense agent"""
import httpx
import sys
import argparse
import time

API_BASE = "http://localhost:8000"

def create_run(raw_text: str, navn: str, sted: str) -> str:
    """Create new agent run"""
    response = httpx.post(
        f"{API_BASE}/runs",
        json={
            "raw_text": raw_text,
            "metadata": {"navn": navn, "sted": sted}
        }
    )
    response.raise_for_status()
    data = response.json()
    return data["run_id"]

def get_status(run_id: str) -> dict:
    """Get run status"""
    response = httpx.get(f"{API_BASE}/runs/{run_id}/status")
    response.raise_for_status()
    return response.json()

def submit_answer(run_id: str, answer: str) -> dict:
    """Submit answer to interrupt"""
    response = httpx.post(
        f"{API_BASE}/runs/{run_id}/answer",
        json={"answer": answer}
    )
    response.raise_for_status()
    return response.json()

def main():
    parser = argparse.ArgumentParser(description="Reiseregning Agent CLI")
    parser.add_argument("--file", required=True, help="Path to receipt text file")
    parser.add_argument("--navn", required=True, help="Your name")
    parser.add_argument("--sted", required=True, help="Your location")
    args = parser.parse_args()

    # Read receipt
    with open(args.file, "r", encoding="utf-8") as f:
        raw_text = f.read()

    print(f"📄 Laster opp kvittering fra {args.file}...")

    # Create run
    run_id = create_run(raw_text, args.navn, args.sted)
    print(f"✅ Opprettet run: {run_id}\n")

    # Poll for completion or interrupt
    while True:
        time.sleep(1)  # Politeness delay
        status_data = get_status(run_id)

        if status_data["status"] == "waiting_user":
            # Show messages
            for msg in status_data.get("messages", []):
                role = msg.get("role", "")
                content = msg.get("content", "")
                if role == "assistant":
                    print(f"🤖 Agent: {content}\n")

            # Get user input
            interrupt = status_data.get("interrupt", {})
            question = interrupt.get("question", "Svar:")
            answer = input(f"❓ {question} ")

            # Submit answer
            print("\n⏳ Sender svar...\n")
            result = submit_answer(run_id, answer)

            # Check if done or another interrupt
            if result["status"] == "done":
                print("✅ Ferdig!\n")
                print("📋 Rapport:\n")
                print(result["report_md"])
                break

        elif status_data["status"] == "done":
            print("✅ Ferdig!\n")
            print("📋 Rapport:\n")
            print(status_data["report_md"])
            break

        else:
            print("⏳ Agent jobber...")

if __name__ == "__main__":
    main()
```

---

## Example Flow

### 1. User runs CLI

```bash
$ python cli/run.py --file sample.txt --navn Arild --sted Oslo
```

**sample.txt:**
```
Kvittering: Lunsj Milano
Total: 23.50 EUR
```

### 2. CLI creates run via API

```
POST /runs
{
  "raw_text": "Kvittering: Lunsj Milano\nTotal: 23.50 EUR",
  "metadata": {"navn": "Arild", "sted": "Oslo"}
}
```

### 3. Agent starts processing

**Agent reasoning:**
```
"I received a receipt for lunch in Milano for 23.50 EUR.
Let me parse it using the parse_receipt tool."

[Calls parse_receipt]
Result: {merchant: "Lunsj Milano", total: 23.50, currency: "EUR", date: null}

"The date is missing. I should ask the user for it."

[Calls ask_user with question="Hvilken dato var denne utgiften? (YYYY-MM-DD)"]
```

### 4. ask_user triggers interrupt

**interrupt() returns control to API:**
```python
# In tool execution
response = interrupt({"question": "Hvilken dato...?"})
# Execution pauses here, returns to API with __interrupt__ flag
```

**API returns to CLI:**
```json
{
  "status": "waiting_user",
  "interrupt": {"question": "Hvilken dato var denne utgiften? (YYYY-MM-DD)"}
}
```

### 5. CLI prompts user

```
❓ Hvilken dato var denne utgiften? (YYYY-MM-DD) 2025-10-18
```

### 6. CLI submits answer

```
POST /runs/{run_id}/answer
{"answer": "2025-10-18"}
```

### 7. Agent resumes

```python
# Agent resumes from interrupt with user's answer
result = agent.invoke(Command(resume="2025-10-18"), config)
```

**Agent reasoning:**
```
"Great, the user said 2025-10-18. Now I have all data:
- Merchant: Lunsj Milano
- Date: 2025-10-18
- Total: 23.50 EUR
- Currency: EUR

I can generate the report now."

[Calls generate_report]
```

### 8. Final report generated

```markdown
# Reiseregning

## Reisende

- **Navn:** Arild
- **Hjemsted:** Oslo

## Utlegg

### Utlegg 1

- **Sted:** Lunsj Milano
- **Dato:** 2025-10-18
- **Beløp:** 23.5 EUR
- **I NOK:** 270.25 NOK (kurs: 11.5)

## Total

**270.25 NOK**
```

---

## Testing Strategy

### Unit Tests

```python
# tests/test_tools.py
import pytest
from agent.tools import parse_receipt

def test_parse_receipt_with_full_data():
    text = """
    Merchant: Test Restaurant
    Date: 2025-01-04
    Total: 150.00 NOK
    """

    result = parse_receipt.invoke(text)

    assert result.merchant == "Test Restaurant"
    assert result.date == "2025-01-04"
    assert result.total == 150.0
    assert result.currency == "NOK"

def test_parse_receipt_missing_date():
    text = "Merchant: Cafe\nTotal: 50 EUR"

    result = parse_receipt.invoke(text)

    assert result.merchant == "Cafe"
    assert result.total == 50.0
    assert result.date is None  # Missing!
```

### Integration Tests

```python
# tests/test_agent.py
import pytest
from agent.graph import create_expense_agent
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

def test_agent_asks_for_missing_date():
    # Setup agent with in-memory checkpointer
    agent = create_expense_agent()
    # Override checkpointer for test
    agent.checkpointer = InMemorySaver()

    config = {"configurable": {"thread_id": "test-001"}}

    # Start with receipt missing date
    result = agent.invoke({
        "messages": [{
            "role": "user",
            "content": "Her er kvittering: Cafe Test, 50 EUR"
        }]
    }, config)

    # Assert agent interrupted to ask for date
    assert "__interrupt__" in result
    interrupt_data = result["__interrupt__"][0]["value"]
    assert "dato" in interrupt_data["question"].lower()

    # Resume with answer
    result = agent.invoke(
        Command(resume="2025-01-04"),
        config
    )

    # Should now be done
    assert result.get("report_md") is not None
    assert "2025-01-04" in result["report_md"]
```

### API Tests

```python
# tests/test_api.py
from fastapi.testclient import TestClient
from api.main import app

client = TestClient(app)

def test_create_run():
    response = client.post("/runs", json={
        "raw_text": "Test receipt",
        "metadata": {"navn": "Test"}
    })

    assert response.status_code == 200
    data = response.json()
    assert "run_id" in data
    assert data["status"] in ["running", "waiting_user", "done"]

def test_full_flow_with_interrupt():
    # Create run
    create_resp = client.post("/runs", json={
        "raw_text": "Lunch: 100 NOK",
        "metadata": {"navn": "Test", "sted": "Oslo"}
    })
    run_id = create_resp.json()["run_id"]

    # Check status (might be waiting for date)
    status_resp = client.get(f"/runs/{run_id}/status")
    status_data = status_resp.json()

    if status_data["status"] == "waiting_user":
        # Submit answer
        answer_resp = client.post(
            f"/runs/{run_id}/answer",
            json={"answer": "2025-01-04"}
        )
        assert answer_resp.status_code == 200

    # Eventually should complete
    final_status = client.get(f"/runs/{run_id}/status").json()
    assert final_status["report_md"] is not None
```

---

## Deployment (v0.1 - Local)

### Setup

```bash
# 1. Clone repo
git clone <repo-url>
cd reiseregning

# 2. Install dependencies with uv
uv sync

# 3. Setup environment
cp .env.example .env
# Edit .env and add ANTHROPIC_API_KEY

# 4. Start API server
uvicorn api.main:app --reload

# 5. In another terminal, run CLI
python cli/run.py --file sample.txt --navn Arild --sted Oslo
```

### Environment Variables

```bash
# .env
ANTHROPIC_API_KEY=sk-ant-...
DATABASE_URL=sqlite:///./checkpoints.db  # v0.1 uses SQLite
LOG_LEVEL=INFO
```

---

## Known Limitations (v0.1)

1. **Single receipt only** - Can't handle multiple receipts in one run (v0.2)
2. **No OCR/PDF** - Requires plain text input (v0.2)
3. **Hardcoded currency conversion** - EUR rate is 11.5 (v0.2 will use real API)
4. **No persistence beyond checkpoints** - Completed reports not saved to DB (v0.2)
5. **No streaming** - CLI waits for full response (v0.2 will add SSE)
6. **CLI only** - No web UI (v0.2)
7. **Single user** - No authentication or multi-tenancy (v0.2)

---

## Success Criteria

v0.1 is successful if:

- ✅ Agent can parse a simple receipt (merchant, date, amount, currency)
- ✅ Agent detects missing data (e.g., no date) and asks user via `interrupt()`
- ✅ User can provide answer via CLI
- ✅ Agent resumes with answer and completes report generation
- ✅ State persists across API restarts (SQLite checkpointer)
- ✅ Clean separation: API ↔ Agent ↔ Tools
- ✅ Code is tested (unit + integration tests pass)
- ✅ Can be run locally with simple setup (<5 min from clone to running)

**Demo scenario:**
```
1. User runs: python cli/run.py --file receipt.txt --navn Arild --sted Oslo
2. receipt.txt has: "Lunch Milano, 23.50 EUR" (missing date)
3. Agent parses, detects missing date, asks: "Hvilken dato?"
4. User answers: "2025-10-18"
5. Agent generates complete report with date, merchant, amount
6. Report printed to terminal
```

If this works end-to-end → v0.1 PoC is **PROVEN** ✅

---

## Next Steps (Post-v0.1)

After v0.1 is validated:

1. **Code review** → Use superpowers:code-reviewer skill
2. **User testing** → Test with 3-5 real receipts
3. **Document learnings** → What worked? What didn't?
4. **Plan v0.2** → Prioritize features from `v0.2-future-features.md`
5. **Decision:** Continue to production or pivot?

---

## References

- **LangChain 1.0 docs:** https://docs.langchain.com/oss/python/releases/langchain-v1
- **LangGraph 1.0 docs:** https://langchain-ai.github.io/langgraph/
- **create_agent API:** https://docs.langchain.com/oss/python/langchain/quickstart
- **interrupt() guide:** https://langchain-ai.github.io/langgraph/how-tos/human_in_the_loop/add-human-in-the-loop
- **v0.2 features:** `docs/plans/v0.2-future-features.md`
