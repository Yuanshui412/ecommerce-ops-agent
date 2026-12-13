# agent-interface Specification

## Purpose
提供 FastAPI 结构化接口与从简问答界面，支撑角色选择、提问、结果展示、审批决定与追踪摘要查看。
## Requirements
### Requirement: 提问接口
系统 SHALL 提供 `POST /ask`（或等价）接口，入参至少包括 question、role、可选 seller_id、可选 session_id、可选 as_of_date。出参 MUST 能表达：status、route、answer、metrics、assumptions、time_range、scope、可选 sql 与结果表、可选 findings/suggestions/tickets、可选 clarification/caveats，以及 trace_id 和/或 analysis_id。

#### Scenario: 问数请求返回可核对载荷
- **WHEN** 客户端对可支持的问数问题调用 /ask
- **THEN** 响应包含回答、口径相关字段、范围与 trace_id，并在成功时含结果数据

#### Scenario: 追问响应
- **WHEN** 问题触发 clarify
- **THEN** 响应 route 为 clarify，并包含 clarification 问题与选项，不含猜测业务数字

### Requirement: 执行单决策接口
系统 SHALL 提供 `POST /tickets/{id}/decision`（或等价），入参含 decision=approve|reject 与可选 note。出参 MUST 返回 ticket 状态与可选 execution_result。

#### Scenario: 通过接口批准执行单
- **WHEN** 客户端对 pending_approval 票据提交 approve
- **THEN** 系统按审批-执行规则处理并返回更新后的 ticket 状态

### Requirement: 简单界面能力
界面 SHALL 支持：选择角色与卖家、输入问题、展示回答/口径/SQL/结果表/分析结论/建议；对可执行建议展示批准/拒绝控件；查看某次请求的追踪摘要。第一期 MUST NOT 要求图表 BI 或完整历史会话产品。界面与 API 文案 MUST NOT 出现「已同步淘宝/天猫/线上店铺」等表述。

#### Scenario: 界面完成审批闭环
- **WHEN** 用户在界面看到待审批建议并点击批准或拒绝
- **THEN** 界面展示决策后的状态；批准则显示本地执行结果，拒绝则明确未改库

### Requirement: 角色选择而无登录体系
第一期 MUST NOT 实现完整登录与账号体系；角色与卖家由界面选择，后端仍 MUST 按所选范围强制过滤查询与约束本地写入。

#### Scenario: 切换商家卖家后范围生效
- **WHEN** 用户在界面将角色设为商家并选择某 seller_id 后提问
- **THEN** 后续问数与可执行写入均约束在该卖家范围

