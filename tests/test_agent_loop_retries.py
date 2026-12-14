from ecommerce_ops_agent.agent_loop.constants import (
    ANALYSIS_SYNTH_MAX_RETRIES,
    OTHER_TOOL_MAX_RETRIES,
    OUTER_TOOL_CALL_LIMIT,
    SQL_GENERATE_MAX_RETRIES,
    SQL_REPAIR_MAX_RETRIES,
)
from ecommerce_ops_agent.agent_loop.runner import _should_retry


def test_retry_budgets_documented():
    assert SQL_GENERATE_MAX_RETRIES == 2
    assert SQL_REPAIR_MAX_RETRIES == 2
    assert ANALYSIS_SYNTH_MAX_RETRIES == 2
    assert OTHER_TOOL_MAX_RETRIES == 2
    assert OUTER_TOOL_CALL_LIMIT == 8


def test_non_retryable():
    assert _should_retry("unsupported_metric", 0) is False
    assert _should_retry("privilege_violation", 0) is False
    assert _should_retry("bad_parameters", 0) is False
    assert _should_retry("approval_not_granted", 0) is False


def test_recoverable_retry():
    assert _should_retry("timeout", 0) is True
    assert _should_retry("timeout", 2) is False
    assert _should_retry("unparseable_output", 1) is True
