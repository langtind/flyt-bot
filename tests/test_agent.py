import pytest
from agent.graph import create_expense_agent, get_agent


def test_create_expense_agent():
    """Test that agent can be created"""
    agent = create_expense_agent()

    # Should have tools
    assert agent is not None
    # Agent should be invocable
    assert hasattr(agent, 'invoke')


def test_get_agent_singleton():
    """Test that get_agent returns singleton"""
    agent1 = get_agent()
    agent2 = get_agent()

    # Should be same instance
    assert agent1 is agent2
