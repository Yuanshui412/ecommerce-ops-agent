"""Approval gate and local merchant execution (OpenSpec §8)."""

from ecommerce_ops_agent.execution.executor import execute_approved_ticket
from ecommerce_ops_agent.execution.tickets import decide_ticket, get_ticket

__all__ = ["decide_ticket", "execute_approved_ticket", "get_ticket"]
