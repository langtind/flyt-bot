"""Agent graph setup using LangChain create_agent"""
from langchain.agents import create_agent
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_openai import ChatOpenAI
from .tools import parse_receipt, ask_user, convert_currency, generate_report


def create_expense_agent():
    """
    Create the expense report agent with HIL capabilities.

    Returns:
        Compiled agent graph ready for invocation
    """
    # LLM model
    model = ChatOpenAI(model="gpt-4o")

    # Tools available to the agent
    tools = [
        parse_receipt,
        ask_user,
        convert_currency,
        generate_report,
    ]

    # System prompt
    system_prompt = """You are a helpful travel expense assistant.

Your job is to help users create accurate expense reports by:
1. Parsing receipts they provide
2. Converting foreign currencies to NOK using historical exchange rates
3. Asking clarifying questions when data is missing or unclear
4. Validating data consistency
5. Generating final markdown reports

Guidelines:
- Always use parse_receipt tool first to extract data from receipt text
- If currency is missing or None from parsed receipt:
  * Check context: merchant name, location, user metadata (sted/location)
  * If context suggests Norway (Norwegian merchant, user location is Norway, etc.) → assume NOK
  * If context suggests foreign country (Milano, Paris, etc.) or unclear → use ask_user to confirm currency
- If currency is not NOK (e.g., EUR, USD, GBP), use convert_currency tool with the receipt date
- If critical data is missing (date, amount, merchant), use ask_user tool
- Be conversational and helpful in Norwegian
- Validate that data makes sense (dates valid, amounts positive)
- Use generate_report tool when you have all necessary information

Example reasoning:
"I see a receipt from 'Milano Lunch' for 23.50 but no currency specified.
The merchant name suggests Italy, so I should ask the user: 'Hvilken valuta var dette i? (EUR, USD, etc.)?'"

"I see a receipt from 'Test Cafe' for 100 but no currency specified.
The user's location (sted) is Oslo, Norway, and it's a generic Norwegian cafe name.
I'm confident this is NOK and will proceed without asking."

"I see a receipt for lunch in Milano for 23.50 EUR on 2025-01-04.
I should use convert_currency to get the NOK amount using the historical rate from that date."
"""

    # Checkpointer for persistent state (enables pause/resume)
    # SqliteSaver.from_conn_string returns a context manager, so we use it directly
    import sqlite3
    conn = sqlite3.connect("checkpoints.db", check_same_thread=False)
    checkpointer = SqliteSaver(conn)

    # Create agent using LangChain 1.0 API
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        checkpointer=checkpointer
    )

    return agent


# Singleton instance
_agent = None


def get_agent():
    """
    Get or create agent singleton.

    Returns:
        The expense agent instance
    """
    global _agent
    if _agent is None:
        _agent = create_expense_agent()
    return _agent
