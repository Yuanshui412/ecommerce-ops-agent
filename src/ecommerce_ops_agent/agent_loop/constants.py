"""Business tool whitelist and retry / outer-loop limits."""

from __future__ import annotations

from typing import Final

TOOL_LOOKUP_METRIC_CATALOG: Final = "lookup_metric_catalog"
TOOL_QUERY_METRICS: Final = "query_metrics"
TOOL_ANALYZE_OPS: Final = "analyze_ops"
TOOL_GENERATE_OPS_REPORT: Final = "generate_ops_report"

BUSINESS_TOOLS: Final[tuple[str, ...]] = (
    TOOL_LOOKUP_METRIC_CATALOG,
    TOOL_QUERY_METRICS,
    TOOL_ANALYZE_OPS,
    TOOL_GENERATE_OPS_REPORT,
)

TOOL_LABELS: Final[dict[str, str]] = {
    TOOL_LOOKUP_METRIC_CATALOG: "查指标口径",
    TOOL_QUERY_METRICS: "问数",
    TOOL_ANALYZE_OPS: "经营分析",
    TOOL_GENERATE_OPS_REPORT: "生成经营报告",
}

BUILTIN_PI_TOOLS: Final[tuple[str, ...]] = (
    "read",
    "bash",
    "powershell",
    "edit",
    "write",
    "grep",
    "find",
    "ls",
)

SQL_GENERATE_MAX_RETRIES: Final = 2
SQL_REPAIR_MAX_RETRIES: Final = 2
ANALYSIS_SYNTH_MAX_RETRIES: Final = 2
OTHER_TOOL_MAX_RETRIES: Final = 2
OUTER_TOOL_CALL_LIMIT: Final = 8

RECOVERABLE_ERROR_KINDS: Final[frozenset[str]] = frozenset(
    {"unparseable_output", "timeout"}
)

NON_RETRYABLE_ERROR_KINDS: Final[frozenset[str]] = frozenset(
    {
        "unsupported_metric",
        "privilege_violation",
        "bad_parameters",
        "approval_not_granted",
        "tool_limit",
    }
)

PI_PACKAGE_NAME: Final = "@earendil-works/pi-coding-agent"
PI_VERIFIED_VERSION: Final = "1.10.0"
