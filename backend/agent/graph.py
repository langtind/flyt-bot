"""Agent graph setup using LangGraph StateGraph

This module implements the expense report agent using LangGraph best practices:
- Explicit node definitions for discrete steps
- Conditional edges for routing decisions
- MessagesState for conversation management
- SqliteSaver checkpointer for persistence and human-in-the-loop
- ToolNode for proper tool execution

Architecture:
    START -> agent -> [should_continue?] -> tools or END
                       ^                       |
                       |_______________________|
"""

from typing import Literal
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, AIMessage
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.prebuilt import ToolNode
from config.logging import logger

from .prompts import get_system_prompt
from .tools import (
    parse_receipt,
    parse_travel_description,
    extract_travel_info_from_receipts,
    ask_user,
    convert_currency,
    validate_expense_data,
    generate_report,
    generate_report_preview,
    finalize_pdf_and_json,
    generate_pdf,
    export_json,
)

# Global checkpointer - set by FastAPI lifespan
_global_checkpointer = None


def set_checkpointer(checkpointer: AsyncSqliteSaver):
    """Set the global checkpointer instance (called from FastAPI lifespan)"""
    global _global_checkpointer
    _global_checkpointer = checkpointer
    logger.info("Checkpointer configured for agent graph")


def create_expense_agent():
    """
    Create the expense report agent with explicit LangGraph structure.

    This follows LangGraph documentation recommendations:
    1. Break agent into discrete nodes (agent_node, tool_node)
    2. Use conditional edges for routing (should_continue)
    3. Share state via MessagesState
    4. Enable persistence with checkpointer

    The agent implements a ReAct pattern:
    - Reason: LLM decides what to do (agent_node)
    - Act: Execute tools (tool_node)
    - Observe: Tool results added to messages
    - Repeat: Loop back to agent_node

    Returns:
        Compiled StateGraph ready for .invoke() or .stream()
    """

    # --- Configuration ---

    model = ChatOpenAI(
        model="gpt-4o",
        temperature=0.5,  # Balanced for natural conversation with consistency
    )

    tools = [
        parse_receipt,
        parse_travel_description,
        extract_travel_info_from_receipts,
        ask_user,
        convert_currency,
        validate_expense_data,
        generate_report_preview,
        finalize_pdf_and_json,
        generate_report,
        generate_pdf,
        export_json,
    ]

    # Bind tools to model for tool calling
    model_with_tools = model.bind_tools(tools)

    # Get system prompt from prompts module
    system_prompt_text = get_system_prompt()

    # --- Define Nodes ---

    async def agent_node(state: MessagesState) -> MessagesState:
        """
        Agent reasoning node.

        The LLM analyzes the conversation history and decides whether to:
        - Call one or more tools to gather information
        - Provide a final response to the user

        Args:
            state: Current conversation state with message history

        Returns:
            Updated state with LLM's response (text or tool calls)
        """
        messages = state["messages"]

        # Inject system prompt if not present
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=system_prompt_text)] + messages
            logger.debug("System prompt injected into conversation")

        # LLM decides next action (async for streaming support)
        logger.debug(f"Agent processing {len(messages)} messages")
        response = await model_with_tools.ainvoke(messages)

        # Log tool calls if any
        if isinstance(response, AIMessage) and response.tool_calls:
            tool_names = [tc.get("name") for tc in response.tool_calls]
            logger.info(f"Agent requesting tools: {tool_names}")

        return {"messages": [response]}

    def tool_node_wrapper(state: MessagesState) -> MessagesState:
        """
        Tool execution node.

        Executes tools requested by the LLM and returns results.
        Uses LangGraph's ToolNode for:
        - Proper error handling
        - Parallel tool execution
        - Correct message formatting

        Args:
            state: Current state with tool calls in last message

        Returns:
            Updated state with ToolMessages containing results
        """
        logger.debug("Executing tools...")
        tool_node = ToolNode(tools)
        result = tool_node.invoke(state)
        logger.debug("Tool execution completed")
        return result

    # --- Define Conditional Edge ---

    def should_continue(state: MessagesState) -> Literal["tools", "end"]:
        """
        Routing function for conditional edge.

        Decides whether to:
        - Continue to tool execution (if LLM made tool calls)
        - End conversation (if LLM provided final response)

        Args:
            state: Current conversation state

        Returns:
            "tools" to execute tools, or "end" to finish
        """
        messages = state["messages"]
        last_message = messages[-1]

        # Check if LLM made tool calls
        if isinstance(last_message, AIMessage) and last_message.tool_calls:
            logger.debug(f"Routing to tools ({len(last_message.tool_calls)} calls)")
            return "tools"

        # No tool calls = conversation is done
        logger.debug("Routing to end - conversation complete")
        return "end"

    # --- Build the Graph ---

    # Create workflow with MessagesState
    # MessagesState provides:
    # - "messages" key with list of BaseMessages
    # - Automatic message accumulation
    workflow = StateGraph(MessagesState)

    # Add nodes
    workflow.add_node("agent", agent_node)
    workflow.add_node("tools", tool_node_wrapper)

    # Define edges
    workflow.add_edge(START, "agent")  # Always start with agent reasoning

    # Conditional routing from agent
    workflow.add_conditional_edges(
        "agent",
        should_continue,
        {"tools": "tools", "end": END},  # Go to tool execution  # Finish
    )

    # After tools, always loop back to agent
    workflow.add_edge("tools", "agent")

    # --- Setup Persistence ---

    # Use global AsyncSqliteSaver checkpointer (initialized in FastAPI lifespan)
    # - Stores conversation state in SQLite database file
    # - Survives server restarts (persistent to disk)
    # - Supports async/await and streaming
    # - Human-in-the-loop: Pause on interrupt() calls (e.g., ask_user)
    # - Resume across sessions via thread_id
    #
    # Database file: checkpoints.db in project root
    # Checkpointer is set via set_checkpointer() during FastAPI startup

    if _global_checkpointer is None:
        logger.error("Checkpointer not initialized - cannot compile agent")
        raise RuntimeError(
            "Checkpointer not initialized. "
            "Ensure FastAPI lifespan has completed startup."
        )

    # --- Compile ---

    # Compile graph with checkpointer
    # This creates the executable agent
    logger.info("Compiling agent graph with checkpointer")
    agent = workflow.compile(checkpointer=_global_checkpointer)
    logger.info("Agent graph compiled successfully")

    return agent


# Module-level cache for performance
_agent_cache = None


def get_agent():
    """
    Get or create the expense agent (cached).

    Caching avoids recreating the graph on every request.
    Cache is reset on module reload (hot reload during development).

    Returns:
        Compiled expense agent graph
    """
    global _agent_cache
    if _agent_cache is None:
        logger.info("Creating new agent instance (cache miss)")
        _agent_cache = create_expense_agent()
    else:
        logger.debug("Returning cached agent instance")
    return _agent_cache
