# ops-tracing Specification

## Purpose
为问数、分析、审批与执行留下可检索的结构化记录，并按失败阶段归档案例以便复盘与评测改进。
## Requirements
### Requirement: 问数查询记录
每次问数/取数 MUST 记录：提问、角色与范围、识别结果、生成的 SQL、校验结果、重试次数、最终状态、失败阶段、耗时、trace_id。记录 MUST 写入 `agent_ops`（或等价追踪分区），不是可选项。

#### Scenario: 成功问数可按 trace 回溯
- **WHEN** 一次问数成功完成
- **THEN** 存在可查询的 trace_id，能还原问题、SQL、状态与耗时

#### Scenario: 失败问数标注阶段
- **WHEN** 问数在校验或执行阶段失败并耗尽重试
- **THEN** 记录中含 fail_stage 与最终 failed 状态

### Requirement: 分析记录
每次分析 MUST 记录：分析问题、调用的取数 trace_id 列表、输出的原因条目与引用数值、是否有无依据结论被拦截、状态与失败阶段。

#### Scenario: 分析关联取数 traces
- **WHEN** 分析支路完成并调用了多次取数
- **THEN** analysis 记录包含这些 query_trace_ids，并能对应到 findings 引用

### Requirement: 审批与执行记录
系统 MUST 记录：建议内容、待写入载荷、审批人操作（批准/拒绝）、审批时间、执行结果、错误信息，以及关联的 analysis_id / trace_id。

#### Scenario: 批准与拒绝均可检索
- **WHEN** 用户完成一次批准或一次拒绝
- **THEN** 对应执行追踪记录可按 ticket 与决策类型检索

### Requirement: 失败案例归档
评测失败与演示失败 SHALL 按阶段归档，阶段至少覆盖：理解错误、口径错误、SQL 错误、校验误拦、分析无依据、建议越界、审批未拦住写操作、执行失败。每条案例 MUST 可回溯到原始记录 ID。

#### Scenario: 从失败案例回到原始记录
- **WHEN** 评测脚本或归档流程标记一道失败题
- **THEN** 案例含失败阶段与可回溯的 trace/analysis/ticket 标识

