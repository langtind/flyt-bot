"""
Tests for ask_user HIL tool.

Note: These tests verify the tool definition, not full HIL flow
(full flow requires agent + checkpointer integration test).
"""
import pytest
from agent.tools import ask_user


def test_ask_user_tool_exists():
    """Verify ask_user tool is properly defined"""
    assert ask_user.name == "ask_user"
    assert "question" in ask_user.description.lower()


def test_ask_user_tool_schema():
    """Verify ask_user tool has correct input schema"""
    # Tool should accept question and context
    schema = ask_user.args_schema
    assert schema is not None

    # Check it has question field
    fields = schema.model_fields
    assert "question" in fields
