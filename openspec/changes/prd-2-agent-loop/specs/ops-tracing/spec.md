## ADDED Requirements

### Requirement: 在现有追踪中查看意图和工具调用
系统 SHALL 扩展现有 `agent_ops` 追踪，使意图识别结果和工具调用记录可查看，MUST NOT 另建追踪体系。`query_traces` 继续用已有 `intent` 保存意图识别结果。`query_traces` 和 `analysis_traces` SHALL 增加可空字段 `turn_id`、`pi_started`、`outer_tool_calls`、`stop_reason`、`tool_calls`。`analysis_traces` SHALL 增加可空 `intent`。

`tool_calls` 的每一项 MUST 包含：`seq`、`tool_name`、`tool_label`、`status`、`retry_count`、`error_kind`、服务端绑定的 `role` 和 `seller_id`、`related_trace_id`、`related_analysis_id`、`related_ticket_ids`。现有 `GET /traces/{trace_id}` 和 `GET /analyses/{analysis_id}` SHALL 返回这些字段。

#### Scenario: 查看一次问数的工具调用
- **WHEN** 一轮需要 Pi 的问数结束，调用方读取该轮查询追踪
- **THEN** 追踪中能看到意图识别结果、是否启动 Pi、工具调用顺序、各次状态和重试次数

#### Scenario: 直接返回也记录未启动 Pi
- **WHEN** 本轮 route 为 `clarify`、`unsupported` 或 `irrelevant`
- **THEN** 对应追踪记录 `pi_started` 为 false，且没有业务工具调用
