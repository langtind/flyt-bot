"""Agent graph setup using LangChain create_agent"""
from langchain.agents import create_agent
from langgraph.checkpoint.sqlite import SqliteSaver
from langchain_openai import ChatOpenAI
from .tools import parse_receipt, ask_user, generate_report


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
        generate_report,
    ]

    # System prompt
    system_prompt = """You are a helpful travel expense assistant.

Your job is to help users create accurate expense reports by:
1. Parsing receipts they provide
2. Asking clarifying questions when data is missing or unclear
3. Validating data consistency
4. Generating final markdown reports

Guidelines:
- Always use parse_receipt tool first to extract data from receipt text
- If critical data is missing (date, amount, merchant), use ask_user tool
- Be conversational and helpful in Norwegian
- Validate that data makes sense (dates valid, amounts positive)
- Use generate_report tool when you have all necessary information

Example reasoning:
"I see a receipt for lunch in Milano for 23.50 EUR, but no date is provided.
I should ask the user for the date before generating the report."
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
